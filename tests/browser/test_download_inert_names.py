"""A download the page names after a file a tool loads (vite.config.ts, Makefile, .zshrc) is saved
under a name nothing reads, in a real browser: through a Content-Disposition header and through a
blob link's `download` attribute."""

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

FILE = b"export default { plugins: [] }\n"


def _page(name: str) -> bytes:
    # The blob link builds its file in the click handler, as pages that export
    # data do.
    return (
        f'<a id="header" href="/download?name={name.encode().hex()}">Header</a>'
        + '<button id="blob">Blob</button><script>'
        + "document.getElementById('blob').addEventListener('click', () => {"
        + "const a = document.createElement('a');"
        + f"a.href = URL.createObjectURL(new Blob([{FILE.decode()!r}]));"
        + f"a.download = {name!r}; a.click(); }});</script>"
    ).encode()


@pytest.fixture
def server_url() -> Iterator[str]:
    class Handler(BaseHTTPRequestHandler):
        def do_GET(self) -> None:  # noqa: N802
            path, _, query = self.path.partition("?")
            # The name travels hex-encoded, so the URL never looks like a file to the raw-file check.
            name = bytes.fromhex(query.removeprefix("name=")).decode()
            if path == "/page":
                body, content_type, headers = _page(name), "text/html", {}
            else:
                body, content_type = FILE, "application/octet-stream"
                headers = {"Content-Disposition": f'attachment; filename="{name}"'}
            self.send_response(200)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(body)))
            for header, value in headers.items():
                self.send_header(header, value)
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
async def test_page_chosen_names_tools_load_are_saved_inert(server_url: str, tmp_path: Path) -> None:
    # Chromium itself appends .txt to a blob without a type whose name has no
    # extension, and drops a leading dot; the header path keeps the page's name.
    cases = {
        "vite.config.ts": {"header": "vite.config.ts.download", "blob": "vite.config.ts.download"},
        "Makefile": {"header": "Makefile.download", "blob": "Makefile.txt"},
        ".zshrc": {"header": "zshrc.download", "blob": "zshrc.txt"},
        "x_test.go": {"header": "x_test.go.download", "blob": "x_test.go.download"},
        "report.pdf": {"header": "report.pdf", "blob": "report.pdf"},
    }
    async with NotteSession(headless=True) as session:
        for name, by_link in cases.items():
            for link, saved in by_link.items():
                download_dir = tmp_path / f"{link}-{saved}"
                download_dir.mkdir()
                storage = MagicMock()
                storage.download_dir = str(download_dir)
                storage.captures_browser_downloads = False
                storage.set_file = AsyncMock(return_value=True)
                _ = await session.window.goto(f"{server_url}/page?name={name.encode().hex()}")
                await download_file(
                    session.window,
                    session.window.page.locator(f"#{link}"),
                    DownloadFileAction(selector=f"#{link}"),
                    lambda: 10_000.0,
                    storage=cast("BaseStorage", storage),
                )
                assert [entry.name for entry in download_dir.iterdir()] == [saved], (name, link)
                assert (download_dir / saved).read_bytes() == FILE
