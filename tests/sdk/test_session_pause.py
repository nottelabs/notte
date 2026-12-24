"""`session.pause()` and `session.resume()`, on the sync and async sessions."""

import json
from pathlib import Path
from typing import Any
from unittest.mock import AsyncMock, MagicMock

import httpx
import pytest
from notte_sdk._retry import is_retryable_status
from notte_sdk.endpoints.sessions import AsyncRemoteSession, RemoteSession
from notte_sdk.errors import NotteAPIError
from notte_sdk.types import SessionResponse

from tests.sdk.test_async_resources import SESSION
from tests.sdk.test_async_sessions import COOKIE, SESSION_ROUTES, same_on_both

PAUSE = ("POST", "/sessions/s-1/pause")
RESUME = ("POST", "/sessions/s-1/resume")
STATUS = ("GET", "/sessions/s-1")
ACTIVE: dict[str, Any] = {**SESSION, "cdp_url": "wss://example.test/first"}
PAUSED: dict[str, Any] = {**SESSION, "status": "paused", "cdp_url": None}
RESUMED: dict[str, Any] = {**SESSION, "cdp_url": "wss://example.test/second"}
ROUTES = {
    **SESSION_ROUTES,
    ("POST", "/sessions/start"): [(200, ACTIVE)],
    PAUSE: [(200, PAUSED)],
    RESUME: [(200, RESUMED)],
    STATUS: [(200, PAUSED)],
}


def _paths(exchange: Any) -> list[tuple[str, str]]:
    return [(call.method, call.url.rsplit("/sessions", 1)[1]) for call in exchange.calls]


def test_a_resumed_session_uses_its_new_cdp_url(monkeypatch: pytest.MonkeyPatch) -> None:
    async def scenario(session: Any) -> list[str]:
        await session.start()
        first = await session.cdp_url()
        await session.pause()
        await session.resume()
        return [first, await session.cdp_url()]

    exchange = same_on_both(monkeypatch, ROUTES, scenario)
    assert exchange.outcome == ("ok", ["wss://example.test/first", "wss://example.test/second"])
    assert _paths(exchange) == [("POST", "/start"), ("POST", "/s-1/pause"), ("POST", "/s-1/resume")]


def test_the_cdp_url_of_a_paused_session_says_to_resume(monkeypatch: pytest.MonkeyPatch) -> None:
    async def scenario(session: Any) -> Any:
        await session.start()
        await session.pause()
        return await session.cdp_url()

    exchange = same_on_both(monkeypatch, ROUTES, scenario)
    assert exchange.outcome == ("error", RuntimeError, "Session s-1 is paused: call resume() to use its browser.")


def test_a_session_resumed_elsewhere_is_usable(monkeypatch: pytest.MonkeyPatch) -> None:
    async def scenario(session: Any) -> Any:
        await session.start()
        await session.pause()
        return await session.cdp_url()

    exchange = same_on_both(monkeypatch, {**ROUTES, STATUS: [(200, RESUMED)]}, scenario)
    assert exchange.outcome == ("ok", "wss://example.test/second")


@pytest.mark.parametrize("status", [409, 429])
def test_a_refused_pause_leaves_the_session_usable(monkeypatch: pytest.MonkeyPatch, status: int) -> None:
    async def scenario(session: Any) -> list[Any]:
        await session.start()
        with pytest.raises(NotteAPIError) as refused:
            await session.pause()
        return [refused.value.status_code, await session.cdp_url()]

    exchange = same_on_both(monkeypatch, {**ROUTES, PAUSE: [(status, {"detail": "no"})]}, scenario, max_retries=3)
    assert exchange.outcome == ("ok", [status, "wss://example.test/first"])


def test_stopping_a_paused_session_does_not_read_its_cookies(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    cookie_file = tmp_path / "cookies.json"
    _ = cookie_file.write_text(json.dumps([COOKIE]))

    async def scenario(session: Any) -> None:
        await session.start()
        await session.pause()
        await session.stop()

    exchange = same_on_both(monkeypatch, ROUTES, scenario, cookie_file=cookie_file)
    assert exchange.outcome[0] == "ok", exchange.outcome
    assert _paths(exchange)[-3:] == [("POST", "/s-1/pause"), ("GET", "/s-1"), ("DELETE", "/s-1/stop")]
    assert json.loads(cookie_file.read_text()) == [COOKIE]


def test_stopping_a_session_resumed_elsewhere_reads_its_cookies(tmp_path: Path) -> None:
    session = _connected(RemoteSession, None)
    session._cookie_file = tmp_path / "cookies.json"
    session.response = SessionResponse.model_validate(PAUSED)
    session.client.status.return_value = SessionResponse.model_validate(RESUMED)
    session.stop()
    session.client.get_cookies.assert_called_once()


def _connected(cls: type[Any], browser: Any, **client: Any) -> Any:
    session = object.__new__(cls)
    session.response = MagicMock(session_id="s-1")
    session.client = MagicMock(**client)
    prefix = "_async_playwright" if cls is AsyncRemoteSession else "_playwright"
    for name, value in (("context", MagicMock()), ("browser", browser), ("page", MagicMock())):
        setattr(session, f"{prefix}_{name}", value)
    return session


@pytest.mark.parametrize("action", ["pause", "resume"])
def test_the_playwright_connection_is_dropped_and_its_driver_kept(action: str) -> None:
    browser = MagicMock()
    browser.close.side_effect = Exception("already disconnected")
    session = _connected(RemoteSession, browser)
    getattr(session, action)()
    browser.close.assert_called_once()
    assert (session._playwright_browser, session._playwright_page) == (None, None)
    assert session._playwright_context is not None


@pytest.mark.asyncio
@pytest.mark.parametrize("action", ["pause", "resume"])
async def test_the_async_playwright_connection_is_dropped_and_its_driver_kept(action: str) -> None:
    browser = MagicMock(close=AsyncMock(side_effect=Exception("already disconnected")))
    session = _connected(AsyncRemoteSession, browser, **{action: AsyncMock()})
    await getattr(session, action)()
    browser.close.assert_awaited_once()
    assert (session._async_playwright_browser, session._async_playwright_page) == (None, None)
    assert session._async_playwright_context is not None


def test_a_refused_pause_keeps_the_playwright_page() -> None:
    session = _connected(RemoteSession, MagicMock())
    session.client.pause.side_effect = RuntimeError("refused")
    page = session._playwright_page
    with pytest.raises(RuntimeError, match="refused"):
        session.pause()
    assert session._playwright_page is page
    session._playwright_browser.close.assert_not_called()


UNCONFIRMED = NotteAPIError(
    "sessions/s-1/pause", httpx.Response(503, json={}, headers={"X-Error-Class": "SessionPauseUnconfirmedError"})
)


def test_an_unconfirmed_pause_counts_as_paused() -> None:
    browser = MagicMock()
    session = _connected(RemoteSession, browser)
    session.response = SessionResponse.model_validate(ACTIVE)
    session.client.pause.side_effect = UNCONFIRMED
    with pytest.raises(NotteAPIError):
        session.pause()
    browser.close.assert_called_once()
    assert (session.response.status, session.response.cdp_url, session._playwright_page) == ("paused", None, None)


@pytest.mark.asyncio
async def test_an_unconfirmed_async_pause_counts_as_paused() -> None:
    session = _connected(AsyncRemoteSession, MagicMock(close=AsyncMock()), pause=AsyncMock(side_effect=UNCONFIRMED))
    session.response = SessionResponse.model_validate(ACTIVE)
    with pytest.raises(NotteAPIError):
        await session.pause()
    assert (session.response.status, session._async_playwright_page) == ("paused", None)


def test_an_unconfirmed_pause_is_not_sent_again() -> None:
    # The session is already marked paused: a second pause would answer 409 "already paused".
    assert not is_retryable_status(503, "POST", "SessionPauseUnconfirmedError")
    for retried in ("SessionPauseUnavailableError", "SessionResumeUnconfirmedError", None):
        assert is_retryable_status(503, "POST", retried)


def test_api_errors_name_their_class() -> None:
    refused = httpx.Response(409, json={"detail": "no"}, headers={"X-Error-Class": "SessionNotPausableError"})
    assert NotteAPIError("sessions/s-1/pause", refused).error_class == "SessionNotPausableError"
    assert NotteAPIError("sessions/s-1", httpx.Response(500, text="oops")).error_class is None
