"""Vault values are typed only into a document whose own origin is https or local http, in a real browser.

The page's URL string is not enough: an `about:blank` popup takes the origin of the page that opened it (and that
page's scripts can write into it and read it), and `data:` and `file:` documents have an opaque origin. The checks
read the document's origin from the browser.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from notte_browser import vault as vault_module
from notte_browser.session import NotteSession
from notte_browser.vault import page_document_origin
from notte_core.actions import ClickAction, FillAction, FormFillAction
from notte_core.config import BrowserBackend, config
from notte_core.credentials import CARD_CVV, CARD_NUMBER, PASSWORD
from notte_core.credentials.types import ValueWithPlaceholder
from notte_core.dom_tree import NodeSelectors
from notte_core.errors import CredentialReplacementError, InsecurePageCredentialError, NonWebCredentialPageError
from playwright.async_api import Route
from playwright.async_api import async_playwright as stock_async_playwright

from tests.browser.test_vault_iframe_origins import (
    ALL_SECRETS,
    SECRET_CARD,
    _make_vault,  # pyright: ignore[reportPrivateUsage]
    _serve_pages,  # pyright: ignore[reportPrivateUsage]
)
from tests.test_vault_credential_redaction import assert_no_secret, error_texts

_CARD_INPUTS = (
    '<input id="cc-number" type="text" autocomplete="cc-number">'
    '<input id="cc-csc" type="text" autocomplete="cc-csc">'
    '<input id="pw" type="password">'
)

# opens an about:blank popup and writes card inputs into it: the popup has this page's origin
_OPENER = f"""<body>
    <button id="open">pay</button>
    <script>
        document.getElementById("open").addEventListener("click", () => {{
            const w = window.open("about:blank", "pay");
            w.document.write({json.dumps("<body>" + _CARD_INPUTS + "</body>")});
            w.document.close();
        }});
    </script>
</body>"""


def _selector(css_id: str) -> NodeSelectors:
    return NodeSelectors(
        css_selector=css_id,
        xpath_selector="",
        notte_selector="",
        in_iframe=False,
        in_shadow_root=False,
        iframe_parent_css_selectors=[],
    )


async def _open_popup(session: NotteSession, opener: str, pages: dict[str, tuple[str, dict[str, str]] | str]) -> None:
    leaks: list[str] = []
    await session.window.page.context.route("**/*", lambda route: _serve_pages(pages, leaks, route))
    _ = await session.window.page.goto(opener, wait_until="load")
    result = await session.aexecute(ClickAction(id="", selector=_selector("#open")), raise_on_failure=True)
    assert result.success
    # the agent switches to the popup (a later observation does it too, `switch_to_new_tab`)
    await session.window.switch_tab(-1)
    assert session.window.page.url == "about:blank"
    assert await session.window.page.evaluate("() => window.origin") == opener.rsplit("/", 1)[0]


async def _assert_card_refused(session: NotteSession, refused: type[CredentialReplacementError]) -> None:
    page = session.window.page
    for css_id, placeholder in (("#cc-number", CARD_NUMBER), ("#cc-csc", CARD_CVV)):
        # the placeholder, resolved by the vault
        result = await session.aexecute(
            FillAction(id="", value=placeholder, selector=_selector(css_id)), raise_on_failure=False
        )
        assert result.success is False
        assert isinstance(result.exception, refused)
        assert_no_secret(error_texts(result.exception), ALL_SECRETS)
        assert await page.locator(css_id).input_value() == ""

    # a value resolved earlier on an https page: checked again right before typing
    resolved = FillAction(
        id="",
        value=ValueWithPlaceholder(SECRET_CARD["card_number"], placeholder_value=CARD_NUMBER, source_url=None),
        selector=_selector("#cc-number"),
    )
    result = await session.aexecute(resolved, raise_on_failure=False)
    assert result.success is False
    assert isinstance(result.exception, refused)

    form_fill = FormFillAction(
        value={
            "cc_number": ValueWithPlaceholder(
                SECRET_CARD["card_number"], placeholder_value=CARD_NUMBER, source_url=None
            ),
            "cc_cvv": ValueWithPlaceholder(SECRET_CARD["card_cvv"], placeholder_value=CARD_CVV, source_url=None),
        }
    )
    result = await session.aexecute(form_fill, raise_on_failure=False)
    assert result.success is False
    assert isinstance(result.exception, refused)
    assert await page.locator("#cc-number").input_value() == ""
    assert await page.locator("#cc-csc").input_value() == ""


@pytest.mark.asyncio
async def test_card_not_filled_into_about_blank_popup_of_http_page() -> None:
    opener = "http://evil.test/shop"
    async with NotteSession(headless=True, vault=_make_vault("https://shop.test/")) as session:
        await _open_popup(session, opener, {opener: _OPENER})
        await _assert_card_refused(session, InsecurePageCredentialError)
        # the popup's origin is the http page that opened it, and the refusal says so
        result = await session.aexecute(
            FillAction(id="", value=CARD_CVV, selector=_selector("#cc-csc")), raise_on_failure=False
        )
        assert isinstance(result.exception, InsecurePageCredentialError)
        assert result.exception.host == "evil.test"

        # login credentials neither
        result = await session.aexecute(
            FillAction(id="", value=PASSWORD, selector=_selector("#pw")), raise_on_failure=False
        )
        assert result.success is False
        assert isinstance(result.exception, CredentialReplacementError)
        assert await session.window.page.locator("#pw").input_value() == ""


@pytest.mark.asyncio
async def test_card_filled_into_about_blank_popup_of_https_page() -> None:
    """The popup's origin is the https page that opened it: its transport is https."""
    opener = "https://shop.test/checkout"
    async with NotteSession(headless=True, vault=_make_vault(opener)) as session:
        await _open_popup(session, opener, {opener: _OPENER})
        result = await session.aexecute(
            FillAction(id="", value=CARD_NUMBER, selector=_selector("#cc-number")), raise_on_failure=True
        )
        assert result.success
        assert await session.window.page.locator("#cc-number").input_value() == SECRET_CARD["card_number"]


@pytest.mark.asyncio
async def test_card_not_filled_into_data_document() -> None:
    async with NotteSession(headless=True, vault=_make_vault("https://shop.test/")) as session:
        _ = await session.window.page.goto(f"data:text/html,<body>{_CARD_INPUTS}</body>", wait_until="load")
        await _assert_card_refused(session, NonWebCredentialPageError)


@pytest.mark.asyncio
async def test_card_not_filled_into_file_document(tmp_path: Path) -> None:
    page_file = tmp_path / "checkout.html"
    _ = page_file.write_text(f"<body>{_CARD_INPUTS}</body>")
    async with NotteSession(headless=True, vault=_make_vault("https://shop.test/")) as session:
        _ = await session.window.page.goto(page_file.as_uri(), wait_until="load")
        await _assert_card_refused(session, NonWebCredentialPageError)


@pytest.mark.asyncio
async def test_card_not_filled_into_noopener_popup_of_http_page() -> None:
    opener = "http://evil.test/shop"
    page = """<body><button id="open">pay</button><script>
        document.getElementById("open").addEventListener("click", () => {
            window.open("about:blank", "_blank", "noopener");
        });
    </script></body>"""
    async with NotteSession(headless=True, vault=_make_vault("https://shop.test/")) as session:
        await session.window.page.context.route("**/*", lambda route: _serve_pages({opener: page}, [], route))
        _ = await session.window.page.goto(opener, wait_until="load")
        _ = await session.aexecute(ClickAction(id="", selector=_selector("#open")), raise_on_failure=True)
        await session.window.switch_tab(-1)
        assert session.window.page.url == "about:blank"
        await session.window.page.set_content(f"<body>{_CARD_INPUTS}</body>")
        result = await session.aexecute(
            FillAction(id="", value=CARD_NUMBER, selector=_selector("#cc-number")), raise_on_failure=False
        )
        assert result.success is False
        assert isinstance(result.exception, (InsecurePageCredentialError, NonWebCredentialPageError))
        assert await session.window.page.locator("#cc-number").input_value() == ""


@pytest.mark.asyncio
async def test_card_not_filled_into_blob_page_of_http_page() -> None:
    opener = "http://evil.test/shop"
    page = f"""<body><script>
        location.href = URL.createObjectURL(new Blob([{json.dumps("<body>" + _CARD_INPUTS + "</body>")}], {{type: "text/html"}}));
    </script></body>"""
    async with NotteSession(headless=True, vault=_make_vault("https://shop.test/")) as session:
        await session.window.page.context.route("**/*", lambda route: _serve_pages({opener: page}, [], route))
        async with session.window.page.expect_navigation(url="blob:**"):
            _ = await session.window.page.goto(opener)
        await session.window.page.locator("#cc-number").wait_for()
        assert session.window.page.url.startswith("blob:http://evil.test/")
        await _assert_card_refused(session, InsecurePageCredentialError)


@pytest.mark.asyncio
async def test_card_not_filled_into_sandboxed_https_page() -> None:
    """A `Content-Security-Policy: sandbox` document has an opaque origin, whatever its URL says."""
    shop = "https://shop.test/checkout"
    pages: dict[str, tuple[str, dict[str, str]] | str] = {
        shop: (f"<body>{_CARD_INPUTS}</body>", {"Content-Security-Policy": "sandbox allow-scripts"})
    }
    async with NotteSession(headless=True, vault=_make_vault(shop)) as session:
        await session.window.page.context.route("**/*", lambda route: _serve_pages(pages, [], route))
        _ = await session.window.page.goto(shop, wait_until="load")
        await _assert_card_refused(session, InsecurePageCredentialError)


@pytest.mark.asyncio
async def test_playwright_reads_popup_origin_from_an_isolated_world(monkeypatch: pytest.MonkeyPatch) -> None:
    """Under stock Playwright the page's own scripts can't make an http popup look https."""
    monkeypatch.setattr(
        vault_module, "config", config.model_copy(update={"browser_backend": BrowserBackend.PLAYWRIGHT})
    )
    opener = "http://evil.test/shop"
    spoof = '<script>Object.defineProperty(window, "origin", {value: "https://shop.test"})</script>'
    # a JS string inside the opener's <script>: its `</` would end that script
    popup_html = json.dumps(spoof + _CARD_INPUTS).replace("</", "<\\/")
    page_html = f"""<body><button id="open">pay</button><script>
        document.getElementById("open").addEventListener("click", () => {{
            const w = window.open("about:blank", "pay");
            w.document.write({popup_html});
            w.document.close();
        }});
    </script></body>"""
    pages: dict[str, tuple[str, dict[str, str]] | str] = {opener: page_html}

    async def serve(route: Route) -> None:
        await _serve_pages(pages, [], route)  # pyright: ignore[reportArgumentType]

    async with stock_async_playwright() as p:
        browser = await p.chromium.launch(channel="chromium", headless=True)
        try:
            page = await browser.new_page()
            await page.context.route("**/*", serve)
            _ = await page.goto(opener, wait_until="load")
            async with page.expect_popup() as popup_info:
                await page.click("#open")
            popup = await popup_info.value
            assert await popup.evaluate("() => window.origin") == "https://shop.test"
            assert await page_document_origin(popup) == "http://evil.test"  # pyright: ignore[reportArgumentType]
            assert await page_document_origin(page) == "http://evil.test"  # pyright: ignore[reportArgumentType]
        finally:
            await browser.close()


@pytest.mark.asyncio
async def test_firefox_path_checks_https_pages_by_url_and_refuses_about_blank(monkeypatch: pytest.MonkeyPatch) -> None:
    """Firefox has no CDP to read the origin from an isolated world: an https page is checked by its URL, and an
    about:blank popup, whose origin can't be read there, is refused. Stock Playwright Chromium on that path."""
    monkeypatch.setattr(vault_module, "_is_playwright_chromium", lambda _frame: False)  # pyright: ignore[reportUnknownLambdaType]
    shop = "https://shop.test/checkout"
    page_html = f"""<body>{_CARD_INPUTS}<button id="open">pay</button><script>
        document.getElementById("open").addEventListener("click", () => {{
            window.open("about:blank", "pay");
        }});
    </script></body>"""
    pages: dict[str, tuple[str, dict[str, str]] | str] = {shop: page_html}

    async def serve(route: Route) -> None:
        await _serve_pages(pages, [], route)  # pyright: ignore[reportArgumentType]

    async with stock_async_playwright() as p:
        browser = await p.chromium.launch(channel="chromium", headless=True)
        try:
            page = await browser.new_page()
            await page.context.route("**/*", serve)
            _ = await page.goto(shop, wait_until="load")
            assert await page_document_origin(page) == "https://shop.test"  # pyright: ignore[reportArgumentType]
            async with page.expect_popup() as popup_info:
                await page.click("#open")
            popup = await popup_info.value
            assert await page_document_origin(popup) == "null"  # pyright: ignore[reportArgumentType]
            _ = await page.goto(f"data:text/html,<body>{_CARD_INPUTS}</body>")
            assert await page_document_origin(page) == "null"  # pyright: ignore[reportArgumentType]
        finally:
            await browser.close()
