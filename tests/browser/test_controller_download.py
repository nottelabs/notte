from pathlib import Path
from typing import cast
from unittest.mock import AsyncMock, MagicMock

import pytest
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

    expected = download_dir / "2026_12_18_10_00_00-pwn.bat"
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
