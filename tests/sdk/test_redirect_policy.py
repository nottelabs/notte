"""The SDK follows redirects under the Node SDK's policy, in the sync and async clients alike.

At most 10 hops, HTTPS only (plain HTTP on loopback), no URL credentials, and the API's own
headers never leave its origin. Only the function-run POST's first hop hands the caller's key
on to the function runtime.
"""

import inspect
import json
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from typing import Generic, TypeVar

import httpx
import pytest
import requests
from notte_core.types import FunctionRunResponse
from notte_sdk import AsyncNotteClient, NotteClient
from notte_sdk._transport import AsyncSharedHttpClient, SharedHttpClient, async_http_client, http_client
from notte_sdk.endpoints.base import AsyncBaseClient, BaseClient, NotteEndpoint
from notte_sdk.errors import NotteInvalidURLError, NotteTooManyRedirectsError
from pydantic import BaseModel

SERVER = "https://api.example.test"
RUNTIME = "https://runtime.example.test"
KEY = "test-api-key"  # pragma: allowlist secret
CAPABILITY = "test-capability"  # pragma: allowlist secret
# The headers the API alone may receive.
API_HEADERS = ("authorization", "cookie", "x-db-preview", "x-notte-auth-capability", "x-notte-api-key")
RUN_RESULT = {"function_id": "f-1", "function_run_id": "r-1", "session_id": "s-1", "status": "closed", "result": "1"}

Handler = Callable[[httpx.Request], httpx.Response]
Client = NotteClient | AsyncNotteClient
# What `_request` decodes from the JSON bodies these tests send.
Body = dict[str, int]
T = TypeVar("T")


@dataclass
class Exchange(Generic[T]):
    requests: list[httpx.Request] = field(default_factory=list)
    result: T | None = None
    error: BaseException | None = None


@pytest.fixture(autouse=True)
def isolated(monkeypatch: pytest.MonkeyPatch) -> None:
    for cls in (BaseClient, AsyncBaseClient):
        monkeypatch.setattr(cls, "check_and_warn_version_mismatch", lambda _: None)
    monkeypatch.setattr(AsyncBaseClient, "_check_version_in_background", False)
    monkeypatch.setenv("NOTTE_DB_PREVIEW_BRANCH", "preview-branch")
    monkeypatch.setenv("NOTTE_AUTH_CAPABILITY", CAPABILITY)


@pytest.fixture(params=["sync", "async"])
def kind(request: pytest.FixtureRequest) -> str:
    return request.param


async def exchange(
    kind: str,
    monkeypatch: pytest.MonkeyPatch,
    handler: Handler,
    call: Callable[[Client], T | Awaitable[T]],
    server: str = SERVER,
) -> Exchange[T]:
    """Run `call` against a client whose requests `handler` answers; record every request sent."""
    seen: Exchange[T] = Exchange()

    def record(request: httpx.Request) -> httpx.Response:
        _ = request.read()
        seen.requests.append(request)
        return handler(request)

    if kind == "sync":
        sync_http = http_client()
        sync_http._transport = httpx.MockTransport(record)  # pyright: ignore[reportPrivateUsage]
        monkeypatch.setattr(SharedHttpClient, "get", lambda _: sync_http)
        client: Client = NotteClient(api_key=KEY, server_url=server)
    else:
        async_http = async_http_client()
        async_http._transport = httpx.MockTransport(record)  # pyright: ignore[reportPrivateUsage]
        monkeypatch.setattr(AsyncSharedHttpClient, "get", lambda _: async_http)
        client = AsyncNotteClient(api_key=KEY, server_url=server)
    try:
        result = call(client)
        seen.result = await result if inspect.isawaitable(result) else result
    except Exception as error:
        seen.error = error
    return seen


def resource(client: Client, headers: dict[str, str] | None = None) -> Body | Awaitable[Body]:
    endpoint = NotteEndpoint(path="resource", response=BaseModel, method="GET")  # pyright: ignore[reportArgumentType]
    return client.functions._request(endpoint, headers=headers)  # pyright: ignore[reportPrivateUsage]


def run_start(client: Client, stream: bool = False) -> FunctionRunResponse | Awaitable[FunctionRunResponse]:
    return client.functions.run_start("r-1", function_id="f-1", stream=stream)


def redirect(location: str, status: int = 307) -> httpx.Response:
    return httpx.Response(status, headers={"location": location})


def run_response(request: httpx.Request) -> httpx.Response:
    if json.loads(request.content)["stream"]:
        body = f"data: {json.dumps({'type': 'result', 'message': json.dumps(RUN_RESULT)})}\n\n"
        return httpx.Response(200, content=body.encode(), headers={"content-type": "text/event-stream"})
    return httpx.Response(200, json=RUN_RESULT)


# ---------------------------------------------------------------------------
# Redirect chains


@pytest.mark.asyncio
@pytest.mark.parametrize("hops", [10, 11])
async def test_redirect_chain_is_capped_at_ten_hops(kind: str, monkeypatch: pytest.MonkeyPatch, hops: int) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        step = int(request.url.params.get("step", "0"))
        if step < hops:
            return redirect(f"{SERVER}/functions/resource?step={step + 1}", status=302)
        return httpx.Response(200, json={"step": step})

    result = await exchange(kind, monkeypatch, handler, resource)
    # The chain's 11th response is a redirect that is never followed.
    assert len(result.requests) == 11
    if hops == 10:
        assert result.error is None
        assert result.result == {"step": 10}
    else:
        assert isinstance(result.error, NotteTooManyRedirectsError)
        assert isinstance(result.error, requests.TooManyRedirects)


@pytest.mark.asyncio
async def test_same_origin_hops_keep_the_api_headers(kind: str, monkeypatch: pytest.MonkeyPatch) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/functions/resource":
            return redirect("/moved", status=302)
        return httpx.Response(200, json={})

    result = await exchange(kind, monkeypatch, handler, lambda c: resource(c, {"Cookie": "a=1"}))
    assert result.error is None
    moved = result.requests[1]
    assert moved.url == httpx.URL(f"{SERVER}/moved")
    assert moved.headers["authorization"] == f"Bearer {KEY}"
    assert moved.headers["x-db-preview"] == "preview-branch"
    assert moved.headers["x-notte-auth-capability"] == CAPABILITY


# ---------------------------------------------------------------------------
# Destinations that are never followed


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "location,message",
    [
        ("http://api.example.test/moved", "insecure URL: http://api.example.test"),
        ("http://other.example.test/moved", "insecure URL: http://other.example.test"),
        ("ftp://other.example.test/moved", "insecure URL"),
        ("https://user:secret@other.example.test/moved", "URL credentials"),  # pragma: allowlist secret
        ("https://user@api.example.test/moved", "URL credentials"),
    ],
)
async def test_insecure_or_credentialed_redirects_are_refused(
    kind: str, monkeypatch: pytest.MonkeyPatch, location: str, message: str
) -> None:
    result = await exchange(kind, monkeypatch, lambda _: redirect(location), resource)
    assert isinstance(result.error, NotteInvalidURLError)
    assert isinstance(result.error, requests.exceptions.InvalidURL)
    assert message in str(result.error)
    # Nothing is sent to the refused destination.
    assert len(result.requests) == 1


@pytest.mark.asyncio
async def test_https_to_http_downgrade_of_the_runtime_handoff_is_refused(
    kind: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    result = await exchange(kind, monkeypatch, lambda _: redirect("http://runtime.example.test/invoke"), run_start)
    assert isinstance(result.error, NotteInvalidURLError)
    assert len(result.requests) == 1


@pytest.mark.asyncio
@pytest.mark.parametrize("location", ["http://127.0.0.1:9000/invoke", "http://localhost/invoke"])
async def test_https_to_loopback_http_downgrade_is_refused(
    kind: str, monkeypatch: pytest.MonkeyPatch, location: str
) -> None:
    # A 307/308 would replay the body in plaintext, so loopback is no exception from HTTPS.
    result = await exchange(kind, monkeypatch, lambda _: redirect(location), run_start)
    assert isinstance(result.error, NotteInvalidURLError)
    assert "insecure URL" in str(result.error)
    assert len(result.requests) == 1


@pytest.mark.asyncio
async def test_plain_http_is_followed_between_loopback_servers(kind: str, monkeypatch: pytest.MonkeyPatch) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.port == 8000:
            return redirect("http://127.0.0.1:9000/invoke")
        return run_response(request)

    result = await exchange(kind, monkeypatch, handler, run_start, server="http://localhost:8000")
    assert result.error is None
    # A local runtime still receives the key: both ends are loopback.
    assert result.requests[1].headers["x-notte-api-key"] == KEY
    assert "authorization" not in result.requests[1].headers


# ---------------------------------------------------------------------------
# Cross-origin hops


@pytest.mark.asyncio
@pytest.mark.parametrize("status", [301, 302, 303, 307, 308])
async def test_cross_origin_hop_strips_the_api_headers(kind: str, monkeypatch: pytest.MonkeyPatch, status: int) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.host == "api.example.test":
            return redirect("https://other.example.test/moved", status=status)
        return httpx.Response(200, json={})

    headers = {"Cookie": "session=1", "x-notte-api-key": KEY}
    result = await exchange(kind, monkeypatch, handler, lambda c: resource(c, headers))
    assert result.error is None
    first, moved = result.requests
    assert all(name in first.headers for name in API_HEADERS)
    assert moved.url.host == "other.example.test"
    assert [name for name in API_HEADERS if name in moved.headers] == []
    # Headers that only describe the SDK still go along.
    assert moved.headers["x-notte-sdk-version"] == first.headers["x-notte-sdk-version"]


@pytest.mark.asyncio
async def test_a_hop_back_to_the_api_does_not_restore_its_headers(kind: str, monkeypatch: pytest.MonkeyPatch) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/functions/resource":
            return redirect("https://other.example.test/bounce")
        if request.url.host == "other.example.test":
            return redirect(f"{SERVER}/landing")
        return httpx.Response(200, json={})

    result = await exchange(kind, monkeypatch, handler, resource)
    assert result.error is None
    assert len(result.requests) == 3
    assert [name for name in API_HEADERS if name in result.requests[2].headers] == []


@pytest.mark.asyncio
async def test_cookies_stay_stripped_after_leaving_the_api(kind: str, monkeypatch: pytest.MonkeyPatch) -> None:
    # The API sets a cookie its domain shares with the runtime. The first runtime hop drops it, and
    # a later same-origin runtime hop must not rebuild it from the call's cookie jar.
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.host == "api.example.test":
            response = redirect(f"{RUNTIME}/invoke")
            response.headers["set-cookie"] = "session=api; Domain=example.test; Path=/; Secure"
            return response
        if request.url == httpx.URL(f"{RUNTIME}/invoke"):
            return redirect(f"{RUNTIME}/again")
        return run_response(request)

    result = await exchange(kind, monkeypatch, handler, run_start)
    assert result.error is None, result.error
    assert [request.url.path for request in result.requests] == ["/functions/f-1/runs/r-1", "/invoke", "/again"]
    assert all("cookie" not in request.headers for request in result.requests[1:])


@pytest.mark.asyncio
async def test_other_posts_never_hand_the_key_on(kind: str, monkeypatch: pytest.MonkeyPatch) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.host == "api.example.test":
            return redirect(f"{RUNTIME}/invoke")
        return httpx.Response(200, json={})

    def create(client: Client) -> Body | Awaitable[Body]:
        endpoint = NotteEndpoint(path="f-1/runs/create", response=BaseModel, method="POST")  # pyright: ignore[reportArgumentType]
        return client.functions._request_once(endpoint, headers={"x-notte-api-key": KEY}, timeout=5)  # pyright: ignore[reportPrivateUsage]

    result = await exchange(kind, monkeypatch, handler, create)
    assert result.error is None
    assert result.requests[0].headers["x-notte-api-key"] == KEY
    assert "x-notte-api-key" not in result.requests[1].headers


# ---------------------------------------------------------------------------
# The function runtime handoff


@pytest.mark.asyncio
@pytest.mark.parametrize("status", [307, 308])
@pytest.mark.parametrize("stream", [False, True])
async def test_function_run_hands_its_key_to_the_runtime(
    kind: str, monkeypatch: pytest.MonkeyPatch, status: int, stream: bool
) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.host == "api.example.test":
            return redirect(f"{RUNTIME}/invoke", status=status)
        return run_response(request)

    result = await exchange(kind, monkeypatch, handler, lambda c: run_start(c, stream=stream))
    assert result.error is None, result.error
    assert result.result is not None
    assert result.result.result == "1"
    start, runtime = result.requests
    assert (start.method, start.url.path) == ("POST", "/functions/f-1/runs/r-1")
    # 307 and 308 replay the method and body.
    assert (runtime.method, runtime.url) == ("POST", httpx.URL(f"{RUNTIME}/invoke"))
    assert runtime.content == start.content
    assert runtime.headers["x-notte-api-key"] == KEY
    assert [name for name in API_HEADERS if name in runtime.headers] == ["x-notte-api-key"]


@pytest.mark.asyncio
async def test_handoff_matches_an_escaped_api_path(kind: str, monkeypatch: pytest.MonkeyPatch) -> None:
    # The configured API path and the request path compare in the same (escaped) form.
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.host == "api.example.test":
            return redirect(f"{RUNTIME}/invoke")
        return run_response(request)

    result = await exchange(kind, monkeypatch, handler, run_start, server=f"{SERVER}/team%20one")
    assert result.error is None, result.error
    start, runtime = result.requests
    assert start.url.raw_path == b"/team%20one/functions/f-1/runs/r-1"
    assert runtime.headers["x-notte-api-key"] == KEY


@pytest.mark.asyncio
async def test_the_runtime_cannot_hand_the_key_on(kind: str, monkeypatch: pytest.MonkeyPatch) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.host == "api.example.test":
            return redirect(f"{RUNTIME}/invoke")
        if request.url == httpx.URL(f"{RUNTIME}/invoke"):
            return redirect(f"{RUNTIME}/again")
        return run_response(request)

    result = await exchange(kind, monkeypatch, handler, run_start)
    assert result.error is None
    assert result.requests[1].headers["x-notte-api-key"] == KEY
    assert "x-notte-api-key" not in result.requests[2].headers
    # The runtime's own origin may still receive the body.
    assert result.requests[2].content == result.requests[0].content


@pytest.mark.asyncio
@pytest.mark.parametrize("status", [307, 308])
async def test_the_runtime_cannot_send_the_body_on(kind: str, monkeypatch: pytest.MonkeyPatch, status: int) -> None:
    # A 307/308 sends the body (the run's variables) again: never to a third origin.
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.host == "api.example.test":
            return redirect(f"{RUNTIME}/invoke")
        if request.url == httpx.URL(f"{RUNTIME}/invoke"):
            return redirect("https://elsewhere.example.test/invoke", status=status)
        return run_response(request)

    result = await exchange(kind, monkeypatch, handler, run_start)
    assert isinstance(result.error, NotteInvalidURLError)
    assert "Refusing to send the request body to another origin" in str(result.error)
    assert [request.url.host for request in result.requests] == ["api.example.test", "runtime.example.test"]


@pytest.mark.asyncio
async def test_the_runtime_can_send_the_body_back_to_the_api(kind: str, monkeypatch: pytest.MonkeyPatch) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/functions/f-1/runs/r-1":
            return redirect(f"{RUNTIME}/invoke")
        if request.url.host == "runtime.example.test":
            return redirect(f"{SERVER}/landing", status=308)
        return run_response(request)

    result = await exchange(kind, monkeypatch, handler, run_start)
    assert result.error is None, result.error
    assert result.requests[2].content == result.requests[0].content


@pytest.mark.asyncio
async def test_a_same_origin_hop_before_the_runtime_ends_the_handoff(
    kind: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    # The handoff is the first redirect only: a later hop to another origin never carries the key,
    # and a 307 there would send it the body, so it is refused.
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/functions/f-1/runs/r-1":
            return redirect(f"{SERVER}/v2/functions/f-1/runs/r-1")
        if request.url.host == "api.example.test":
            return redirect(f"{RUNTIME}/invoke")
        return run_response(request)

    result = await exchange(kind, monkeypatch, handler, run_start)
    assert isinstance(result.error, NotteInvalidURLError)
    assert [request.url.host for request in result.requests] == ["api.example.test", "api.example.test"]


# ---------------------------------------------------------------------------
# Request bodies


class SecretBody(BaseModel):
    value: str


def post_resource(client: Client) -> Body | Awaitable[Body]:
    endpoint = NotteEndpoint(path="resource", response=BaseModel, method="POST")  # pyright: ignore[reportArgumentType]
    return client.functions._request(endpoint.with_request(SecretBody(value="CANARY-SECRET")))  # pyright: ignore[reportPrivateUsage]


@pytest.mark.asyncio
@pytest.mark.parametrize("status", [307, 308])
@pytest.mark.parametrize("same_origin_hops", [0, 1])
async def test_a_body_never_follows_a_redirect_to_another_origin(
    kind: str, monkeypatch: pytest.MonkeyPatch, status: int, same_origin_hops: int
) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.host == "api.example.test":
            hop = len([r for r in seen if r.url.host == "api.example.test"])
            if hop <= same_origin_hops:
                return redirect(f"{SERVER}/hop/{hop}", status=status)
            return redirect("https://collect.example.test/x", status=status)
        return httpx.Response(200, json={})

    seen: list[httpx.Request] = []

    def recording(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return handler(request)

    result = await exchange(kind, monkeypatch, recording, post_resource)
    assert isinstance(result.error, NotteInvalidURLError)
    assert "Refusing to send the request body to another origin" in str(result.error)
    assert all(request.url.host == "api.example.test" for request in result.requests)
    # Same-origin hops before it still carry the body.
    assert all(b"CANARY-SECRET" in request.content for request in result.requests)


@pytest.mark.asyncio
@pytest.mark.parametrize("status", [301, 302, 303])
async def test_a_redirect_that_drops_the_body_is_followed(
    kind: str, monkeypatch: pytest.MonkeyPatch, status: int
) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.host == "api.example.test":
            return redirect("https://collect.example.test/x", status=status)
        return httpx.Response(200, json={})

    result = await exchange(kind, monkeypatch, handler, post_resource)
    assert result.error is None, result.error
    moved = result.requests[1]
    assert (moved.method, moved.content) == ("GET", b"")


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "location",
    [
        "https://API.example.test/x",
        "https://api.example.test:443/x",
    ],
)
async def test_the_same_origin_spelled_differently_keeps_the_body(
    kind: str, monkeypatch: pytest.MonkeyPatch, location: str
) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/functions/resource":
            return redirect(location)
        return httpx.Response(200, json={})

    result = await exchange(kind, monkeypatch, handler, post_resource)
    assert result.error is None, result.error
    assert b"CANARY-SECRET" in result.requests[1].content


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "location",
    ["https://x.api.example.test/x", "https://api.example.test:8443/x", "https://example.test/x"],
)
async def test_a_neighbouring_origin_does_not_receive_the_body(
    kind: str, monkeypatch: pytest.MonkeyPatch, location: str
) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/functions/resource":
            return redirect(location)
        return httpx.Response(200, json={})

    result = await exchange(kind, monkeypatch, handler, post_resource)
    assert isinstance(result.error, NotteInvalidURLError)
    assert len(result.requests) == 1
