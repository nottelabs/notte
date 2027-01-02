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

    def check_then_race(
        metadata: SessionFile, file_id: str, local_dir: str, force: bool, filename: str | None = None
    ) -> Path:
        destination = checked(metadata, file_id, local_dir, force, filename)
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


# Names a server may return that a shell, a build tool, a project loader or the file
# manager would act on once they sit in the directory. Without filename= none is saved.
REFUSED_SERVER_NAMES = [
    # Hidden files: shell startup files, direnv, dotenv, package managers, git.
    ".zshrc", ".bashrc", ".bash_profile", ".profile", ".envrc", ".env", ".npmrc",
    ".gitconfig", ".gitattributes", ".tool-versions", ".git", ".ZshRc",
    # Build and project files, in any case (macOS and Windows file systems ignore case).
    "Makefile", "makefile", "GNUmakefile", "MAKEFILE", "justfile", "Rakefile", "Gemfile",
    "package.json", "pyproject.toml", "setup.py", "conftest.py", "sitecustomize.py", "go.mod",
    "Cargo.toml", "build.rs", "build.gradle", "gradlew", "pom.xml", "CMakeLists.txt", "flake.nix",
    "mise.toml", "Taskfile.yml", "desktop.ini", "autorun.inf", "binding.gyp",
    # Python source and native modules shadow a module of the same name under python -m/-c.
    "json.py", "requests.py", "json.so", "json.pyd", "index.node",
    # Files Windows runs from the working directory or acts on when the folder is opened.
    "git.exe", "git.bat", "python.cmd", "npm.com", "notte.ps1", "run.vbs", "tool.js",
    "Report.LNK", "page.url", "@x.scf", "dll.dll", "x.command", "x.desktop", "x.library-ms",
    # Windows device names, with or without an extension.
    "CON", "nul", "nul.txt", "COM1", "lpt9.log", "AUX.json", "CONIN$", "com\u00b9",
    # Trailing dots and spaces, which Windows strips: "Makefile." is Makefile.
    "Makefile.", "Makefile ", "report.txt.", "report.txt ",
    # Lookalikes a case-insensitive file system or a Unicode-folding lookup treats as a
    # refused name: Kelvin sign K, long s, fullwidth letters and a one-dot leader.
    "Ma\u212aefile", "\u017fetup.py", "\uff2dakefile", "\u2024zshrc",
    # Fullwidth forms of a trailing dot, an asterisk and a slash before an extension.
    "Makefile\uff0e", "a\uff0ab.txt", "report\uff0f.exe",
    # Control and invisible characters, and characters Windows gives a meaning.
    "report\x00.txt", "report\n.txt", "report\x1b[31m.txt", "report\x85.txt",
    "report\u202egnp.exe", "report\u200b.txt", "report:stream.txt",
    "a<b.txt", "a|b.txt", "a?b.txt", "a*b.txt", 'a"b.txt',
    # A leading dash: `tar cf out.tar *` reads it as an option (fullwidth too).
    "--checkpoint=1", "--checkpoint-action=exec=sh x.sh", "-rf", "\uff0d-help.txt",
    # The last element of a path is what is checked.
    "dir/sub/.zshrc", "..\\..\\Makefile",
    # Code and configuration that tools load from the folder by its name: config files
    # (eslint, vite, next, tailwind, playwright, jest), Go and shell sources, Terraform,
    # Compose overrides, Ansible, Homebrew and CocoaPods.
    "eslint.config.mjs", "next.config.mjs", "vite.config.ts", "tailwind.config.cjs",
    "playwright.config.js", "jest.config.json", "babel.config.json", "x_test.go", "main.go",
    "run.sh", "setup.bash", "install.zsh", "prod.tfvars", "main_override.tf", "x.auto.tfvars.json",
    "main.tf.json", "compose.override.yml", "docker-compose.override.yaml", "ansible.cfg",
    "Brewfile", "Podfile", "Fastfile", "Dangerfile", "Guardfile", "Snakefile", "Jenkinsfile",
    "configure", "BUILD", "WORKSPACE", "conftest.py", "index.ts", "x.mts", "x.rb", "x.pl",
    "x.php", "x.lua", "x.toml", "x.ini", "x.cfg", "x.yaml", "x.xsh", "x.fish", "x.nu",
    # Names with a document or data extension that tools still read on their own.
    "package.json", "PACKAGE.JSON", "composer.json", "deno.json", "nodemon.json", "vercel.json",
    "requirements.txt", "CMakeLists.txt", "pom.xml", "AGENTS.md", "CLAUDE.md", "GEMINI.md",
    "opencode.json", "mcp.json", "dprint.json",
    # An extension written with a fullwidth dot is no extension.
    "report\uff0epdf",
]  # fmt: skip

ACCEPTED_SERVER_NAMES = [
    "report.csv", "export_2026-12-24.json", "rapport-\u00e9t\u00e9.pdf", "\u5831\u544a.xlsx",
    "page.html", "screenshot.png", "Makefile.txt", "notes.md", "makefile-notes.pdf",
    "data.tar.gz", "console.log", "nullable.txt", "con-fig.txt", "COM10.txt", "make file.txt",
    "REPORT.PDF", "photo.JPEG", "vite.config.ts.download", "export.jsonl", "trace.har",
    # Not device names: a non-ASCII digit, and a space Windows keeps.
    "com\u0663.txt", "nul\u1680.log",
]  # fmt: skip


@pytest.mark.parametrize("filename", REFUSED_SERVER_NAMES)
def test_download_refuses_server_names_tools_act_on(
    files_client: FileStorageClient, tmp_path: Path, filename: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    api = fake(monkeypatch, b"planted")
    metadata = file_metadata().model_copy(update={"filename": filename})
    for force in (False, True):
        with patch.object(files_client, "metadata", return_value=metadata):
            with pytest.raises(ValueError, match="pass filename= to choose one"):
                _ = files_client.download("session-id", "file-id", str(tmp_path), force=force)

    assert list(tmp_path.iterdir()) == []
    assert api.calls == []


@pytest.mark.parametrize("filename", ACCEPTED_SERVER_NAMES)
def test_download_keeps_ordinary_server_names(
    files_client: FileStorageClient, tmp_path: Path, filename: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    _ = fake(monkeypatch, b"hello")
    metadata = file_metadata().model_copy(update={"filename": filename})
    with patch.object(files_client, "metadata", return_value=metadata):
        destination = files_client.download("session-id", "file-id", str(tmp_path))

    assert Path(destination) == tmp_path / filename
    assert Path(destination).read_bytes() == b"hello"


def test_download_saves_under_a_name_the_caller_chose(
    files_client: FileStorageClient, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _ = fake(monkeypatch, b"all:")
    metadata = file_metadata().model_copy(update={"filename": ".zshrc"})
    with patch.object(files_client, "metadata", return_value=metadata):
        destination = files_client.download("session-id", "file-id", str(tmp_path), filename="Makefile")

    assert Path(destination) == tmp_path / "Makefile"
    assert Path(destination).read_bytes() == b"all:"


def test_download_saves_under_a_long_chosen_name(
    files_client: FileStorageClient, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # The temporary file is not named after the destination, so a name near the
    # 255-byte limit still fits.
    _ = fake(monkeypatch, b"hello")
    filename = "a" * 246 + ".txt"
    with patch.object(files_client, "metadata", return_value=file_metadata()):
        destination = files_client.download("session-id", "file-id", str(tmp_path), filename=filename)

    assert Path(destination) == tmp_path / filename
    assert [p.name for p in tmp_path.iterdir()] == [filename]


def test_get_file_keeps_the_upload_name_in_the_cache(
    files_client: FileStorageClient, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # The upload cache is the SDK's own directory: an upload named .env is found there.
    _ = fake(monkeypatch, b"KEY=value")
    metadata = file_metadata().model_copy(update={"filename": ".env"})
    storage = RemoteFileStorage("session-id", _client=files_client)
    storage.upload_dir = f"{tmp_path}{os.sep}"
    page = SessionFilesPage.model_validate(
        {"files": [metadata.model_dump(mode="json")], "total": 1, "limit": 1000, "offset": 0}
    )
    with (
        patch.object(files_client, "list", return_value=page),
        patch.object(files_client, "metadata", return_value=metadata),
    ):
        destination = storage.get_file(".env")

    assert destination is not None
    assert Path(destination) == tmp_path / ".env"
    assert Path(destination).read_bytes() == b"KEY=value"
