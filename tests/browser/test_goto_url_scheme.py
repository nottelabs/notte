"""`BrowserWindow.goto` only defaults to `https://` for schemeless URLs and rejects
explicit non-HTTP(S) schemes with a non-retryable `InvalidURLError` instead of rewriting
them to `https://<scheme>://...`."""

from collections.abc import Callable
from typing import cast

import pytest
from notte_browser.driver import Page
from notte_browser.errors import InvalidURLError
from notte_browser.window import BrowserWindow, BrowserWindowOptions
from notte_core.types import LocalSessionStartRequest


class FakeContext:
    def on(self, event: str, handler: Callable[..., None]) -> None:
        pass

    def remove_listener(self, event: str, handler: Callable[..., None]) -> None:
        pass


class FakePage:
    def __init__(self, initial_url: str = "about:blank") -> None:
        self.url = initial_url
        self.context = FakeContext()
        self.goto_calls: list[str] = []

    def once(self, event: str, handler: Callable[..., None]) -> None:
        pass

    def on(self, event: str, handler: Callable[..., None]) -> None:
        pass

    def set_default_timeout(self, timeout: float) -> None:
        pass

    async def goto(self, url: str, *, timeout: float, wait_until: str) -> None:
        self.goto_calls.append(url)
        self.url = url

    async def wait_for_load_state(self, state: str, *, timeout: float) -> None:
        pass


def make_window(page: FakePage, monkeypatch: pytest.MonkeyPatch) -> BrowserWindow:
    async def short_wait(self: BrowserWindow) -> None:
        pass

    monkeypatch.setattr(BrowserWindow, "short_wait", short_wait)
    monkeypatch.setattr(BrowserWindow, "page", property(lambda self: self._page))
    return BrowserWindow(cast(Page, page), BrowserWindowOptions.from_request(LocalSessionStartRequest()))


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "bad_url",
    [
        "file:///tmp/report.html",
        "file://C:/tmp/report.html",
        "file:/tmp/report.html",
        "FILE:1234",
        "  file:///tmp/report.html  ",
        "ftp://files.example.com/archive.tar.gz",
        "data:text/html,<h1>Local</h1>",
        "javascript:alert(1)",
        "chrome://settings",
    ],
)
async def test_goto_rejects_explicit_non_http_schemes_without_rewriting(
    monkeypatch: pytest.MonkeyPatch, bad_url: str
) -> None:
    page = FakePage(initial_url="https://example.com/")
    window = make_window(page, monkeypatch)

    with pytest.raises(InvalidURLError) as exc_info:
        await window.goto(bad_url)

    err = exc_info.value
    assert err.should_retry_later is False
    assert bad_url.strip() in err.agent_message
    assert f"https://{bad_url.strip()}" not in err.agent_message
    assert page.goto_calls == []


@pytest.mark.asyncio
async def test_goto_validates_the_current_url_before_skipping_navigation(monkeypatch: pytest.MonkeyPatch) -> None:
    page = FakePage(initial_url="about:blank")
    window = make_window(page, monkeypatch)

    with pytest.raises(InvalidURLError):
        await window.goto(page.url)
    assert page.goto_calls == []


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("raw_url", "expected_url"),
    [
        ("example.com", "https://example.com"),
        ("example.com/a:b", "https://example.com/a:b"),
        ("localhost:3000", "https://localhost:3000"),
        ("intranet:3000", "https://intranet:3000"),
        ("example.com:8080/path?q=1", "https://example.com:8080/path?q=1"),
        ("127.0.0.1:8000/ok", "https://127.0.0.1:8000/ok"),
        ("http://example.com/page", "http://example.com/page"),
        ("https://example.com/page", "https://example.com/page"),
        ("HTTP://EXAMPLE.COM/page", "HTTP://EXAMPLE.COM/page"),
    ],
)
async def test_goto_prepends_https_only_when_no_scheme_is_present(
    monkeypatch: pytest.MonkeyPatch, raw_url: str, expected_url: str
) -> None:
    page = FakePage()
    window = make_window(page, monkeypatch)

    await window.goto(raw_url)

    assert page.goto_calls == [expected_url]
