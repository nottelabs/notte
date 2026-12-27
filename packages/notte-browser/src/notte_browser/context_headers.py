"""The extra HTTP headers a browser context currently sends, as Playwright's request context reads them.

Playwright's request context (`page.request`) sends the context's extra headers as last set with
`BrowserContext.set_extra_http_headers`, but gives no way to read them back. A request this process
makes without that request context (`download_refetch`) needs them too, so each window's context
records the headers it started with and every later `set_extra_http_headers` call.
"""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from weakref import WeakKeyDictionary

from notte_browser.driver import BrowserContext

_HEADERS: WeakKeyDictionary[BrowserContext, dict[str, str]] = WeakKeyDictionary()


def track_extra_http_headers(context: BrowserContext, initial: dict[str, str] | None) -> None:
    """Start recording `context`'s extra headers, which are `initial` until it sets others."""
    # Only a real context: a stand-in (a test double, even one specced on the class) keeps its own method.
    if type(context) is not BrowserContext or context in _HEADERS:
        return
    _HEADERS[context] = dict(initial or {})
    original: Callable[[dict[str, str]], Awaitable[None]] = context.set_extra_http_headers

    async def set_extra_http_headers(headers: dict[str, str]) -> None:
        await original(headers)
        _HEADERS[context] = dict(headers)

    # An instance attribute, so this context alone records its calls.
    setattr(context, "set_extra_http_headers", set_extra_http_headers)  # noqa: B010


def extra_http_headers(context: BrowserContext) -> dict[str, str] | None:
    """The extra headers `context` sends now, or None when it is not tracked."""
    headers = _HEADERS.get(context)
    return None if headers is None else dict(headers)
