"""Writing a local file at a name a caller or a default chose (a replay, downloaded code, a profile).

The name may already exist in a folder someone else prepared, such as a cloned repository or a
shared job folder, and be a symlink to a file elsewhere. Opening it by name would write through
the link and replace that other file. Here the content goes to a new file next to it, which then
replaces the entry itself: a symlink is replaced, never followed, and a regular file is still
overwritten. A write that fails leaves the name as it was.
"""

import os
import tempfile
from collections.abc import Generator
from contextlib import contextmanager
from pathlib import Path
from typing import IO

__all__ = ["ReplacingFile", "replace_file", "write_replacing"]


class ReplacingFile:
    """A new file next to `path`, only its owner can read or write, that `commit` moves to `path`.

    Write to `output`, then call `commit` to put the file in place, or `discard` to remove it.
    """

    def __init__(self, path: str | os.PathLike[str]) -> None:
        destination = Path(path)
        if destination.name in {"", ".", ".."}:
            raise IsADirectoryError(f"{path} names a folder, not a file")
        # The folder is resolved once for both names, so the new file and the name it replaces are
        # in the same folder even when `path` has a `..` after a symlinked folder.
        directory = destination.parent.resolve(strict=True)
        self.destination: Path = directory / destination.name
        # Not named after the destination: a long chosen name must still fit. mkstemp creates it
        # with O_EXCL and mode 0600, so nothing planted under that name is opened.
        descriptor, name = tempfile.mkstemp(dir=directory, prefix=".notte-", suffix=".part")
        self._temporary: Path = Path(name)
        try:
            if hasattr(os, "fchmod"):  # the 0600 above went through the umask
                os.fchmod(descriptor, 0o600)
            self.output: IO[bytes] = os.fdopen(descriptor, "wb")
        except BaseException:
            os.close(descriptor)
            self._temporary.unlink(missing_ok=True)
            raise

    def commit(self) -> None:
        """Close the file and move it to the destination, replacing whatever entry is there."""
        try:
            self.output.close()
            os.replace(self._temporary, self.destination)
        except BaseException:
            self._temporary.unlink(missing_ok=True)
            raise

    def discard(self) -> None:
        """Close and remove the file, leaving the destination as it was."""
        try:
            self.output.close()
        finally:
            self._temporary.unlink(missing_ok=True)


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
