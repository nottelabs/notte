"""No vault value (login or card) is filled into a plain-http page or a plain-http frame.

Card fields are vault-global and may be filled in cross-origin payment iframes, but like login credentials they are
only typed into documents served over https (or over http from localhost, a loopback address or a literal IP
address), so a network observer never reads them. The check runs in `BaseVault.replace_credentials`, the shared
path every vault backend goes through, before the vault is queried.
"""

import asyncio

import pytest
from notte_core.actions import FillAction, FormFillAction
from notte_core.credentials import CARD_CVV, CARD_EXPIRATION, CARD_HOLDER_NAME, CARD_NUMBER, PASSWORD
from notte_core.credentials.base import (
    CreditCardDict,
    LocatorAttributes,
    validate_credential_transport,
)
from notte_core.credentials.types import ValueWithPlaceholder
from notte_core.errors import (
    CredentialReplacementError,
    CrossOriginCredentialError,
    InsecurePageCredentialError,
    NonWebCredentialPageError,
)

from tests.mock.mock_vault import MockVault
from tests.mock.snapshot_factory import make_snapshot

SECRET_CARD: CreditCardDict = {
    "card_holder_name": "Transport Canary Holder",
    "card_number": "4000 0027 6000 3184",
    "card_cvv": "731",  # pragma: allowlist secret
    "card_full_expiration": "04/33",
}
SECRET_PASSWORD = "Transport-Canary-Pw-77c1"  # pragma: allowlist secret

CARD_ATTRS: dict[str, LocatorAttributes] = {
    CARD_HOLDER_NAME: LocatorAttributes(type="text", autocomplete="cc-name", outerHTML=None),
    CARD_NUMBER: LocatorAttributes(type="text", autocomplete="cc-number", outerHTML=None),
    CARD_CVV: LocatorAttributes(type="text", autocomplete="cc-csc", outerHTML=None),
    CARD_EXPIRATION: LocatorAttributes(type="text", autocomplete="cc-exp", outerHTML=None),
}
CARD_PLACEHOLDERS = list(CARD_ATTRS)


class CardVault(MockVault):
    """Holds one card (and one login for every URL) and counts card and login lookups."""

    def __init__(self) -> None:
        super().__init__()
        self._card = dict(SECRET_CARD)  # pyright: ignore[reportAttributeAccessIssue]
        self.card_lookups: int = 0
        self.login_lookups: int = 0

    async def get_credit_card_async(self) -> CreditCardDict:
        self.card_lookups += 1
        return await super().get_credit_card_async()

    async def _get_credentials_impl(self, url: str):
        self.login_lookups += 1
        return {"email": "transport@example.net", "password": SECRET_PASSWORD}


def _attrs(placeholder: str, frame_origins: tuple[str, ...] = ()) -> LocatorAttributes:
    return CARD_ATTRS[placeholder].model_copy(update={"frame_origins": frame_origins})


def _fill(vault: CardVault, value: str, url: str, attrs: LocatorAttributes) -> FillAction:
    action = FillAction(id="I1", value=value)
    replaced = asyncio.run(vault.replace_credentials(action, attrs, make_snapshot(url)))
    assert isinstance(replaced, FillAction)
    return replaced


def _assert_no_card(error: InsecurePageCredentialError) -> None:
    for message in (error.dev_message, error.agent_message, error.user_message):
        assert "isn't https" in message
        for secret in SECRET_CARD.values():
            assert secret not in message
        assert "/checkout" not in message


@pytest.mark.parametrize("placeholder", CARD_PLACEHOLDERS)
@pytest.mark.parametrize(
    "url",
    ["http://shop.example.com/checkout", "HTTP://Shop.Example.COM/checkout", "http://shop.intranet:8080/checkout"],
)
def test_card_fields_refused_on_http_page(placeholder: str, url: str) -> None:
    vault = CardVault()
    with pytest.raises(InsecurePageCredentialError) as exc_info:
        _ = _fill(vault, placeholder, url, _attrs(placeholder))
    # refused before the vault is queried
    assert vault.card_lookups == 0
    assert isinstance(exc_info.value, CredentialReplacementError)
    assert exc_info.value.in_iframe is False
    _assert_no_card(exc_info.value)


@pytest.mark.parametrize("placeholder", CARD_PLACEHOLDERS)
@pytest.mark.parametrize(
    "top_url",
    # an https page cannot load an http frame (mixed content); an http page on a local host can
    ["http://localhost:3000/checkout", "http://127.0.0.1:8101/checkout", "https://shop.example.com/checkout"],
)
@pytest.mark.parametrize("frame", ["http://evil.test", "http://evil.test:8080", "http://pay.example.com"])
def test_card_fields_refused_in_http_frame(placeholder: str, top_url: str, frame: str) -> None:
    vault = CardVault()
    with pytest.raises(InsecurePageCredentialError) as exc_info:
        _ = _fill(vault, placeholder, top_url, _attrs(placeholder, (frame,)))
    assert vault.card_lookups == 0
    assert exc_info.value.in_iframe is True
    assert exc_info.value.host == frame.removeprefix("http://").split(":")[0]
    _assert_no_card(exc_info.value)


def test_card_fields_refused_when_any_ancestor_frame_is_http() -> None:
    # the card input sits in an https payment frame nested inside an http frame of another host
    vault = CardVault()
    with pytest.raises(InsecurePageCredentialError) as exc_info:
        _ = _fill(
            vault,
            CARD_NUMBER,
            "http://localhost:3000/",
            _attrs(CARD_NUMBER, ("https://js.stripe.test", "http://evil.test")),
        )
    assert exc_info.value.host == "evil.test"
    assert vault.card_lookups == 0


def test_card_fields_refused_in_opaque_frame_on_http_page() -> None:
    # an opaque (sandboxed or data:) frame on an http page has no origin to check, and no mixed-content rule
    vault = CardVault()
    with pytest.raises(InsecurePageCredentialError) as exc_info:
        _ = _fill(vault, CARD_CVV, "http://localhost:3000/", _attrs(CARD_CVV, ("null",)))
    assert exc_info.value.in_iframe is True
    assert vault.card_lookups == 0


@pytest.mark.parametrize("placeholder", CARD_PLACEHOLDERS)
@pytest.mark.parametrize(
    ("top_url", "frames"),
    [
        ("https://shop.example.com/checkout", ()),
        ("https://shop.example.com/checkout", ("https://js.stripe.test",)),
        ("https://shop.example.com/checkout", ("https://checkoutshopper-live.adyen.test", "https://shop.example.com")),
        ("http://localhost:3000/checkout", ()),
        ("http://localhost:3000/checkout", ("https://js.stripe.test",)),
        ("http://localhost:3000/checkout", ("http://localhost:4000",)),
        ("http://127.0.0.1:8101/", ("http://127.0.0.1:8102",)),
        ("http://[::1]:5000/", ("http://[::1]:5001",)),
        ("http://192.168.1.20/pos", ("http://10.0.0.5",)),
    ],
)
def test_card_fields_filled_on_https_or_local_transport(
    placeholder: str, top_url: str, frames: tuple[str, ...]
) -> None:
    vault = CardVault()
    replaced = _fill(vault, placeholder, top_url, _attrs(placeholder, frames))
    key = {
        CARD_HOLDER_NAME: "card_holder_name",
        CARD_NUMBER: "card_number",
        CARD_CVV: "card_cvv",
        CARD_EXPIRATION: "card_full_expiration",
    }[placeholder]
    assert replaced.value.get_secret_value() == SECRET_CARD[key]


def test_form_fill_cards_refused_on_http_page() -> None:
    vault = CardVault()
    action = FormFillAction(value={"cc_number": CARD_NUMBER, "cc_cvv": CARD_CVV})
    with pytest.raises(InsecurePageCredentialError):
        _ = asyncio.run(
            vault.replace_credentials(
                action,
                LocatorAttributes(type=None, autocomplete=None, outerHTML=None),
                make_snapshot("http://shop.example.com/checkout"),
            )
        )
    assert vault.card_lookups == 0


def test_card_holder_and_number_outside_payment_fields_stay_plain_text_on_http() -> None:
    # 'John Doe' and '4242 4242 4242 4242' typed into an ordinary field are text, not vault values
    vault = CardVault()
    plain = LocatorAttributes(type="text", autocomplete=None, outerHTML='<input name="comment">')
    for value in (CARD_HOLDER_NAME, CARD_NUMBER):
        replaced = _fill(vault, value, "http://shop.example.com/", plain)
        assert replaced.value == value
    assert vault.card_lookups == 0


def test_login_refused_in_allowlisted_http_frame() -> None:
    # an allowlisted frame origin still has to be https (or local) for a login to be typed into it
    vault = CardVault()
    vault.allow_iframe_origin("http://sso.intranet.test")
    attrs = LocatorAttributes(
        type="password",
        autocomplete=None,
        outerHTML='<input type="password">',
        frame_origins=("http://sso.intranet.test",),
    )
    with pytest.raises(InsecurePageCredentialError) as exc_info:
        _ = _fill(vault, PASSWORD, "http://localhost:3000/", attrs)
    assert exc_info.value.in_iframe is True
    assert vault.login_lookups == 0


def test_login_in_cross_origin_http_frame_still_reports_cross_origin() -> None:
    vault = CardVault()
    attrs = LocatorAttributes(
        type="password", autocomplete=None, outerHTML='<input type="password">', frame_origins=("http://evil.test",)
    )
    with pytest.raises(CrossOriginCredentialError):
        _ = _fill(vault, PASSWORD, "http://localhost:3000/", attrs)
    assert vault.login_lookups == 0


@pytest.mark.parametrize(
    ("page_url", "frames", "refused_host"),
    [
        ("http://evil.com\\@localhost/", (), "evil.com"),
        ("ht\ttp://evil.com/", (), "evil.com"),
        ("http://evil.com\n/", (), "evil.com"),
        ("  http://evil.com/  ", (), "evil.com"),
        ("https://shop.example.com/", ("HTTP://Evil.Test",), "evil.test"),
        ("http://localhost/", ("blob:http://evil.test/5b3c",), "evil.test"),
        ("http://localhost/", ("blob:null/5b3c",), None),
        # an opaque frame is refused on an https page too: mixed-content blocking can be off
        ("https://shop.example.com/", ("null",), None),
        ("https://shop.example.com/", ("blob:null/5b3c",), None),
        ("blob:https://shop.example.com/7d1e", ("null",), None),
        ("blob:https://shop.example.com/7d1e", ("blob:https://shop.example.com",), "allowed"),
        ("blob:http://localhost/7d1e", ("null",), None),
        ("blob:http://evil.test/7d1e", (), "evil.test"),
    ],
)
def test_transport_variants(page_url: str, frames: tuple[str, ...], refused_host: str | None) -> None:
    # `refused_host` is the http host refused, None for a refused opaque frame, or "allowed"
    if refused_host == "allowed":
        validate_credential_transport("card_number", page_url, frames)
        return
    with pytest.raises(InsecurePageCredentialError) as exc_info:
        validate_credential_transport("card_number", page_url, frames)
    assert exc_info.value.host == refused_host


def test_form_fill_keeps_card_literals_of_non_payment_fields_on_http() -> None:
    # 'John Doe' and '4242 4242 4242 4242' in a name or company field of a form are ordinary text, as on https
    # when the vault has no card: the http page does not turn them into a refused card value
    vault = CardVault()
    action = FormFillAction(value={"full_name": CARD_HOLDER_NAME, "company": CARD_NUMBER, "first_name": "John"})
    snapshot = make_snapshot("http://shop.example.com/signup")
    replaced = asyncio.run(
        vault.replace_credentials(action, LocatorAttributes(type=None, autocomplete=None, outerHTML=None), snapshot)
    )
    assert isinstance(replaced, FormFillAction)
    assert replaced.value == {"full_name": CARD_HOLDER_NAME, "company": CARD_NUMBER, "first_name": "John"}
    assert vault.card_lookups == 0


@pytest.mark.parametrize("key", ["cc_name", "cc_number"])
def test_form_fill_payment_fields_still_refused_on_http(key: str) -> None:
    vault = CardVault()
    value = CARD_HOLDER_NAME if key == "cc_name" else CARD_NUMBER
    action = FormFillAction(value={key: value, "full_name": CARD_HOLDER_NAME})
    with pytest.raises(InsecurePageCredentialError):
        _ = asyncio.run(
            vault.replace_credentials(
                action,
                LocatorAttributes(type=None, autocomplete=None, outerHTML=None),
                make_snapshot("http://shop.example.com/checkout"),
            )
        )
    assert vault.card_lookups == 0


class NoCardVault(CardVault):
    """A login-only vault: it holds no card."""

    async def get_credit_card_async(self) -> CreditCardDict:
        self.card_lookups += 1
        raise ValueError("no card stored")


@pytest.mark.parametrize("vault_class", [CardVault, NoCardVault], ids=["with-card", "login-only"])
@pytest.mark.parametrize(
    ("value", "attrs"),
    [
        # `autocomplete="name"` and a bare `number` pass `CardHolderField` and `CardNumberField`, but are no payment input
        (
            CARD_HOLDER_NAME,
            LocatorAttributes(type="text", autocomplete="name", outerHTML='<input autocomplete="name">'),
        ),
        (CARD_HOLDER_NAME, LocatorAttributes(type="text", autocomplete=None, outerHTML='<input name="full-name">')),
        (CARD_NUMBER, LocatorAttributes(type="tel", autocomplete="tel", outerHTML='<input name="phone-number">')),
        # the field's current value and the text inside it are not its attributes
        (
            CARD_HOLDER_NAME,
            LocatorAttributes(
                type="text", autocomplete="name", outerHTML='<input autocomplete="name" value="Riccardo">'
            ),
        ),
        (
            CARD_HOLDER_NAME,
            LocatorAttributes(
                type="text", autocomplete="name", outerHTML="<input autocomplete=name value='Card Smith'>"
            ),
        ),
        (
            CARD_HOLDER_NAME,
            LocatorAttributes(
                type=None,
                autocomplete="name",
                outerHTML='<div contenteditable="true" autocomplete="name">Credit card</div>',
            ),
        ),
    ],
)
def test_single_field_card_literals_of_non_payment_inputs_stay_text_on_http(
    vault_class: type[CardVault], value: str, attrs: LocatorAttributes
) -> None:
    vault = vault_class()
    replaced = _fill(vault, value, "http://shop.example.com/signup", attrs)
    assert replaced.value == value
    assert vault.card_lookups == 0


@pytest.mark.parametrize(
    ("value", "attrs"),
    [
        (CARD_HOLDER_NAME, LocatorAttributes(type="text", autocomplete=None, outerHTML='<input name="cardholder">')),
        (CARD_HOLDER_NAME, LocatorAttributes(type="text", autocomplete=None, outerHTML='<input id="cc-name">')),
        (CARD_NUMBER, LocatorAttributes(type="text", autocomplete=None, outerHTML='<input name="card_number">')),
        (CARD_NUMBER, LocatorAttributes(type="text", autocomplete="cc-number", outerHTML="<input>")),
        (
            CARD_NUMBER,
            LocatorAttributes(type="text", autocomplete=None, outerHTML='<input title="a>b" name="card_number">'),
        ),
        (
            CARD_HOLDER_NAME,
            LocatorAttributes(type="text", autocomplete=None, outerHTML='<input name="cardholder" value="Riccardo">'),
        ),
    ],
)
def test_single_field_payment_inputs_still_refused_on_http(value: str, attrs: LocatorAttributes) -> None:
    vault = CardVault()
    with pytest.raises(InsecurePageCredentialError):
        _ = _fill(vault, value, "http://shop.example.com/checkout", attrs)
    assert vault.card_lookups == 0


# Pages that are not web documents: no origin is https, whatever the browser reports for them
NON_WEB_PAGES = [
    "file:///tmp/checkout.html",
    "FILE:///tmp/checkout.html",
    "data:text/html,<input autocomplete=cc-number>",
    " data:text/html,x",
    "javascript:void(0)",
    "chrome-extension://abcdefghijklmnop/pay.html",
    "view-source:https://shop.example.com/",
    "filesystem:https://shop.example.com/temporary/pay.html",
    "blob:null/7d1e",
]


@pytest.mark.parametrize("page_url", NON_WEB_PAGES)
@pytest.mark.parametrize("page_origin", [None, "null", "https://shop.example.com"])
def test_card_refused_on_non_web_pages(page_url: str, page_origin: str | None) -> None:
    with pytest.raises(NonWebCredentialPageError):
        validate_credential_transport("card_number", page_url, (), page_origin=page_origin)


@pytest.mark.parametrize(
    "page_url", ["about:blank", "ABOUT:BLANK", "about:blank#pay", "about:blank?x=1", "", "about:srcdoc"]
)
@pytest.mark.parametrize(
    ("page_origin", "refused_host"),
    [
        # the origin of the page that opened the popup, read from the document
        ("http://evil.test", "evil.test"),
        ("HTTP://Evil.Test:80", "evil.test"),
        ("http://evil.test:8080", "evil.test"),
        ("https://shop.example.com", "allowed"),
        ("http://127.0.0.1:8101", "allowed"),
        ("http://localhost:3000", "allowed"),
    ],
)
def test_about_blank_is_checked_by_its_document_origin(
    page_url: str, page_origin: str | None, refused_host: str | None
) -> None:
    if refused_host == "allowed":
        validate_credential_transport("card_number", page_url, (), page_origin=page_origin)
        return
    with pytest.raises(InsecurePageCredentialError) as exc_info:
        validate_credential_transport("card_number", page_url, (), page_origin=page_origin)
    assert exc_info.value.host == refused_host


@pytest.mark.parametrize(
    ("page_url", "page_origin", "refused_host"),
    [
        ("https://shop.example.com/checkout", "https://shop.example.com", "allowed"),
        ("HTTPS://Shop.Example.com:443/checkout", "https://shop.example.com", "allowed"),
        ("blob:https://shop.example.com/7d1e", "https://shop.example.com", "allowed"),
        # a sandboxed document has an opaque origin: not known to be https
        ("https://shop.example.com/checkout", "null", None),
        # an origin the URL doesn't name: one of the two is wrong, so neither is trusted
        ("https://shop.example.com/checkout", "https://other.example.com", None),
        ("https://shop.example.com/checkout", "http://shop.example.com", None),
        ("http://127.0.0.1:8101/checkout", "http://127.0.0.1:8102", None),
        ("http://evil.test/checkout", "http://evil.test", "evil.test"),
        ("blob:http://evil.test/7d1e", "http://evil.test", "evil.test"),
    ],
)
def test_page_is_checked_by_its_document_origin(page_url: str, page_origin: str, refused_host: str | None) -> None:
    if refused_host == "allowed":
        validate_credential_transport("card_number", page_url, (), page_origin=page_origin)
        return
    with pytest.raises(InsecurePageCredentialError) as exc_info:
        validate_credential_transport("card_number", page_url, (), page_origin=page_origin)
    assert exc_info.value.host == refused_host


@pytest.mark.parametrize("placeholder", CARD_PLACEHOLDERS)
@pytest.mark.parametrize("url", ["data:text/html,x", "file:///tmp/checkout.html", "about:blank"])
def test_card_fields_refused_on_non_https_documents_before_vault_lookup(placeholder: str, url: str) -> None:
    vault = CardVault()
    with pytest.raises((InsecurePageCredentialError, NonWebCredentialPageError)) as exc_info:
        _ = _fill(vault, placeholder, url, _attrs(placeholder))
    assert vault.card_lookups == 0
    for message in (exc_info.value.dev_message, exc_info.value.agent_message, exc_info.value.user_message):
        for secret in SECRET_CARD.values():
            assert secret not in message
        assert "/tmp/checkout" not in message


@pytest.mark.parametrize("page_url", ["about:blank", "about:srcdoc", ""])
@pytest.mark.parametrize("page_origin", [None, "null", "", "blob:null/7d1e", "file://"])
def test_about_blank_without_a_web_document_origin_is_refused(page_url: str, page_origin: str | None) -> None:
    # without the browser's reading the origin of the page that opened it is unknown; an opaque one is no web origin
    with pytest.raises(NonWebCredentialPageError):
        validate_credential_transport("card_number", page_url, (), page_origin=page_origin)


def test_card_in_about_blank_popup_follows_the_opener_origin() -> None:
    vault = CardVault()
    attrs = _attrs(CARD_NUMBER).model_copy(update={"page_origin": "http://evil.test"})
    with pytest.raises(InsecurePageCredentialError) as exc_info:
        _ = _fill(vault, CARD_NUMBER, "about:blank", attrs)
    assert exc_info.value.host == "evil.test"
    assert vault.card_lookups == 0

    filled = _fill(vault, CARD_NUMBER, "about:blank", attrs.model_copy(update={"page_origin": "https://pay.example"}))
    assert isinstance(filled.value, ValueWithPlaceholder)
    assert filled.value.get_secret_value() == SECRET_CARD["card_number"]


def test_card_literals_of_non_payment_fields_stay_text_on_non_web_pages() -> None:
    # 'John Doe' in a name field of a data: page is ordinary text, as on an http page
    vault = CardVault()
    attrs = LocatorAttributes(type="text", autocomplete="name", outerHTML='<input name="full_name">')
    filled = _fill(vault, CARD_HOLDER_NAME, "data:text/html,x", attrs)
    assert filled.value == CARD_HOLDER_NAME
    assert vault.card_lookups == 0
