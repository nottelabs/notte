"""The extra HTTP headers a browser context currently sends, as Playwright's request context reads them.

Playwright's request context (`page.request`) sends the context's extra headers: those it was
created with, until `BrowserContext.set_extra_http_headers` replaces them. Playwright gives no way
to read them back, and a request this process makes without that request context
(`download_refetch`) needs them too. So the headers a context was created with are read from its
creation options, and every `set_extra_http_headers` call on any context of this process is recorded
from the moment `notte_browser.window` loads (it imports this module, so before any window, session
or connection exists), whether notte or the caller made the context. A change made before that,
by code that later hands its context to notte, cannot be seen: neither Playwright nor Chromium can
report a context's extra headers, so such a header is not sent on the re-fetch.
"""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable
from typing import TypedDict, cast
from weakref import WeakKeyDictionary

from notte_browser.driver import BrowserContext

_HEADERS: WeakKeyDictionary[BrowserContext, dict[str, str]] = WeakKeyDictionary()

# How long a cancelled update may take to settle before the cancellation goes on anyway; a late
# success is still recorded by the update's own callback.
_CANCELLED_UPDATE_SETTLE_S = 1.0


class _HeaderEntry(TypedDict):
    name: str
    value: str


class _CreationOptions(TypedDict, total=False):
    extraHTTPHeaders: list[_HeaderEntry]


_ORIGINAL_SET: Callable[[BrowserContext, dict[str, str]], Awaitable[None]] = BrowserContext.set_extra_http_headers


async def _recording_set_extra_http_headers(self: BrowserContext, headers: dict[str, str]) -> None:
    update = asyncio.ensure_future(_ORIGINAL_SET(self, headers))

    def record(done: asyncio.Future[None]) -> None:
        if not done.cancelled() and done.exception() is None:
            _HEADERS[self] = dict(headers)

    update.add_done_callback(record)
    try:
        await asyncio.shield(update)
    except asyncio.CancelledError:
        # The browser may have applied the headers already: let the update settle, so the record
        # matches the browser, before the cancellation goes on.
        if not update.done():
            _ = await asyncio.wait({update}, timeout=_CANCELLED_UPDATE_SETTLE_S)
        raise


if getattr(BrowserContext.set_extra_http_headers, "__name__", "") != _recording_set_extra_http_headers.__name__:
    setattr(BrowserContext, "set_extra_http_headers", _recording_set_extra_http_headers)  # noqa: B010


def _creation_headers(context: BrowserContext) -> dict[str, str]:
    """The extra headers `context` was created with (`new_context(extra_http_headers=...)`), from the
    creation options the driver gave Playwright's client for it."""
    options = cast("_CreationOptions | None", getattr(getattr(context, "_impl_obj", None), "_options", None))
    try:
        return {entry["name"]: entry["value"] for entry in (options or {}).get("extraHTTPHeaders") or []}
    except (KeyError, TypeError):
        return {}


def extra_http_headers(context: BrowserContext) -> dict[str, str] | None:
    """The extra headers `context` sends now, or None for a stand-in that is not a Playwright context."""
    if type(context) is not BrowserContext:
        return None
    recorded = _HEADERS.get(context)
    return dict(recorded) if recorded is not None else _creation_headers(context)
