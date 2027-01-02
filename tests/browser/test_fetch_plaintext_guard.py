"""`afetch()` never sends its request over plaintext HTTP unless the caller passes `allow_insecure=True`.

The request carries the page's cookies, headers and body. A plain-HTTP target is refused before anything is
sent, and redirects are not followed: the browser would send the redirected request before the script could
check its URL, so an HTTPS request redirected to HTTP would go out in cleartext.

The page and the plain-HTTP side are a real server on 127.0.0.1, which records what the browser actually sent;
the HTTPS origin is a Patchright route. The page is plain HTTP because Chromium blocks an HTTPS page's requests
to a loopback address on its own, which would hide what the SDK does.
"""

import socket
from collections.abc import AsyncIterator
from contextlib import closing
from dataclasses import dataclass, field

import notte_browser.window as window_module
import pytest
import pytest_asyncio
from aiohttp import web
from notte_browser.session import NotteSession
from notte_core.errors import ActionExecutionError
from patchright.async_api import Route

SECURE_ORIGIN = "https://secure.test"


@dataclass
class PlainServer:
    port: int
    received: list[str] = field(default_factory=list)

    @property
    def origin(self) -> str:
        return f"http://127.0.0.1:{self.port}"


@pytest_asyncio.fixture(loop_scope="function")
async def plain() -> AsyncIterator[PlainServer]:
    server = PlainServer(port=0)

    async def page(_request: web.Request) -> web.Response:
        return web.Response(text="<html><body>plain</body></html>", content_type="text/html")

    async def land(request: web.Request) -> web.Response:
        server.received.append(f"{request.method} {request.path} {await request.text()}")
        return web.Response(text="landed", headers={"Access-Control-Allow-Origin": "*"})

    app = web.Application()

    async def based(_request: web.Request) -> web.Response:
        body = f'<html><head><base href="{SECURE_ORIGIN}/"></head><body>based</body></html>'
        return web.Response(text=body, content_type="text/html")

    app.router.add_get("/", page)
    app.router.add_get("/based", based)

    async def clobbered(_request: web.Request) -> web.Response:
        body = f'<html><head><base href="{SECURE_ORIGIN}/"></head><body><img name="baseURI"></body></html>'
        return web.Response(text=body, content_type="text/html")

    app.router.add_get("/clobbered", clobbered)
    app.router.add_route("*", "/land", land)
    runner = web.AppRunner(app)
    await runner.setup()
    with closing(socket.socket()) as server_socket:
        server_socket.bind(("127.0.0.1", 0))
        server_socket.listen()
        await web.SockSite(runner, server_socket).start()
        server.port = server_socket.getsockname()[1]
        try:
            yield server
        finally:
            await runner.cleanup()


@pytest_asyncio.fixture(loop_scope="function")
async def session(plain: PlainServer, monkeypatch: pytest.MonkeyPatch) -> AsyncIterator[NotteSession]:
    # hosted browsers keep web security on; the test config turns it off
    monkeypatch.setattr(window_module, "config", window_module.config.model_copy(update={"web_security": True}))

    async def serve(route: Route) -> None:
        cors = {
            "Access-Control-Allow-Origin": route.request.headers.get("origin", "*"),
            "Access-Control-Allow-Credentials": "true",
        }
        path = route.request.url.removeprefix(SECURE_ORIGIN)
        if path == "/downgrade":
            await route.fulfill(status=307, headers={**cors, "Location": f"{plain.origin}/land"})
        elif path == "/hop":
            await route.fulfill(status=302, headers={**cors, "Location": f"{SECURE_ORIGIN}/ok"})
        else:
            await route.fulfill(body="ok", headers=cors)

    async with NotteSession(headless=True) as session:
        await session.page.route(f"{SECURE_ORIGIN}/**", serve)
        _ = await session.aexecute(type="goto", url=f"{plain.origin}/", wait_until="load")
        yield session


@pytest.mark.asyncio
async def test_an_https_to_http_redirect_is_not_followed(session: NotteSession, plain: PlainServer) -> None:
    with pytest.raises(ActionExecutionError) as raised:
        _ = await session.afetch(f"{SECURE_ORIGIN}/downgrade", method="POST", data="dummy-body")

    assert plain.received == []
    assert "was redirected" in str(raised.value)


@pytest.mark.asyncio
async def test_an_https_to_https_redirect_raises_too(session: NotteSession) -> None:
    # the browser follows a redirect before the script can read its target, so none is followed by default
    with pytest.raises(ActionExecutionError, match="was redirected"):
        _ = await session.afetch(f"{SECURE_ORIGIN}/hop")


@pytest.mark.asyncio
async def test_an_https_target_is_fetched(session: NotteSession) -> None:
    response = await session.afetch(f"{SECURE_ORIGIN}/ok")

    assert response.text == "ok"


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "url",
    [
        "http://127.0.0.1:{port}/land",
        "HTTP://127.0.0.1:{port}/land",
        "hTtP://127.0.0.1:{port}/land",
        " http://127.0.0.1:{port}/land",
        "/land",
        "land",
        "//127.0.0.1:{port}/land",
        "http://localhost:{port}/land",
    ],
)
async def test_a_plain_http_target_is_refused_before_anything_is_sent(
    session: NotteSession, plain: PlainServer, url: str
) -> None:
    with pytest.raises(ActionExecutionError) as raised:
        _ = await session.afetch(url.format(port=plain.port), method="POST", data="dummy-body")

    assert plain.received == []
    assert "over plaintext HTTP" in str(raised.value)


@pytest.mark.asyncio
async def test_allow_insecure_follows_the_downgrade(session: NotteSession, plain: PlainServer) -> None:
    response = await session.afetch(
        f"{SECURE_ORIGIN}/downgrade", method="POST", data="dummy-body", credentials="omit", allow_insecure=True
    )

    assert response.text == "landed"
    assert plain.received == ["POST /land dummy-body"]


@pytest.mark.asyncio
async def test_allow_insecure_reaches_a_plain_http_target(session: NotteSession, plain: PlainServer) -> None:
    response = await session.afetch("/land", method="POST", data="dummy-body", allow_insecure=True)

    assert response.text == "landed"
    assert plain.received == ["POST /land dummy-body"]


@pytest.mark.asyncio
async def test_a_relative_url_resolves_against_the_document_base(session: NotteSession, plain: PlainServer) -> None:
    # fetch() resolves against `<base href>`, not the page's own URL: the check must read the same URL
    _ = await session.aexecute(type="goto", url=f"{plain.origin}/based", wait_until="load")

    response = await session.afetch("ok")

    assert response.text == "ok"
    assert plain.received == []


@pytest.mark.asyncio
async def test_a_named_element_does_not_shadow_the_document_base(session: NotteSession, plain: PlainServer) -> None:
    # `<img name="baseURI">` shadows `document.baseURI`; the script must still read the real base
    _ = await session.aexecute(type="goto", url=f"{plain.origin}/clobbered", wait_until="load")

    response = await session.afetch("ok")

    assert response.text == "ok"
    assert plain.received == []
