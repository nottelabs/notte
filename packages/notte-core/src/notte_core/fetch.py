"""Issue an HTTP request from the page a session is on.

`session.fetch()` runs the browser's own `fetch()` inside the current page, so
the request carries the page's cookies, the session's proxy and the browser's
network fingerprint. This module builds the script and reads the result back
into a standard `requests.Response`; it is shared by the remote SDK session and
the local browser session.
"""

from __future__ import annotations

import base64
import io
import json
from collections.abc import Mapping
from http import HTTPStatus
from typing import Any, Literal, cast, get_args
from urllib.parse import urlencode, urlsplit, urlunsplit

import requests
from requests.structures import CaseInsensitiveDict

from notte_core.errors import FetchResponseDecodeError

FetchData = str | Mapping[str, Any]
# The browser `fetch()` credentials mode. "include" sends the cookies the browser holds for the request's
# target, cross-origin too. A cross-origin API that answers `Access-Control-Allow-Origin: *` does not let a
# credentialed request read its response: the browser blocks it and `fetch()` rejects with
# "TypeError: Failed to fetch" (a request that needs no preflight may still have taken effect). Call such
# public APIs with "omit".
FetchCredentials = Literal["include", "same-origin", "omit"]

_CONTENT_TYPE = "content-type"


def _has_header(headers: Mapping[str, str], name: str) -> bool:
    return any(key.lower() == name for key in headers)


def build_fetch_script(
    url: str,
    *,
    method: str = "GET",
    headers: Mapping[str, str] | None = None,
    params: Mapping[str, Any] | None = None,
    json_body: Any = None,
    data: FetchData | None = None,
    timeout: float | None = None,
    credentials: FetchCredentials = "include",
    allow_insecure: bool = False,
) -> str:
    """Return the JavaScript that performs the request and serialises the response.

    The script is an async IIFE, which `evaluate_js` awaits. It returns a JSON
    string so the value survives the evaluate round-trip unchanged.

    The request carries the page's cookies, headers and body, so by default it
    never goes over plaintext HTTP: an `http:` URL (after resolving it against
    the page) is refused, and redirects are not followed, because the browser
    would send the redirected request before its URL can be checked and an
    `https:` request redirected to `http:` would go out in cleartext. A
    redirected response raises instead. `allow_insecure=True` allows `http:`
    URLs and follows redirects, as the Node SDK's `allowInsecure` does.
    """
    if json_body is not None and data is not None:
        raise ValueError("pass either json or data, not both")
    if timeout is not None and timeout <= 0:
        raise ValueError("timeout must be positive")
    if credentials not in get_args(FetchCredentials):
        raise ValueError(f"credentials must be one of {', '.join(get_args(FetchCredentials))}")

    request_url = url
    if params:
        # insert before any fragment: the browser strips `#...` before sending,
        # so parameters appended after it would be silently dropped
        parts = urlsplit(url)
        query = urlencode(params, doseq=True)
        if parts.query:
            query = f"{parts.query}&{query}"
        request_url = urlunsplit((parts.scheme, parts.netloc, parts.path, query, parts.fragment))

    request_headers: dict[str, str] = dict(headers or {})
    body: str | None = None
    if json_body is not None:
        body = json.dumps(json_body)
        if not _has_header(request_headers, _CONTENT_TYPE):
            request_headers["Content-Type"] = "application/json"
    elif isinstance(data, Mapping):
        body = urlencode(data, doseq=True)
        if not _has_header(request_headers, _CONTENT_TYPE):
            request_headers["Content-Type"] = "application/x-www-form-urlencoded"
    elif data is not None:
        body = data

    init: dict[str, Any] = {
        "method": method.upper(),
        "headers": request_headers,
        "credentials": credentials,
        # "manual": the browser stops at the first redirect and returns an opaque response, so nothing is sent
        # to the redirect's target, which could be plain HTTP; "follow" would send it before any check runs
        "redirect": "follow" if allow_insecure else "manual",
    }
    if body is not None:
        if init["method"] in {"GET", "HEAD"}:
            # browser fetch() rejects these outright, so fail before the round-trip
            raise ValueError(f"{init['method']} requests cannot have a body")
        init["body"] = body

    abort = ""
    if timeout is not None:
        abort = (
            "const controller = new AbortController();"
            f"setTimeout(() => controller.abort(), {int(timeout * 1000)});"
            "init.signal = controller.signal;"
        )
    return (
        "(async () => {"
        f"const init = {json.dumps(init)};"
        f"{abort}"
        # resolve against the document's base URL, as fetch() does (a `<base href>` changes it), so a relative or
        # `//host` URL gets the scheme fetch() would use, and fetch the resolved URL so the check and the request
        # read the same one. Read it through Node.prototype: on `document` itself, an element such as
        # `<img name="baseURI">` shadows the property
        "const baseURI = Object.getOwnPropertyDescriptor(Node.prototype, 'baseURI').get.call(document);"
        f"const target = new URL({json.dumps(request_url)}, baseURI);"
        f"const allowInsecure = {'true' if allow_insecure else 'false'};"
        "if (target.protocol === 'http:' && !allowInsecure) {"
        "  throw new Error('Refusing to fetch ' + target.origin + ' over plaintext HTTP; pass allow_insecure=True to override');"
        "}"
        "const response = await fetch(target.toString(), init);"
        "if (response.type === 'opaqueredirect') {"
        "  throw new Error('The request to ' + target.origin + ' was redirected; redirects are not followed because the"
        " redirected request could go over plaintext HTTP. Fetch the final URL directly or pass allow_insecure=True');"
        "}"
        "if (!allowInsecure && new URL(response.url).protocol === 'http:') {"
        "  throw new Error('Refusing to read a response served over plaintext HTTP from ' + new URL(response.url).origin"
        " + '; pass allow_insecure=True to override');"
        "}"
        # ship the raw bytes as base64: `response.text()` would decode with
        # replacement and lose any non-UTF-8 or binary body for good
        "const bytes = new Uint8Array(await response.arrayBuffer());"
        "let binary = '';"
        "for (let i = 0; i < bytes.length; i += 0x8000) {"
        "  binary += String.fromCharCode.apply(null, bytes.subarray(i, i + 0x8000));"
        "}"
        "const headers = {};"
        "response.headers.forEach((value, key) => { headers[key] = value; });"
        "return JSON.stringify({status: response.status, url: response.url, headers: headers, body_b64: btoa(binary)});"
        "})()"
    )


def _encoding_for(headers: Mapping[str, str], content: bytes) -> str | None:
    """The charset the response declares, else utf-8 when the bytes are valid utf-8.

    Returning None leaves `requests` to detect the encoding from the bytes, which
    is the right call for the odd legacy page that declares nothing.
    """
    content_type = next((value for key, value in headers.items() if key.lower() == _CONTENT_TYPE), "")
    for param in content_type.split(";")[1:]:
        name, _, value = param.strip().partition("=")
        if name.strip().lower() == "charset" and value:
            return value.strip().strip("\"'")
    try:
        _ = content.decode("utf-8")
    except UnicodeDecodeError:
        return None
    return "utf-8"


# What `RemoteSession.fetch` returns, so SDK modules can name it without importing the HTTP library.
FetchResponse = requests.Response


def response_from_evaluated(raw: str) -> requests.Response:
    """Turn the envelope `build_fetch_script` returns into a `requests.Response`.

    A non-2xx status is a response, not an error; `raise_for_status()` raises
    `requests.HTTPError` as usual. `url` is the final URL after redirects.
    `content` holds the exact bytes the server sent, so binary bodies survive;
    `text` decodes them with the declared charset, or utf-8 when none is given.
    """
    try:
        payload: Any = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise FetchResponseDecodeError(reason=str(exc)) from exc
    if not isinstance(payload, dict):
        raise FetchResponseDecodeError(reason="envelope is not an object")
    envelope = cast(dict[str, Any], payload)
    try:
        status_code = int(envelope["status"])
        raw_headers: Any = envelope.get("headers") or {}
        headers = {str(key): str(value) for key, value in dict(raw_headers).items()}
        content = base64.b64decode(str(envelope.get("body_b64", "")), validate=True)
        url = str(envelope.get("url", ""))
    except (KeyError, TypeError, ValueError) as exc:
        raise FetchResponseDecodeError(reason=str(exc)) from exc

    response = requests.Response()
    response.status_code = status_code
    response.headers = CaseInsensitiveDict(headers)
    response.encoding = _encoding_for(headers, content)
    response.raw = io.BytesIO(content)
    response.url = url
    try:
        response.reason = HTTPStatus(status_code).phrase
    except ValueError:
        response.reason = ""
    return response
