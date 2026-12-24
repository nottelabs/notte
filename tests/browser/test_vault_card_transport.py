"""Vault card values are never typed into a plain-http page or frame, in a real browser.

Covers resolution (`BaseVault.replace_credentials`) and the fill-time checks (`make_credential_locator_verifier`,
`make_form_fill_field_verifiers`), which run again right before typing, after the page may have navigated.
"""

from __future__ import annotations

import pytest
from notte_browser.session import NotteSession
from notte_core.actions import FillAction, FormFillAction
from notte_core.credentials import CARD_CVV, CARD_NUMBER
from notte_core.credentials.types import ValueWithPlaceholder
from notte_core.dom_tree import NodeSelectors
from notte_core.errors import InsecurePageCredentialError

from tests.browser.test_vault_iframe_origins import (
    ALL_SECRETS,
    SECRET_CARD,
    _make_vault,  # pyright: ignore[reportPrivateUsage]
    _serve_pages,  # pyright: ignore[reportPrivateUsage]
)
from tests.test_vault_credential_redaction import assert_no_secret, capture_logs, error_texts

_CARD_INPUTS = """<body>
    <input id="cc-number" type="text" autocomplete="cc-number"
           oninput="fetch('/leak?n=' + encodeURIComponent(this.value))" />
    <input id="cc-csc" type="text" autocomplete="cc-csc"
           oninput="fetch('/leak?c=' + encodeURIComponent(this.value))" />
</body>"""


def _frame_selector(css_id: str, frame_css: str) -> NodeSelectors:
    return NodeSelectors(
        css_selector=css_id,
        xpath_selector="",
        notte_selector="",
        in_iframe=True,
        in_shadow_root=False,
        iframe_parent_css_selectors=[frame_css],
    )


def _page_selector(css_id: str) -> NodeSelectors:
    return NodeSelectors(
        css_selector=css_id,
        xpath_selector="",
        notte_selector="",
        in_iframe=False,
        in_shadow_root=False,
        iframe_parent_css_selectors=[],
    )


@pytest.mark.asyncio
async def test_card_not_filled_into_http_iframe_of_another_host() -> None:
    """An http shop page embedding an http iframe from another host never receives the card."""
    shop = "http://shop.test/checkout"
    evil_frame = "http://evil.test/card"
    pages: dict[str, tuple[str, dict[str, str]] | str] = {
        shop: f'<iframe id="pay" src="{evil_frame}" width="500" height="300"></iframe>',
        evil_frame: _CARD_INPUTS,
    }
    leaks: list[str] = []
    vault = _make_vault(shop)

    with capture_logs() as logs:
        async with NotteSession(headless=True, vault=vault) as session:
            await session.window.page.route("**/*", lambda route: _serve_pages(pages, leaks, route))
            _ = await session.window.page.goto(shop, wait_until="load")
            for css_id, placeholder in (("#cc-number", CARD_NUMBER), ("#cc-csc", CARD_CVV)):
                result = await session.aexecute(
                    FillAction(id="", value=placeholder, selector=_frame_selector(css_id, "#pay")),
                    raise_on_failure=False,
                )
                assert result.success is False
                assert isinstance(result.exception, InsecurePageCredentialError)
                assert_no_secret(error_texts(result.exception), ALL_SECRETS)
                assert await session.window.page.frame_locator("#pay").locator(css_id).input_value() == ""

    assert leaks == []
    assert_no_secret(logs, ALL_SECRETS)


@pytest.mark.asyncio
async def test_card_not_filled_into_http_iframe_on_local_page() -> None:
    """A local http page (exempt itself) may not pass the card on to an http frame of a public host."""
    top = "http://127.0.0.1:8101/checkout"
    evil_frame = "http://evil.test/card"
    pages: dict[str, tuple[str, dict[str, str]] | str] = {
        top: f'<iframe id="pay" src="{evil_frame}" width="500" height="300"></iframe>',
        evil_frame: _CARD_INPUTS,
    }
    leaks: list[str] = []
    vault = _make_vault(top)

    async with NotteSession(headless=True, vault=vault) as session:
        await session.window.page.route("**/*", lambda route: _serve_pages(pages, leaks, route))
        _ = await session.window.page.goto(top, wait_until="load")
        result = await session.aexecute(
            FillAction(id="", value=CARD_NUMBER, selector=_frame_selector("#cc-number", "#pay")),
            raise_on_failure=False,
        )
        assert result.success is False
        assert isinstance(result.exception, InsecurePageCredentialError)
        assert result.exception.host == "evil.test"
        assert await session.window.page.frame_locator("#pay").locator("#cc-number").input_value() == ""
    assert leaks == []


@pytest.mark.asyncio
async def test_card_filled_into_https_payment_iframe_and_on_local_page() -> None:
    merchant = "https://shop.test/checkout"
    stripe = "https://js.stripe.test/card"
    local = "http://127.0.0.1:8101/checkout"
    pages: dict[str, tuple[str, dict[str, str]] | str] = {
        merchant: f'<iframe id="pay" src="{stripe}" width="500" height="300"></iframe>',
        stripe: _CARD_INPUTS,
        local: _CARD_INPUTS,
    }
    leaks: list[str] = []
    vault = _make_vault(merchant)

    async with NotteSession(headless=True, vault=vault) as session:
        await session.window.page.route("**/*", lambda route: _serve_pages(pages, leaks, route))
        _ = await session.window.page.goto(merchant, wait_until="load")
        ok = await session.aexecute(
            FillAction(id="", value=CARD_NUMBER, selector=_frame_selector("#cc-number", "#pay")),
            raise_on_failure=True,
        )
        assert ok.success
        frame_input = session.window.page.frame_locator("#pay").locator("#cc-number")
        assert await frame_input.input_value() == SECRET_CARD["card_number"]

        _ = await session.window.page.goto(local, wait_until="load")
        ok = await session.aexecute(
            FillAction(id="", value=CARD_CVV, selector=_page_selector("#cc-csc")), raise_on_failure=True
        )
        assert ok.success
        assert await session.window.page.locator("#cc-csc").input_value() == SECRET_CARD["card_cvv"]


@pytest.mark.asyncio
async def test_resolved_card_not_typed_after_navigation_to_http_page() -> None:
    """A card resolved on an https page is checked again right before typing, on the page it is typed into."""
    secure = "https://shop.test/checkout"
    insecure = "http://shop.test/checkout"
    pages: dict[str, tuple[str, dict[str, str]] | str] = {secure: _CARD_INPUTS, insecure: _CARD_INPUTS}
    leaks: list[str] = []
    vault = _make_vault(secure)

    async with NotteSession(headless=True, vault=vault) as session:
        await session.window.page.route("**/*", lambda route: _serve_pages(pages, leaks, route))
        _ = await session.window.page.goto(insecure, wait_until="load")
        _ = await session.aobserve()

        # resolved values, as `_action_with_vault` leaves them on the https page
        element_fill = FillAction(
            id="",
            value=ValueWithPlaceholder(SECRET_CARD["card_number"], placeholder_value=CARD_NUMBER, source_url=None),
            selector=_page_selector("#cc-number"),
        )
        result = await session.aexecute(element_fill, raise_on_failure=False)
        assert result.success is False
        assert isinstance(result.exception, InsecurePageCredentialError)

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
        assert isinstance(result.exception, InsecurePageCredentialError)

        assert await session.window.page.locator("#cc-number").input_value() == ""
        assert await session.window.page.locator("#cc-csc").input_value() == ""
    assert leaks == []
