"""Presigned and signed URLs never reach an exception message or a log line: errors name the resource instead.

A presigned storage URL, a signed download link or a decrypted function URL is a bearer credential until it expires.
These tests fail when one is copied, signature included, into an error (or anything it chains to) or a log line.
"""

import ast
import logging
import socket
import traceback
from pathlib import Path

import httpx
import pytest
import requests
from notte_core.logging import logger
from notte_core.types import ReplayResponse
from notte_core.url import redact_url
from notte_sdk import AsyncNotteClient, NotteClient
from notte_sdk._encryption import Encryption
from notte_sdk._transport import (
    aget_object,
    aget_text,
    aput_object,
    async_http_client,
    get_object,
    get_text,
    http_client,
    put_object,
)
from notte_sdk.endpoints.functions import _decrypted_url  # pyright: ignore[reportPrivateUsage]
from notte_sdk.errors import NotteHTTPStatusError

from tests.sdk.test_async_functions_files import LINK, STORAGE_HOST, Api, run_routes
from tests.sdk.test_async_resources import exchange_async, exchange_sync, mocked

SIGNATURE = "SECRET-SIG-123"
QUERY = f"X-Amz-Algorithm=AWS4-HMAC-SHA256&X-Amz-Credential=AKIA%2F20261222&X-Amz-Signature={SIGNATURE}"
SIGNED = f"https://{STORAGE_HOST}/functions/f-1/code.py?{QUERY}"
NAMED = f"https://{STORAGE_HOST}/functions/f-1/code.py"


def everything(error: BaseException) -> str:
    """The text a log or error tracker records for `error`: its traceback with every chained exception."""
    return "".join(traceback.format_exception(error))


def closed_port() -> int:
    """A local port nothing listens on, so a connection to it is refused at once."""
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        return probe.getsockname()[1]


# ---------------------------------------------------------------------------
# The helper


@pytest.mark.parametrize(
    ("url", "named"),
    [
        (SIGNED, NAMED),
        ("https://user:SECRET@files.test:8443/a#SECRET", "https://files.test:8443/a"),  # pragma: allowlist secret
        ("https://files.test/a?SECRET", "https://files.test/a"),
        ("https://files.test?SECRET", "https://files.test"),
        ("https://files.test#SECRET", "https://files.test"),
        ("https://files.test/a#frag?SECRET", "https://files.test/a"),
        ("HTTPS://Files.Test/A?SECRET", "HTTPS://Files.Test/A"),
        ("https:\\\\user:SECRET@files.test\\a?SECRET", "https:\\\\files.test\\a"),  # pragma: allowlist secret
        ("\t https://files.test/a\n?SECRET \x00", "https://files.test/a"),
        ("https://files.test/a\t?SECRET", "https://files.test/a"),
        ("https://files.test/a%3Fb?SECRET", "https://files.test/a%3Fb"),
        ("https://[::1]:9000/a?SECRET", "https://[::1]:9000/a"),
        ("//user:SECRET@files.test/a?SECRET", "//files.test/a"),  # pragma: allowlist secret
        ("user:SECRET@files.test/a?SECRET", "files.test/a"),  # pragma: allowlist secret
        ("wss://cdp.test/devtools?token=SECRET", "wss://cdp.test/devtools"),
        ("https://user:pa\\ss@files.test/a?SECRET", "https://files.test/a"),  # pragma: allowlist secret
        ("https://user:SECRET\\x@files.test\\a/b", "https://files.test\\a/b"),  # pragma: allowlist secret
        ("https://evil.test\\@files.test/a", "https://files.test/a"),
        ("https://files.test/a@b/c?SECRET", "https://files.test/a@b/c"),
        ("https://files.test/a", "https://files.test/a"),
    ],
    ids=[f"form-{index}" for index in range(20)],
)
def test_redact_url_drops_query_fragment_and_userinfo(url: str, named: str) -> None:
    assert redact_url(url) == named
    assert "SECRET" not in redact_url(url)


# ---------------------------------------------------------------------------
# Function code download (sync and async), the reported place


def failing_download(status: int) -> Api:
    routes = run_routes()
    routes[("GET", "/functions/f-1")] = {**LINK, "url": SIGNED}
    routes[("GET", "storage")] = httpx.Response(status, text="denied")
    return Api(routes)


@pytest.mark.asyncio
@pytest.mark.parametrize("status", [403, 500])
async def test_function_download_error_names_the_code_without_its_signature(
    monkeypatch: pytest.MonkeyPatch, status: int
) -> None:
    seen: list[str] = []

    def sync_call(c: NotteClient) -> str:
        try:
            return c.Function("f-1").download()
        except ValueError as error:
            seen.append(everything(error))
            raise

    async def async_call(c: AsyncNotteClient) -> str:
        try:
            return await c.Function("f-1").download()
        except ValueError as error:
            seen.append(everything(error))
            raise

    sync = exchange_sync(monkeypatch, failing_download(status), sync_call)
    asynchronous = await exchange_async(monkeypatch, failing_download(status), async_call)
    assert sync.outcome == asynchronous.outcome
    kind, error_type, message = sync.outcome
    assert (kind, error_type) == ("error", ValueError)
    assert message.startswith(f"Failed to download function code from {NAMED} in 30 seconds: {status} ")
    assert f"for url: {NAMED}" in message
    assert len(seen) == 2
    for text in seen:
        assert SIGNATURE not in text
        assert "X-Amz-" not in text


def test_function_download_transport_error_has_no_signature(monkeypatch: pytest.MonkeyPatch) -> None:
    """A connection that fails before any response: httpx's own error text and its chain."""
    url = f"http://127.0.0.1:{closed_port()}/code.py?{QUERY}"
    with pytest.raises(Exception) as error:
        _ = get_text(url, timeout=5)
    assert SIGNATURE not in everything(error.value)


@pytest.mark.asyncio
async def test_async_function_download_transport_error_has_no_signature() -> None:
    url = f"http://127.0.0.1:{closed_port()}/code.py?{QUERY}"
    with pytest.raises(Exception) as error:
        _ = await aget_text(url, timeout=5)
    assert SIGNATURE not in everything(error.value)


def test_failed_decryption_never_names_the_decrypted_value() -> None:
    key = "a-test-decryption-key"  # pragma: allowlist secret
    token = Encryption(root_key=key).encrypt(f"storage.test/code.py?{QUERY}")
    with pytest.raises(ValueError, match="the decrypted value is not a URL") as error:
        _ = _decrypted_url(token, key)
    assert SIGNATURE not in everything(error.value)


# ---------------------------------------------------------------------------
# Every presigned storage request of the transport (run payloads, file downloads)


def storage(monkeypatch: pytest.MonkeyPatch, status: int) -> None:
    def handle(request: httpx.Request) -> httpx.Response:
        return httpx.Response(status, text="expired")

    monkeypatch.setattr("notte_sdk._transport.http_client", lambda: mocked(http_client(), handle))
    monkeypatch.setattr("notte_sdk._transport.async_http_client", lambda: mocked(async_http_client(), handle))


@pytest.mark.parametrize("status", [403, 503])
def test_storage_status_errors_name_the_object_without_its_signature(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, status: int
) -> None:
    storage(monkeypatch, status)
    errors: list[NotteHTTPStatusError] = []
    with pytest.raises(NotteHTTPStatusError) as error:
        _ = get_text(SIGNED, timeout=5)
    errors.append(error.value)
    with pytest.raises(NotteHTTPStatusError) as error:
        _ = put_object(SIGNED, (tmp_path / "p").open("w+b"), headers={}, timeout=(5, 5))
    errors.append(error.value)
    with pytest.raises(NotteHTTPStatusError) as error:
        with get_object(SIGNED, timeout=(5, 5), chunk_size=1024):
            pass
    errors.append(error.value)
    for each in errors:
        assert str(each).endswith(f"for url: {NAMED}")
        assert SIGNATURE not in everything(each)
        # The full URL stays on the request for code that needs it.
        assert each.request is not None and str(each.request.url) == SIGNED


@pytest.mark.asyncio
@pytest.mark.parametrize("status", [403, 503])
async def test_async_storage_status_errors_name_the_object_without_its_signature(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, status: int
) -> None:
    storage(monkeypatch, status)
    errors: list[NotteHTTPStatusError] = []
    with pytest.raises(NotteHTTPStatusError) as error:
        _ = await aget_text(SIGNED, timeout=5)
    errors.append(error.value)
    with pytest.raises(NotteHTTPStatusError) as error:
        _ = await aput_object(SIGNED, (tmp_path / "p").open("w+b"), headers={}, timeout=(5, 5))
    errors.append(error.value)
    with pytest.raises(NotteHTTPStatusError) as error:
        async with aget_object(SIGNED, timeout=(5, 5), chunk_size=1024):
            pass
    errors.append(error.value)
    for each in errors:
        assert str(each).endswith(f"for url: {NAMED}")
        assert SIGNATURE not in everything(each)


def test_session_file_download_status_error_has_no_signature(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    from tests.sdk.test_httpx_transport import api, serve

    _ = serve(monkeypatch, lambda request: httpx.Response(403, text="expired"))
    with pytest.raises(NotteHTTPStatusError) as error:
        _ = api().request_download(SIGNED, str(tmp_path / "file"))
    assert str(error.value).endswith(f"for url: {NAMED}")
    assert SIGNATURE not in everything(error.value)


# ---------------------------------------------------------------------------
# Session replay download (notte_core, through requests)


def test_replay_download_status_error_has_no_signature(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    mp4 = f"https://{STORAGE_HOST}/replays/s-1.mp4?{QUERY}"

    def get(url: str, allow_redirects: bool = True) -> requests.Response:
        assert not allow_redirects
        response = requests.Response()
        response.status_code = 403
        response.reason = "Forbidden"
        response.url = url
        response._content = b"expired"
        return response

    monkeypatch.setattr(requests, "get", get)
    with pytest.raises(requests.HTTPError) as error:
        _ = ReplayResponse(mp4_url=mp4).download(tmp_path / "r.mp4")
    assert str(error.value) == f"Failed to download https://{STORAGE_HOST}/replays/s-1.mp4: 403 Forbidden"
    assert error.value.response is not None and error.value.response.status_code == 403
    assert SIGNATURE not in everything(error.value)


def test_replay_download_connection_error_has_no_signature(tmp_path: Path) -> None:
    """urllib3 writes the URL's path and query into its own message: the error must not carry it."""
    mp4 = f"http://127.0.0.1:{closed_port()}/replays/s-1.mp4?{QUERY}"
    with pytest.raises(requests.ConnectionError) as error:
        _ = ReplayResponse(mp4_url=mp4).download(tmp_path / "r.mp4")
    assert SIGNATURE not in everything(error.value)
    assert "replays/s-1.mp4" in str(error.value)


def test_replay_response_repr_hides_its_urls() -> None:
    replay = ReplayResponse(mp4_url=SIGNED, playlist_content=f"#EXTM3U\n{SIGNED}\n")
    assert SIGNATURE not in repr(replay) and SIGNATURE not in str(replay)


# ---------------------------------------------------------------------------
# A new error or log line that formats a URL goes through `redact_url`


ROOT = Path(__file__).resolve().parents[2]
SCANNED = (ROOT / "packages/notte-sdk/src/notte_sdk", ROOT / "packages/notte-core/src/notte_core")
# Formatted URLs that are not presigned or signed links, each with the reason.
NOT_BEARER = {
    ("notte_sdk/client.py", "self.sessions.server_url"): "the API base URL; the key travels in a header",
    ("notte_sdk/endpoints/base.py", "url"): "an API path checked against the server URL; the key is a header",
    ("notte_sdk/endpoints/base.py", "self.server_url"): "the API base URL",
    ("notte_sdk/endpoints/functions.py", "viewer_url"): "the live viewer link the caller asked to be shown",
    ("notte_sdk/endpoints/page.py", "OBSERVE_MIGRATION_URL"): "a documentation link",
    ("notte_core/credentials/base.py", "url"): "the site a credential is for",
    ("notte_core/credentials/bitwarden.py", "url"): "the site a credential is for",
}


def _url_values(path: Path) -> list[str]:
    """The URL-named values `path` formats into a raised exception or a log call."""
    found: list[str] = []
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        if isinstance(node, ast.Raise) and node.exc is not None:
            sinks: list[ast.expr] = [node.exc]
        elif (
            isinstance(node, ast.Call)
            and isinstance(node.func, ast.Attribute)
            and isinstance(node.func.value, ast.Name)
            and node.func.value.id in ("logger", "logging", "warnings")
        ):
            sinks = list(node.args)
        else:
            continue
        for sink in sinks:
            for value in ast.walk(sink):
                if not isinstance(value, ast.FormattedValue):
                    continue
                named = value.value
                name = (
                    named.attr
                    if isinstance(named, ast.Attribute)
                    else named.id
                    if isinstance(named, ast.Name)
                    else None
                )
                if name is not None and name.lower().endswith(("url", "urls")):
                    found.append(ast.unparse(named))
    return found


def test_errors_and_logs_format_urls_through_redact_url() -> None:
    unredacted: list[str] = []
    for package in SCANNED:
        for path in sorted(package.rglob("*.py")):
            if "_generated" in path.parts:
                continue
            relative = path.relative_to(package.parent).as_posix()
            for value in _url_values(path):
                if (relative, value) not in NOT_BEARER:
                    unredacted.append(f"{relative}: {value}")
    assert not unredacted, (
        "These errors or log lines format a URL as is. A presigned or signed URL must go through "
        + "notte_core.url.redact_url; add any other URL to NOT_BEARER with the reason: "
        + ", ".join(unredacted)
    )


@pytest.mark.asyncio
async def test_no_log_line_names_a_signed_url(
    monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    """Neither the SDK's logger nor httpx's request line (stdlib `httpx` logger, INFO) holds the signature."""
    captured: list[str] = []
    handler = logger.add(lambda message: captured.append(str(message)), level="TRACE")
    caplog.set_level(logging.DEBUG)
    try:
        _ = exchange_sync(monkeypatch, failing_download(403), lambda c: c.Function("f-1").download())
        _ = await exchange_async(monkeypatch, failing_download(403), lambda c: c.Function("f-1").download())
    finally:
        logger.remove(handler)
    lines = captured + [record.getMessage() for record in caplog.records]
    assert any(f"GET {NAMED} " in line for line in lines), lines
    assert not any(SIGNATURE in line for line in lines)


def test_other_httpx_request_lines_are_left_alone(caplog: pytest.LogCaptureFixture) -> None:
    """Only the SDK's own requests are redacted: an application's httpx client logs as httpx writes it."""
    caplog.set_level(logging.INFO, logger="httpx")
    with httpx.Client(transport=httpx.MockTransport(lambda request: httpx.Response(204))) as client:
        _ = client.get("https://app.test/a?page=2")
    assert [record.getMessage() for record in caplog.records if record.name == "httpx"] == [
        'HTTP Request: GET https://app.test/a?page=2 "HTTP/1.1 204 No Content"'
    ]
