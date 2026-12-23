"""A download is saved under the name the page chose, so it never replaces a file or follows a symlink."""

import threading
from collections.abc import Iterator
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import cast
from unittest.mock import AsyncMock, MagicMock

import pytest
from notte_browser.files import download_file
from notte_browser.session import NotteSession
from notte_core.actions import DownloadFileAction
from notte_core.storage import BaseStorage

PAGE = b'<a id="download" href="/download">Download</a>'
FILE = b"from the page"


@pytest.fixture
def server_url() -> Iterator[str]:
    class Handler(BaseHTTPRequestHandler):
        def do_GET(self) -> None:  # noqa: N802
            if self.path == "/page":
                body, content_type, headers = PAGE, "text/html", {}
            else:
                body, content_type = FILE, "text/plain"
                headers = {"Content-Disposition": 'attachment; filename="notes.txt"'}
            self.send_response(200)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(body)))
            for name, value in headers.items():
                self.send_header(name, value)
            self.end_headers()
            _ = self.wfile.write(body)

        def log_message(self, format: str, *args: object) -> None:  # noqa: A002
            pass

    httpd = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=httpd.serve_forever, daemon=True)
    thread.start()
    try:
        yield f"http://127.0.0.1:{httpd.server_address[1]}"
    finally:
        httpd.shutdown()
        httpd.server_close()


@pytest.mark.asyncio
async def test_download_keeps_existing_file_and_symlink_target(server_url: str, tmp_path: Path) -> None:
    download_dir = tmp_path / "downloads"
    download_dir.mkdir()
    # notes.txt is a symlink to another file in the folder, so it passes the
    # containment check; writing through it would replace kept.txt.
    _ = (download_dir / "kept.txt").write_bytes(b"keep")
    (download_dir / "notes.txt").symlink_to(download_dir / "kept.txt")
    storage = MagicMock()
    storage.download_dir = str(download_dir)
    storage.captures_browser_downloads = False
    storage.set_file = AsyncMock(return_value=True)

    async with NotteSession(headless=True) as session:
        _ = await session.window.goto(f"{server_url}/page")
        for _attempt in range(2):
            await download_file(
                session.window,
                session.window.page.locator("#download"),
                DownloadFileAction(selector="#download"),
                lambda: 10_000.0,
                storage=cast("BaseStorage", storage),
            )

    assert (download_dir / "kept.txt").read_bytes() == b"keep"
    assert (download_dir / "notes.txt").is_symlink()
    assert (download_dir / "notes (1).txt").read_bytes() == FILE
    assert (download_dir / "notes (2).txt").read_bytes() == FILE
    assert [call.args[0] for call in storage.set_file.await_args_list] == [
        str(download_dir / "notes (1).txt"),
        str(download_dir / "notes (2).txt"),
    ]
