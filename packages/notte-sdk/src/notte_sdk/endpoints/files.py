from __future__ import annotations

import asyncio
import os
import shutil
import tempfile
from abc import ABC
from pathlib import Path
from typing import IO, ClassVar, Generic, TypeVar, final

from notte_core.cache import CacheDirectory, ensure_cache_directory
from notte_core.storage import FileInfo, StoragePaths
from notte_core.telemetry import track_usage
from typing_extensions import override

from notte_sdk._file_names import base_name, server_file_name
from notte_sdk._generated import operations as api
from notte_sdk._generated.resources import AsyncFilesOperations, FilesOperations
from notte_sdk._requests import wire_request
from notte_sdk._transport import athread, athread_finally, athread_owned, awrite_chunks
from notte_sdk.endpoints.base import NotteEndpoint, UploadFile
from notte_sdk.types import FileSource, SessionFile, SessionFilesPage


def _get_cache_dir() -> Path:
    configured = os.getenv("NOTTE_CACHE_DIR")
    return Path(configured) if configured else ensure_cache_directory(CacheDirectory.FILES)


NOTTE_CACHE_DIR = _get_cache_dir()


def _upload_request(
    session_id: str, file_path: str, upload_file_name: str | None
) -> tuple[NotteEndpoint[SessionFile], dict[str, UploadFile]]:
    """The endpoint and the file of `upload`; raises when `file_path` is not a file."""
    path = Path(file_path)
    if not path.is_file():
        raise FileNotFoundError(f"Cannot upload file {file_path}: it is not a file")
    endpoint = api.upload_session_file(session_id, wire_request(None, {}))
    return endpoint, {"file": (upload_file_name or path.name, path)}


def _find_file(page: SessionFilesPage, session_id: str, file_id: str, offset: int) -> SessionFile | int:
    """The file when `page` has it, else the offset of the next page; raises after the last page."""
    match = next((item for item in page.files if item.id == file_id), None)
    if match is not None:
        return match
    offset += len(page.files)
    if offset >= page.total or not page.files:
        raise FileNotFoundError(f"File {file_id} was not found in session {session_id}")
    return offset


def _download_destination(
    metadata: SessionFile, file_id: str, local_dir: str, force: bool, filename: str | None = None
) -> Path:
    """Where `download` writes a file, in `local_dir`, which is created if needed: under
    `filename` when the caller chose one, else under the server's name when
    `server_file_name` accepts it."""
    if filename is not None and (filename in {"", ".", ".."} or base_name(filename, file_id) != filename):
        raise ValueError(f"filename must be a single path element: {filename!r}")
    name = filename if filename is not None else server_file_name(metadata.filename, file_id)
    directory = Path(local_dir)
    _ = directory.mkdir(parents=True, exist_ok=True)
    destination = directory / name
    # lexists: a symlink counts even when its target does not exist.
    if os.path.lexists(destination) and not force:
        raise _exists_error(destination)
    return destination


def _exists_error(destination: Path) -> FileExistsError:
    return FileExistsError(f"{destination} already exists; pass force=True to overwrite it")


def _place_download(temporary: Path, destination: Path, *, force: bool) -> None:
    """Move a finished download into place and remove `temporary`.

    With `force` it replaces the entry itself, a symlink included, never the file
    a symlink points to. Without it, it never replaces an existing entry, even one
    created after `_download_destination` checked: a hard link fails if the name
    exists, whatever it is, and does not follow a symlink. On a file system
    without hard links the name is created with O_EXCL instead, which is just as
    atomic and also refuses a symlink, and the download is copied into it.
    """
    if force:
        _ = temporary.replace(destination)
        return
    try:
        try:
            os.link(temporary, destination)
        except FileExistsError:
            raise _exists_error(destination) from None
        except OSError:
            _copy_exclusive(temporary, destination)
    finally:
        temporary.unlink(missing_ok=True)


def _copy_exclusive(source_path: Path, destination: Path) -> None:
    """Copy `source_path` to a new file at `destination`, private to its owner.

    O_EXCL refuses any entry with that name, a symlink included. A failed copy
    removes the file it created unless another download has replaced it since.
    The check and the removal are separate steps (POSIX has no conditional
    unlink), so a replacement made between them is narrowed, not ruled out; the
    hard-link path in `_place_download` never removes the name.
    """
    try:
        descriptor = os.open(destination, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    except FileExistsError:
        raise _exists_error(destination) from None
    created = os.fstat(descriptor)
    try:
        with os.fdopen(descriptor, "wb") as output, open(source_path, "rb") as source:
            shutil.copyfileobj(source, output)
    except BaseException:
        try:
            current = os.lstat(destination)
        except FileNotFoundError:
            pass
        else:
            if (current.st_dev, current.st_ino) == (created.st_dev, created.st_ino):
                destination.unlink()
        raise


def _partial_file(destination: Path) -> IO[bytes]:
    """The temporary file a download is written to, next to its destination."""
    return tempfile.NamedTemporaryFile(
        mode="wb",
        dir=destination.parent,
        # Not named after the destination: a long chosen name must still fit.
        prefix=".notte-download-",
        suffix=".part",
        delete=False,
    )


def _discard_partial(output: IO[bytes]) -> None:
    output.close()
    Path(output.name).unlink(missing_ok=True)


@final
class FileStorageClient(FilesOperations):
    """Client for session-owned uploads and browser downloads."""

    @track_usage("cloud.files.upload")
    def upload(self, session_id: str, file_path: str, upload_file_name: str | None = None) -> SessionFile:
        return self._request_upload(*_upload_request(session_id, file_path, upload_file_name))

    def metadata(self, session_id: str, file_id: str) -> SessionFile:
        offset = 0
        while True:
            found = _find_file(self.list(session_id, limit=1000, offset=offset), session_id, file_id, offset)
            if isinstance(found, SessionFile):
                return found
            offset = found

    @track_usage("cloud.files.download")
    def download(
        self, session_id: str, file_id: str, local_dir: str = ".", *, force: bool = False, filename: str | None = None
    ) -> str:
        """Save a session file in `local_dir` and return its path.

        Without `filename` the file keeps the name the server returned, reduced to its
        last element; a name that is not a document, data, media or archive file, or that a tool
        reads on its own (a hidden file such as `.zshrc`, `Makefile`, `vite.config.ts`,
        `run.sh`, `package.json`, `AGENTS.md`) raises `ValueError`: pass `filename` to
        choose one (a single path element). An existing file is kept unless `force` is set.
        """
        metadata = self.metadata(session_id, file_id)
        destination = _download_destination(metadata, file_id, local_dir, force, filename)
        temporary: Path | None = None
        try:
            with self._stream_bytes(api.download_session_file(session_id, file_id)) as chunks:
                with _partial_file(destination) as output:
                    temporary = Path(output.name)
                    for chunk in chunks:
                        _ = output.write(chunk)
            _place_download(temporary, destination, force=force)
            temporary = None
        finally:
            if temporary is not None:
                temporary.unlink(missing_ok=True)
        return str(destination)


@final
class AsyncFileStorageClient(AsyncFilesOperations):
    """The async twin of `FileStorageClient`, for `AsyncNotteClient`. Local files are read and
    written in worker threads; an uploaded file is read whole before it is sent."""

    @track_usage("cloud.files.upload")
    async def upload(self, session_id: str, file_path: str, upload_file_name: str | None = None) -> SessionFile:
        endpoint, files = await asyncio.to_thread(_upload_request, session_id, file_path, upload_file_name)
        return await self._request_upload(endpoint, files)

    async def metadata(self, session_id: str, file_id: str) -> SessionFile:
        offset = 0
        while True:
            found = _find_file(await self.list(session_id, limit=1000, offset=offset), session_id, file_id, offset)
            if isinstance(found, SessionFile):
                return found
            offset = found

    @track_usage("cloud.files.download")
    async def download(
        self, session_id: str, file_id: str, local_dir: str = ".", *, force: bool = False, filename: str | None = None
    ) -> str:
        """Save a session file in `local_dir` and return its path.

        Without `filename` the file keeps the name the server returned, reduced to its
        last element; a name that is not a document, data, media or archive file, or that a tool
        reads on its own (a hidden file such as `.zshrc`, `Makefile`, `vite.config.ts`,
        `run.sh`, `package.json`, `AGENTS.md`) raises `ValueError`: pass `filename` to
        choose one (a single path element). An existing file is kept unless `force` is set.
        """
        metadata = await self.metadata(session_id, file_id)
        destination = await asyncio.to_thread(_download_destination, metadata, file_id, local_dir, force, filename)
        temporary: Path | None = None
        try:
            async with self._stream_bytes(api.download_session_file(session_id, file_id)) as chunks:
                # A cancellation while the file is created still removes it.
                output = await athread_owned(_discard_partial, _partial_file, destination)
                temporary = Path(output.name)
                try:
                    await awrite_chunks(chunks, output)
                finally:
                    await athread_finally(output.close)
            # athread waits for the placement to finish before a cancellation
            # propagates, so no copy is still writing the destination after it.
            await athread(_place_download, temporary, destination, force=force)
            temporary = None
        finally:
            if temporary is not None:
                await athread_finally(temporary.unlink, missing_ok=True)
        return str(destination)


TFiles = TypeVar("TFiles", FileStorageClient, AsyncFileStorageClient)


# What `RemoteFileStorage` and `AsyncRemoteFileStorage` share: the session binding, without I/O.
class _SessionStorage(StoragePaths, ABC, Generic[TFiles]):
    _CLIENT: ClassVar[str] = "FileStorageClient"

    def __init__(self, session_id: str | None = None, *, _client: TFiles | None = None):
        if _client is None:
            raise ValueError(f"{self._CLIENT} is required")
        self.client: TFiles = _client
        self._session_id: str | None = session_id
        super().__init__(upload_dir=str(NOTTE_CACHE_DIR / "uploads"), download_dir=str(NOTTE_CACHE_DIR / "downloads"))

    @property
    @override
    def is_remote(self) -> bool:
        return True

    def set_session_id(self, session_id: str) -> None:
        self._session_id = session_id

    def _bind(self, session_id: str) -> bool:
        """Bind this storage to `session_id` unless another session owns it; whether it is bound to it."""
        if self._session_id is None:
            self._session_id = session_id
            return True
        return self._session_id == session_id

    @property
    def session_id(self) -> str:
        if self._session_id is None:
            raise ValueError("A session ID is required for every file operation")
        return self._session_id

    @staticmethod
    def _named(page: SessionFilesPage, name: str) -> SessionFile | None:
        return next((file for file in page.files if file.filename == name), None)

    @staticmethod
    def _file_info(file: SessionFile) -> FileInfo:
        return FileInfo(
            name=file.filename, size=file.size, file_ext=Path(file.filename).suffix, updated_at=file.created_at
        )


class RemoteFileStorage(_SessionStorage[FileStorageClient]):
    """Session-owned file storage with synchronous upload and download operations."""

    def for_session(self, session_id: str) -> RemoteFileStorage:
        """Bind this storage once, cloning it when another session already owns it."""
        return self if self._bind(session_id) else RemoteFileStorage(session_id, _client=self.client)

    def upload(self, file_path: str, upload_file_name: str | None = None) -> SessionFile:
        return self.client.upload(self.session_id, file_path, upload_file_name)

    def list(self, source: FileSource | str | None = None, *, limit: int = 100, offset: int = 0) -> SessionFilesPage:
        return self.client.list(self.session_id, source=source, limit=limit, offset=offset)

    def download(self, file_id: str, local_dir: str = ".", *, force: bool = False, filename: str | None = None) -> str:
        """Save a session file in `local_dir` and return its path.

        Without `filename` the file keeps the name the server returned, reduced to its
        last element; a name that is not a document, data, media or archive file, or that a tool
        reads on its own (a hidden file such as `.zshrc`, `Makefile`, `vite.config.ts`,
        `run.sh`, `package.json`, `AGENTS.md`) raises `ValueError`: pass `filename` to
        choose one (a single path element). An existing file is kept unless `force` is set.
        """
        return self.client.download(self.session_id, file_id, local_dir, force=force, filename=filename)

    def delete(self, file_id: str) -> None:
        self.client.delete(self.session_id, file_id)

    def get_file(self, name: str) -> str | None:
        """Return the local path for an uploaded file, or None if it is absent."""
        assert self.upload_dir is not None
        match = self._named(self.list(FileSource.USER_UPLOAD, limit=1000), name)
        if match is None:
            return None
        # The SDK's own cache directory, where nothing acts on a file's name: keep the upload's name.
        return self.download(match.id, self.upload_dir, force=True, filename=base_name(match.filename, match.id))

    def set_file(self, path: str) -> bool:
        """Upload a file from its local path."""
        _ = self.upload(path)
        return True

    def list_uploaded_files(self) -> list[FileInfo]:
        """List uploaded files."""
        return [self._file_info(file) for file in self.list(FileSource.USER_UPLOAD, limit=1000).files]

    def list_downloaded_files(self) -> list[FileInfo]:
        """List browser downloads."""
        return [self._file_info(file) for file in self.list(FileSource.SESSION_DOWNLOAD, limit=1000).files]

    def instructions(self) -> str:
        """Return LLM instructions listing available uploads."""
        files = ", ".join(file.name for file in self.list_uploaded_files())
        return f"(the following files are available at these paths: {files})" if files else ""


class AsyncRemoteFileStorage(_SessionStorage[AsyncFileStorageClient]):
    """The async twin of `RemoteFileStorage`, from `AsyncNotteClient.FileStorage`.

    All file operations are coroutines, including `list_uploaded_files` and
    `list_downloaded_files`.
    """

    _CLIENT: ClassVar[str] = "AsyncFileStorageClient"

    def for_session(self, session_id: str) -> AsyncRemoteFileStorage:
        """Bind this storage once, cloning it when another session already owns it."""
        return self if self._bind(session_id) else AsyncRemoteFileStorage(session_id, _client=self.client)

    async def upload(self, file_path: str, upload_file_name: str | None = None) -> SessionFile:
        return await self.client.upload(self.session_id, file_path, upload_file_name)

    async def list(
        self, source: FileSource | str | None = None, *, limit: int = 100, offset: int = 0
    ) -> SessionFilesPage:
        return await self.client.list(self.session_id, source=source, limit=limit, offset=offset)

    async def download(
        self, file_id: str, local_dir: str = ".", *, force: bool = False, filename: str | None = None
    ) -> str:
        """Save a session file in `local_dir` and return its path.

        Without `filename` the file keeps the name the server returned, reduced to its
        last element; a name that is not a document, data, media or archive file, or that a tool
        reads on its own (a hidden file such as `.zshrc`, `Makefile`, `vite.config.ts`,
        `run.sh`, `package.json`, `AGENTS.md`) raises `ValueError`: pass `filename` to
        choose one (a single path element). An existing file is kept unless `force` is set.
        """
        return await self.client.download(self.session_id, file_id, local_dir, force=force, filename=filename)

    async def delete(self, file_id: str) -> None:
        await self.client.delete(self.session_id, file_id)

    async def get_file(self, name: str) -> str | None:
        assert self.upload_dir is not None
        match = self._named(await self.list(FileSource.USER_UPLOAD, limit=1000), name)
        if match is None:
            return None
        # The SDK's own cache directory, where nothing acts on a file's name: keep the upload's name.
        return await self.download(match.id, self.upload_dir, force=True, filename=base_name(match.filename, match.id))

    async def set_file(self, path: str) -> bool:
        _ = await self.upload(path)
        return True

    async def alist_uploaded_files(self) -> list[FileInfo]:
        return [self._file_info(file) for file in (await self.list(FileSource.USER_UPLOAD, limit=1000)).files]

    async def alist_downloaded_files(self) -> list[FileInfo]:
        return [self._file_info(file) for file in (await self.list(FileSource.SESSION_DOWNLOAD, limit=1000)).files]

    async def list_uploaded_files(self) -> list[FileInfo]:
        """List uploaded files."""
        return await self.alist_uploaded_files()

    async def list_downloaded_files(self) -> list[FileInfo]:
        """List browser downloads."""
        return await self.alist_downloaded_files()

    async def instructions(self) -> str:
        """Return LLM instructions listing available uploads."""
        files = ", ".join(file.name for file in await self.list_uploaded_files())
        return f"(the following files are available at these paths: {files})" if files else ""
