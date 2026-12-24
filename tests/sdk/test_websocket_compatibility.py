import asyncio
import inspect
import json

import pytest
from notte_core.logging import logger
from notte_sdk.websockets.base import _PROXY_OPTION, WebsocketService, _refusal_message
from websockets.asyncio.client import connect as websocket_connect
from websockets.asyncio.server import ServerConnection, serve
from websockets.datastructures import Headers
from websockets.exceptions import InvalidStatus
from websockets.http11 import Request, Response


@pytest.mark.parametrize("cancel", [False, True])
def test_recording_stream_closes_its_connection(cancel: bool) -> None:
    async def exercise() -> None:
        closed = asyncio.Event()
        close_codes: list[int | None] = []

        async def recording(connection: ServerConnection) -> None:
            await connection.send("ignore text frames")
            await connection.send(b"recording frame")
            await connection.wait_closed()
            close_codes.append(connection.close_code)
            closed.set()

        async with serve(recording, "127.0.0.1", 0) as server:
            port = server.sockets[0].getsockname()[1]
            service = WebsocketService(wss_url=f"ws://127.0.0.1:{port}", process=lambda _: None)
            stream = service.connect()
            assert await asyncio.wait_for(anext(stream), timeout=2) == b"recording frame"
            if cancel:
                pending = asyncio.create_task(anext(stream))
                await asyncio.sleep(0)
                pending.cancel()
                with pytest.raises(asyncio.CancelledError):
                    await pending
            else:
                await stream.aclose()
            await asyncio.wait_for(closed.wait(), timeout=2)
            # A normal close, not 1011, on both shutdown paths.
            assert close_codes == [1000]

    with asyncio.Runner() as runner:
        runner.run(exercise())


def test_a_refused_live_view_logs_the_api_explanation() -> None:
    detail = "The live view of session 'synthetic' cannot be opened on this socket with this token."
    messages: list[str] = []
    sink = logger.add(lambda message: messages.append(str(message)), level="WARNING", format="{message}")

    async def exercise() -> None:
        def refuse(connection: ServerConnection, _: Request) -> Response:
            response = connection.respond(501, json.dumps({"detail": detail}))
            response.headers["Content-Type"] = "application/json"
            return response

        async def never(_: ServerConnection) -> None:
            raise AssertionError("the handshake must be refused")

        async with serve(never, "127.0.0.1", 0, process_request=refuse) as server:
            port = server.sockets[0].getsockname()[1]
            service = WebsocketService(wss_url=f"ws://127.0.0.1:{port}", process=lambda _: None)
            with pytest.raises(InvalidStatus):
                _ = await asyncio.wait_for(anext(service.connect()), timeout=2)

    try:
        with asyncio.Runner() as runner:
            runner.run(exercise())
    finally:
        logger.remove(sink)
    assert messages == [f"[Session Viewer] Live view not available: HTTP 501: {detail}\n"]


def test_a_deeply_nested_refusal_body_still_reports_the_status() -> None:
    response = Response(501, "Not Implemented", Headers(), b"[" * 5000 + b"]" * 5000)
    assert _refusal_message(InvalidStatus(response)) == "HTTP 501"


def test_the_viewer_connects_directly_without_proxy_discovery() -> None:
    assert _PROXY_OPTION == ("proxy" in inspect.signature(websocket_connect).parameters)


def test_a_system_proxy_does_not_reroute_the_viewer(monkeypatch: pytest.MonkeyPatch) -> None:
    # A SOCKS proxy the client cannot use (no python-socks) must not stop a
    # direct connection, as with the legacy client.
    monkeypatch.setenv("all_proxy", "socks5://127.0.0.1:9")
    monkeypatch.setenv("wss_proxy", "socks5://127.0.0.1:9")
    monkeypatch.setenv("ws_proxy", "socks5://127.0.0.1:9")

    async def exercise() -> None:
        async def recording(connection: ServerConnection) -> None:
            await connection.send(b"recording frame")
            await connection.wait_closed()

        async with serve(recording, "127.0.0.1", 0) as server:
            port = server.sockets[0].getsockname()[1]
            stream = WebsocketService(wss_url=f"ws://127.0.0.1:{port}", process=lambda _: None).connect()
            assert await asyncio.wait_for(anext(stream), timeout=2) == b"recording frame"
            await stream.aclose()

    with asyncio.Runner() as runner:
        runner.run(exercise())
