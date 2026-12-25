"""`session.pause()` and `session.resume()`, on the sync and async sessions."""

import asyncio
import contextlib
from unittest.mock import AsyncMock, MagicMock

import httpx
import pytest
from notte_sdk import AsyncNotteClient, NotteClient
from notte_sdk.endpoints.sessions import AsyncRemoteSession, RemoteSession
from notte_sdk.errors import NotteAPIError, NotteReadTimeoutError
from notte_sdk.types import SessionResponse

from tests.sdk.test_async_resources import SESSION, Exchange
from tests.sdk.test_async_sessions import SESSION_ROUTES, same_on_both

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


def _attached(session: AsyncRemoteSession) -> AsyncRemoteSession:
    """`session` as `client.Session(session_id)` gives it, whose status was not read yet."""
    attached = AsyncNotteClient(api_key="test").Session(session_id="s-1")  # pragma: allowlist secret
    attached.client = session.client
    return attached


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


def test_a_disconnected_browser_without_a_page_is_replaced() -> None:
    # A first connection that found no open page keeps only its browser.
    session = _sync_session(_browser(connected=False), status=_response(RESUMED))
    session._playwright_page = None
    connect = session._playwright_context.chromium.connect_over_cdp
    assert session.page is connect.return_value.contexts[0].pages[0]


@pytest.mark.asyncio
async def test_a_disconnected_async_browser_without_a_page_is_replaced() -> None:
    session = _async_session(_browser(connected=False), status=_response(RESUMED))
    session._async_playwright_page = None
    session._async_playwright_context.chromium.connect_over_cdp.return_value = connected = _browser()
    assert await session.page is connected.contexts[0].pages[0]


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


def test_a_pause_that_timed_out_and_did_not_happen_keeps_the_page() -> None:
    session = _sync_session(browser := _browser(), pause=NotteReadTimeoutError("timed out"), status=_response(ACTIVE))
    page = session._playwright_page
    with pytest.raises(NotteReadTimeoutError):
        session.pause()
    assert session.page is page
    browser.close.assert_not_called()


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


@pytest.mark.asyncio
async def test_a_pause_that_fails_while_a_resume_closes_the_page_is_noticed() -> None:
    session = _async_session(browser := _browser(), resume=_response(RESUMED), status=_response(PAUSED))
    session.client.pause = AsyncMock(side_effect=NotteReadTimeoutError("timed out"))

    async def close() -> None:
        with pytest.raises(NotteReadTimeoutError):
            await session.pause()

    browser.close = close
    await session.resume()
    with pytest.raises(RuntimeError, match="is paused: call resume"):
        _ = await session.cdp_url()


def test_a_pause_that_fails_while_a_sync_resume_closes_the_page_is_noticed() -> None:
    session = _sync_session(browser := _browser(), resume=_response(RESUMED), status=_response(PAUSED))
    session.client.pause = MagicMock(side_effect=NotteReadTimeoutError("timed out"))

    def close() -> None:
        with pytest.raises(NotteReadTimeoutError):
            session.pause()

    browser.close = close
    session.resume()
    with pytest.raises(RuntimeError, match="is paused: call resume"):
        _ = session.cdp_url()


@pytest.mark.parametrize("error_class", ["SessionPauseExpiredError", "SessionNotResumableError"])
def test_after_a_resume_that_closed_the_session_it_is_read_again(error_class: str) -> None:
    closed = NotteAPIError("sessions/s-1/resume", httpx.Response(409, json={}, headers={"X-Error-Class": error_class}))
    session = _sync_session(_browser(), resume=closed, status=_response({**SESSION, "status": "closed"}))
    with pytest.raises(NotteAPIError):
        session.resume()
    _ = session.cdp_url()
    session.client.status.assert_called_once()


@pytest.mark.asyncio
async def test_a_slow_first_read_of_an_attached_session_does_not_replace_a_newer_response() -> None:
    session = _attached(_async_session(_browser(), pause=_response(PAUSED), resume=_response(RESUMED)))
    release = asyncio.Event()

    async def slow_status(session_id: str) -> SessionResponse:
        _ = await release.wait()
        return _response(ACTIVE)

    session.client.status = slow_status
    first = asyncio.create_task(session.cdp_url())
    await asyncio.sleep(0)
    await session.pause()
    await session.resume()
    release.set()
    assert await first == SECOND
    assert await session.cdp_url() == SECOND


# When a pause and a resume overlap, their order in the API is not known here: only the latest call keeps
# its answer, and an older one that answers after it makes the session be read again.


def test_an_older_answer_does_not_replace_a_newer_one() -> None:
    session = _sync_session(_browser(), pause=_response(PAUSED), status=_response(PAUSED))
    session.response = _response(PAUSED)

    def resume_answers_last(session_id: str) -> SessionResponse:
        session.pause()
        return _response(RESUMED)

    session.client.resume = resume_answers_last
    session.resume()
    with pytest.raises(RuntimeError, match="is paused: call resume"):
        _ = session.cdp_url()


@pytest.mark.asyncio
@pytest.mark.parametrize("pause", [_response(PAUSED), NotteReadTimeoutError("timed out")], ids=["answers", "times out"])
async def test_an_older_async_answer_does_not_replace_a_newer_one(pause: SessionResponse | Exception) -> None:
    session = _async_session(_browser(), pause=pause, status=_response(PAUSED))
    session.response, release = _response(PAUSED), asyncio.Event()

    async def slow_resume(session_id: str) -> SessionResponse:
        _ = await release.wait()
        return _response(RESUMED)

    session.client.resume = slow_resume
    resumed = asyncio.create_task(session.resume())
    await asyncio.sleep(0)
    with contextlib.suppress(NotteReadTimeoutError):
        await session.pause()
    release.set()
    await resumed
    with pytest.raises(RuntimeError, match="is paused: call resume"):
        _ = await session.cdp_url()


def test_an_older_unconfirmed_pause_keeps_the_page_opened_since() -> None:
    session = _sync_session(_browser(), resume=_response(RESUMED))
    browser, page = _browser(), MagicMock()

    def pause_answers_last(session_id: str) -> SessionResponse:
        session.resume()
        session._playwright_browser, session._playwright_page = browser, page
        raise _unconfirmed()

    session.client.pause = pause_answers_last
    with pytest.raises(NotteAPIError):
        session.pause()
    assert session.page is page
    browser.close.assert_not_called()


@pytest.mark.asyncio
async def test_an_older_unconfirmed_async_pause_keeps_the_page_opened_since() -> None:
    session = _async_session(_browser(), resume=_response(RESUMED))
    browser, page = _browser(), MagicMock()

    async def pause_answers_last(session_id: str) -> SessionResponse:
        await session.resume()
        session._async_playwright_browser, session._async_playwright_page = browser, page
        raise _unconfirmed()

    session.client.pause = pause_answers_last
    with pytest.raises(NotteAPIError):
        await session.pause()
    assert await session.page is page
    browser.close.assert_not_called()


# A pause or resume whose session was stopped or replaced before its answer only ends itself: it does
# not stop, read, disconnect or answer for the replacement.

REPLACEMENT: SessionFields = {**ACTIVE, "session_id": "s-2"}
OUTCOMES = [_response(RESUMED), _response(PAUSED), NotteReadTimeoutError("timed out"), _unconfirmed()]


@pytest.mark.parametrize("action", ["pause", "resume"])
@pytest.mark.parametrize("outcome", OUTCOMES, ids=["resumed", "paused", "timeout", "unconfirmed"])
def test_a_superseded_call_leaves_the_replacement_alone(action: str, outcome: SessionResponse | Exception) -> None:
    stopped = _response({**SESSION, "status": "closed"})
    session = _sync_session(_browser(), stop=stopped, start=_response(REPLACEMENT))
    browser, page = _browser(), MagicMock()

    def answer_after_a_reset(session_id: str) -> SessionResponse:
        session.reset()
        session._playwright_browser, session._playwright_page = browser, page
        if isinstance(outcome, Exception):
            raise outcome
        return outcome

    setattr(session.client, action, answer_after_a_reset)
    with contextlib.suppress(NotteReadTimeoutError, NotteAPIError):
        getattr(session, action)()
    assert (session.session_id, session.cdp_url(), session.page) == ("s-2", FIRST, page)
    browser.close.assert_not_called()
    session.client.stop.assert_called_once()
    session.client.status.assert_not_called()


@pytest.mark.asyncio
@pytest.mark.parametrize("action", ["pause", "resume"])
@pytest.mark.parametrize("outcome", OUTCOMES, ids=["resumed", "paused", "timeout", "unconfirmed"])
async def test_a_superseded_async_call_leaves_the_replacement_alone(
    action: str, outcome: SessionResponse | Exception
) -> None:
    stopped = _response({**SESSION, "status": "closed"})
    session = _async_session(_browser(), stop=stopped, start=_response(REPLACEMENT))
    browser, page, release = _browser(), MagicMock(), asyncio.Event()

    async def late_answer(session_id: str) -> SessionResponse:
        _ = await release.wait()
        if isinstance(outcome, Exception):
            raise outcome
        return outcome

    setattr(session.client, action, late_answer)
    superseded = asyncio.create_task(getattr(session, action)())
    await asyncio.sleep(0)
    await session.reset()
    session._async_playwright_browser, session._async_playwright_page = browser, page
    release.set()
    _ = await asyncio.gather(superseded, return_exceptions=True)
    assert (session.session_id, await session.cdp_url(), await session.page) == ("s-2", FIRST, page)
    browser.close.assert_not_called()
    session.client.stop.assert_awaited_once()
    session.client.status.assert_not_called()


def test_api_errors_name_their_class() -> None:
    refused = httpx.Response(409, json={"detail": "no"}, headers={"X-Error-Class": "SessionNotPausableError"})
    assert NotteAPIError("sessions/s-1/pause", refused).error_class == "SessionNotPausableError"
    assert NotteAPIError("sessions/s-1", httpx.Response(500, text="oops")).error_class is None
