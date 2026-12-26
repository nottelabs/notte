"""Remote `fetch()`: the request runs in the page via `evaluate_js` and comes back as a `requests.Response`."""

import base64
import datetime as dt
import json

import pytest
import requests
from notte_core.actions import EvaluateJsAction
from notte_core.data import DataSpace
from notte_core.errors import FetchResponseDecodeError
from notte_core.fetch import build_fetch_script
from notte_core.observation import ExecutionResult

from tests.sdk.test_execute_raise_on_failure import over_the_wire, remote_session


def envelope(
    status: int = 200,
    text: str = '{"ok": true}',
    url: str = "https://example.com/api",
    content_type: str = "application/json",
    body: bytes | None = None,
) -> str:
    payload = body if body is not None else text.encode("utf-8")
    return json.dumps(
        {
            "status": status,
            "url": url,
            "headers": {"content-type": content_type},
            "body_b64": base64.b64encode(payload).decode("ascii"),
        }
    )


def eval_result(markdown: str) -> ExecutionResult:
    now = dt.datetime.now(dt.timezone.utc)
    return ExecutionResult(
        action=EvaluateJsAction(code="fetch"),
        success=True,
        message="ok",
        data=DataSpace(markdown=markdown),
        started_at=now,
        ended_at=now,
    )


# --- the script -----------------------------------------------------------------


def test_script_defaults_to_a_credentialed_get_with_no_body() -> None:
    script = build_fetch_script("/api")

    assert script.startswith("(async () => {")
    assert '"method": "GET"' in script
    assert '"credentials": "include"' in script
    assert 'new URL("/api", document.baseURI)' in script
    assert '"body"' not in script
    assert "AbortController" not in script


def test_script_appends_params_to_the_query_string() -> None:
    assert 'new URL("/api?page=2&q=a+b", document.baseURI)' in build_fetch_script(
        "/api", params={"page": 2, "q": "a b"}
    )
    assert 'new URL("/api?x=1&page=2", document.baseURI)' in build_fetch_script("/api?x=1", params={"page": 2})
    # before the fragment, which the browser strips before sending
    assert 'new URL("/items?page=2#results", document.baseURI)' in build_fetch_script(
        "/items#results", params={"page": 2}
    )
    assert 'new URL("https://a.test/p?x=1&page=2#f", document.baseURI)' in build_fetch_script(
        "https://a.test/p?x=1#f", params={"page": 2}
    )


def test_script_serialises_a_json_body_and_sets_the_content_type() -> None:
    script = build_fetch_script("/graphql", method="post", json_body={"query": "{ me }"})

    assert '"method": "POST"' in script
    assert '"Content-Type": "application/json"' in script
    assert json.dumps(json.dumps({"query": "{ me }"})) in script


def test_script_keeps_a_caller_content_type() -> None:
    script = build_fetch_script(
        "/x", method="POST", json_body={}, headers={"content-type": "application/graphql-response+json"}
    )

    assert script.count("ontent-") == 1
    assert "application/graphql-response+json" in script


def test_script_form_encodes_a_mapping_and_passes_a_string_through() -> None:
    form = build_fetch_script("/login", method="POST", data={"user": "a b", "pw": "c"})
    assert '"body": "user=a+b&pw=c"' in form
    assert '"Content-Type": "application/x-www-form-urlencoded"' in form

    raw = build_fetch_script("/raw", method="PUT", data="<xml/>")
    assert '"body": "<xml/>"' in raw
    assert "Content-Type" not in raw


def test_script_rejects_json_and_data_together() -> None:
    with pytest.raises(ValueError, match="either json or data"):
        _ = build_fetch_script("/x", json_body={}, data="y")


def test_script_rejects_a_body_on_get_and_head() -> None:
    with pytest.raises(ValueError, match="GET requests cannot have a body"):
        _ = build_fetch_script("/x", json_body={"a": 1})
    with pytest.raises(ValueError, match="HEAD requests cannot have a body"):
        _ = build_fetch_script("/x", method="head", data="y")


def test_script_aborts_after_the_timeout() -> None:
    script = build_fetch_script("/slow", timeout=2.5)

    assert "controller.abort(), 2500" in script
    assert "init.signal = controller.signal" in script
    with pytest.raises(ValueError, match="positive"):
        _ = build_fetch_script("/slow", timeout=0)


def test_script_takes_the_credentials_mode() -> None:
    # a public cross-origin API with `Access-Control-Allow-Origin: *` needs an uncredentialed request
    assert '"credentials": "omit"' in build_fetch_script("https://api.test/jobs", credentials="omit")
    assert '"credentials": "same-origin"' in build_fetch_script("/api", credentials="same-origin")
    with pytest.raises(ValueError, match="credentials must be one of include, same-origin, omit"):
        _ = build_fetch_script("/api", credentials="always")  # pyright: ignore[reportArgumentType]


def test_fetch_sends_the_credentials_mode_to_the_page() -> None:
    session = remote_session(over_the_wire(eval_result(envelope())))

    _ = session.fetch("https://api.test/jobs", credentials="omit")

    sent = session.client.page.execute.call_args.kwargs["action"]
    assert isinstance(sent, EvaluateJsAction)
    assert '"credentials": "omit"' in sent.code


def test_script_refuses_plaintext_and_follows_no_redirect_by_default() -> None:
    # a followed redirect is sent before the script can read its target, which could be plain HTTP
    script = build_fetch_script("/api")

    assert '"redirect": "manual"' in script
    assert "const allowInsecure = false;" in script
    assert "target.protocol === 'http:' && !allowInsecure" in script
    assert "response.type === 'opaqueredirect'" in script
    assert "new URL(response.url).protocol === 'http:'" in script
    # the request goes to the URL the check read, not a second parse of the input
    assert "fetch(target.toString(), init)" in script


def test_allow_insecure_allows_plaintext_and_follows_redirects() -> None:
    script = build_fetch_script("http://intranet.test/status", allow_insecure=True)

    assert '"redirect": "follow"' in script
    assert "const allowInsecure = true;" in script


@pytest.mark.parametrize("allow_insecure", [False, True])
def test_fetch_sends_allow_insecure_to_the_page(allow_insecure: bool) -> None:
    session = remote_session(over_the_wire(eval_result(envelope())))

    _ = session.fetch("/api", allow_insecure=allow_insecure)

    sent = session.client.page.execute.call_args.kwargs["action"]
    assert isinstance(sent, EvaluateJsAction)
    assert f"const allowInsecure = {'true' if allow_insecure else 'false'};" in sent.code
    assert f'"redirect": "{"follow" if allow_insecure else "manual"}"' in sent.code


# --- the response ----------------------------------------------------------------


def test_fetch_returns_a_requests_response() -> None:
    session = remote_session(over_the_wire(eval_result(envelope())))

    response = session.fetch("/api")

    assert isinstance(response, requests.Response)
    assert response.status_code == 200
    assert response.ok
    assert response.reason == "OK"
    assert response.json() == {"ok": True}
    assert response.text == '{"ok": true}'
    assert response.content == b'{"ok": true}'
    # browsers lowercase header names; requests keeps the lookup case-insensitive
    assert response.headers["Content-Type"] == "application/json"
    assert response.url == "https://example.com/api"
    response.raise_for_status()


def test_fetch_returns_http_errors_and_raises_only_when_asked() -> None:
    session = remote_session(over_the_wire(eval_result(envelope(status=403, text="denied"))))

    response = session.fetch("/api")

    assert response.status_code == 403
    assert not response.ok
    assert response.text == "denied"
    with pytest.raises(requests.HTTPError, match="403 Client Error: Forbidden") as raised:
        response.raise_for_status()
    assert raised.value.response is response


def test_fetch_preserves_binary_bodies_byte_for_byte() -> None:
    payload = b"caf\xe9\x00\xff"
    session = remote_session(
        over_the_wire(eval_result(envelope(content_type="application/octet-stream", body=payload)))
    )

    response = session.fetch("/blob")

    assert response.content == payload
    # undeclared charset and not valid utf-8: left to requests' detection, never forced
    assert response.encoding is None


def test_fetch_decodes_text_with_the_declared_charset() -> None:
    payload = "caf\u00e9".encode("latin-1")
    session = remote_session(
        over_the_wire(eval_result(envelope(content_type="text/html; charset=ISO-8859-1", body=payload)))
    )

    response = session.fetch("/page")

    assert response.encoding == "ISO-8859-1"
    assert response.text == "caf\u00e9"


def test_fetch_rejects_an_unreadable_envelope() -> None:
    session = remote_session(over_the_wire(eval_result("not json")))

    with pytest.raises(FetchResponseDecodeError, match="unreadable"):
        _ = session.fetch("/api")
