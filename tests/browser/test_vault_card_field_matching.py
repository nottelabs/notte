"""In a real page, the vault's card goes into the card form only, not into contact or sign-in fields beside it."""

import pytest
from notte_browser.session import NotteSession
from notte_core.credentials import CARD_CVV, CARD_EXPIRATION, CARD_HOLDER_NAME, CARD_NUMBER
from notte_core.credentials.base import CreditCardDict
from notte_core.errors import CredentialFieldValidationError

from tests.mock.mock_vault import MockVault
from tests.mock.web_page import serve_page

SECRET_CARD: CreditCardDict = {
    "card_holder_name": "Canary Holder 77b1",
    "card_number": "4000 0566 5566 5556",
    "card_cvv": "Canary-CVV-c3e9",  # pragma: allowlist secret
    "card_full_expiration": "11/33",
}
PAGE = """
<html><body>
<form id="contact" class="card number cvc-wrapper" data-region="csc-west">
    <input id="contact-name" name="full_name" autocomplete="name" type="text" />
    <input id="phone" name="phone_number" type="tel" />
    <input id="quantity" name="quantity" type="number" />
    <input id="otp" name="verification-code" autocomplete="one-time-code" type="text" />
</form>
<form id="payment">
    <input id="holder" type="text" placeholder="Name on card" />
    <input id="number" name="cardnumber" type="tel" inputmode="numeric" />
    <input id="cvc" name="cvc" type="text" />
    <input id="exp" name="exp-date" aria-label="Card expiration date" type="text" />
</form>
</body></html>
"""


@pytest.mark.asyncio
async def test_card_goes_into_the_card_form_only() -> None:
    vault = MockVault()
    vault._card = SECRET_CARD  # pyright: ignore[reportPrivateUsage]
    async with NotteSession(headless=True, vault=vault) as session:
        await serve_page(session.window.page, PAGE)
        page = session.window.page

        # Sample text that happens to be a card placeholder is typed as written outside the card form.
        for selector, value in {"#contact-name": CARD_HOLDER_NAME, "#phone": CARD_NUMBER}.items():
            result = await session.aexecute(type="fill", selector=selector, value=value, raise_on_failure=True)
            assert result.success
            assert await page.input_value(selector) == value

        # A secret card placeholder outside the card form fails, and nothing is typed.
        result = await session.aexecute(type="fill", selector="#otp", value=CARD_CVV, raise_on_failure=False)
        assert not result.success
        assert isinstance(result.exception, CredentialFieldValidationError)
        assert await page.input_value("#otp") == ""

        # The card form's fields, named by their own attributes, get the vault's card.
        fills = {
            "#holder": (CARD_HOLDER_NAME, SECRET_CARD["card_holder_name"]),
            "#number": (CARD_NUMBER, SECRET_CARD["card_number"]),
            "#cvc": (CARD_CVV, SECRET_CARD["card_cvv"]),
            "#exp": (CARD_EXPIRATION, SECRET_CARD["card_full_expiration"]),
        }
        for selector, (value, secret) in fills.items():
            result = await session.aexecute(type="fill", selector=selector, value=value, raise_on_failure=True)
            assert result.success
            assert await page.input_value(selector) == secret
