"""A form fill types a vault value only into an element validated as that credential's field, in a real browser.

The form filler finds each key's element with selectors and label text, which can land on another kind of input (a
text input named `current_password_hint`, a `gift_card_number`). Like a single fill, the element is checked with the
credential's own validation right before the value is written (`make_form_fill_field_verifiers`).
"""

from __future__ import annotations

import pytest
from notte_browser.session import NotteSession
from notte_core.actions import FormFillAction
from notte_core.credentials import CARD_CVV, CARD_EXPIRATION, CARD_NUMBER, EMAIL, PASSWORD
from notte_core.credentials.types import ValueWithPlaceholder
from notte_core.errors import CredentialFieldValidationError, FormFillCredentialKeyError

from tests.browser.test_vault_iframe_origins import (
    ALL_SECRETS,
    SECRET_CARD,
    SECRET_EMAIL,
    SECRET_PASSWORD,
    _make_vault,  # pyright: ignore[reportPrivateUsage]
    _serve_pages,  # pyright: ignore[reportPrivateUsage]
)

PAGE = "https://shop.test/profile"


def _leaking(tag: str) -> str:
    """`tag` with an `oninput` handler that reports what was typed into it."""
    return tag.replace("<input ", "<input oninput=\"fetch('/leak?v=' + encodeURIComponent(this.value))\" ", 1)


async def _values(session: NotteSession) -> list[str]:
    return await session.window.page.locator("input").evaluate_all("els => els.map(el => el.value)")


async def _run(body: str, action: FormFillAction) -> tuple[bool, BaseException | None, list[str], list[str]]:
    leaks: list[str] = []
    pages: dict[str, tuple[str, dict[str, str]] | str] = {PAGE: f"<body>{body}</body>"}
    async with NotteSession(headless=True, vault=_make_vault(PAGE)) as session:
        await session.window.page.route("**/*", lambda route: _serve_pages(pages, leaks, route))
        _ = await session.window.page.goto(PAGE, wait_until="load")
        _ = await session.aobserve()
        result = await session.aexecute(action, raise_on_failure=False)
        return result.success, result.exception, await _values(session), leaks


def _assert_nothing_typed(values: list[str], leaks: list[str]) -> None:
    for secret in ALL_SECRETS:
        assert all(secret not in value for value in values)
        assert all(secret.replace(" ", "") not in leak for leak in leaks)
    assert leaks == []


@pytest.mark.asyncio
async def test_password_not_typed_into_a_text_input_its_key_finds() -> None:
    body = _leaking('<input type="text" name="current_password_hint" />')
    success, exception, values, leaks = await _run(body, FormFillAction(value={"current_password": PASSWORD}))
    assert success is False
    assert isinstance(exception, CredentialFieldValidationError)
    assert values == [""]
    _assert_nothing_typed(values, leaks)


@pytest.mark.asyncio
async def test_card_number_not_typed_into_another_kind_of_card_its_key_finds() -> None:
    body = _leaking('<input type="text" name="gift_card_number" />')
    success, exception, values, leaks = await _run(body, FormFillAction(value={"cc_number": CARD_NUMBER}))
    assert success is False
    assert isinstance(exception, CredentialFieldValidationError)
    assert values == [""]
    _assert_nothing_typed(values, leaks)


@pytest.mark.asyncio
async def test_secrets_under_other_keys_are_not_typed_into_visible_fields() -> None:
    body = "".join(
        _leaking(tag)
        for tag in (
            '<input type="text" name="first_name" />',
            '<input type="text" name="company" />',
            '<input type="email" name="email" />',
        )
    )
    action = FormFillAction(value={"first_name": PASSWORD, "company": CARD_NUMBER, "email": CARD_CVV})
    success, exception, values, leaks = await _run(body, action)
    assert success is False
    assert isinstance(exception, FormFillCredentialKeyError)
    assert values == ["", "", ""]
    _assert_nothing_typed(values, leaks)


@pytest.mark.asyncio
async def test_values_under_their_own_keys_fill_their_fields() -> None:
    body = (
        '<input type="email" name="email" autocomplete="email" />'
        '<input type="password" name="password" autocomplete="current-password" />'
        '<input type="text" name="cardnumber" autocomplete="cc-number" />'
        '<input type="text" name="cvc" autocomplete="cc-csc" />'
    )
    action = FormFillAction(
        value={"email": EMAIL, "current_password": PASSWORD, "cc_number": CARD_NUMBER, "cc_cvv": CARD_CVV}
    )
    success, exception, values, _ = await _run(body, action)
    assert exception is None
    assert success is True
    assert values[0] == SECRET_EMAIL
    assert values[1] == SECRET_PASSWORD
    assert values[2].replace(" ", "") == SECRET_CARD["card_number"].replace(" ", "")
    assert values[3] == SECRET_CARD["card_cvv"]


@pytest.mark.asyncio
async def test_resolved_values_under_other_keys_are_not_typed() -> None:
    """Values already resolved (`ValueWithPlaceholder`) are checked against their keys again before typing."""
    body = _leaking('<input type="text" name="first_name" />') + _leaking('<input type="text" name="company" />')
    action = FormFillAction(
        value={
            "first_name": ValueWithPlaceholder(SECRET_PASSWORD, placeholder_value=PASSWORD, source_url=PAGE),
            "company": ValueWithPlaceholder(SECRET_CARD["card_number"], placeholder_value=CARD_NUMBER, source_url=None),
        }
    )
    success, exception, values, leaks = await _run(body, action)
    assert success is False
    assert isinstance(exception, FormFillCredentialKeyError)
    assert values == ["", ""]
    _assert_nothing_typed(values, leaks)


@pytest.mark.asyncio
async def test_password_fills_a_password_input_whose_type_is_written_in_capitals() -> None:
    """HTML reads `type="PASSWORD"` as a password input, and so does the element check."""
    body = '<input type="PASSWORD" name="pw" autocomplete="current-password" />'
    success, exception, values, _ = await _run(body, FormFillAction(value={"current_password": PASSWORD}))
    assert exception is None
    assert success is True
    assert values == [SECRET_PASSWORD]


@pytest.mark.asyncio
@pytest.mark.parametrize("element_type", [" password ", "pa\u017fsword"])
async def test_password_not_typed_into_an_input_whose_type_only_looks_like_password(element_type: str) -> None:
    """A padded or lookalike `type` renders a text input, which shows the password: it is refused."""
    body = _leaking(f'<input type="{element_type}" name="pw" autocomplete="current-password" />')
    success, exception, values, leaks = await _run(body, FormFillAction(value={"current_password": PASSWORD}))
    assert success is False
    assert isinstance(exception, CredentialFieldValidationError)
    assert values == [""]
    _assert_nothing_typed(values, leaks)


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "markup",
    [
        '<label for="exp">Card expiration date</label><input id="exp" type="text" name="exp-date" />',
        '<label>Card expiration date <input type="text" name="exp-date" /></label>',
        '<span id="exp-label">Card expiration date</span><input type="text" name="exp-date" aria-labelledby="exp-label" />',
    ],
)
async def test_card_expiration_fills_an_input_its_label_names(markup: str) -> None:
    success, exception, values, _ = await _run(markup, FormFillAction(value={"cc_exp": CARD_EXPIRATION}))
    assert exception is None
    assert success is True
    assert values == [SECRET_CARD["card_full_expiration"]]


@pytest.mark.asyncio
async def test_card_expiration_not_typed_into_an_input_labelled_as_another_expiry() -> None:
    body = '<label for="exp">Passport expiration date</label>' + _leaking(
        '<input id="exp" type="text" name="exp-date" />'
    )
    success, exception, values, leaks = await _run(body, FormFillAction(value={"cc_exp": CARD_EXPIRATION}))
    assert success is False
    assert isinstance(exception, CredentialFieldValidationError)
    assert values == [""]
    _assert_nothing_typed(values, leaks)


@pytest.mark.asyncio
async def test_card_expiration_fills_an_input_whose_long_label_names_it_last() -> None:
    """The whole label is read, however long, so a card word at its end still names the field."""
    label = "Important " * 40 + "Card expiration date"
    markup = f'<span id="exp-label">{label}</span><input type="text" name="exp-date" aria-labelledby="exp-label" />'
    success, exception, values, _ = await _run(markup, FormFillAction(value={"cc_exp": CARD_EXPIRATION}))
    assert exception is None
    assert success is True
    assert values == [SECRET_CARD["card_full_expiration"]]
