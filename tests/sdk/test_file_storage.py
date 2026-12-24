import os
import stat
from pathlib import Path
from typing import IO
from unittest.mock import Mock, patch

import pytest
from notte_sdk.endpoints import files as files_module
from notte_sdk.endpoints.files import FileStorageClient, RemoteFileStorage
from notte_sdk.errors import NotteAPIError
from notte_sdk.types import FileSource, SessionFile, SessionFilesPage

from tests.sdk.test_generated_endpoints import fake

# A path argument, as os.link takes it.
StrPath = str | os.PathLike[str]


@pytest.fixture
def files_client() -> FileStorageClient:
    with patch.object(FileStorageClient, "check_and_warn_version_mismatch"):
        return FileStorageClient(
            Mock(),
            api_key="test-api-key",  # pragma: allowlist secret
            server_url="https://api.notte.test",
        )


def file_metadata() -> SessionFile:
    return SessionFile.model_validate(
        {
            "id": "file-id",
            "session_id": "session-id",
            "filename": "input.txt",
            "mime_type": "text/plain",
            "size": 5,
            "checksum": "a" * 64,
            "created_at": "2026-08-21T00:00:00Z",
            "expires_at": "2026-08-22T00:00:00Z",
            "source": "user_upload",
        }
    )


def test_every_operation_requires_a_session(files_client: FileStorageClient) -> None:
    storage = RemoteFileStorage(_client=files_client)
    with pytest.raises(ValueError, match="session ID"):
        storage.list()


def test_list_uses_session_endpoint(files_client: FileStorageClient, monkeypatch: pytest.MonkeyPatch) -> None:
    session = fake(
        monkeypatch,
        {
            # A server that predates `browser_download_id` leaves it out.
            "files": [file_metadata().model_dump(mode="json", exclude={"browser_download_id"})],
            "total": 1,
            "limit": 100,
            "offset": 0,
        },
    )
    result = files_client.list("session-id", source=FileSource.USER_UPLOAD)
    assert isinstance(result, SessionFilesPage)
    assert result.files[0].id == "file-id"
    assert session.calls[0].url == "https://api.notte.test/sessions/session-id/files"
    assert session.calls[0].params == {"source": "user_upload"}
    assert result.files[0].browser_download_id is None


def test_listed_downloads_carry_the_browser_download_id(
    files_client: FileStorageClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    downloads = [
        {
            **file_metadata().model_dump(mode="json"),
            "id": file_id,
            "source": "session_download",
            "browser_download_id": guid,
        }
        for file_id, guid in (("new", "guid-new"), ("old", "guid-old"))
    ]
    _ = fake(monkeypatch, {"files": downloads, "total": 2, "limit": 100, "offset": 0})
    result = files_client.list("session-id", source=FileSource.SESSION_DOWNLOAD)
    assert [(file.id, file.browser_download_id) for file in result.files] == [("new", "guid-new"), ("old", "guid-old")]


def test_download_is_id_based(files_client: FileStorageClient, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    api = fake(monkeypatch, b"hello")
    with patch.object(files_client, "metadata", return_value=file_metadata()):
        destination = files_client.download("session-id", "file-id", str(tmp_path))

    assert Path(destination).read_bytes() == b"hello"
    assert [(c.method, c.url) for c in api.calls] == [
        ("GET", "https://api.notte.test/sessions/session-id/files/file-id")
    ]
    assert api.calls[0].headers["Authorization"] == "Bearer test-api-key"  # pragma: allowlist secret
    assert api.bodies[0].closed


def test_download_error_raises_api_error(
    files_client: FileStorageClient, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    api = fake(monkeypatch, {"detail": "File not found"}, 404)
    with patch.object(files_client, "metadata", return_value=file_metadata()):
        with pytest.raises(NotteAPIError) as error:
            _ = files_client.download("session-id", "file-id", str(tmp_path))

    assert error.value.status_code == 404
    assert error.value.error == {"detail": "File not found"}
    assert api.bodies[0].closed
    assert list(tmp_path.iterdir()) == []


@pytest.mark.parametrize("filename", ["../../secret.txt", "..\\..\\secret.txt", "/tmp/secret.txt"])
def test_download_sanitizes_server_filename(
    files_client: FileStorageClient, tmp_path: Path, filename: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    _ = fake(monkeypatch, b"hello")
    metadata = file_metadata().model_copy(update={"filename": filename})
    with patch.object(files_client, "metadata", return_value=metadata):
        destination = files_client.download("session-id", "file-id", str(tmp_path))

    assert Path(destination) == tmp_path / "secret.txt"
    assert Path(destination).read_bytes() == b"hello"


def test_download_does_not_follow_predictable_temporary_symlink(
    files_client: FileStorageClient, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    outside = tmp_path.parent / "outside.txt"
    outside.write_text("safe")
    (tmp_path / ".input.txt.part").symlink_to(outside)
    _ = fake(monkeypatch, b"download")
    with patch.object(files_client, "metadata", return_value=file_metadata()):
        destination = files_client.download("session-id", "file-id", str(tmp_path))

    assert Path(destination).read_bytes() == b"download"
    assert outside.read_text() == "safe"


def test_download_never_replaces_a_file_created_during_the_transfer(
    files_client: FileStorageClient, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # The existence check passes, then another writer takes the name before the
    # download is placed: that file is kept and the download is refused.
    checked = files_module._download_destination

    def check_then_race(metadata: SessionFile, file_id: str, local_dir: str, force: bool) -> Path:
        destination = checked(metadata, file_id, local_dir, force)
        _ = destination.write_text("written meanwhile")
        return destination

    monkeypatch.setattr(files_module, "_download_destination", check_then_race)
    _ = fake(monkeypatch, b"download")
    with patch.object(files_client, "metadata", return_value=file_metadata()):
        with pytest.raises(FileExistsError):
            _ = files_client.download("session-id", "file-id", str(tmp_path))

    assert (tmp_path / "input.txt").read_text() == "written meanwhile"
    assert [p.name for p in tmp_path.iterdir()] == ["input.txt"]


@pytest.mark.parametrize("hard_links", [True, False])
def test_place_download_never_replaces_or_follows(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, hard_links: bool
) -> None:
    if not hard_links:
        # A file system without hard links (FAT, exFAT, some network shares).
        def no_link(src: StrPath, dst: StrPath) -> None:
            raise PermissionError(1, "Operation not permitted")

        monkeypatch.setattr(files_module.os, "link", no_link)
    outside = tmp_path / "outside.txt"
    _ = outside.write_text("safe")
    for name, prepare in {
        "existing.txt": lambda p: p.write_text("keep"),
        "link.txt": lambda p: p.symlink_to(outside),
        "dangling.txt": lambda p: p.symlink_to(tmp_path / "missing.txt"),
    }.items():
        destination = tmp_path / name
        _ = prepare(destination)
        temporary = tmp_path / f".{name}.part"
        _ = temporary.write_bytes(b"download")
        with pytest.raises(FileExistsError):
            files_module._place_download(temporary, destination, force=False)
        assert not temporary.exists()
    assert (tmp_path / "existing.txt").read_text() == "keep"
    assert outside.read_text() == "safe"
    assert not (tmp_path / "missing.txt").exists()

    temporary = tmp_path / ".new.part"
    _ = temporary.write_bytes(b"download")
    files_module._place_download(temporary, tmp_path / "new.txt", force=False)
    assert (tmp_path / "new.txt").read_bytes() == b"download"
    assert not temporary.exists()

    # force replaces the symlink itself, never the file it points to.
    temporary = tmp_path / ".link.part"
    _ = temporary.write_bytes(b"forced")
    files_module._place_download(temporary, tmp_path / "link.txt", force=True)
    assert not (tmp_path / "link.txt").is_symlink()
    assert (tmp_path / "link.txt").read_bytes() == b"forced"
    assert outside.read_text() == "safe"


def _without_hard_links(monkeypatch: pytest.MonkeyPatch) -> None:
    def no_link(src: StrPath, dst: StrPath) -> None:
        raise PermissionError(1, "Operation not permitted")

    monkeypatch.setattr(files_module.os, "link", no_link)


def test_place_download_copy_is_private(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    # The copy made where hard links are unavailable is as private as the
    # temporary file, whatever the umask.
    _without_hard_links(monkeypatch)
    previous = os.umask(0o022)
    try:
        temporary = tmp_path / ".private.part"
        _ = temporary.write_bytes(b"download")
        temporary.chmod(0o600)
        files_module._place_download(temporary, tmp_path / "private.txt", force=False)
    finally:
        _ = os.umask(previous)
    assert stat.S_IMODE((tmp_path / "private.txt").stat().st_mode) == 0o600


def test_failed_copy_keeps_a_download_placed_meanwhile(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    # Another download replaces the name (force=True) while this copy runs, then
    # the copy fails: the other download is kept.
    _without_hard_links(monkeypatch)
    destination = tmp_path / "report.txt"
    other = tmp_path / ".other.part"
    _ = other.write_bytes(b"other download")

    def copy_then_fail(source: IO[bytes], output: IO[bytes]) -> None:
        _ = other.replace(destination)
        raise OSError(28, "No space left on device")

    monkeypatch.setattr(files_module.shutil, "copyfileobj", copy_then_fail)
    temporary = tmp_path / ".report.part"
    _ = temporary.write_bytes(b"download")
    with pytest.raises(OSError, match="No space left"):
        files_module._place_download(temporary, destination, force=False)
    assert destination.read_bytes() == b"other download"
    assert not temporary.exists()


def test_failed_copy_removes_its_own_file(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    _without_hard_links(monkeypatch)

    def fail(source: IO[bytes], output: IO[bytes]) -> None:
        raise OSError(28, "No space left on device")

    monkeypatch.setattr(files_module.shutil, "copyfileobj", fail)
    temporary = tmp_path / ".report.part"
    _ = temporary.write_bytes(b"download")
    with pytest.raises(OSError, match="No space left"):
        files_module._place_download(temporary, tmp_path / "report.txt", force=False)
    assert list(tmp_path.iterdir()) == []


def test_remote_storage_upload_is_session_scoped(files_client: FileStorageClient, tmp_path: Path) -> None:
    local = tmp_path / "input.txt"
    local.write_text("hello")
    metadata = file_metadata()
    with patch.object(files_client, "upload", return_value=metadata) as upload:
        result = RemoteFileStorage("session-id", _client=files_client).upload(str(local))

    assert result == metadata
    upload.assert_called_once_with("session-id", str(local), None)


def test_remote_storage_is_cloned_when_reused_across_sessions(files_client: FileStorageClient) -> None:
    storage = RemoteFileStorage(_client=files_client)

    first = storage.for_session("session-a")
    second = storage.for_session("session-b")

    assert first is storage
    assert first.session_id == "session-a"
    assert second is not storage
    assert second.session_id == "session-b"
    assert second.client is storage.client
