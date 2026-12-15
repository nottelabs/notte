"""Starting a session is not idempotent: a start that may have reached the API is never sent again.

A fake API answers both clients through their real transports (`httpx.MockTransport`). When a
start fails after the API may have created the session (500, 502, 504, a read timeout), sending
it again would create a second session whose first twin's ID was never returned, so it could
not be stopped.
"""

import asyncio
import json
from collections.abc import Callable

import httpx
import pytest
from notte_sdk import AsyncNotteClient, NotteClient
from notte_sdk.errors import NotteAPIError, NotteConnectionError, NotteRequestTimeoutError

from tests.sdk.test_async_resources import SERVER, SESSION, Exchange, exchange_async, exchange_sync

START = f"{SERVER}/sessions/start"
Answer = int | type[httpx.TransportError]


def api(answers: list[Answer]) -> Callable[[httpx.Request], httpx.Response]:
    """Answer each start with the next of `answers` (a status, or a transport error to raise)."""
    queue = list(answers)

    def handle(request: httpx.Request) -> httpx.Response:
        assert (request.method, str(request.url)) == ("POST", START), request
        answer = queue.pop(0)
        if isinstance(answer, type):
            raise answer("fake failure", request=request)
        payload = SESSION if answer == 200 else {"detail": "fake failure", "status": answer}
        return httpx.Response(answer, content=json.dumps(payload).encode())

    return handle


def start_both(monkeypatch: pytest.MonkeyPatch, answers: list[Answer], max_retries: int) -> list[Exchange]:
    """Start a session with the sync and the async client, each against a fresh fake API."""

    def sync_start(client: NotteClient) -> str:
        session = client.Session()
        session.start()
        return session.session_id

    async def async_start(client: AsyncNotteClient) -> str:
        session = client.Session()
        await session.start()
        return session.session_id

    return [
        exchange_sync(monkeypatch, api(answers), sync_start, max_retries=max_retries),
        asyncio.run(exchange_async(monkeypatch, api(answers), async_start, max_retries=max_retries)),
    ]


@pytest.mark.parametrize("max_retries", [0, 2, 6])
@pytest.mark.parametrize("status", [500, 502, 504])
def test_a_start_the_api_may_have_processed_is_sent_once(
    monkeypatch: pytest.MonkeyPatch, status: int, max_retries: int
) -> None:
    for exchange in start_both(monkeypatch, [status, 200, 200], max_retries):
        assert [call.url for call in exchange.calls] == [START]
        assert exchange.outcome[:2] == ("error", NotteAPIError)
        assert exchange.sleeps == []


@pytest.mark.parametrize("status", [503, 529])
def test_no_retries_means_one_start(monkeypatch: pytest.MonkeyPatch, status: int) -> None:
    for exchange in start_both(monkeypatch, [status, 200, 200], max_retries=0):
        assert [call.url for call in exchange.calls] == [START]
        assert exchange.outcome[:2] == ("error", NotteAPIError)
        assert exchange.sleeps == []


@pytest.mark.parametrize("status", [503, 529])
def test_a_refused_start_is_retried(monkeypatch: pytest.MonkeyPatch, status: int) -> None:
    # 503 and 529 mean the API did no work, so the transport sends the start again.
    for exchange in start_both(monkeypatch, [status, 200], max_retries=2):
        assert [call.url for call in exchange.calls] == [START, START]
        assert exchange.outcome == ("ok", "s-1")
        assert len(exchange.sleeps) == 1


def test_a_start_without_an_answer_is_sent_once(monkeypatch: pytest.MonkeyPatch) -> None:
    for exchange in start_both(monkeypatch, [httpx.ReadTimeout, 200], max_retries=2):
        assert [call.url for call in exchange.calls] == [START]
        assert exchange.outcome[0] == "error" and issubclass(exchange.outcome[1], NotteRequestTimeoutError)


@pytest.mark.parametrize("max_retries,sent", [(0, 1), (2, 2)])
def test_a_start_that_could_not_connect_is_retried(
    monkeypatch: pytest.MonkeyPatch, max_retries: int, sent: int
) -> None:
    # A connection that never opened carried no request, so sending it again is safe.
    for exchange in start_both(monkeypatch, [httpx.ConnectError, 200], max_retries):
        assert [call.url for call in exchange.calls] == [START] * sent
        if max_retries:
            assert exchange.outcome == ("ok", "s-1")
        else:
            assert exchange.outcome[:2] == ("error", NotteConnectionError)
