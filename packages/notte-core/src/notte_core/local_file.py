"""Writing a local file at a name a caller or a default chose (a replay, downloaded code, a profile).

The name may already exist in a folder someone else prepared, such as a cloned repository or a
shared job folder, and be a symlink to a file elsewhere. Opening it by name would write through
the link and replace that other file. Here the content goes to a new file next to it, which then
replaces the entry itself: a symlink is replaced, never followed, and a regular file is still
overwritten. A write that fails leaves the name as it was.
"""

import os
import subprocess
import sys
import tempfile
from collections.abc import Generator
from contextlib import contextmanager
from pathlib import Path
from typing import IO

__all__ = ["ReplacingFile", "make_private_directory", "replace_file", "write_replacing"]


def make_private_directory(path: Path) -> None:
    """Make a folder `mkdtemp` just created private, so files created inside get no other access."""
    path.chmod(0o700)  # mkdtemp's 0700 went through the umask, which may have dropped search access
    if sys.platform == "darwin":
        # Mode bits do not override macOS ACL entries, and a new folder inherits its parent's
        # inheritable ones (a shared folder granting others read on new files): remove them all,
        # so the file created inside inherits none.
        _ = subprocess.run(["/bin/chmod", "-N", str(path)], check=True, capture_output=True)


class ReplacingFile:
    """A new file next to `path`, only its owner can read or write, that `commit` moves to `path`.

    Write to `output`, then call `commit` to put the file in place, or `discard` to remove it.
    On Linux and macOS the file is created inside a private staging folder in the same folder, so
    it gets no ACL entries from the folder and nobody else can open it while it is written.
    Windows has no mode bits: the file is created next to `path` and gets the folder's permissions.
    """

    def __init__(self, path: str | os.PathLike[str]) -> None:
        # Checked on the raw name: `Path` drops a trailing separator or `/.`, which name a folder.
        if os.path.basename(os.fspath(path)) in {"", ".", ".."}:
            raise IsADirectoryError(f"{os.fspath(path)} names a folder, not a file")
        destination = Path(path)
        # The folder is resolved once for both names, so the new file and the name it replaces are
        # in the same folder even when `path` has a `..` after a symlinked folder.
        directory = destination.parent.resolve(strict=True)
        self.destination: Path = directory / destination.name
        # Not named after the destination: a long chosen name must still fit. The file is created
        # with O_EXCL and mode 0600, so nothing planted under that name is opened.
        self._staging: Path | None = None
        if os.name == "posix":
            self._staging = Path(tempfile.mkdtemp(dir=directory, prefix=".notte-"))
            self._temporary: Path = self._staging / "file"
            try:
                make_private_directory(self._staging)
                flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW
                descriptor = os.open(self._temporary, flags, 0o600)
            except BaseException:
                self._staging.rmdir()
                raise
        else:
            descriptor, name = tempfile.mkstemp(dir=directory, prefix=".notte-", suffix=".part")
            self._temporary = Path(name)
        try:
            if hasattr(os, "fchmod"):  # the 0600 above went through the umask
                os.fchmod(descriptor, 0o600)
            self.output: IO[bytes] = os.fdopen(descriptor, "wb")
        except BaseException:
            os.close(descriptor)
            self._remove()
            raise

    def commit(self) -> None:
        """Close the file and move it to the destination, replacing whatever entry is there."""
        try:
            self.output.close()
            os.replace(self._temporary, self.destination)
        finally:
            self._remove()

    def discard(self) -> None:
        """Close and remove the file, leaving the destination as it was."""
        try:
            self.output.close()
        finally:
            self._remove()

    def _remove(self) -> None:
        self._temporary.unlink(missing_ok=True)
        if self._staging is not None:
            self._staging.rmdir()
            self._staging = None


@contextmanager
def replace_file(path: str | os.PathLike[str]) -> Generator[IO[bytes]]:
    """A binary file to write that replaces `path` when the block ends, or is removed if it raises."""
    file = ReplacingFile(path)
    try:
        yield file.output
    except BaseException:
        file.discard()
        raise
    file.commit()


def write_replacing(path: str | os.PathLike[str], content: bytes | str) -> None:
    """Replace `path` with a file holding `content` (text is written as UTF-8)."""
    data = content.encode("utf-8") if isinstance(content, str) else content
    with replace_file(path) as output:
        _ = output.write(data)
