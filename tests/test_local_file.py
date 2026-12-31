"""`notte_core.local_file`: writing a file at a name a caller or a default chose."""

import os
import subprocess
import sys
from pathlib import Path

import pytest
from notte_core.local_file import replace_file, write_replacing

from tests.test_local_writes_replace_symlinks import VICTIM, assert_replaced, planted

pytestmark = pytest.mark.skipif(os.name != "posix", reason="symlinks need privileges on Windows")


def test_replaces_a_symlink_not_its_target(tmp_path: Path) -> None:
    link, victim = planted(tmp_path, "out.bin")
    write_replacing(link, b"new")
    assert_replaced(link, victim, b"new")


def test_replaces_a_dangling_symlink(tmp_path: Path) -> None:
    link = tmp_path / "out.bin"
    link.symlink_to(tmp_path / "missing" / "target")
    write_replacing(link, b"new")
    assert not link.is_symlink() and link.read_bytes() == b"new"
    assert not (tmp_path / "missing").exists()


def test_overwrites_a_regular_file(tmp_path: Path) -> None:
    target = tmp_path / "out.bin"
    _ = target.write_bytes(b"old content, longer")
    write_replacing(target, b"new")
    assert target.read_bytes() == b"new"


def test_writes_text(tmp_path: Path) -> None:
    link, victim = planted(tmp_path, "code.py")
    write_replacing(link, "print('é')\n")
    assert_replaced(link, victim, "print('é')\n".encode())


def test_a_failed_write_leaves_the_name_as_it_was(tmp_path: Path) -> None:
    link, victim = planted(tmp_path, "out.bin")
    with pytest.raises(RuntimeError):
        with replace_file(link) as output:
            _ = output.write(b"partial")
            raise RuntimeError("download failed")
    assert link.is_symlink() and victim.read_bytes() == VICTIM
    assert [entry.name for entry in link.parent.iterdir()] == ["out.bin"]


def test_a_failed_rename_removes_its_temporary_file(tmp_path: Path) -> None:
    (tmp_path / "folder").mkdir()
    with pytest.raises(OSError):
        write_replacing(tmp_path / "folder", b"x")
    assert sorted(entry.name for entry in tmp_path.iterdir()) == ["folder"]


@pytest.mark.parametrize("name", [".", ".."])
def test_refuses_a_name_that_is_a_folder(tmp_path: Path, name: str) -> None:
    with pytest.raises(IsADirectoryError):
        write_replacing(tmp_path / name, b"x")


def test_a_relative_name_lands_in_the_current_folder(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.chdir(tmp_path)
    link, victim = planted(tmp_path, "replay.mp4")
    monkeypatch.chdir(link.parent)
    write_replacing("replay.mp4", b"video")
    assert_replaced(link, victim, b"video")


@pytest.mark.parametrize("suffix", ["/", "/."])
def test_refuses_a_folder_form_of_an_existing_name(tmp_path: Path, suffix: str) -> None:
    target = tmp_path / "out.bin"
    _ = target.write_bytes(b"keep")
    with pytest.raises(IsADirectoryError):
        write_replacing(f"{target}{suffix}", b"x")
    assert target.read_bytes() == b"keep"
    assert [entry.name for entry in tmp_path.iterdir()] == ["out.bin"]


@pytest.mark.skipif(sys.platform != "darwin", reason="macOS ACLs")
def test_a_replaced_file_gets_no_acl_from_its_folder(tmp_path: Path) -> None:
    target = tmp_path / "out.bin"
    write_replacing(target, b"private")
    # A folder that grants everyone read on new files, added after the file was made private.
    _ = subprocess.run(["/bin/chmod", "+a", "everyone allow read,file_inherit", str(tmp_path)], check=True)
    _ = (tmp_path / "probe").write_bytes(b"")
    assert "everyone" in acl(tmp_path / "probe")  # the folder does pass the entry to new files
    (tmp_path / "probe").unlink()
    write_replacing(target, b"replaced")
    assert target.read_bytes() == b"replaced"
    assert acl(target) == ""


def acl(path: Path) -> str:
    """The ACL lines `ls -le` prints under the file's own line (empty without ACL entries)."""
    lines = subprocess.run(["/bin/ls", "-le", str(path)], check=True, capture_output=True, text=True).stdout
    return "".join(lines.splitlines(keepends=True)[1:])
