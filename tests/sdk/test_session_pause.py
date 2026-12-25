"""`session.pause()` and `session.resume()`, on the sync and async sessions."""

import asyncio
import json
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock

import httpx
import pytest
from notte_sdk import AsyncNotteClient, NotteClient
from notte_sdk.endpoints.sessions import AsyncRemoteSession, RemoteSession
from notte_sdk.errors import NotteAPIError, NotteReadTimeoutError
from notte_sdk.types import SessionResponse

from tests.sdk.test_async_resources import SESSION, Exchange
from tests.sdk.test_async_sessions import COOKIE, SESSION_ROUTES, same_on_both

SessionFields = dict[str, str | int | None]

FIRST, SECOND = "wss://example.test/first", "wss://example.test/second"
PAUSE = ("POST", "/sessions/s-1/pause")
RESUME = ("POST", "/sessions/s-1/resume")
STATUS = ("GET", "/sessions/s-1")
ACTIVE: SessionFields = {**SESSION, "cdp_url": FIRST}
PAUSED: SessionFields = {**SESSION, "status": "paused", "cdp_url": None}
RESUMED: SessionFields = {**SESSION, "cdp_url": SECOND}
ROUTES = {
    **SESSION_ROUTES,
    ("POST", "/sessions/start"): [(200, ACTIVE)],
    PAUSE: [(200, PAUSED)],
    RESUME: [(200, RESUMED)],
    STATUS: [(200, PAUSED)],
}


def _paths(exchange: Exchange) -> list[tuple[str, str]]:
    return [(call.method, call.url.rsplit("/sessions", 1)[1]) for call in exchange.calls]


# The scenarios below are written for the async session; `same_on_both` also runs them on the sync one.


def test_a_resumed_session_uses_its_new_cdp_url(monkeypatch: pytest.MonkeyPatch) -> None:
    async def scenario(session: AsyncRemoteSession) -> list[str]:
        await session.start()
        first = await session.cdp_url()
        await session.pause()
        await session.resume()
        return [first, await session.cdp_url()]

    exchange = same_on_both(monkeypatch, ROUTES, scenario)
    assert exchange.outcome == ("ok", [FIRST, SECOND])
    assert _paths(exchange) == [("POST", "/start"), ("POST", "/s-1/pause"), ("POST", "/s-1/resume")]


def test_the_cdp_url_of_a_paused_session_says_to_resume(monkeypatch: pytest.MonkeyPatch) -> None:
    async def scenario(session: AsyncRemoteSession) -> str:
        await session.start()
        await session.pause()
        return await session.cdp_url()

    exchange = same_on_both(monkeypatch, ROUTES, scenario)
    assert exchange.outcome == ("error", RuntimeError, "Session s-1 is paused: call resume() to use its browser.")
    # Resumed by another client since.
    exchange = same_on_both(monkeypatch, {**ROUTES, STATUS: [(200, RESUMED)]}, scenario)
    assert exchange.outcome == ("ok", SECOND)


def test_status_updates_the_cdp_url(monkeypatch: pytest.MonkeyPatch) -> None:
    async def scenario(session: AsyncRemoteSession) -> str:
        await session.start()
        _ = await session.status()
        return await session.cdp_url()

    exchange = same_on_both(monkeypatch, {**ROUTES, STATUS: [(200, RESUMED)]}, scenario)
    assert exchange.outcome == ("ok", SECOND)


@pytest.mark.parametrize("status", [409, 429])
def test_a_refused_pause_changes_nothing(monkeypatch: pytest.MonkeyPatch, status: int) -> None:
    async def scenario(session: AsyncRemoteSession) -> str:
        await session.start()
        with pytest.raises(NotteAPIError) as refused:
            await session.pause()
        assert refused.value.status_code == status
        return await session.cdp_url()

    exchange = same_on_both(monkeypatch, {**ROUTES, PAUSE: [(status, {"detail": "no"})]}, scenario, max_retries=3)
    assert exchange.outcome == ("ok", FIRST)
    assert _paths(exchange) == [("POST", "/start"), ("POST", "/s-1/pause")]


def test_stopping_a_paused_session_does_not_read_its_cookies(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    cookie_file = tmp_path / "cookies.json"
    _ = cookie_file.write_text(json.dumps([COOKIE]))

    async def scenario(session: AsyncRemoteSession) -> None:
        await session.start()
        await session.pause()
        await session.stop()

    exchange = same_on_both(monkeypatch, ROUTES, scenario, cookie_file=cookie_file)
    assert exchange.outcome[0] == "ok", exchange.outcome
    assert _paths(exchange)[-3:] == [("POST", "/s-1/pause"), ("GET", "/s-1"), ("DELETE", "/s-1/stop")]
    assert json.loads(cookie_file.read_text()) == [COOKIE]


# Sessions with an open page. `answers` holds what the API answers to each method of the client.


def _browser(connected: bool = True) -> MagicMock:
    browser = MagicMock()
    browser.is_connected.return_value = connected
    browser.close.side_effect = Exception("already disconnected")
    return browser


def _sync_session(browser: MagicMock, **answers: SessionResponse | BaseException) -> RemoteSession:
    session = NotteClient(api_key="test").Session()  # pragma: allowlist secret
    session.response = SessionResponse.model_validate(ACTIVE)
    session.client = MagicMock(**{name: MagicMock(side_effect=[answer]) for name, answer in answers.items()})
    session.client._with_db_preview, session.client.server_url = lambda url: url, "https://api.example.test"
    session._playwright_context, session._playwright_browser = MagicMock(), browser
    session._playwright_page = MagicMock()
    return session


def _async_session(browser: MagicMock, **answers: SessionResponse | BaseException) -> AsyncRemoteSession:
    session = AsyncNotteClient(api_key="test").Session()  # pragma: allowlist secret
    session.response = SessionResponse.model_validate(ACTIVE)
    session.client = MagicMock(**{name: AsyncMock(side_effect=[answer]) for name, answer in answers.items()})
    session.client._with_db_preview, session.client.server_url = lambda url: url, "https://api.example.test"
    browser.close = AsyncMock(side_effect=browser.close.side_effect)
    session._async_playwright_context, session._async_playwright_browser = MagicMock(), browser
    session._async_playwright_context.chromium.connect_over_cdp = AsyncMock()
    session._async_playwright_page = MagicMock()
    return session


def _response(fields: SessionFields) -> SessionResponse:
    return SessionResponse.model_validate(fields)


def test_pause_and_resume_drop_the_connection_and_keep_the_driver() -> None:
    session = _sync_session(browser := _browser(), pause=_response(PAUSED), resume=_response(RESUMED))
    session.pause()
    browser.close.assert_called_once()
    assert (session._playwright_browser, session._playwright_page) == (None, None)
    session._playwright_browser, session._playwright_page = browser, MagicMock()
    session.resume()
    assert (session._playwright_browser, session._playwright_page) == (None, None)
    assert session._playwright_context is not None


def test_a_page_is_kept_while_connected_and_replaced_once_disconnected() -> None:
    session = _sync_session(browser := _browser(), status=_response(RESUMED))
    page = session.page
    assert session.page is page
    session.client.status.assert_not_called()

    # Another client paused and resumed the session.
    browser.is_connected.return_value = False
    connect = session._playwright_context.chromium.connect_over_cdp
    assert session.page is connect.return_value.contexts[0].pages[0]
    assert connect.call_args.args == (SECOND,)
    session.client.status.assert_called_once()


@pytest.mark.asyncio
async def test_an_async_page_is_kept_while_connected_and_replaced_once_disconnected() -> None:
    session = _async_session(browser := _browser(), status=_response(RESUMED))
    page = await session.page
    assert await session.page is page
    session.client.status.assert_not_called()

    browser.is_connected.return_value = False
    connect = session._async_playwright_context.chromium.connect_over_cdp
    connect.return_value = connected = _browser()
    assert await session.page is connected.contexts[0].pages[0]
    assert connect.call_args.args == (SECOND,)
    session.client.status.assert_awaited_once()


def _unconfirmed() -> NotteAPIError:
    headers = {"X-Error-Class": "SessionPauseUnconfirmedError"}
    return NotteAPIError("sessions/s-1/pause", httpx.Response(503, json={}, headers=headers))


# A pause that fails without a refusal may have happened: the session is read before its URL is used.
@pytest.mark.parametrize("error", [_unconfirmed(), NotteReadTimeoutError("timed out"), KeyboardInterrupt()], ids=type)
def test_after_a_pause_that_may_have_happened_the_session_is_read_again(error: BaseException) -> None:
    session = _sync_session(_browser(), pause=error, status=_response(PAUSED))
    with pytest.raises(type(error)):
        session.pause()
    with pytest.raises(RuntimeError, match="is paused: call resume"):
        _ = session.cdp_url()


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "error", [_unconfirmed(), NotteReadTimeoutError("timed out"), asyncio.CancelledError()], ids=type
)
async def test_after_an_async_pause_that_may_have_happened_the_session_is_read_again(error: BaseException) -> None:
    session = _async_session(_browser(), pause=error, status=_response(PAUSED))
    with pytest.raises(type(error)):
        await session.pause()
    with pytest.raises(RuntimeError, match="is paused: call resume"):
        _ = await session.cdp_url()


def test_an_unconfirmed_pause_drops_the_page() -> None:
    session = _sync_session(browser := _browser(), pause=_unconfirmed())
    with pytest.raises(NotteAPIError):
        session.pause()
    browser.close.assert_called_once()
    assert session._playwright_page is None


@pytest.mark.asyncio
async def test_a_pause_cancelled_while_it_closes_the_page_drops_it() -> None:
    session = _async_session(browser := _browser(), pause=_response(PAUSED))
    browser.close = AsyncMock(side_effect=asyncio.CancelledError())
    with pytest.raises(asyncio.CancelledError):
        await session.pause()
    assert (session._async_playwright_browser, session._async_playwright_page) == (None, None)


def test_a_status_read_after_a_stop_does_not_reopen_the_session() -> None:
    # The session's record can close after the stop answered.
    session = _sync_session(_browser(), status=_response(PAUSED))
    session.response = _response({**SESSION, "status": "closed"})
    assert session.status().status == "paused"
    assert session.response.status == "closed"


def test_stopping_a_session_resumed_elsewhere_saves_its_cookies(tmp_path: Path) -> None:
    session = _sync_session(_browser(), status=_response(RESUMED))
    session._cookie_file = tmp_path / "cookies.json"
    session.response = _response(PAUSED)
    session.stop()
    session.client.get_cookies.assert_called_once()


def test_api_errors_name_their_class() -> None:
    refused = httpx.Response(409, json={"detail": "no"}, headers={"X-Error-Class": "SessionNotPausableError"})
    assert NotteAPIError("sessions/s-1/pause", refused).error_class == "SessionNotPausableError"
    assert NotteAPIError("sessions/s-1", httpx.Response(500, text="oops")).error_class is None
