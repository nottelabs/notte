"""A vault card value is typed only into an element whose own attributes name it as that card field.

The element's `autocomplete`, `name`, `id`, `aria-label` and `placeholder` count, each on its own: a word in its
classes, data attributes, current value or the markup inside it does not, nor words spread over two attributes. A
card holder or card number placeholder ('John Doe', '4242 4242 4242 4242') typed anywhere else is ordinary text and
is filled as written; a CVV or expiration placeholder typed anywhere else fails the action.
"""

import asyncio

import pytest
from notte_core.actions import FillAction
from notte_core.credentials import CARD_CVV, CARD_EXPIRATION, CARD_HOLDER_NAME, CARD_NUMBER
from notte_core.credentials.base import (
    CardCVVField,
    CardFullExpirationField,
    CardHolderField,
    CardNumberField,
    CredentialField,
    CreditCardDict,
    LocatorAttributes,
)
from notte_core.credentials.types import ValueWithPlaceholder
from notte_core.errors import CredentialFieldValidationError

from tests.mock.mock_vault import MockVault
from tests.mock.snapshot_factory import make_snapshot

URL = "https://shop.example.com/checkout"
SECRET_CARD: CreditCardDict = {
    "card_holder_name": "Canary Holder 31d7",
    "card_number": "4000 0566 5566 5556",
    "card_cvv": "Canary-CVV-5a0e",  # pragma: allowlist secret
    "card_full_expiration": "09/32",
}


def attrs(html: str, autocomplete: str | None = None) -> LocatorAttributes:
    return LocatorAttributes(type=None, autocomplete=autocomplete, outerHTML=html)


def matches(field: type[CredentialField], html: str, autocomplete: str | None = None) -> bool:
    return field(value="x").validate_element(attrs(html, autocomplete))


# Real card inputs: Stripe Elements, Shopify's card fields, and plain checkout forms with and without autocomplete
STRIPE_NUMBER = (
    '<input class="InputElement is-empty Input Input--empty" autocomplete="cc-number" autocorrect="off" '
    'spellcheck="false" type="text" name="cardnumber" data-elements-stable-field-name="cardNumber" '
    'inputmode="numeric" aria-label="Credit or debit card number" placeholder="1234 1234 1234 1234" '
    'aria-invalid="false" value="">'
)
STRIPE_CVC = (
    '<input class="InputElement" autocomplete="cc-csc" type="text" name="cvc" inputmode="numeric" '
    'aria-label="Credit or debit card CVC/CVV" placeholder="CVC" value="">'
)
STRIPE_EXP = (
    '<input class="InputElement" autocomplete="cc-exp" type="text" name="exp-date" inputmode="numeric" '
    'aria-label="Credit or debit card expiration date" placeholder="MM / YY" value="">'
)
CARD_INPUTS: list[tuple[type[CredentialField], str]] = [
    (CardNumberField, STRIPE_NUMBER),
    (CardCVVField, STRIPE_CVC),
    (CardFullExpirationField, STRIPE_EXP),
    (CardNumberField, '<input id="number" name="number" type="text" autocomplete="cc-number">'),
    (CardHolderField, '<input id="name" name="name" type="text" autocomplete="cc-name">'),
    (CardFullExpirationField, '<input id="expiry" name="expiry" type="text" autocomplete="cc-exp">'),
    (CardCVVField, '<input id="verification_value" name="verification_value" autocomplete="cc-csc">'),
    (CardNumberField, '<input autocomplete="billing cc-number">'),
    (CardNumberField, '<input name="card_number">'),
    (CardNumberField, '<input id="cardNumber">'),
    (CardNumberField, '<input name="cc-num">'),
    (CardNumberField, '<input name="ccnumber">'),
    (CardNumberField, '<input name="card-no">'),
    (CardNumberField, '<input id="CardNo">'),
    (CardNumberField, '<input type="tel" name="cardnumber" inputmode="numeric">'),
    (CardNumberField, '<input name="payment[card][number]">'),
    (CardNumberField, '<input name="f1" aria-label="Card number">'),
    (CardNumberField, '<input name="f1" placeholder="Credit card number">'),
    (CardNumberField, '<input name="encryptedCardNumber">'),
    (CardNumberField, '<input name="\uff23\uff41\uff52\uff44\uff2e\uff55\uff4d\uff42\uff45\uff52">'),  # full width
    (CardNumberField, '<input NAME="CARD_NUMBER">'),
    (CardHolderField, '<input name="cardholder">'),
    (CardHolderField, '<input name="card_holder_name">'),
    (CardHolderField, '<input name="cardHolderName">'),
    (CardHolderField, '<input id="cc-name">'),
    (CardHolderField, '<input placeholder="Name on card">'),
    (CardCVVField, '<input name="cvv">'),
    (CardCVVField, '<input name="CVV">'),
    (CardCVVField, '<input id="cvc2">'),
    (CardCVVField, '<input name="card_cvc">'),
    (CardCVVField, '<input name="cardCode">'),
    (CardCVVField, '<input name="card-security-code">'),
    (CardCVVField, '<input name="cc_csc">'),
    (CardCVVField, '<input placeholder="CVC">'),
    (CardFullExpirationField, '<input name="cc-exp">'),
    (CardFullExpirationField, '<input name="card_expiry">'),
    (CardFullExpirationField, '<input id="cardExpirationDate">'),
    (CardFullExpirationField, '<input name="f2" aria-label="Card expiration date (MM/YY)">'),
    (CardFullExpirationField, '<input name="card-mm-yy" placeholder="MM/YY">'),
    (CardFullExpirationField, '<input name="card-mm-yyyy">'),
    (CardFullExpirationField, '<input name="ccmmyy">'),
    (CardFullExpirationField, '<input name="f3" aria-label="Card expiry (month/year)">'),
    (CardHolderField, '<input name="full_name" autocomplete="section-card cc-name">'),
    (CardHolderField, '<input placeholder="Cardholder name (first and last)">'),
    (CardCVVField, '<input name="card_cvv" id="cvv-id">'),
    (CardCVVField, '<input name="card_verification_value">'),
    (CardCVVField, '<input name="f5" aria-label="Card security code">'),
    (CardFullExpirationField, '<input name="card-expiration" placeholder="MM/AA">'),
    (CardFullExpirationField, '<input name="card_exp" placeholder="MM / AAAA">'),
    (CardNumberField, '<input name="card_number" aria-label="Business credit card number">'),
    (CardCVVField, '<input name="f6" aria-label="Business debit card CVV">'),
    (CardHolderField, '<input name="cardholder_name" aria-label="Cardholder full name including middle name">'),
    (CardHolderField, '<input name="cardholderFullName">'),
    (CardHolderField, '<input name="f8" aria-label="Full name on card">'),
    (CardCVVField, '<input name="card-code-input">'),
    (CardCVVField, '<input id="cardCode_2">'),
    (CardNumberField, '<input name="card_number" id="card-number-id">'),
    (CardFullExpirationField, '<input name="cc-exp" id="field_id">'),
    (CardHolderField, '<input name="cc_name" aria-label="Name on card (first and last name)">'),
]


@pytest.mark.parametrize(("field", "html"), CARD_INPUTS)
def test_card_inputs_match_their_field(field: type[CredentialField], html: str) -> None:
    assert matches(field, html)


def test_autocomplete_read_by_the_browser_matches_without_markup() -> None:
    for field, token in [
        (CardHolderField, "cc-name"),
        (CardNumberField, "cc-number"),
        (CardCVVField, "cc-csc"),
        (CardFullExpirationField, "cc-exp"),
    ]:
        assert field(value="x").validate_element(LocatorAttributes(type="text", autocomplete=token, outerHTML=None))
        assert field(value="x").validate_element(
            LocatorAttributes(type="text", autocomplete=f"section-pay shipping {token.upper()}", outerHTML=None)
        )


# Inputs that are not that card field: a word in the markup, in another attribute or in another kind of card
NON_CARD_INPUTS: list[tuple[type[CredentialField], str]] = [
    (CardNumberField, '<input name="phone_number" type="tel">'),
    (CardNumberField, '<input name="order_number">'),
    (CardNumberField, '<input type="number" name="quantity">'),
    (CardNumberField, '<input placeholder="Enter a number">'),
    (CardNumberField, '<input class="number-input">'),
    (CardNumberField, '<input name="account_number">'),
    (CardNumberField, '<input name="acc_number">'),
    (CardNumberField, '<input name="phoneNumber" data-card="cc-number">'),
    (CardNumberField, '<input name="gift_card_number">'),
    (CardNumberField, '<input name="giftcardnumber">'),
    (CardNumberField, '<input name="loyalty-card-number">'),
    (CardNumberField, '<input name="id_card_number">'),
    (CardNumberField, '<input name="f4" aria-label="ID card number">'),
    (CardNumberField, '<input name="idCardNumber">'),
    (CardNumberField, '<input name="membership_card_no">'),
    (CardNumberField, '<input id="card-search" name="phone_number">'),
    (CardNumberField, '<input name="code" value="card number">'),
    (CardNumberField, '<input name="code" title="x" class="card number">'),
    (CardNumberField, '<div class="field"><label>Card number</label><input name="cardnumber"></div>'),
    (CardNumberField, '<select name="country"><option id="cardnumber">x</option></select>'),
    (CardHolderField, '<input autocomplete="name">'),
    (CardHolderField, '<input autocomplete="name" name="full_name" placeholder="John Doe">'),
    (CardHolderField, '<input name="company_name">'),
    (CardHolderField, '<input name="first_name" value="Riccardo">'),
    (CardHolderField, '<input name="gift_card_name">'),
    (CardHolderField, '<input name="policy_holder_name">'),
    (CardCVVField, '<input data-region="csc-west" name="region">'),
    (CardCVVField, '<input class="cvc-wrapper" name="zip">'),
    (CardCVVField, '<input name="verification-code" autocomplete="one-time-code">'),
    (CardCVVField, '<input name="security_code">'),
    (CardCVVField, '<input name="security-code">'),
    (CardCVVField, '<input id="csc-west">'),
    (CardCVVField, '<input name="gift_card_code">'),
    (CardFullExpirationField, '<input name="expiration-date">'),
    (CardFullExpirationField, '<input name="passport_expiry">'),
    (CardFullExpirationField, '<input name="id_card_expiration">'),
    (CardFullExpirationField, '<input name="expiry" class="card-exp">'),
    (CardFullExpirationField, '<input autocomplete="cc-exp-month">'),
    (CardFullExpirationField, '<input name="cc-exp-month">'),
    (CardFullExpirationField, '<input name="card_exp_year">'),
    (CardFullExpirationField, '<input name="card-mm">'),
    (CardFullExpirationField, '<input id="cc-yy">'),
    (CardHolderField, '<input autocomplete="cc-given-name">'),
    (CardHolderField, '<input name="card_first_name">'),
    (CardHolderField, '<input name="cardholder-last-name">'),
    (CardHolderField, '<input name="full_name" autocomplete="section-card name">'),
    (CardNumberField, '<input name="phone" autocomplete="section-cc tel">'),
    (CardCVVField, '<input name="gift_card_cvv" placeholder="CVV">'),
    (CardCVVField, '<input name="card_zip_code" aria-label="Credit card ZIP code">'),
    (CardCVVField, '<input name="card_postal_code">'),
    (CardCVVField, '<input name="card_pin_code">'),
    (CardCVVField, '<input name="f7" aria-label="Card security password">'),
    (CardCVVField, '<input name="card_security_password" placeholder="CVV">'),
    (CardCVVField, '<input name="discount_card_code">'),
    (CardFullExpirationField, '<input name="card_exp_month" placeholder="MM">'),
    (CardFullExpirationField, '<input name="card-expiration" placeholder="AA">'),
    (CardNumberField, '<input name="business_card_number">'),
    (CardNumberField, '<input name="card_verification_number">'),
    (CardNumberField, '<input name="card_pin_number">'),
    (CardHolderField, '<input name="card_middle_name">'),
    (CardHolderField, '<input name="f9" aria-label="Cardholder full middle name">'),
    (CardCVVField, '<input name="card">'),
    (CardCVVField, '<input name="card-input">'),
    (CardCVVField, '<input name="card_access_code">'),
    (CardNumberField, '<input name="loyalty_card_number" aria-label="Card number">'),
    (CardFullExpirationField, '<input name="card_exp_month" aria-label="Card expiration date">'),
    (CardHolderField, '<input name="card_first_name" placeholder="Name on card">'),
]


@pytest.mark.parametrize(("field", "html"), NON_CARD_INPUTS)
def test_other_inputs_do_not_match(field: type[CredentialField], html: str) -> None:
    assert not matches(field, html)


def test_another_fields_autocomplete_is_no_card_field() -> None:
    assert not CardHolderField(value="x").validate_element(
        LocatorAttributes(type="text", autocomplete="name", outerHTML=None)
    )
    assert not CardNumberField(value="x").validate_element(
        LocatorAttributes(type="number", autocomplete="tel", outerHTML=None)
    )


def _card_vault() -> MockVault:
    vault = MockVault()
    vault._card = SECRET_CARD  # pyright: ignore[reportPrivateUsage]
    return vault


def _fill(value: str, html: str) -> FillAction:
    action = FillAction(id="I1", value=value)
    updated = asyncio.run(_card_vault().replace_credentials(action, attrs(html), make_snapshot(URL)))
    assert isinstance(updated, FillAction)
    return updated


@pytest.mark.parametrize(
    ("value", "html"),
    [
        (CARD_HOLDER_NAME, '<input autocomplete="name" name="full_name">'),
        (CARD_NUMBER, '<input name="phone_number" type="tel">'),
        (CARD_NUMBER, '<input type="number" name="order_number">'),
        (CARD_NUMBER, '<input name="gift_card_number">'),
    ],
)
def test_plain_text_placeholder_outside_its_card_field_is_typed_as_written(value: str, html: str) -> None:
    updated = _fill(value, html)
    assert not isinstance(updated.value, ValueWithPlaceholder)
    assert updated.value == value


@pytest.mark.parametrize(
    ("value", "html"),
    [
        (CARD_CVV, '<input name="verification-code" autocomplete="one-time-code">'),
        (CARD_CVV, '<input class="cvc-wrapper" name="zip">'),
        (CARD_EXPIRATION, '<input name="passport_expiry">'),
    ],
)
def test_secret_placeholder_outside_its_card_field_fails(value: str, html: str) -> None:
    with pytest.raises(CredentialFieldValidationError):
        _ = _fill(value, html)


@pytest.mark.parametrize(
    ("value", "html", "secret"),
    [
        (CARD_HOLDER_NAME, '<input name="cardholder">', SECRET_CARD["card_holder_name"]),
        (CARD_NUMBER, STRIPE_NUMBER, SECRET_CARD["card_number"]),
        (CARD_CVV, STRIPE_CVC, SECRET_CARD["card_cvv"]),
        (CARD_EXPIRATION, STRIPE_EXP, SECRET_CARD["card_full_expiration"]),
    ],
)
def test_card_placeholder_in_its_card_field_is_replaced(value: str, html: str, secret: str) -> None:
    updated = _fill(value, html)
    assert isinstance(updated.value, ValueWithPlaceholder)
    assert updated.value.get_secret_value() == secret


def test_long_attribute_values_are_matched_in_linear_time() -> None:
    long_name = "card" * 50_000 + "number"
    assert CardNumberField(value="x").validate_element(attrs(f'<input name="{long_name}">'))
    assert not CardNumberField(value="x").validate_element(attrs(f'<input name="{"x" * 200_000}number">'))
