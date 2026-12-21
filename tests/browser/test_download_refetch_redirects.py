"""Re-fetching a download must not follow redirects: the URL it re-fetches is already final."""

import threading
from collections.abc import Iterator
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import cast
from unittest.mock import AsyncMock, MagicMock

import pytest
from notte_browser.errors import DownloadRedirectedError
from notte_browser.files import download_file, download_raw_file
from notte_browser.session import NotteSession
from notte_core.actions import DownloadFileAction
from notte_core.storage import BaseStorage

PAGE = b'<a id="download" href="/download">Download</a>'
FILE = b"file contents"


class FileServer:
    """Serves each file once, then answers every later request for it with a redirect to /elsewhere."""

    def __init__(self, redirect_refetch: bool) -> None:
        self.redirect_refetch: bool = redirect_refetch
        self.hits: dict[str, int] = {}
        server = self

        class Handler(BaseHTTPRequestHandler):
            def do_GET(self) -> None:  # noqa: N802
                hits = server.hits[self.path] = server.hits.get(self.path, 0) + 1
                if self.path == "/page":
                    self._send(200, "text/html", PAGE)
                elif self.path in ("/file.pdf", "/download") and (hits == 1 or not server.redirect_refetch):
                    headers = {"Content-Disposition": 'attachment; filename="file.pdf"'}
                    self._send(200, "application/pdf", FILE, headers if self.path == "/download" else {})
                elif self.path in ("/file.pdf", "/download"):
                    self.send_response(302)
                    self.send_header("Location", "/elsewhere")
                    self.send_header("Content-Length", "0")
                    self.end_headers()
                else:
                    self._send(200, "application/pdf", b"redirect target")

            def _send(self, status: int, content_type: str, body: bytes, headers: dict[str, str] | None = None) -> None:
                self.send_response(status)
                self.send_header("Content-Type", content_type)
                self.send_header("Content-Length", str(len(body)))
                for name, value in (headers or {}).items():
                    self.send_header(name, value)
                self.end_headers()
                _ = self.wfile.write(body)

        self.httpd: ThreadingHTTPServer = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.url: str = f"http://127.0.0.1:{self.httpd.server_address[1]}"


@pytest.fixture(params=[True, False], ids=["refetch-redirects", "refetch-ok"])
def server(request: pytest.FixtureRequest) -> Iterator[FileServer]:
    file_server = FileServer(redirect_refetch=cast("bool", request.param))
    thread = threading.Thread(target=file_server.httpd.serve_forever, daemon=True)
    thread.start()
    try:
        yield file_server
    finally:
        file_server.httpd.shutdown()
        file_server.httpd.server_close()


def _storage(download_dir: Path) -> BaseStorage:
    storage = MagicMock()
    storage.download_dir = str(download_dir)
    storage.captures_browser_downloads = False
    storage.set_file = AsyncMock(return_value=True)
    return cast("BaseStorage", storage)


def test_redirect_error_does_not_leak_download_url() -> None:
    error = DownloadRedirectedError("https://user:pw@files.example.com:8443/s/TOKEN123/a.pdf?sig=SECRET#frag", 302)
    # Only the host and port: no userinfo, path, query or fragment.
    assert (
        error.user_message
        == "Download from files.example.com:8443 failed: the server answered with a redirect (HTTP 302)."
    )
    assert error.agent_message.startswith(
        "The download from files.example.com:8443 failed because the server redirected the request (HTTP 302)."
    )
    assert error.dev_message.startswith("Re-fetching the download from files.example.com:8443 returned HTTP 302.")
    for message in (error.dev_message, error.user_message, error.agent_message):
        for secret in ("user", "pw", "TOKEN123", "a.pdf", "SECRET", "frag"):
            assert secret not in message


@pytest.mark.asyncio
async def test_raw_file_refetch_does_not_follow_redirects(server: FileServer) -> None:
    async with NotteSession(headless=True) as session:
        _ = await session.window.goto(f"{server.url}/file.pdf")
        if server.redirect_refetch:
            with pytest.raises(DownloadRedirectedError, match="HTTP 302"):
                _ = await download_raw_file(session.window)
        else:
            content, _filename = await download_raw_file(session.window)
            assert content == FILE

    assert "/elsewhere" not in server.hits


@pytest.mark.asyncio
async def test_download_refetch_does_not_follow_redirects(server: FileServer, tmp_path: Path) -> None:
    async with NotteSession(headless=True) as session:
        _ = await session.window.goto(f"{server.url}/page")
        page = session.window.page

        async def download() -> None:
            await download_file(
                session.window,
                page.locator("#download"),
                DownloadFileAction(selector="#download"),
                lambda: 10_000.0,
                storage=_storage(tmp_path),
            )

        if server.redirect_refetch:
            with pytest.raises(DownloadRedirectedError, match="HTTP 302"):
                await download()
        else:
            await download()
            assert [path.read_bytes() for path in tmp_path.iterdir()] == [FILE]

    assert server.hits["/download"] == 2
    assert "/elsewhere" not in server.hits
