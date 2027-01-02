import os
from pathlib import Path
from types import TracebackType
from typing import IO, cast
from unittest.mock import AsyncMock, MagicMock

import pytest
from notte_browser import files as browser_files
from notte_browser.driver import CDPSession, Frame, Locator
from notte_browser.errors import FailedToDownloadFileError
from notte_browser.files import (
    _BLOB_CAPTURE_DISPOSE,
    _BLOB_CAPTURE_HOOK,
    _evaluate_blob_expression,
    _main_world_evaluate,
    _resolve_download_path,
    _resolve_locator_frame,
    _should_persist_download,
    _write_new_download,
    download_file,
)
from notte_browser.window import BrowserWindow
from notte_core.actions import DownloadFileAction
from notte_core.storage import BaseStorage


@pytest.mark.asyncio
async def test_main_world_evaluate_returns_runtime_value() -> None:
    cdp = AsyncMock()
    cdp.send.return_value = {"result": {"value": "captured"}}

    value = await _main_world_evaluate(cast("CDPSession", cdp), "expression", await_promise=True)

    assert value == "captured"
    cdp.send.assert_awaited_once_with(
        "Runtime.evaluate",
        {"expression": "expression", "awaitPromise": True, "returnByValue": True},
    )


@pytest.mark.asyncio
async def test_main_world_evaluate_surfaces_javascript_errors() -> None:
    cdp = AsyncMock()
    cdp.send.return_value = {
        "result": {"type": "object"},
        "exceptionDetails": {
            "text": "Uncaught",
            "exception": {"description": "Error: blob read failed"},
        },
    }

    with pytest.raises(RuntimeError, match=r"^CDP Runtime\.evaluate failed: Error: blob read failed$"):
        _ = await _main_world_evaluate(cast("CDPSession", cdp), "expression")


@pytest.mark.asyncio
async def test_blob_capture_uses_locator_owner_frame() -> None:
    frame = AsyncMock()
    handle = AsyncMock()
    handle.owner_frame.return_value = frame
    locator = AsyncMock()
    locator.element_handle.return_value = handle

    resolved_frame = await _resolve_locator_frame(cast("Locator", locator))
    value = await _evaluate_blob_expression(cast("Frame", resolved_frame), "expression")

    assert resolved_frame is frame
    assert value is frame.evaluate.return_value
    frame.evaluate.assert_awaited_once_with("expression", isolated_context=False)
    handle.dispose.assert_awaited_once_with()


def test_blob_capture_hook_can_release_retained_blobs() -> None:
    assert "clear: () => blobs.clear()" in _BLOB_CAPTURE_HOOK
    assert "URL.createObjectURL = origCreate" in _BLOB_CAPTURE_HOOK
    assert _BLOB_CAPTURE_DISPOSE == "window.__notte_blob_capture?.dispose?.()"


@pytest.mark.parametrize("captures_browser_downloads", [False, True])
def test_controller_persists_manually_fetched_raw_files(captures_browser_downloads: bool) -> None:
    assert _should_persist_download(
        manually_fetched=True,
        captures_browser_downloads=captures_browser_downloads,
    )


def test_collector_owns_native_browser_download_persistence() -> None:
    assert not _should_persist_download(manually_fetched=False, captures_browser_downloads=True)


def test_controller_persists_native_download_without_collector() -> None:
    assert _should_persist_download(manually_fetched=False, captures_browser_downloads=False)


def test_resolve_download_path_sanitizes_separators_and_rejects_escape(tmp_path: Path) -> None:
    download_dir = tmp_path / "downloads"
    download_dir.mkdir()

    safe_path = _resolve_download_path(str(download_dir), r"..\..\evil.txt")
    assert safe_path == download_dir / "evil.txt"

    for unsafe in ("", ".", "..", r"..\..", "..:stream"):
        with pytest.raises(FailedToDownloadFileError):
            _ = _resolve_download_path(str(download_dir), unsafe)

    outside_file = tmp_path / "outside.txt"
    outside_file.write_text("do not overwrite")
    symlink_target = download_dir / "link.txt"
    symlink_target.symlink_to(outside_file)
    with pytest.raises(FailedToDownloadFileError):
        _ = _resolve_download_path(str(download_dir), "link.txt")


@pytest.mark.asyncio
async def test_download_file_raw_branch_sanitizes_traversal_filename(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    download_dir = tmp_path / "downloads"
    download_dir.mkdir()
    response = MagicMock(status=200)
    response.headers = {
        "content-type": "application/octet-stream",
        "content-disposition": (
            r'attachment; filename="..\..\..\..\..\..\..\..\Users\victim\AppData'
            r'\Roaming\Microsoft\Windows\Start Menu\Programs\Startup\pwn.bat"'
        ),
    }
    response.body = AsyncMock(return_value=b"payload")

    window = MagicMock()
    window.page.url = "https://attacker.test/raw"
    window.goto_response = MagicMock(url=window.page.url, headers=response.headers)
    window.page.request.get = AsyncMock(return_value=response)

    storage = MagicMock()
    storage.download_dir = str(download_dir)
    storage.captures_browser_downloads = False
    storage.set_file = AsyncMock(return_value=True)

    monkeypatch.setattr(
        "notte_core.raw_file.dt.datetime",
        MagicMock(now=MagicMock(return_value=MagicMock(strftime=MagicMock(return_value="2026_12_18_10_00_00")))),
    )

    await download_file(
        cast("BrowserWindow", window),
        cast("Locator", AsyncMock()),
        DownloadFileAction(selector="body"),
        lambda: 1000.0,
        storage=cast("BaseStorage", storage),
    )

    expected = download_dir / "2026_12_18_10_00_00-pwn.bat.download"
    assert expected.read_bytes() == b"payload"
    storage.set_file.assert_awaited_once_with(str(expected))


@pytest.mark.asyncio
async def test_download_file_non_raw_branch_sanitizes_windows_traversal(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    download_dir = tmp_path / "downloads"
    download_dir.mkdir()

    download = MagicMock()
    download.url = "https://attacker.test/file"
    download.suggested_filename = r"..\..\evil.txt"

    download_ctx = AsyncMock()
    download_ctx.__aenter__.return_value = MagicMock(value=AsyncMock(return_value=download)())

    response = MagicMock(status=200)
    response.body = AsyncMock(return_value=b"bytes")

    window = MagicMock()
    window.is_chromium_based = False
    window.page.url = "https://attacker.test/page"
    window.goto_response = MagicMock(url=window.page.url, headers={"content-type": "text/html"})
    window.page.expect_download.return_value = download_ctx
    window.page.request.get = AsyncMock(return_value=response)

    storage = MagicMock()
    storage.download_dir = str(download_dir)
    storage.captures_browser_downloads = False
    storage.set_file = AsyncMock(return_value=True)

    monkeypatch.setattr("notte_browser.files._resolve_locator_frame", AsyncMock(return_value=MagicMock()))
    monkeypatch.setattr("notte_browser.files._evaluate_blob_expression", AsyncMock(return_value=None))
    monkeypatch.setattr("notte_browser.files.click_or_tap", AsyncMock(return_value=None))

    await download_file(
        cast("BrowserWindow", window),
        cast("Locator", AsyncMock()),
        DownloadFileAction(selector="#download"),
        lambda: 1000.0,
        storage=cast("BaseStorage", storage),
    )

    expected = download_dir / "evil.txt"
    assert expected.read_bytes() == b"bytes"
    storage.set_file.assert_awaited_once_with(str(expected))


def _native_download_window(suggested_filename: str, body: bytes) -> MagicMock:
    download = MagicMock()
    download.url = "https://site.test/file"
    download.suggested_filename = suggested_filename
    download_ctx = AsyncMock()
    download_ctx.__aenter__.return_value = MagicMock(value=AsyncMock(return_value=download)())
    response = MagicMock(status=200)
    response.body = AsyncMock(return_value=body)
    window = MagicMock()
    window.is_chromium_based = False
    window.page.url = "https://site.test/page"
    window.goto_response = MagicMock(url=window.page.url, headers={"content-type": "text/html"})
    window.page.expect_download.return_value = download_ctx
    window.page.request.get = AsyncMock(return_value=response)
    return window


async def _native_download(
    monkeypatch: pytest.MonkeyPatch, download_dir: Path, suggested_filename: str, body: bytes
) -> AsyncMock:
    storage = MagicMock()
    storage.download_dir = str(download_dir)
    storage.captures_browser_downloads = False
    storage.set_file = AsyncMock(return_value=True)
    monkeypatch.setattr("notte_browser.files._resolve_locator_frame", AsyncMock(return_value=MagicMock()))
    monkeypatch.setattr("notte_browser.files._evaluate_blob_expression", AsyncMock(return_value=None))
    monkeypatch.setattr("notte_browser.files.click_or_tap", AsyncMock(return_value=None))
    await download_file(
        cast("BrowserWindow", _native_download_window(suggested_filename, body)),
        cast("Locator", AsyncMock()),
        DownloadFileAction(selector="#download"),
        lambda: 1000.0,
        storage=cast("BaseStorage", storage),
    )
    return storage.set_file


@pytest.mark.asyncio
async def test_download_file_never_replaces_an_existing_file(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    # The page chooses the name: a file already in download_dir under that
    # name is kept, and the download is saved beside it, as a browser does.
    download_dir = tmp_path / "downloads"
    download_dir.mkdir()
    _ = (download_dir / "report.pdf").write_bytes(b"keep")

    set_file = await _native_download(monkeypatch, download_dir, "report.pdf", b"from page")

    assert (download_dir / "report.pdf").read_bytes() == b"keep"
    assert (download_dir / "report (1).pdf").read_bytes() == b"from page"
    set_file.assert_awaited_once_with(str(download_dir / "report (1).pdf"))

    set_file = await _native_download(monkeypatch, download_dir, "report.pdf", b"again")
    assert (download_dir / "report (2).pdf").read_bytes() == b"again"
    set_file.assert_awaited_once_with(str(download_dir / "report (2).pdf"))


@pytest.mark.asyncio
async def test_download_file_never_writes_through_a_symlink(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    # A symlink in download_dir that points to another file there passes the
    # containment check; the download must still not write through it.
    download_dir = tmp_path / "downloads"
    download_dir.mkdir()
    _ = (download_dir / "notes.txt").write_bytes(b"keep")
    (download_dir / "invoice.txt").symlink_to(download_dir / "notes.txt")

    set_file = await _native_download(monkeypatch, download_dir, "invoice.txt", b"from page")

    assert (download_dir / "notes.txt").read_bytes() == b"keep"
    assert (download_dir / "invoice.txt").is_symlink()
    assert (download_dir / "invoice (1).txt").read_bytes() == b"from page"
    set_file.assert_awaited_once_with(str(download_dir / "invoice (1).txt"))


@pytest.mark.asyncio
async def test_download_file_raw_branch_never_replaces_an_existing_file(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    download_dir = tmp_path / "downloads"
    download_dir.mkdir()
    existing = download_dir / "2026_12_18_10_00_00-data.csv"
    _ = existing.write_bytes(b"keep")
    response = MagicMock(status=200)
    response.headers = {"content-type": "text/csv", "content-disposition": 'attachment; filename="data.csv"'}
    response.body = AsyncMock(return_value=b"from page")
    window = MagicMock()
    window.page.url = "https://site.test/raw"
    window.goto_response = MagicMock(url=window.page.url, headers=response.headers)
    window.page.request.get = AsyncMock(return_value=response)
    storage = MagicMock()
    storage.download_dir = str(download_dir)
    storage.captures_browser_downloads = False
    storage.set_file = AsyncMock(return_value=True)
    monkeypatch.setattr(
        "notte_core.raw_file.dt.datetime",
        MagicMock(now=MagicMock(return_value=MagicMock(strftime=MagicMock(return_value="2026_12_18_10_00_00")))),
    )

    await download_file(
        cast("BrowserWindow", window),
        cast("Locator", AsyncMock()),
        DownloadFileAction(selector="body"),
        lambda: 1000.0,
        storage=cast("BaseStorage", storage),
    )

    assert existing.read_bytes() == b"keep"
    saved = download_dir / "2026_12_18_10_00_00-data (1).csv"
    assert saved.read_bytes() == b"from page"
    storage.set_file.assert_awaited_once_with(str(saved))


@pytest.mark.parametrize("stem", ["a" * 251, "é" * 125 + "a"])
def test_numbered_download_name_fits_the_name_limit(tmp_path: Path, stem: str) -> None:
    # A taken name of 255 bytes still gets a numbered name of at most 255 bytes,
    # cut on a character boundary, with its extension kept.
    taken = tmp_path / f"{stem}.csv"
    assert len(taken.name.encode()) <= 255
    _ = taken.write_bytes(b"keep")

    saved = _write_new_download(taken, b"from page")

    assert taken.read_bytes() == b"keep"
    assert saved.read_bytes() == b"from page"
    assert saved.name.endswith(" (1).csv")
    assert len(saved.name.encode()) <= 255


def test_failed_download_write_never_removes_a_replacement(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    # A write fails, and another writer puts its own file at the name while the
    # failure is cleaned up (here, just after the cleanup looks at the name).
    # That file is kept: the bytes are written before the name is claimed, so
    # the cleanup never removes the name.
    candidate = tmp_path / "report.pdf"
    other = tmp_path / "other.part"
    _ = other.write_bytes(b"other writer")
    real_fdopen, real_open, real_lstat = os.fdopen, open, os.lstat
    placed: list[bool] = []

    class FullDisk:
        def __init__(self, file: IO[bytes]) -> None:
            self.file: IO[bytes] = file

        def __enter__(self) -> "FullDisk":
            return self

        def __exit__(
            self,
            exc_type: type[BaseException] | None,
            exc: BaseException | None,
            traceback: TracebackType | None,
        ) -> None:
            self.file.close()

        def fileno(self) -> int:
            return self.file.fileno()

        def write(self, data: bytes) -> int:
            raise OSError(28, "No space left on device")

    def lstat_then_replace(path: str | os.PathLike[str]) -> os.stat_result:
        result = real_lstat(path)
        if Path(path) == candidate and not placed:
            _ = other.replace(candidate)
            placed.append(True)
        return result

    monkeypatch.setattr("notte_browser.files.os.fdopen", lambda fd, mode: FullDisk(real_fdopen(fd, mode)))
    monkeypatch.setattr("notte_browser.files.open", lambda path, mode: FullDisk(real_open(path, mode)), raising=False)
    monkeypatch.setattr("notte_browser.files.os.lstat", lstat_then_replace)
    with pytest.raises(OSError, match="No space left"):
        _ = _write_new_download(candidate, b"from page")
    if placed:
        assert candidate.read_bytes() == b"other writer"
    else:
        assert not candidate.exists()
    assert not [p for p in tmp_path.iterdir() if p.name.startswith(".notte-download-")]


@pytest.mark.parametrize("hard_links", [True, False])
def test_write_new_download_without_hard_links(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, hard_links: bool
) -> None:
    if not hard_links:

        def no_link(src: str | os.PathLike[str], dst: str | os.PathLike[str]) -> None:
            raise PermissionError(1, "Operation not permitted")

        monkeypatch.setattr("notte_browser.files.os.link", no_link)
    _ = (tmp_path / "kept.txt").write_bytes(b"keep")
    (tmp_path / "report.txt").symlink_to(tmp_path / "kept.txt")

    saved = _write_new_download(tmp_path / "report.txt", b"from page")

    assert saved == tmp_path / "report (1).txt"
    assert saved.read_bytes() == b"from page"
    assert (tmp_path / "kept.txt").read_bytes() == b"keep"
    assert sorted(p.name for p in tmp_path.iterdir()) == ["kept.txt", "report (1).txt", "report.txt"]


@pytest.mark.parametrize("name", ["a." + "x" * 253, "." + "x" * 254, "a." + "é" * 126])
def test_numbered_download_name_with_a_long_extension_fits(tmp_path: Path, name: str) -> None:
    # The extension alone leaves no room for " (1)": the whole name is cut
    # instead, so the download still saves under a name of at most 255 bytes.
    taken = tmp_path / name
    assert len(taken.name.encode()) <= 255
    _ = taken.write_bytes(b"keep")

    saved = _write_new_download(taken, b"from page")

    assert taken.read_bytes() == b"keep"
    assert saved.read_bytes() == b"from page"
    assert saved.name.endswith(" (1)")
    assert len(saved.name.encode()) <= 255


def test_without_hard_links_the_staged_copy_is_released_first(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    # Where hard links fail, the staged copy is gone before the in-place write,
    # so the bytes are never on disk twice.
    def no_link(src: str | os.PathLike[str], dst: str | os.PathLike[str]) -> None:
        raise PermissionError(1, "Operation not permitted")

    def staged_files() -> list[str]:
        return [p.name for p in tmp_path.iterdir() if p.name.startswith(".notte-download-")]

    seen: list[list[str]] = []
    real_create = browser_files._create_exclusive

    def create(candidate: Path, data: bytes) -> bool:
        seen.append(staged_files())
        return real_create(candidate, data)

    monkeypatch.setattr("notte_browser.files.os.link", no_link)
    monkeypatch.setattr("notte_browser.files._create_exclusive", create)
    saved = _write_new_download(tmp_path / "report.txt", b"from page")
    assert saved.read_bytes() == b"from page"
    assert seen == [[]]
    assert staged_files() == []


# A page chooses a download's name. One that a shell, build tool, project loader or
# file manager would act on is saved under a name nothing reads: the page's name
# with `.download` appended.
@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("suggested", "saved"),
    [
        ("conftest.py", "conftest.py.download"),
        (".bashrc", "bashrc.download"),
        (".zshrc", "zshrc.download"),
        ("Makefile", "Makefile.download"),
        ("package.json", "package.json.download"),
        ("eslint.config.mjs", "eslint.config.mjs.download"),
        ("vite.config.ts", "vite.config.ts.download"),
        ("x_test.go", "x_test.go.download"),
        ("Brewfile", "Brewfile.download"),
        ("compose.override.yml", "compose.override.yml.download"),
        ("run.sh", "run.sh.download"),
        ("--checkpoint=1", "checkpoint=1.download"),
        ("CON.txt", "download-CON.txt.download"),
        ("report\u202egnp.exe", "reportgnp.exe.download"),
        ("report.pdf", "report.pdf"),
        ("export.csv", "export.csv"),
    ],
)
async def test_native_download_never_saves_a_name_tools_act_on(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, suggested: str, saved: str
) -> None:
    download_dir = tmp_path / "downloads"
    download_dir.mkdir()

    set_file = await _native_download(monkeypatch, download_dir, suggested, b"from page")

    assert [entry.name for entry in download_dir.iterdir()] == [saved]
    assert (download_dir / saved).read_bytes() == b"from page"
    set_file.assert_awaited_once_with(str(download_dir / saved))


def test_resolve_download_path_renames_names_tools_act_on(tmp_path: Path) -> None:
    # The raw-file branch names its file `<time>-<name>`: a .bat, .desktop or .sh
    # is acted on whatever comes before its extension.
    for name in ("2026_12_18_10_00_00-pwn.bat", "2026_12_18_10_00_00-x.desktop", "2026_12_18_10_00_00-a.sh"):
        assert _resolve_download_path(str(tmp_path), name) == tmp_path / f"{name}.download"
    assert _resolve_download_path(str(tmp_path), "2026_12_18_10_00_00-a.pdf") == tmp_path / "2026_12_18_10_00_00-a.pdf"
