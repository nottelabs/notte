"""A `start()` that fails after the API started the session stops that session before raising.

Without `with client.Session()`, nothing else would stop it: the browser would keep running and billing.
"""

import asyncio
import json
from pathlib import Path

import httpx
import pytest
from notte_sdk import AsyncNotteClient, NotteClient

from tests.sdk.test_async_resources import SERVER, SESSION, Exchange, exchange_async, exchange_sync

START = f"{SERVER}/sessions/start"


def handle(request: httpx.Request) -> httpx.Response:
    url = str(request.url)
    if url == START:
        payload = SESSION
    elif url.endswith("/cookies") and request.method == "POST":
        payload = {"success": True, "message": "ok"}
    elif url.endswith("/cookies"):
        payload = {"cookies": []}
    elif "/stop" in url:
        payload = dict(SESSION, status="closed")
    else:
        raise AssertionError(f"unexpected request: {request.method} {url}")
    return httpx.Response(200, content=json.dumps(payload).encode())


def start_both(monkeypatch: pytest.MonkeyPatch, cookie_file: Path) -> list[Exchange]:
    def sync_start(client: NotteClient) -> None:
        client.Session(cookie_file=cookie_file).start()

    async def async_start(client: AsyncNotteClient) -> None:
        await client.Session(cookie_file=cookie_file).start()

    return [
        exchange_sync(monkeypatch, handle, sync_start),
        asyncio.run(exchange_async(monkeypatch, handle, async_start)),
    ]


def test_an_invalid_cookie_file_stops_the_started_session(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    cookie_file = tmp_path / "cookies.json"
    _ = cookie_file.write_text("not json", encoding="utf-8")

    for exchange in start_both(monkeypatch, cookie_file):
        assert exchange.outcome[:2] == ("error", json.JSONDecodeError)
        urls = [call.url for call in exchange.calls]
        assert urls[0] == START
        assert any("/stop" in url for url in urls), urls
        # The stop's cookie save cannot read the invalid file either, and leaves it as it was.
        assert cookie_file.read_text(encoding="utf-8") == "not json"


def test_a_failed_viewer_stops_the_started_session(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    def fail(*_args: object) -> None:
        raise RuntimeError("no browser")

    monkeypatch.setattr("notte_sdk.endpoints.sessions.RemoteSession.viewer", fail)

    async def afail(*_args: object) -> None:
        raise RuntimeError("no browser")

    monkeypatch.setattr("notte_sdk.endpoints.sessions.AsyncRemoteSession.viewer", afail)

    def sync_start(client: NotteClient) -> None:
        client.Session(open_viewer=True).start()

    async def async_start(client: AsyncNotteClient) -> None:
        await client.Session(open_viewer=True).start()

    for exchange in [
        exchange_sync(monkeypatch, handle, sync_start),
        asyncio.run(exchange_async(monkeypatch, handle, async_start)),
    ]:
        assert exchange.outcome == ("error", RuntimeError, "no browser")
        urls = [call.url for call in exchange.calls]
        assert urls[0] == START
        assert any("/stop" in url for url in urls), urls


def test_a_valid_cookie_file_leaves_the_session_running(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    cookie_file = tmp_path / "cookies.json"
    cookie = {"name": "n", "value": "é", "domain": "example.com", "path": "/", "httpOnly": False}
    _ = cookie_file.write_text(json.dumps([cookie]), encoding="utf-8")

    for exchange in start_both(monkeypatch, cookie_file):
        assert exchange.outcome == ("ok", None)
        assert not any("/stop" in call.url for call in exchange.calls)
