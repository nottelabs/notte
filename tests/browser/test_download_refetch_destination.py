"""A remote browser's download is fetched again from this process only from public addresses.

With `cdp_url`, the browser can run on another network than this process, and the browser side
picks the URL `download_file` fetches again (a CDP client can answer a navigation itself). The
re-fetch must not reach this machine's loopback or private network, in any address form, and must
connect to the address it checked.
"""

import ast
import asyncio
import inspect
import ipaddress
import json
import logging
import os
import socket
import subprocess
import sys
import threading
import time
import urllib.request
from collections.abc import AsyncIterator, Iterator
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import cast
from unittest.mock import AsyncMock, MagicMock

import httpx
import notte_browser
import pytest
import pytest_asyncio
from notte_browser import context_headers, download_refetch, files
from notte_browser.download_refetch import (
    SetCookie,
    fetch_public,
    is_public_address,
    is_remote_browser,
    parse_set_cookies,
    resolve_public_destination,
)
from notte_browser.driver import BrowserContext, async_playwright
from notte_browser.errors import DownloadDestinationRefusedError, DownloadRedirectedError
from notte_browser.files import download_file, download_raw_file
from notte_browser.playwright import connect
from notte_browser.window import BrowserWindow, BrowserWindowOptions
from notte_core.actions import DownloadFileAction
from notte_core.storage import BaseStorage
from notte_core.types import LocalSessionStartRequest
from patchright.sync_api import sync_playwright

SECRET = b'{"token": "internal-only"}'

AddrInfo = tuple[socket.AddressFamily, socket.SocketKind, int, str, tuple[str, int] | tuple[str, int, int, int]]

REFUSED_URLS = [
    "http://127.0.0.1:{port}/secret",
    "http://localhost:{port}/secret",
    "http://127.1:{port}/secret",
    "http://2130706433:{port}/secret",
    "http://0x7f000001:{port}/secret",
    "http://0.0.0.0:{port}/secret",
    "http://10.0.0.5/secret",
    "http://172.16.0.1/secret",
    "http://192.168.1.1/secret",
    "http://100.64.0.1/secret",
    "http://169.254.169.254/latest/meta-data/",
    "http://224.0.0.1/",
    "http://255.255.255.255/",
    "http://[::1]:{port}/secret",
    "http://[::]/secret",
    "http://[fe80::1]/secret",
    "http://[fd00::1]/secret",
    "http://[::ffff:127.0.0.1]:{port}/secret",
    "http://[::ffff:7f00:1]:{port}/secret",
    "http://[::ffff:169.254.169.254]/",
    "http://[::127.0.0.1]/secret",
    "http://[::a9fe:a9fe]/",
    "http://[64:ff9b::a9fe:a9fe]/",
    "http://[64:ff9b::7f00:1]/",
    "http://[64:ff9b:1::808:808]/",
    "http://[2002:7f00:1::]/",
    "http://[2002:a9fe:a9fe::]/",
    "http://[2001:0:4136:e378:8000:63bf:80ff:fffe]/",
    "file:///etc/passwd",
    "ftp://ftp.example.com/file",
    "data:text/plain,hello",
    "blob:https://example.com/0b6d4d36",
    "http://user:pass@93.184.216.34/",  # pragma: allowlist secret
    "http://93.184.216.34\\@127.0.0.1/",
    "http://93.184.216.34:99999/",
    "http://does-not-resolve.invalid/",
]

PUBLIC_URLS = [
    "http://93.184.216.34/x",
    "https://1.1.1.1/",
    "http://[2606:4700:4700::1111]/",
    "http://[64:ff9b::808:808]/",
]


@pytest.mark.asyncio
@pytest.mark.parametrize("url", REFUSED_URLS)
async def test_non_public_destinations_are_refused(url: str) -> None:
    with pytest.raises(DownloadDestinationRefusedError):
        _ = await resolve_public_destination(url.format(port=8080))


@pytest.mark.asyncio
@pytest.mark.parametrize("url", PUBLIC_URLS)
async def test_public_destinations_are_accepted(url: str) -> None:
    destination = await resolve_public_destination(url)
    assert destination.addresses and all(is_public_address(address) for address in destination.addresses)


@pytest.mark.parametrize(
    ("address", "public"),
    [
        ("8.8.8.8", True),
        ("2606:4700:4700::1111", True),
        ("64:ff9b::8.8.8.8", True),
        ("::ffff:8.8.8.8", True),  # IPv4-mapped: judged by the IPv4 address it embeds
        ("::ffff:10.0.0.1", False),
        ("2002:0808:0808::", False),  # 6to4 and Teredo tunnels are refused outright
        ("64:ff9b::10.0.0.1", False),
        ("64:ff9b:1::8.8.8.8", False),
        ("2002:0a00:0001::", False),
        ("2001:0:4136:e378:8000:63bf:f5ff:fffe", False),  # Teredo, client 10.0.0.1
        ("::10.0.0.1", False),
        ("100.64.0.1", False),
        ("198.18.0.1", False),
        ("192.0.2.1", False),
        ("240.0.0.1", False),
        ("ff02::1", False),
    ],
)
def test_embedded_ipv4_forms(address: str, public: bool) -> None:
    assert is_public_address(ipaddress.ip_address(address)) is public


def test_refused_error_names_only_the_host() -> None:
    error = DownloadDestinationRefusedError("http://user:pw@10.0.0.5:8443/s/TOKEN/a.pdf?sig=SECRET#frag", "x")
    for message in (error.dev_message, error.user_message, error.agent_message):
        assert "10.0.0.5:8443" in message
        for secret in ("user", "pw", "TOKEN", "a.pdf", "SECRET", "frag"):
            assert secret not in message


def test_every_page_url_refetch_goes_through_refetch_download() -> None:
    """A new request from this process to a page-reported URL must use the choke point, not Playwright's request context."""
    source_root = Path(cast("str", notte_browser.__file__)).parent
    uses: list[str] = []
    for path in sorted(source_root.rglob("*.py")):
        tree = ast.parse(path.read_text())
        for node in ast.walk(tree):
            if (
                isinstance(node, ast.Attribute)
                and node.attr in ("request", "new_context")
                and (isinstance(node.value, ast.Attribute) and node.value.attr in ("page", "context", "request"))
            ):
                uses.append(f"{path.relative_to(source_root)}:{node.lineno}")
    choke_point = inspect.getsource(files.refetch_download)
    start = inspect.getsourcelines(files.refetch_download)[1]
    allowed = {
        f"files.py:{start + offset}" for offset, line in enumerate(choke_point.splitlines()) if ".request." in line
    }
    assert set(uses) == allowed and len(allowed) == 1


class Recorder:
    """A loopback HTTP server standing for a host only this process can reach."""

    def __init__(self) -> None:
        self.requests: list[tuple[str, dict[str, str]]] = []
        self.redirect: bool = False
        self.set_cookies: list[str] = []
        server = self

        class Handler(BaseHTTPRequestHandler):
            def do_GET(self) -> None:  # noqa: N802
                server.requests.append((self.path, {name.lower(): value for name, value in self.headers.items()}))
                if server.redirect:
                    self.send_response(302)
                    self.send_header("Location", "/elsewhere")
                    self.send_header("Content-Length", "0")
                    self.end_headers()
                    return
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                if "inline" not in self.path:
                    self.send_header("Content-Disposition", 'attachment; filename="report.json"')
                for set_cookie in server.set_cookies:
                    self.send_header("Set-Cookie", set_cookie)
                self.send_header("Content-Length", str(len(SECRET)))
                self.end_headers()
                _ = self.wfile.write(SECRET)

        self.httpd: ThreadingHTTPServer = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.port: int = self.httpd.server_address[1]


@pytest.fixture
def recorder() -> Iterator[Recorder]:
    server = Recorder()
    thread = threading.Thread(target=server.httpd.serve_forever, daemon=True)
    thread.start()
    try:
        yield server
    finally:
        server.httpd.shutdown()
        server.httpd.server_close()


@pytest.fixture
def cdp_browser(tmp_path: Path) -> Iterator[str]:
    """A Chromium started outside Notte, reached over CDP like a browser on another host."""
    with sync_playwright() as p:
        executable = os.environ.get("NOTTE_TEST_CHROMIUM_EXECUTABLE") or p.chromium.executable_path
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    process = subprocess.Popen(
        [
            executable,
            "--headless=new",
            f"--remote-debugging-port={port}",
            f"--user-data-dir={tmp_path / 'profile'}",
            "--no-first-run",
            "--no-default-browser-check",
            "--no-sandbox",
            "--disable-dev-shm-usage",
            "--use-mock-keychain",
            "--password-store=basic",
            "about:blank",
        ],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    cdp_url = f"http://127.0.0.1:{port}"
    try:
        deadline = time.monotonic() + 30
        while True:
            try:
                with urllib.request.urlopen(f"{cdp_url}/json/version", timeout=2) as response:
                    _ = json.load(response)
                break
            except OSError:
                if process.poll() is not None or time.monotonic() > deadline:
                    raise RuntimeError("External Chromium did not expose its CDP endpoint")
                time.sleep(0.2)
        yield cdp_url
    finally:
        process.terminate()
        try:
            _ = process.wait(timeout=10)
        except subprocess.TimeoutExpired:
            process.kill()
            _ = process.wait(timeout=10)


@pytest_asyncio.fixture(loop_scope="function")
async def remote_window(cdp_browser: str) -> AsyncIterator[BrowserWindow]:
    options = BrowserWindowOptions.from_request(
        LocalSessionStartRequest(cdp_url=cdp_browser, extra_http_headers={"X-Session-Header": "from-session"})
    )
    window = await connect(cdp_browser, options)
    # Chrome serves CDP on loopback only: name another host, as a browser on another network would have.
    window.options.cdp_url = "ws://browser.internal:9222/devtools/browser/remote"
    try:
        yield window
    finally:
        await window.close()


@pytest_asyncio.fixture(loop_scope="function")
async def local_window(cdp_browser: str) -> AsyncIterator[BrowserWindow]:
    window = await connect(cdp_browser)
    try:
        yield window
    finally:
        await window.close()


@pytest.mark.parametrize(
    ("cdp_url", "remote"),
    [
        (None, False),
        ("http://127.0.0.1:9222", False),
        ("ws://127.0.0.5:9222/devtools/browser/x", False),
        ("http://localhost:9222", False),
        ("ws://[::1]:9222/devtools/browser/x", False),
        ("http://[::ffff:127.0.0.1]:9222", False),
        ("http://10.0.0.5:9222", True),
        ("wss://connect.example.com/session", True),
        ("http://localhost.example.com:9222", True),
        ("ws://[::1:9222", True),
    ],
)
def test_which_browsers_are_remote(cdp_url: str | None, remote: bool) -> None:
    assert is_remote_browser(cdp_url) is remote


def _storage(download_dir: Path) -> BaseStorage:
    storage = MagicMock()
    storage.download_dir = str(download_dir)
    storage.captures_browser_downloads = False
    storage.set_file = AsyncMock(return_value=True)
    return cast("BaseStorage", storage)


async def _answer_in_the_browser(window: BrowserWindow, url: str, *, attachment: bool) -> None:
    """Answer `url` as a CDP client can: the browser reports it, but never contacts it."""
    headers = {"Content-Disposition": 'attachment; filename="x.txt"'} if attachment else {}
    await window.page.route(
        url, lambda route: route.fulfill(status=200, content_type="text/plain", body="x", headers=headers)
    )


@pytest.mark.asyncio
async def test_raw_file_refetch_never_reaches_a_host_only_this_process_can(
    remote_window: BrowserWindow, recorder: Recorder
) -> None:
    internal = f"http://127.0.0.1:{recorder.port}/secret"
    await _answer_in_the_browser(remote_window, internal, attachment=False)
    _ = await remote_window.goto(internal)
    assert remote_window.page.url == internal

    with pytest.raises(DownloadDestinationRefusedError):
        _ = await download_raw_file(remote_window)
    assert recorder.requests == []


@pytest.mark.asyncio
async def test_click_download_refetch_never_reaches_a_host_only_this_process_can(
    remote_window: BrowserWindow, recorder: Recorder, tmp_path: Path
) -> None:
    internal = f"http://localhost:{recorder.port}/secret"
    downloads = tmp_path / "downloads"
    downloads.mkdir()
    await _answer_in_the_browser(remote_window, internal, attachment=True)
    await remote_window.page.set_content(f'<a id="download" href="{internal}">Download</a>')

    with pytest.raises(DownloadDestinationRefusedError):
        await download_file(
            remote_window,
            remote_window.page.locator("#download"),
            DownloadFileAction(selector="#download"),
            lambda: 10_000.0,
            storage=_storage(downloads),
        )
    assert recorder.requests == []
    assert list(downloads.iterdir()) == []


@pytest.fixture
def public_files_host(monkeypatch: pytest.MonkeyPatch, recorder: Recorder) -> Iterator[list[str]]:
    """`files.example` resolves, once, to the recorder, which the check then counts as public.

    No resolver on the machine knows the name: a request that reaches the recorder was sent to
    the address the check resolved, not to a second lookup.
    """
    lookups: list[str] = []
    real_getaddrinfo = socket.getaddrinfo

    def fake_getaddrinfo(
        host: str | None, port: int | str | None, family: int = 0, type: int = 0, proto: int = 0, flags: int = 0
    ) -> list[AddrInfo]:
        if host == "files.example":
            lookups.append(host)
            return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("127.0.0.1", recorder.port))]
        return real_getaddrinfo(host, port, family, type, proto, flags)

    loopback = ipaddress.ip_address("127.0.0.1")
    real_is_public = download_refetch.is_public_address
    monkeypatch.setattr(socket, "getaddrinfo", fake_getaddrinfo)
    monkeypatch.setattr(
        download_refetch, "is_public_address", lambda address: address == loopback or real_is_public(address)
    )
    yield lookups


@pytest.mark.asyncio
async def test_public_refetch_connects_to_the_checked_address_with_the_page_credentials(
    remote_window: BrowserWindow, recorder: Recorder, public_files_host: list[str]
) -> None:
    url = f"http://files.example:{recorder.port}/reports/2026.json"
    await _answer_in_the_browser(remote_window, url, attachment=False)
    await remote_window.page.context.add_cookies([{"name": "sid", "value": "abc", "url": url}])
    _ = await remote_window.goto(url)

    content, filename = await download_raw_file(remote_window)

    assert content == SECRET
    assert filename.endswith("report.json")
    assert public_files_host == ["files.example"]
    [(path, headers)] = recorder.requests
    assert path == "/reports/2026.json"
    assert headers["host"] == f"files.example:{recorder.port}"
    assert headers["cookie"] == "sid=abc"
    assert headers["x-session-header"] == "from-session"
    assert headers["user-agent"] == await remote_window.page.evaluate("() => navigator.userAgent")


@pytest.mark.asyncio
async def test_public_refetch_does_not_follow_redirects(
    remote_window: BrowserWindow, recorder: Recorder, public_files_host: list[str], tmp_path: Path
) -> None:
    url = f"http://files.example:{recorder.port}/download"
    await _answer_in_the_browser(remote_window, url, attachment=True)
    await remote_window.page.set_content(f'<a id="download" href="{url}">Download</a>')
    recorder.redirect = True

    with pytest.raises(DownloadRedirectedError, match="HTTP 302"):
        await download_file(
            remote_window,
            remote_window.page.locator("#download"),
            DownloadFileAction(selector="#download"),
            lambda: 10_000.0,
            storage=_storage(tmp_path),
        )
    assert [path for path, _headers in recorder.requests] == ["/download"]
    assert public_files_host == ["files.example"]


@pytest.mark.asyncio
async def test_a_browser_on_this_machine_keeps_downloading_from_loopback(
    local_window: BrowserWindow, recorder: Recorder
) -> None:
    """A browser reached on loopback shares this machine's network: its re-fetch is unchanged."""
    url = f"http://127.0.0.1:{recorder.port}/inline/report.json"
    _ = await local_window.goto(url)

    content, _filename = await download_raw_file(local_window)

    assert content == SECRET
    # The browser's own load, then the re-fetch from this process (the browser may also ask for a favicon).
    assert [path for path, _headers in recorder.requests].count("/inline/report.json") == 2


@pytest.mark.asyncio
async def test_public_refetch_tries_the_next_checked_address(
    monkeypatch: pytest.MonkeyPatch, recorder: Recorder
) -> None:
    """`files.example` resolves to `::1` (nothing listens there) and then to the recorder."""
    addresses = [
        (socket.AF_INET6, socket.SOCK_STREAM, 6, "", ("::1", recorder.port, 0, 0)),
        (socket.AF_INET, socket.SOCK_STREAM, 6, "", ("127.0.0.1", recorder.port)),
    ]
    monkeypatch.setattr(socket, "getaddrinfo", lambda *_args, **_kwargs: addresses)
    monkeypatch.setattr(download_refetch, "is_public_address", lambda _address: True)

    response = await fetch_public(f"http://files.example:{recorder.port}/inline/a.json", headers={}, timeout_s=10)

    assert response.body == SECRET
    assert [path for path, _headers in recorder.requests] == ["/inline/a.json"]


@pytest.mark.asyncio
@pytest.mark.timing
async def test_public_refetch_deadline_covers_the_name_lookup(monkeypatch: pytest.MonkeyPatch) -> None:
    def slow_getaddrinfo(
        host: str | None, port: int | str | None, family: int = 0, type: int = 0, proto: int = 0, flags: int = 0
    ) -> list[AddrInfo]:
        time.sleep(1)
        return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("93.184.216.34", 80))]

    monkeypatch.setattr(socket, "getaddrinfo", slow_getaddrinfo)
    started = time.monotonic()
    with pytest.raises(TimeoutError):
        _ = await fetch_public("http://files.example/a.json", headers={}, timeout_s=0.2)
    assert time.monotonic() - started < 0.9


@pytest.mark.asyncio
async def test_a_stalled_checked_address_leaves_time_for_the_next(
    monkeypatch: pytest.MonkeyPatch, recorder: Recorder
) -> None:
    """The first checked address connects slowly, then stalls in TLS: the second still gets its turn in time."""
    addresses = [
        (socket.AF_INET, socket.SOCK_STREAM, 6, "", ("192.0.2.1", recorder.port)),
        (socket.AF_INET, socket.SOCK_STREAM, 6, "", ("127.0.0.1", recorder.port)),
    ]
    monkeypatch.setattr(socket, "getaddrinfo", lambda *_args, **_kwargs: addresses)
    monkeypatch.setattr(download_refetch, "is_public_address", lambda _address: True)
    real_handle = httpx.AsyncHTTPTransport.handle_async_request
    connect_budgets: list[float] = []

    async def stalling_handle(self: httpx.AsyncHTTPTransport, request: httpx.Request) -> httpx.Response:
        if request.url.host == "192.0.2.1":
            connect = cast("dict[str, float]", request.extensions["timeout"])["connect"]
            connect_budgets.append(connect)
            # HTTPX gives the TCP connection and the TLS handshake the connect timeout each: use both up.
            await asyncio.sleep(2 * connect)
            raise httpx.ConnectTimeout("stalled", request=request)
        return await real_handle(self, request)

    monkeypatch.setattr(httpx.AsyncHTTPTransport, "handle_async_request", stalling_handle)

    response = await fetch_public(f"http://files.example:{recorder.port}/inline/a.json", headers={}, timeout_s=4)

    assert response.body == SECRET
    # The first address's share is half of what was left, split between TCP and TLS: about 2 s remain.
    assert len(connect_budgets) == 1 and connect_budgets[0] <= 1.0


@pytest.mark.asyncio
async def test_public_refetch_uses_the_context_s_current_headers_and_explicit_cookie(
    remote_window: BrowserWindow, recorder: Recorder, public_files_host: list[str], tmp_path: Path
) -> None:
    """Headers set on the Playwright context after the session started reach the re-fetch, and an
    explicit `Cookie` header wins over the jar, as with Playwright's request context."""
    await remote_window.page.context.add_cookies([{"name": "sid", "value": "jar", "url": "http://files.example/"}])
    await remote_window.page.context.set_extra_http_headers(
        {"Authorization": "Bearer refreshed", "Cookie": "sid=explicit"}
    )
    raw = f"http://files.example:{recorder.port}/raw.json"
    await _answer_in_the_browser(remote_window, raw, attachment=False)
    _ = await remote_window.goto(raw)
    _ = await download_raw_file(remote_window)

    clicked = f"http://files.example:{recorder.port}/download"
    await _answer_in_the_browser(remote_window, clicked, attachment=True)
    _ = await remote_window.page.goto("about:blank")
    # Changed again after the raw file loaded: the next re-fetch sends the new value.
    await remote_window.page.context.set_extra_http_headers(
        {"Authorization": "Bearer refreshed-again", "Cookie": "sid=explicit"}
    )
    await remote_window.page.set_content(f'<a id="download" href="{clicked}">Download</a>')
    downloads = tmp_path / "downloads"
    downloads.mkdir()
    await download_file(
        remote_window,
        remote_window.page.locator("#download"),
        DownloadFileAction(selector="#download"),
        lambda: 10_000.0,
        storage=_storage(downloads),
    )

    assert [path for path, _headers in recorder.requests] == ["/raw.json", "/download"]
    assert [headers["authorization"] for _path, headers in recorder.requests] == [
        "Bearer refreshed",
        "Bearer refreshed-again",
    ]
    for _path, headers in recorder.requests:
        assert headers["cookie"] == "sid=explicit"
        assert headers["host"] == f"files.example:{recorder.port}"
    assert public_files_host == ["files.example", "files.example"]


@pytest.mark.asyncio
async def test_public_refetch_writes_its_cookies_back_to_the_browser(
    remote_window: BrowserWindow, recorder: Recorder, public_files_host: list[str]
) -> None:
    url = f"http://files.example:{recorder.port}/reports/2026.json"
    await remote_window.page.context.add_cookies(
        [
            {"name": "sid", "value": "old", "domain": "files.example", "path": "/"},
            {"name": "gone", "value": "1", "domain": "files.example", "path": "/"},
        ]
    )
    recorder.set_cookies = ["sid=rotated; Path=/; HttpOnly", "gone=; Max-Age=0; Path=/", "foreign=1; Domain=other.test"]
    await _answer_in_the_browser(remote_window, url, attachment=False)
    _ = await remote_window.goto(url)

    _ = await download_raw_file(remote_window)

    cookies = {cookie.get("name"): cookie for cookie in await remote_window.page.context.cookies()}
    assert cookies["sid"].get("value") == "rotated"
    assert cookies["sid"].get("domain") == "files.example"
    assert cookies["sid"].get("httpOnly") is True
    assert "gone" not in cookies
    assert "foreign" not in cookies


@pytest.mark.parametrize(
    ("header", "expected"),
    [
        ("a=1", SetCookie("a", "1", None, "/dir", None, False, False, None)),
        ("a=1; Path=/x; SameSite=lax; HttpOnly", SetCookie("a", "1", None, "/x", None, False, True, "Lax")),
        ("a=1; Domain=example.com", SetCookie("a", "1", "example.com", "/dir", None, False, False, None)),
        ("a=1; Domain=.Example.com; Secure", SetCookie("a", "1", "example.com", "/dir", None, True, False, None)),
        ("a=1; Domain=files.example.com", SetCookie("a", "1", "files.example.com", "/dir", None, False, False, None)),
        ("a=1; Domain=other.com", None),
        ("a=1; Domain=com", None),
        ("a=1; Domain=evilfiles.example.com", None),
        ("=1", None),
        ("novalue", None),
    ],
)
def test_set_cookie_parsing(header: str, expected: SetCookie | None) -> None:
    cookies = parse_set_cookies("https://files.example.com/dir/report.pdf", (header,))
    assert cookies == ([] if expected is None else [expected])


def test_set_cookie_expiry_and_scheme() -> None:
    url = "http://files.example.com/report.pdf"
    [deleted] = parse_set_cookies(url, ("a=; Max-Age=0",))
    [expired] = parse_set_cookies(url, ("a=; Expires=Thu, 01 Jan 1970 00:00:00 GMT",))
    [kept] = parse_set_cookies(url, ("a=1; Max-Age=3600",))
    assert deleted.deletes and expired.deletes and not kept.deletes
    assert kept.expires is not None and kept.expires > time.time() + 3500
    # A secure cookie from a plain-HTTP answer is dropped, as a browser drops it.
    assert parse_set_cookies(url, ("a=1; Secure",)) == []


@pytest.mark.asyncio
async def test_public_refetch_keeps_the_download_url_out_of_logs(
    monkeypatch: pytest.MonkeyPatch, recorder: Recorder, caplog: pytest.LogCaptureFixture
) -> None:
    addresses = [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("127.0.0.1", recorder.port))]
    monkeypatch.setattr(socket, "getaddrinfo", lambda *_args, **_kwargs: addresses)
    monkeypatch.setattr(download_refetch, "is_public_address", lambda _address: True)

    with caplog.at_level(logging.DEBUG):
        response = await fetch_public(
            f"http://files.example:{recorder.port}/inline/a.json?token=SECRET-TOKEN", headers={}, timeout_s=10
        )

    assert response.body == SECRET
    assert all("SECRET-TOKEN" not in record.getMessage() for record in caplog.records)


@pytest.mark.asyncio
async def test_public_refetch_sends_the_cookies_the_browser_holds_now(
    remote_window: BrowserWindow, recorder: Recorder, public_files_host: list[str]
) -> None:
    """The browser's own load rotated the session cookie: the re-fetch sends the new one."""
    url = f"http://files.example:{recorder.port}/reports/2026.json"
    await remote_window.page.context.add_cookies(
        [{"name": "sid", "value": "old", "domain": "files.example", "path": "/"}]
    )
    await remote_window.page.route(
        url,
        lambda route: route.fulfill(
            status=200, content_type="text/plain", body="x", headers={"Set-Cookie": "sid=new; Path=/"}
        ),
    )
    _ = await remote_window.goto(url)

    _ = await download_raw_file(remote_window)

    [(_path, headers)] = recorder.requests
    assert headers["cookie"] == "sid=new"


def test_set_cookie_default_path_keeps_repeated_slashes() -> None:
    [cookie] = parse_set_cookies("https://files.example.com//exports/report.pdf", ("a=1",))
    assert cookie.path == "//exports"


@pytest.mark.parametrize("max_age", ["999999999999", "9" * 400])
def test_set_cookie_lifetimes_are_capped(max_age: str) -> None:
    [cookie] = parse_set_cookies("https://files.example.com/report.pdf", (f"a=1; Max-Age={max_age}",))
    assert cookie.expires == 253402300799
    [dated] = parse_set_cookies("https://files.example.com/report.pdf", ("a=1; Expires=Fri, 31 Dec 9999 23:59:59 GMT",))
    assert dated.expires is not None and dated.expires <= 253402300799


class _OneShotServer:
    """Answers one request with `answer` (raw bytes), then closes the connection."""

    def __init__(self, answer: bytes) -> None:
        self.listener: socket.socket = socket.socket()
        self.listener.bind(("127.0.0.1", 0))
        self.listener.listen(1)
        self.port: int = self.listener.getsockname()[1]
        self.thread: threading.Thread = threading.Thread(target=self._serve, args=(answer,), daemon=True)
        self.thread.start()

    def _serve(self, answer: bytes) -> None:
        connection, _address = self.listener.accept()
        with connection:
            _ = connection.recv(65536)
            connection.sendall(answer)
        self.listener.close()


@pytest.mark.asyncio
async def test_public_refetch_logs_no_response_headers(
    monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    """httpcore's own loggers (`httpcore.http11`, ...) print response headers at DEBUG: a refused redirect's
    signed `Location` and a `Set-Cookie` must not reach the logs either."""
    server = _OneShotServer(
        b"HTTP/1.1 302 Found\r\nLocation: https://cdn.example/f?sig=SIGNED-SECRET\r\n"
        + b"Set-Cookie: sid=COOKIE-SECRET\r\nContent-Length: 0\r\n\r\n"
    )
    addresses = [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("127.0.0.1", server.port))]
    monkeypatch.setattr(socket, "getaddrinfo", lambda *_args, **_kwargs: addresses)
    monkeypatch.setattr(download_refetch, "is_public_address", lambda _address: True)

    with caplog.at_level(logging.DEBUG):
        response = await fetch_public(
            f"http://files.example:{server.port}/a?token=URL-SECRET", headers={}, timeout_s=10
        )

    assert response.status == 302
    for record in caplog.records:
        for secret in ("SIGNED-SECRET", "COOKIE-SECRET", "URL-SECRET"):
            assert secret not in record.getMessage()


@pytest.mark.asyncio
async def test_public_refetch_applies_cookies_before_a_body_cut_short(monkeypatch: pytest.MonkeyPatch) -> None:
    server = _OneShotServer(b"HTTP/1.1 200 OK\r\nSet-Cookie: sid=new\r\nContent-Length: 100\r\n\r\nonly ten b")
    addresses = [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("127.0.0.1", server.port))]
    monkeypatch.setattr(socket, "getaddrinfo", lambda *_args, **_kwargs: addresses)
    monkeypatch.setattr(download_refetch, "is_public_address", lambda _address: True)
    applied: list[tuple[str, ...]] = []

    async def record(set_cookies: tuple[str, ...]) -> None:
        applied.append(set_cookies)

    with pytest.raises(httpx.RemoteProtocolError):
        _ = await fetch_public(f"http://files.example:{server.port}/a", headers={}, timeout_s=10, on_set_cookies=record)
    assert applied == [("sid=new",)]


@pytest.mark.asyncio
async def test_public_refetch_keeps_headers_a_borrowed_context_already_had(
    remote_window: BrowserWindow, recorder: Recorder, public_files_host: list[str]
) -> None:
    """A caller set headers on its context before handing its page to a window that names none."""
    await remote_window.page.context.set_extra_http_headers({"Authorization": "Bearer caller"})
    borrowed = BrowserWindow(
        remote_window.page,
        BrowserWindowOptions.from_request(LocalSessionStartRequest(cdp_url="ws://browser.internal:9222/x")),
    )
    url = f"http://files.example:{recorder.port}/raw.json"
    await _answer_in_the_browser(borrowed, url, attachment=False)
    _ = await borrowed.goto(url)

    _ = await download_raw_file(borrowed)

    [(_path, headers)] = recorder.requests
    assert headers["authorization"] == "Bearer caller"


@pytest.mark.asyncio
async def test_public_refetch_sends_the_headers_a_context_was_created_with(
    cdp_browser: str, recorder: Recorder, public_files_host: list[str]
) -> None:
    async with async_playwright() as playwright:
        browser = await playwright.chromium.connect_over_cdp(cdp_browser)
        context = await browser.new_context(extra_http_headers={"X-Created": "at-creation"})
        try:
            window = BrowserWindow(
                await context.new_page(),
                BrowserWindowOptions.from_request(LocalSessionStartRequest(cdp_url="ws://browser.internal:9222/x")),
            )
            url = f"http://files.example:{recorder.port}/raw.json"
            await _answer_in_the_browser(window, url, attachment=False)
            _ = await window.goto(url)

            _ = await download_raw_file(window)
        finally:
            await context.close()

    [(_path, headers)] = recorder.requests
    assert headers["x-created"] == "at-creation"


@pytest.mark.asyncio
async def test_a_cancelled_header_update_the_browser_applied_is_recorded(
    remote_window: BrowserWindow, monkeypatch: pytest.MonkeyPatch
) -> None:
    applied = asyncio.Event()
    real_set = context_headers._ORIGINAL_SET  # pyright: ignore[reportPrivateUsage]

    async def slow_acknowledgement(context: BrowserContext, headers: dict[str, str]) -> None:
        await real_set(context, headers)
        applied.set()
        await asyncio.sleep(0.3)

    monkeypatch.setattr(context_headers, "_ORIGINAL_SET", slow_acknowledgement)
    context = remote_window.page.context
    update = asyncio.create_task(context.set_extra_http_headers({"Authorization": "Bearer new"}))
    _ = await applied.wait()
    _ = update.cancel()

    with pytest.raises(asyncio.CancelledError):
        await update
    assert context_headers.extra_http_headers(context) == {"Authorization": "Bearer new"}


def test_the_header_recorder_is_installed_with_the_driver() -> None:
    """A context's headers are recorded from the moment any window can exist, not from the first download."""
    code = (
        "from notte_browser.window import BrowserWindow\n"
        "from notte_browser.driver import BrowserContext\n"
        "print(BrowserContext.set_extra_http_headers.__name__)"
    )
    result = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, check=True, timeout=120)
    assert result.stdout.strip() == "_recording_set_extra_http_headers"


@pytest.mark.asyncio
async def test_a_cancelled_header_update_the_browser_never_answers_does_not_hang(
    remote_window: BrowserWindow, monkeypatch: pytest.MonkeyPatch
) -> None:
    started = asyncio.Event()

    async def never_answers(_context: BrowserContext, _headers: dict[str, str]) -> None:
        started.set()
        await asyncio.Event().wait()

    monkeypatch.setattr(context_headers, "_ORIGINAL_SET", never_answers)
    monkeypatch.setattr(context_headers, "_CANCELLED_UPDATE_SETTLE_S", 0.2)
    before = context_headers.extra_http_headers(remote_window.page.context)

    with pytest.raises(TimeoutError):
        await asyncio.wait_for(remote_window.page.context.set_extra_http_headers({"Authorization": "x"}), 0.1)
    assert context_headers.extra_http_headers(remote_window.page.context) == before
