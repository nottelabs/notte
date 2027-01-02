"""A form fill resolves a vault placeholder only under a key of that credential's kind.

A `FormFillAction` names each field by its key and the form filler finds the element from that key alone, so the
key is what says which field a value goes into. A password under `first_name`, or a card number under `company`,
would be typed into a visible field of another kind. The check runs in `BaseVault.replace_credentials`, before the
vault is queried, like the element check of a single fill.
"""

import asyncio
from typing import get_args

import pytest
from notte_core.actions import FormFillAction
from notte_core.credentials import (
    CARD_CVV,
    CARD_EXPIRATION,
    CARD_HOLDER_NAME,
    CARD_NUMBER,
    EMAIL,
    MFA,
    PASSWORD,
    USERNAME,
)
from notte_core.credentials.base import (
    FORM_FILL_CREDENTIAL_KEYS,
    PLAIN_TEXT_PLACEHOLDER_FIELDS,
    CredentialField,
    CredentialsDict,
    CreditCardDict,
    LocatorAttributes,
)
from notte_core.credentials.types import ValueWithPlaceholder
from notte_core.errors import CredentialFieldValidationError, FormFillCredentialKeyError

from tests.mock.mock_vault import MockVault
from tests.mock.snapshot_factory import make_snapshot

PAGE = "https://example.com/profile"
SECRET_LOGIN: CredentialsDict = {
    "email": "form-key-canary@example.net",
    "username": "form-key-canary-user",
    "password": "Form-Key-Canary-Pw-4e1d",  # pragma: allowlist secret
    "mfa_secret": "JBSWY3DPEHPK3PXP",  # pragma: allowlist secret
}
SECRET_CARD: CreditCardDict = {
    "card_holder_name": "Form Key Canary Holder",
    "card_number": "4000 0035 6000 0008",
    "card_cvv": "582",  # pragma: allowlist secret
    "card_full_expiration": "07/32",
}
SECRETS = (*(v for k, v in SECRET_LOGIN.items() if k != "mfa_secret"), *SECRET_CARD.values())
NO_ELEMENT = LocatorAttributes(type=None, autocomplete=None, outerHTML=None)

FORM_KEYS: tuple[str, ...] = tuple(get_args(get_args(FormFillAction.model_fields["value"].annotation)[0]))
PLACEHOLDERS = {
    EMAIL: "email",
    USERNAME: "username",
    PASSWORD: "password",  # pragma: allowlist secret
    MFA: "mfa_secret",
    CARD_HOLDER_NAME: "card_holder_name",
    CARD_NUMBER: "card_number",
    CARD_CVV: "card_cvv",
    CARD_EXPIRATION: "card_full_expiration",
}


class CountingVault(MockVault):
    def __init__(self) -> None:
        super().__init__({PAGE: dict(SECRET_LOGIN)})  # pyright: ignore[reportArgumentType]
        self._card = dict(SECRET_CARD)  # pyright: ignore[reportAttributeAccessIssue]
        self.lookups: int = 0

    async def get_credit_card_async(self) -> CreditCardDict:
        self.lookups += 1
        return await super().get_credit_card_async()

    async def _get_credentials_impl(self, url: str) -> CredentialsDict | None:
        self.lookups += 1
        return await super()._get_credentials_impl(url)


def _replace(vault: CountingVault, value: dict[str, str]) -> FormFillAction:
    action = FormFillAction.model_construct(type="form_fill", value=dict(value))
    replaced = asyncio.run(vault.replace_credentials(action, NO_ELEMENT, make_snapshot(PAGE)))
    assert isinstance(replaced, FormFillAction)
    return replaced


def _cred_class(placeholder: str) -> type[CredentialField]:
    cred_class = CredentialField.from_placeholder(placeholder)
    assert cred_class is not None
    return cred_class


def _assert_no_secret(error: Exception) -> None:
    assert isinstance(error, CredentialFieldValidationError)
    for message in (error.dev_message, error.agent_message, error.user_message):
        for secret in SECRETS:
            assert secret not in message


def test_every_credential_kind_has_form_fill_keys() -> None:
    """A new credential kind must say which form fill keys it may go under; listed keys must exist."""
    assert set(FORM_FILL_CREDENTIAL_KEYS) == set(CredentialField.registry.values())
    for keys in FORM_FILL_CREDENTIAL_KEYS.values():
        assert keys
        assert keys <= set(FORM_KEYS)


MISMATCHES = [
    (placeholder, key)
    for placeholder in PLACEHOLDERS
    for key in FORM_KEYS
    if key not in FORM_FILL_CREDENTIAL_KEYS[_cred_class(placeholder)]
]


@pytest.mark.parametrize(("placeholder", "key"), MISMATCHES)
def test_placeholder_under_another_kind_of_key_is_never_resolved(placeholder: str, key: str) -> None:
    vault = CountingVault()
    cred_class = _cred_class(placeholder)
    if cred_class in PLAIN_TEXT_PLACEHOLDER_FIELDS:
        # 'John Doe' as a full name, '4242 4242 4242 4242' as a phone: the ordinary text, never the card
        replaced = _replace(vault, {key: placeholder})
        assert replaced.value[key] == placeholder  # pyright: ignore[reportArgumentType]
        assert not isinstance(replaced.value[key], ValueWithPlaceholder)  # pyright: ignore[reportArgumentType]
    else:
        with pytest.raises(FormFillCredentialKeyError) as error:
            _ = _replace(vault, {key: placeholder})
        _assert_no_secret(error.value)
        assert repr(key) in error.value.dev_message
    assert vault.lookups == 0


def test_reported_form_fill_resolves_nothing() -> None:
    """A password under `first_name`, a card number under `company` and a CVV under `email`."""
    vault = CountingVault()
    with pytest.raises(FormFillCredentialKeyError) as error:
        _ = _replace(vault, {"company": CARD_NUMBER, "first_name": PASSWORD, "email": CARD_CVV})
    _assert_no_secret(error.value)
    assert vault.lookups == 0


@pytest.mark.parametrize("placeholder", [f"  {PASSWORD} ", f"\t{CARD_CVV}\n", f" {MFA}"])
def test_padded_placeholder_under_another_kind_of_key_is_refused(placeholder: str) -> None:
    vault = CountingVault()
    with pytest.raises(FormFillCredentialKeyError):
        _ = _replace(vault, {"first_name": placeholder})
    assert vault.lookups == 0


@pytest.mark.parametrize("key", ["password ", "PASSWORD", "Current_Password", "cc-number", "first_name\u200b", ""])
def test_unknown_key_is_refused(key: str) -> None:
    """A key no form field has (another case, separator or an invisible character) resolves nothing."""
    vault = CountingVault()
    with pytest.raises(FormFillCredentialKeyError):
        _ = _replace(vault, {key: PASSWORD})
    assert vault.lookups == 0


MATCHES = [
    (placeholder, key)
    for placeholder in PLACEHOLDERS
    for key in sorted(FORM_FILL_CREDENTIAL_KEYS[_cred_class(placeholder)])
]


@pytest.mark.parametrize(("placeholder", "key"), MATCHES)
def test_placeholder_under_its_own_kind_of_key_is_resolved(placeholder: str, key: str) -> None:
    vault = CountingVault()
    replaced = _replace(vault, {key: placeholder})
    value = replaced.value[key]  # pyright: ignore[reportArgumentType]
    assert isinstance(value, ValueWithPlaceholder)
    assert value.placeholder_value == placeholder
    alias = PLACEHOLDERS[placeholder]
    if alias == "mfa_secret":
        assert value.get_secret_value().isdigit()
    elif alias in SECRET_CARD:
        assert value.get_secret_value() == SECRET_CARD[alias]  # pyright: ignore[reportUnknownArgumentType]
    else:
        assert value.get_secret_value() == SECRET_LOGIN[alias]  # pyright: ignore[reportUnknownArgumentType]


def test_password_alias_key_resolves() -> None:
    """`password` is normalized to `current_password` by the action and resolves there."""
    vault = CountingVault()
    action = FormFillAction(value={"email": EMAIL, "password": PASSWORD})
    replaced = asyncio.run(vault.replace_credentials(action, NO_ELEMENT, make_snapshot(PAGE)))
    assert isinstance(replaced, FormFillAction)
    value = replaced.value["current_password"]
    assert isinstance(value, ValueWithPlaceholder)
    assert value.get_secret_value() == SECRET_LOGIN["password"]


def test_ordinary_values_under_any_key_are_untouched() -> None:
    vault = CountingVault()
    replaced = _replace(vault, {"first_name": "Johnny", "company": "Acme mycoolpassword Corp"})
    assert replaced.value == {"first_name": "Johnny", "company": "Acme mycoolpassword Corp"}
    assert vault.lookups == 0


@pytest.mark.parametrize("element_type", ["password", "PASSWORD", "Password"])
def test_password_field_accepts_its_type_in_any_case(element_type: str) -> None:
    attrs = LocatorAttributes(type=element_type, autocomplete=None, outerHTML=None)
    assert _cred_class(PASSWORD)(value=PASSWORD).validate_element(attrs)


# a padded value or a non-ASCII lookalike (the long s, U+017F) renders a text input
@pytest.mark.parametrize(
    "element_type",
    [None, "", "text", "passwords", "pass word", " password ", "password\t", "pa\u017fsword", "PA\u017fSWORD"],
)
def test_password_field_refuses_other_types(element_type: str | None) -> None:
    attrs = LocatorAttributes(type=element_type, autocomplete=None, outerHTML=None)
    assert not _cred_class(PASSWORD)(value=PASSWORD).validate_element(attrs)


_EXP_DATE_INPUT = '<input type="text" name="exp-date">'


@pytest.mark.parametrize(
    ("placeholder", "outer_html", "labels"),
    [
        (CARD_EXPIRATION, _EXP_DATE_INPUT, ("Card expiration date",)),
        (CARD_EXPIRATION, _EXP_DATE_INPUT, ("Shipping", "Credit card expiry (MM/YY)")),
        (CARD_NUMBER, '<input type="text" name="number">', ("Card number",)),
        (CARD_CVV, '<input type="text" name="code">', ("Card security code",)),
    ],
)
def test_card_field_is_named_by_its_label(placeholder: str, outer_html: str, labels: tuple[str, ...]) -> None:
    attrs = LocatorAttributes(type="text", autocomplete=None, outerHTML=outer_html, labels=labels)
    assert _cred_class(placeholder)(value=placeholder).validate_element(attrs)


@pytest.mark.parametrize(
    ("placeholder", "outer_html", "labels"),
    [
        # no label: the input's own name says no card
        (CARD_EXPIRATION, _EXP_DATE_INPUT, ()),
        # a label of another kind of field, card or not
        (CARD_EXPIRATION, _EXP_DATE_INPUT, ("Passport expiration date",)),
        (CARD_NUMBER, '<input type="text" name="number">', ("Gift card number",)),
        # another kind of card in the input's own name, whatever its label says
        (CARD_NUMBER, '<input type="text" name="gift_card_number">', ("Card number",)),
        # only part of the field
        (CARD_EXPIRATION, '<input type="text" name="exp">', ("Card expiration month",)),
        # words spread over two labels do not count
        (CARD_NUMBER, '<input type="text" name="field-7">', ("Card", "Number")),
    ],
)
def test_card_field_label_of_another_field_is_refused(
    placeholder: str, outer_html: str, labels: tuple[str, ...]
) -> None:
    attrs = LocatorAttributes(type="text", autocomplete=None, outerHTML=outer_html, labels=labels)
    assert not _cred_class(placeholder)(value=placeholder).validate_element(attrs)


@pytest.mark.parametrize(
    "value",
    [
        {"email": EMAIL, "first_name": PASSWORD},
        {"cc_number": CARD_NUMBER, "company": CARD_CVV},
        {"current_password": PASSWORD, "totp": MFA, "phone": CARD_NUMBER, "last_name": MFA},
    ],
)
def test_a_mismatched_key_resolves_no_other_key_first(value: dict[str, str]) -> None:
    """Keys are all checked before any value is resolved, so the caller's action keeps every placeholder."""
    vault = CountingVault()
    original = dict(value)
    action = FormFillAction.model_construct(type="form_fill", value=value)
    with pytest.raises(FormFillCredentialKeyError):
        _ = asyncio.run(vault.replace_credentials(action, NO_ELEMENT, make_snapshot(PAGE)))
    assert vault.lookups == 0
    assert action.value == original
    assert not any(isinstance(v, ValueWithPlaceholder) for v in action.value.values())
