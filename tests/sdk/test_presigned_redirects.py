"""Presigned storage downloads (function code, replay videos) fetch the URL the API returned and nothing else.

The URL must be HTTPS, or plain HTTP on a loopback host for local development, with no URL credentials, and no
redirect is followed: storage serves a presigned object itself, so a redirect means the URL or the answer is not what
the API meant to hand out. The servers here are local, so the tests start from loopback HTTP.
"""

import threading
from collections.abc import Callable, Iterator
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import httpx
import pytest
import requests
from notte_core.types import ReplayResponse
from notte_sdk._transport import aget_text, get_text

SIGNATURE = "X-Amz-Signature=SECRET-SIG"


class Server:
    def __init__(self, respond: Callable[[BaseHTTPRequestHandler], None]) -> None:
        self.hits: int = 0
        server = self

        class Handler(BaseHTTPRequestHandler):
            def do_GET(self) -> None:
                server.hits += 1
                respond(self)

        self._httpd: ThreadingHTTPServer = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.url: str = f"http://127.0.0.1:{self._httpd.server_address[1]}"
        threading.Thread(target=self._httpd.serve_forever, daemon=True).start()

    def close(self) -> None:
        self._httpd.shutdown()
        self._httpd.server_close()


Respond = Callable[[BaseHTTPRequestHandler], None]
StartServer = Callable[[Respond], Server]


@pytest.fixture
def servers() -> Iterator[StartServer]:
    started: list[Server] = []

    def start(respond: Respond) -> Server:
        server = Server(respond)
        started.append(server)
        return server

    yield start
    for server in started:
        server.close()


def marker(handler: BaseHTTPRequestHandler) -> None:
    body = b"internal-marker"
    handler.send_response(200)
    handler.send_header("Content-Length", str(len(body)))
    handler.end_headers()
    _ = handler.wfile.write(body)


def redirect_to(location: str, status: int = 302) -> Callable[[BaseHTTPRequestHandler], None]:
    def respond(handler: BaseHTTPRequestHandler) -> None:
        handler.send_response(status)
        handler.send_header("Location", location)
        handler.send_header("Content-Length", "0")
        handler.end_headers()

    return respond


STATUSES = [301, 302, 303, 307, 308]

INSECURE = [
    f"http://files.example.test/code.py?{SIGNATURE}",
    "http://10.0.0.1/internal",
    "http://169.254.169.254/latest/meta-data/",
    "http://127.0.0.2:8080/internal",
    "http://0.0.0.0:8080/internal",
    "http://[::ffff:127.0.0.1]:8080/internal",
    "http://localhost.example.test/internal",
    "http://127.0.0.1.nip.io/internal",
    "ftp://files.example.test/code.py",
    "file:///etc/passwd",
    "https://user:pass@files.example.test/code.py",  # pragma: allowlist secret
    "http://user@127.0.0.1:8080/code.py",
    "https://[::1/replay.mp4",
    "http://[::1/replay.mp4",
    "https://files.example.test:notaport/replay.mp4",
    "http://127.0.0.1:99999/replay.mp4",
]


@pytest.mark.parametrize("status", STATUSES)
def test_function_code_download_follows_no_redirect(servers: StartServer, status: int) -> None:
    target = servers(marker)
    storage = servers(redirect_to(f"{target.url}/internal", status))
    with pytest.raises(requests.RequestException) as error:
        _ = get_text(f"{storage.url}/code.py?{SIGNATURE}", timeout=5)
    assert "Refusing to follow a redirect from a presigned download URL" in str(error.value)
    assert "SECRET-SIG" not in str(error.value)
    assert target.hits == 0


@pytest.mark.asyncio
@pytest.mark.parametrize("status", STATUSES)
async def test_async_function_code_download_follows_no_redirect(servers: StartServer, status: int) -> None:
    target = servers(marker)
    storage = servers(redirect_to(f"{target.url}/internal", status))
    with pytest.raises(requests.RequestException) as error:
        _ = await aget_text(f"{storage.url}/code.py?{SIGNATURE}", timeout=5)
    assert "Refusing to follow a redirect from a presigned download URL" in str(error.value)
    assert target.hits == 0


@pytest.mark.parametrize("status", STATUSES)
def test_replay_download_follows_no_redirect(servers: StartServer, tmp_path: Path, status: int) -> None:
    target = servers(marker)
    storage = servers(redirect_to(f"{target.url}/internal", status))
    destination = tmp_path / "replay.mp4"
    with pytest.raises(requests.RequestException) as error:
        _ = ReplayResponse(mp4_url=f"{storage.url}/replay.mp4?{SIGNATURE}").download(destination)
    assert "Refusing to follow a redirect from a presigned download URL" in str(error.value)
    assert "SECRET-SIG" not in str(error.value)
    assert target.hits == 0
    assert not destination.exists()


@pytest.mark.parametrize("url", INSECURE)
def test_insecure_urls_are_refused_before_any_request(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, url: str
) -> None:
    def never_get(url: str, allow_redirects: bool = True) -> requests.Response:
        raise AssertionError(f"an insecure URL was sent (allow_redirects={allow_redirects})")

    def never_client() -> httpx.Client:
        raise AssertionError("an insecure URL was sent")

    monkeypatch.setattr(requests, "get", never_get)
    monkeypatch.setattr("notte_sdk._transport.http_client", never_client)
    for download in (
        lambda: get_text(url, timeout=5),
        lambda: ReplayResponse(mp4_url=url).download(tmp_path / "replay.mp4"),
    ):
        with pytest.raises(requests.RequestException) as error:
            _ = download()
        assert "SECRET-SIG" not in str(error.value)
        assert "pass" not in str(error.value)
    assert not (tmp_path / "replay.mp4").exists()


@pytest.mark.asyncio
@pytest.mark.parametrize("url", INSECURE)
async def test_async_insecure_urls_are_refused_before_any_request(monkeypatch: pytest.MonkeyPatch, url: str) -> None:
    async def never_client() -> httpx.AsyncClient:
        raise AssertionError("an insecure URL was sent")

    monkeypatch.setattr("notte_sdk._transport._aopen_client", never_client)
    with pytest.raises(requests.RequestException) as error:
        _ = await aget_text(url, timeout=5)
    assert "SECRET-SIG" not in str(error.value)
    assert "pass" not in str(error.value)


def test_https_and_loopback_http_still_download(servers: StartServer, tmp_path: Path) -> None:
    storage = servers(marker)
    for url in (storage.url, storage.url.replace("127.0.0.1", "localhost")):
        assert get_text(f"{url}/code.py", timeout=5) == "internal-marker"
        destination = ReplayResponse(mp4_url=f"{url}/replay.mp4").download(tmp_path / "replay.mp4")
        assert destination.read_bytes() == b"internal-marker"
