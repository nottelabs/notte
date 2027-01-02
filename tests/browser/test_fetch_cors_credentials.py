"""`afetch()` against a cross-origin API that answers `Access-Control-Allow-Origin: *`.

Such an API does not let a credentialed request read its response: with the default `credentials="include"`
the browser blocks the response and `fetch()` rejects with "TypeError: Failed to fetch". `credentials="omit"` reads it.
The local server is plain HTTP, so every call passes `allow_insecure=True`.
"""

import socket
from collections.abc import AsyncIterator
from contextlib import closing

import notte_browser.window as window_module
import pytest
import pytest_asyncio
from aiohttp import web
from notte_browser.session import NotteSession
from notte_core.errors import ActionExecutionError


@pytest_asyncio.fixture(loop_scope="function")
async def site() -> AsyncIterator[int]:
    async def page(_request: web.Request) -> web.Response:
        return web.Response(text="<html><body>Jobs portal</body></html>", content_type="text/html")

    async def api(_request: web.Request) -> web.Response:
        return web.json_response({"total": 2}, headers={"Access-Control-Allow-Origin": "*"})

    app = web.Application()
    app.router.add_get("/", page)
    app.router.add_get("/api", api)
    runner = web.AppRunner(app)
    await runner.setup()
    with closing(socket.socket()) as server_socket:
        server_socket.bind(("127.0.0.1", 0))
        server_socket.listen()
        await web.SockSite(runner, server_socket).start()
        try:
            yield server_socket.getsockname()[1]
        finally:
            await runner.cleanup()


@pytest_asyncio.fixture(loop_scope="function")
async def session(site: int, monkeypatch: pytest.MonkeyPatch) -> AsyncIterator[NotteSession]:
    # the test config turns web security (and with it CORS) off; hosted browsers keep it on
    monkeypatch.setattr(window_module, "config", window_module.config.model_copy(update={"web_security": True}))
    async with NotteSession(headless=True) as session:
        _ = await session.aexecute(type="goto", url=f"http://127.0.0.1:{site}/", wait_until="load")
        yield session


@pytest.mark.asyncio
async def test_a_credentialed_fetch_to_a_wildcard_cors_api_fails(session: NotteSession, site: int) -> None:
    # the same server on another host name is another origin
    with pytest.raises(ActionExecutionError, match="Failed to fetch"):
        _ = await session.afetch(f"http://localhost:{site}/api", allow_insecure=True)


@pytest.mark.asyncio
async def test_an_uncredentialed_fetch_reads_a_wildcard_cors_api(session: NotteSession, site: int) -> None:
    response = await session.afetch(f"http://localhost:{site}/api", credentials="omit", allow_insecure=True)

    assert response.status_code == 200
    assert response.json() == {"total": 2}


@pytest.mark.asyncio
async def test_a_same_origin_fetch_works_in_every_credentials_mode(session: NotteSession) -> None:
    for credentials in ("include", "same-origin", "omit"):
        response = await session.afetch("/api", credentials=credentials, allow_insecure=True)

        assert response.json() == {"total": 2}
