from __future__ import annotations

import datetime as dt
import ipaddress
import json
import os
import re
import unicodedata
from abc import ABC, abstractmethod
from collections.abc import Collection, Coroutine, Sequence
from html.parser import HTMLParser
from typing import Any, Callable, ClassVar, NotRequired, Unpack, cast
from urllib.parse import urlparse, urlsplit

from pydantic import BaseModel, Field, model_serializer
from pydantic_core import Url, ValidationError
from pyotp import parse_uri
from pyotp.totp import TOTP
from typing_extensions import TypedDict, override

from notte_core._sync import run_sync
from notte_core.actions import (
    BaseAction,
    FallbackFillAction,
    FillAction,
    FormFillAction,
    MultiFactorFillAction,
    SelectDropdownOptionAction,
)
from notte_core.credentials.types import ValueWithPlaceholder
from notte_core.errors import (
    CredentialFieldValidationError,
    CredentialReplacementError,
    CrossOriginCredentialError,
    FormFillCredentialKeyError,
    InsecurePageCredentialError,
    MissingCredentialFieldError,
    NoCredentialsFoundError,
    NonWebCredentialPageError,
    VaultLookupError,
)
from notte_core.logging import logger
from notte_core.profiling import profiler
from notte_core.schema import TResponseFormat
from notte_core.snapshot import BrowserSnapshot
from notte_core.url import get_root_domain, url_host, url_scheme


class Credential(BaseModel):
    username: str | None
    email: str | None
    url: str


class Vault(BaseModel):
    name: str
    created_at: dt.datetime
    vault_id: str
    for_persona: bool = False


_DEFAULT_PORTS: dict[str, int] = {"http": 80, "https": 443}
# the schemes of pages login credentials are filled on
_WEB_SCHEMES = frozenset(_DEFAULT_PORTS)


def normalize_origin(url: str) -> str | None:
    """Normalize an HTTP(S) URL or origin to lowercase `scheme://host[:port]` (default ports stripped).

    Returns `None` for non-HTTP(S) schemes (`about:`, `data:`, `javascript:`, `file:`), opaque `"null"`
    origins, wildcards, or malformed URLs.
    """
    raw = url.strip()
    if not raw or raw == "null":
        return None
    try:
        parsed = Url(raw)
    except ValidationError:
        return None
    scheme = parsed.scheme.lower()
    if scheme not in _DEFAULT_PORTS:
        return None
    host = parsed.host
    if not host or "*" in host:
        return None
    host_lower = host.lower()
    port = parsed.port
    if port is None or port == _DEFAULT_PORTS[scheme]:
        return f"{scheme}://{host_lower}"
    return f"{scheme}://{host_lower}:{port}"


def _origin_display(url: str) -> str:
    """Safe origin label for error messages (never includes URL path, query, or credentials)."""
    normalized = normalize_origin(url)
    if normalized is not None:
        return normalized
    stripped = url.strip()
    if stripped == "about:blank":
        return "about:blank"
    scheme = urlparse(stripped).scheme.lower()
    return f"{scheme}:" if scheme else "current page"


def _is_ip_address(host: str) -> bool:
    try:
        _ = ipaddress.ip_address(host)
        return True
    except ValueError:
        return False


def _is_local_host(host: str) -> bool:
    """Whether `host` is localhost, a loopback address or a literal IP address."""
    host = host.lower().rstrip(".")
    return host == "localhost" or host.endswith(".localhost") or _is_ip_address(host)


def _without_blob(url: str) -> str:
    """The URL a `blob:` URL was created by (its origin's), or `url` itself."""
    return url.strip()[len("blob:") :] if url_scheme(url) == "blob" else url


def _cleartext_host(url: str) -> str | None:
    """The host of an `http://` URL (a `blob:http://` one too) that is not localhost, a loopback address or a
    literal IP address: a document served from it reaches the browser in clear text. None for any other URL."""
    url = _without_blob(url)
    if url_scheme(url) != "http":
        return None
    # the host the browser loads the page from: `http://evil.com\\@localhost/` is on `evil.com`
    host = url_host(url) or ""
    if _is_local_host(host.removeprefix("[").removesuffix("]")):
        return None
    return host


def validate_credential_transport(cred_key: str, page_url: str, frame_origins: Sequence[str] = ()) -> None:
    """Refuse to fill a vault value (login or card) into a plain `http://` page or frame.

    Vaults match login credentials on the site's root domain whatever the scheme, and card details are vault-global,
    so either would otherwise be typed into an `http://` document and sent in clear text. `http://` documents on
    localhost, a loopback address or a literal IP address (local development, intranet appliances) are still filled.

    `frame_origins` are the origins of the element's frame and each iframe ancestor (`LocatorAttributes`): each must
    be https or local http too. An opaque frame (`"null"`: sandboxed, `data:`, or one whose origin could not be
    verified) has no origin to check, so it is refused on every page: mixed-content blocking is not relied on, since
    a browser can run without it (launch flags, a browser connected over CDP).
    """
    host = _cleartext_host(page_url)
    if host is not None:
        raise InsecurePageCredentialError(cred_key, host)
    for frame_origin in frame_origins:
        if normalize_origin(_without_blob(frame_origin)) is None:
            raise InsecurePageCredentialError(cred_key, None, in_iframe=True)
        host = _cleartext_host(frame_origin)
        if host is not None:
            raise InsecurePageCredentialError(cred_key, host, in_iframe=True)


def validate_login_credential_scheme(cred_key: str, page_url: str) -> None:
    """Refuse to fill a login credential on a plain `http://` page (`validate_credential_transport` without frames)."""
    validate_credential_transport(cred_key, page_url)


def is_allowed_credential_frame(
    page_url: str,
    frame_origin: str,
    allowed_iframe_origins: Collection[str] = (),
) -> bool:
    """Whether a frame with `frame_origin` may receive login credentials resolved for `page_url`.

    Opaque origins (`"null"`) are always rejected. Otherwise a frame is allowed when:
    - its normalized origin is explicitly listed in `allowed_iframe_origins`,
    - it has the exact same origin (`scheme://host[:port]`) as `page_url`, or
    - both `page_url` and the frame use `https://` on the same port, are public/PSL hostnames (not IPs or
      `localhost`), and share the same PSL-aware registrable root domain (`get_root_domain`).
    """
    normalized_frame = normalize_origin(frame_origin)
    if normalized_frame is None:
        return False
    if normalized_frame in allowed_iframe_origins:
        return True
    top_origin = normalize_origin(page_url)
    if top_origin is None:
        return False
    if normalized_frame == top_origin:
        return True

    top_parsed = urlparse(top_origin)
    frame_parsed = urlparse(normalized_frame)
    if top_parsed.scheme != "https" or frame_parsed.scheme != "https":
        return False
    top_port = _DEFAULT_PORTS["https"] if top_parsed.port is None else top_parsed.port
    frame_port = _DEFAULT_PORTS["https"] if frame_parsed.port is None else frame_parsed.port
    if top_port != frame_port:
        return False
    top_host = (top_parsed.hostname or "").lower()
    frame_host = (frame_parsed.hostname or "").lower()
    if not top_host or not frame_host or top_host == "localhost" or frame_host == "localhost":
        return False
    if _is_ip_address(top_host) or _is_ip_address(frame_host):
        return False

    top_root = get_root_domain(top_origin)
    frame_root = get_root_domain(normalized_frame)
    return bool(top_root) and "." in top_root and top_root == frame_root


def validate_credential_frame_origins(
    cred_key: str,
    page_url: str,
    frame_origins: Sequence[str],
    allowed_iframe_origins: Collection[str] = (),
) -> None:
    """Validate every frame in `frame_origins` (target frame up through iframe ancestors).

    Raises `CrossOriginCredentialError` on the first disallowed frame so nothing is typed into an untrusted
    or opaque cross-origin frame (including `A -> evil -> A` nested iframe sandwiches).
    """
    page_origin = _origin_display(page_url)
    for frame_origin in frame_origins:
        if not is_allowed_credential_frame(page_url, frame_origin, allowed_iframe_origins):
            reported = normalize_origin(frame_origin) or "null"
            raise CrossOriginCredentialError(
                cred_key=cred_key,
                page_origin=page_origin,
                frame_origin=reported,
            )


class LocatorAttributes(BaseModel):
    type: str | None
    autocomplete: str | None
    outerHTML: str | None
    # Normalized origins (or `"null"` for opaque frames) from the element's frame up through its iframe ancestors.
    # Empty when the element is in the top-level document (main frame).
    frame_origins: tuple[str, ...] = ()
    # The text of the element's labels (`<label for>`, a wrapping `<label>`, `aria-labelledby`), each on its own: the
    # field's visible name, read as an identifying attribute by the card field checks
    labels: tuple[str, ...] = ()


class CredentialField(BaseModel, ABC, frozen=True):  # pyright: ignore[reportUnsafeMultipleInheritance]
    value: str = Field(description="Stored value (sensitive)", repr=False)
    alias: ClassVar[str] = Field(description="Keyword when setting value")
    placeholder_value: ClassVar[str] = Field(
        description="Value the llm has to set before being transcribed to actual value"
    )
    secret: ClassVar[bool] = False
    registry: ClassVar[dict[str, type[CredentialField]]] = {}
    placeholder_map: ClassVar[dict[str, type[CredentialField]]] = {}
    inverse_registry: ClassVar[dict[type[CredentialField], str]] = {}

    def __init_subclass__(cls, **kwargs: dict[Any, Any]):
        super().__init_subclass__(**kwargs)  # pyright: ignore[reportArgumentType]

        if hasattr(cls, "alias") and isinstance(getattr(cls, "alias"), str):
            CredentialField.registry[cls.alias] = cls
            CredentialField.inverse_registry[cls] = cls.alias
            CredentialField.placeholder_map[cls.placeholder_value] = cls

    @abstractmethod
    def validate_element(self, attrs: LocatorAttributes) -> bool:
        raise NotImplementedError

    @classmethod
    def from_dict(cls, dic: dict[str, Any]):
        field_name = dic["field_name"]
        del dic["field_name"]
        return CredentialField.registry[field_name].model_validate(dic)

    @model_serializer
    def to_dict(self):
        dic = dict(self.__dict__)
        dic["field_name"] = self.alias
        return dic

    @staticmethod
    def all_placeholders() -> set[str]:
        placeholders: set[str] = set()
        for cred_type in CredentialField.registry.values():
            if hasattr(cred_type, "placeholder_value") and isinstance(getattr(cred_type, "placeholder_value"), str):
                placeholders.add(cred_type.placeholder_value)
        return placeholders

    @staticmethod
    def from_placeholder(value: str) -> type[CredentialField] | None:
        """Return the credential field whose placeholder is exactly `value` (ignoring surrounding whitespace).

        Values that merely contain a placeholder (e.g. 'John Doe Corp') are regular values, not placeholders.
        """
        return CredentialField.placeholder_map.get(value.strip())


class EmailField(CredentialField, frozen=True):
    alias: ClassVar[str] = "email"
    placeholder_value: ClassVar[str] = "user@example.org"
    field_autocomplete: ClassVar[str] = "username"

    @override
    def validate_element(self, attrs: LocatorAttributes) -> bool:
        return True


class UserNameField(CredentialField, frozen=True):
    alias: ClassVar[str] = "username"
    placeholder_value: ClassVar[str] = "cooljohnny1567"

    @override
    def validate_element(self, attrs: LocatorAttributes) -> bool:
        return True


class MFAField(CredentialField, frozen=True):
    secret: ClassVar[bool] = True
    alias: ClassVar[str] = "mfa_secret"
    placeholder_value: ClassVar[str] = "999779"

    @override
    def validate_element(self, attrs: LocatorAttributes) -> bool:
        return True


class PasswordField(CredentialField, frozen=True):
    secret: ClassVar[bool] = True
    alias: ClassVar[str] = "password"
    placeholder_value: ClassVar[str] = "mycoolpassword"
    field_autocomplete: ClassVar[str] = "current-password"

    @override
    def validate_element(self, attrs: LocatorAttributes) -> bool:
        # HTML matches the `type` keyword ASCII case-insensitively (`type="PASSWORD"`), without trimming it: a padded
        # or non-ASCII lookalike value (`" password "`, `paſsword`) renders a text input
        element_type = attrs.type or ""
        return element_type.isascii() and element_type.lower() == "password"


# The attributes that say which field an element is, besides its `autocomplete` token: what the page submits it as and
# what it shows the user. Not its classes, data attributes, current value or the markup inside it.
_IDENTIFYING_ATTRIBUTES = ("name", "id", "aria-label", "placeholder")
# An element's opening tag in its `outerHTML` (quoted attribute values may hold `>`)
_OPENING_TAG_REGEX = re.compile(r"""\s*<[^\s/>]+(?:[^>"']|"[^"]*"|'[^']*')*>""")
_CAMEL_CASE_BOUNDARY = re.compile(r"(?<=[a-z0-9])(?=[A-Z])|(?<=[A-Z])(?=[A-Z][a-z])")
_NON_WORD = re.compile(r"[^0-9a-z]+")
# Words that mark a payment card, and the words that make a payment card field of it
_CARD_WORDS = frozenset({"card", "cc", "credit", "debit"})
_PAYMENT_CARD_WORDS = frozenset({"credit", "debit"})
_HOLDER_WORDS = frozenset({"name", "holder"})
_NUMBER_WORDS = frozenset({"number", "num", "no", "nr"})
_CVV_WORDS = frozenset({"cvv", "cvc", "csc", "cvv2", "cvc2", "cvn", "code", "security", "verification"})
# Card codes that are no CVV: a billing ZIP code, a card PIN or a 3-D Secure password
_OTHER_CODE_WORDS = frozenset({"zip", "postal", "postcode", "post", "pin", "password", "passcode", "otp"})
_EXPIRATION_WORDS = frozenset({"exp", "expiry", "expiration", "expire", "expires"})
# The words of a field that holds only part of the holder name (`card_first_name`), unless it asks for the first and
# the last name together ("Cardholder name (first and last)") or for the full name
_FIRST_NAME_WORDS = frozenset({"first", "given"})
_LAST_NAME_WORDS = frozenset({"last", "family", "surname"})
_PARTIAL_NAME_WORDS = _FIRST_NAME_WORDS | _LAST_NAME_WORDS | {"middle"}
_FULL_NAME_WORDS = frozenset({"full", "complete", "whole", "entire"})
_MONTH_WORDS = frozenset({"month", "mm"})
# `aa`/`aaaa`: the year in Spanish, French and Portuguese date hints (`MM/AA`)
_YEAR_WORDS = frozenset({"year", "yy", "yyyy", "aa", "aaaa"})
# What a payment card field name is glued from (`cardnumber`, `ccexp`, `nameoncard`, `ccmmyy`)
_COMPOUND_PARTS = (
    _CARD_WORDS
    | _HOLDER_WORDS
    | _NUMBER_WORDS
    | _CVV_WORDS
    | _EXPIRATION_WORDS
    | _PARTIAL_NAME_WORDS
    | _FULL_NAME_WORDS
    | _MONTH_WORDS
    | _YEAR_WORDS
    | {"on", "date", "value"}
)
_LONGEST_COMPOUND_PART = max(len(part) for part in _COMPOUND_PARTS)
# Word pairs whose order matters, added to an attribute's words when one word directly precedes the other
_ID_CARD = "id card"
_FULL_NAME = "full name"
# Words that name no field: an element-kind suffix (`card-code-input`)
_NEUTRAL_WORDS = frozenset({"input", "field", "box", "text", "txt", "control", "entry", "element"})
# Cards that are no payment card: a gift card's number or an ID card's expiry is not the vault's card, unless the same
# attribute says it is a credit or debit card ("Business credit card number")
_OTHER_CARD_WORDS = frozenset(
    {
        "gift",
        "loyalty",
        "member",
        "membership",
        "reward",
        "rewards",
        "bonus",
        "club",
        "library",
        "student",
        # `id` directly before `card` (`id_card_number`, "ID card"): a plain `id` is an identifier (`cvv-id`)
        _ID_CARD,
        "identity",
        "national",
        "passport",
        "insurance",
        "health",
        "sim",
        "business",
        "voucher",
        "coupon",
        "discount",
        "promo",
    }
)


class _OpeningTagAttributes(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.attributes: dict[str, str] | None = None

    @override
    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if self.attributes is None:
            self.attributes = {}
            for name, value in attrs:
                _ = self.attributes.setdefault(name, value or "")


def _opening_tag_attributes(attrs: LocatorAttributes) -> dict[str, str]:
    """The attributes of the element's own opening tag in its `outerHTML`."""
    opening_tag = _OPENING_TAG_REGEX.match(attrs.outerHTML or "")
    if opening_tag is None:
        return {}
    parser = _OpeningTagAttributes()
    parser.feed(opening_tag.group(0))
    parser.close()
    return parser.attributes or {}


def _split_compound(word: str) -> list[str]:
    """`word` split into the payment field words it is glued from (`cardholdername`), or `word` itself."""
    # starts[i]: where the last part of word[:i] begins when word[:i] is made only of `_COMPOUND_PARTS`, else -1
    starts = [-1] * (len(word) + 1)
    starts[0] = 0
    for end in range(1, len(word) + 1):
        for begin in range(max(0, end - _LONGEST_COMPOUND_PART), end):
            if starts[begin] >= 0 and word[begin:end] in _COMPOUND_PARTS:
                starts[end] = begin
                break
    if starts[-1] < 0:
        return [word]
    parts: list[str] = []
    end = len(word)
    while end > 0:
        parts.append(word[starts[end] : end])
        end = starts[end]
    return parts[::-1]


def _names_other_card(words: frozenset[str]) -> bool:
    return bool(words & _OTHER_CARD_WORDS) and not words & _PAYMENT_CARD_WORDS


def _field_words(value: str) -> frozenset[str]:
    """The words of an attribute value, whatever its case, width and separators (`card_number`, `CardNumber`)."""
    text = _CAMEL_CASE_BOUNDARY.sub(" ", unicodedata.normalize("NFKC", value))
    parts = [part for word in _NON_WORD.split(text.casefold()) if word for part in _split_compound(word)]
    pairs = list(zip(parts, parts[1:]))
    if ("id", "card") in pairs:
        parts.append(_ID_CARD)
    # "full name including middle name" asks for the whole name, "full middle name" for a part of it
    if any(word in _FULL_NAME_WORDS and following == "name" for word, following in pairs):
        parts.append(_FULL_NAME)
    return frozenset(parts)


class CardCredentialField(CredentialField, ABC, frozen=True):
    """A payment card field: it accepts an element whose own attributes name it as this field.

    That is its `autocomplete` token, or one identifying attribute (`_IDENTIFYING_ATTRIBUTES`) whose words name a
    payment card and this field (`card_number`, `aria-label="Card number"`), or this field alone (`cvc`). A word
    elsewhere in the element's markup, or spread over two of its attributes, does not count: the vault's card is
    never typed into a phone number or a contact name field.
    """

    placeholder_value: ClassVar[str]
    field_autocomplete: ClassVar[str]
    # words that, beside a card word (`_CARD_WORDS`), name this field
    field_words: ClassVar[frozenset[str]]
    # words that name this field on their own
    standalone_words: ClassVar[frozenset[str]] = frozenset()
    # words that name a field holding only part of this one's value (`card_first_name`)
    partial_words: ClassVar[frozenset[str]] = frozenset()

    def names_part_of_field(self, words: frozenset[str]) -> bool:
        return bool(words & self.partial_words)

    def names_field(self, words: frozenset[str]) -> bool:
        return bool(words & self.standalone_words or (words & _CARD_WORDS and words & self.field_words))

    @override
    def validate_element(self, attrs: LocatorAttributes) -> bool:
        found = _opening_tag_attributes(attrs)
        # An `autocomplete` value names the field by its exact token only: its other tokens are a section name or
        # another field's (`section-card name`, `cc-given-name`), whatever words they hold.
        autocomplete = f"{attrs.autocomplete or ''} {found.get('autocomplete', '')}".casefold().split()
        if self.field_autocomplete in autocomplete:
            return True
        values = [_field_words(found.get(name, "")) for name in _IDENTIFYING_ATTRIBUTES]
        # each label of the element is one more identifying attribute ("Card expiration date" on `name="exp-date"`)
        values += [_field_words(label) for label in attrs.labels]
        # One attribute or label naming another kind of card or only part of this field is enough to refuse the
        # element, whatever its other attributes say (`name="gift_card_cvv" placeholder="CVV"`).
        if any(_names_other_card(words) or self.names_part_of_field(words) for words in values):
            return False
        return any(self.names_field(words) for words in values)


class CardHolderField(CardCredentialField, frozen=True):
    alias: ClassVar[str] = "card_holder_name"
    placeholder_value: ClassVar[str] = "John Doe"
    field_autocomplete: ClassVar[str] = "cc-name"
    field_words: ClassVar[frozenset[str]] = _HOLDER_WORDS
    partial_words: ClassVar[frozenset[str]] = _PARTIAL_NAME_WORDS

    @override
    def names_part_of_field(self, words: frozenset[str]) -> bool:
        full_name = _FULL_NAME in words or bool(words & _FIRST_NAME_WORDS and words & _LAST_NAME_WORDS)
        return super().names_part_of_field(words) and not full_name


class CardNumberField(CardCredentialField, frozen=True):
    alias: ClassVar[str] = "card_number"
    placeholder_value: ClassVar[str] = "4242 4242 4242 4242"
    field_autocomplete: ClassVar[str] = "cc-number"
    field_words: ClassVar[frozenset[str]] = _NUMBER_WORDS
    # other card numbers: a verification number, a billing ZIP code or a PIN
    partial_words: ClassVar[frozenset[str]] = frozenset({"security", "verification", "cvv", "cvc", "csc"}) | (
        _OTHER_CODE_WORDS
    )


class CardCVVField(CardCredentialField, frozen=True):
    secret: ClassVar[bool] = True
    alias: ClassVar[str] = "card_cvv"
    placeholder_value: ClassVar[str] = "[CardCVVPlaceholder]"
    field_autocomplete: ClassVar[str] = "cc-csc"
    field_words: ClassVar[frozenset[str]] = _CVV_WORDS
    # `csc` and `code` alone also name other things (a service center, a sign-in code)
    standalone_words: ClassVar[frozenset[str]] = frozenset({"cvv", "cvc", "cvv2", "cvc2", "cvn"})
    partial_words: ClassVar[frozenset[str]] = _OTHER_CODE_WORDS

    @override
    def names_field(self, words: frozenset[str]) -> bool:
        if words & self.standalone_words:
            return True
        if not words & _CARD_WORDS:
            return False
        # beside a card word: `csc`, a security or verification code, or a bare card code (`cardCode`), not any code
        # or any security word (`card_zip_code`, "Card security password")
        security_code = bool(words & {"security", "verification"} and words & {"code", "value", "number"})
        card_code = "code" in words and not {
            word for word in words - _CARD_WORDS - _NEUTRAL_WORDS - {"code"} if not word.isdigit()
        }
        return "csc" in words or security_code or card_code


class CardFullExpirationField(CardCredentialField, frozen=True):
    secret: ClassVar[bool] = True
    alias: ClassVar[str] = "card_full_expiration"
    placeholder_value: ClassVar[str] = "[CardExpirationPlaceholder]"
    field_autocomplete: ClassVar[str] = "cc-exp"
    field_words: ClassVar[frozenset[str]] = _EXPIRATION_WORDS

    @override
    def names_part_of_field(self, words: frozenset[str]) -> bool:
        # a month field or a year field, not both (`card_exp_month`, `cc-yy`)
        return bool(words & _MONTH_WORDS) != bool(words & _YEAR_WORDS)

    @override
    def names_field(self, words: frozenset[str]) -> bool:
        # `card-mm-yy`, `card-mm-yyyy`: the month and the year make a full expiration
        full_date = bool(words & _MONTH_WORDS and words & _YEAR_WORDS)
        return super().names_field(words) or bool(words & _CARD_WORDS and full_date)


# Placeholders that are also ordinary text: filled as typed into an element that
# does not look like their payment field, instead of failing the action.
PLAIN_TEXT_PLACEHOLDER_FIELDS: tuple[type[CredentialField], ...] = (CardHolderField, CardNumberField)


# `FormFillAction` keys of payment fields (`cc_name`, `cc_number`, ...)
_FORM_FILL_CARD_KEY_PREFIX = "cc_"
# What marks an element as a payment input, unlike the wider `CardHolderField` and `CardNumberField` matches
# (`autocomplete="name"`, a bare `number`): a `cc-*` autocomplete, `card` or a standalone `cc` in its attributes
_PAYMENT_ELEMENT_REGEX = re.compile(r"card|(?<![a-z])cc(?![a-z])|cc[-_]?(?:name|num|number|no)\b", re.IGNORECASE)
# the `value` attribute in the element's opening tag (`_OPENING_TAG_REGEX`)
_VALUE_ATTRIBUTE_REGEX = re.compile(r"""\svalue\s*=\s*(?:"[^"]*"|'[^']*'|[^\s>]+)""", re.IGNORECASE)


def _is_payment_target(action: BaseAction, action_key: str, attrs: LocatorAttributes) -> bool:
    """Whether a fill targets a payment input (a form fill's `cc_*` key, an element with payment attributes).

    Only the element's own attributes count, without its current `value` or any text inside it: a name field
    already holding 'Riccardo' or 'Card' is still a name field.
    """
    if isinstance(action, FormFillAction):
        return action_key.startswith(_FORM_FILL_CARD_KEY_PREFIX)
    if (attrs.autocomplete or "").lower().startswith("cc-"):
        return True
    opening_tag = _OPENING_TAG_REGEX.search(attrs.outerHTML or "")
    if opening_tag is None:
        return False
    return _PAYMENT_ELEMENT_REGEX.search(_VALUE_ATTRIBUTE_REGEX.sub("", opening_tag.group(0))) is not None


# Card details are stored once per vault, not per site
CARD_FIELDS: tuple[type[CredentialField], ...] = (
    CardHolderField,
    CardNumberField,
    CardCVVField,
    CardFullExpirationField,
)
# key of the card the vault typed in `BaseVault.past_credentials()` (login credentials are keyed by URL)
_CREDIT_CARD_KEY = "credit_card"
# Placeholders that are also ordinary values (e.g. 'John Doe', or the '4242 4242 4242 4242' test card): when the vault
# cannot resolve them, they are filled as written instead of failing the action
FILLED_AS_IS_WHEN_UNRESOLVED: tuple[type[CredentialField], ...] = (CardHolderField, CardNumberField)
# The `FormFillAction` keys each credential may go under. A form fill finds every element from its key alone, so the key
# says which field a value is typed into: a password is never typed into `first_name`, nor a card number into
# `company`. A credential kind without an entry goes under no key.
FORM_FILL_CREDENTIAL_KEYS: dict[type[CredentialField], frozenset[str]] = {
    EmailField: frozenset({"email", "username"}),
    UserNameField: frozenset({"username", "email"}),
    # `password` is normalized to `current_password` when the action is validated
    PasswordField: frozenset({"password", "current_password", "new_password"}),
    MFAField: frozenset({"totp"}),
    CardHolderField: frozenset({"cc_name"}),
    CardNumberField: frozenset({"cc_number"}),
    CardCVVField: frozenset({"cc_cvv"}),
    # the full `MM/YY` expiration, never a month or a year field
    CardFullExpirationField: frozenset({"cc_exp"}),
}


recursive_data = list["recursive_data"] | dict[str, "recursive_data"] | str | Any


class CredentialsDict(TypedDict, total=True):
    """Dictionary type for storing login credentials.

    At least one of email or username must be provided, but not both.
    Password is required. MFA secret is optional.

    Args:
        email: The email address used for login. Cannot be used with username.
        username: The username used for login. Cannot be used with email.
        password: The password for the account. Required.
        mfa_secret: Optional MFA/2FA secret key for generating one-time codes.
    """

    email: NotRequired[str]
    username: NotRequired[str]
    password: str
    mfa_secret: NotRequired[str]


def get_with_fallback(creds: CredentialsDict | CreditCardDict, key: str) -> str | None:
    correct = creds.get(key)

    if isinstance(correct, str):
        return correct

    retval = None
    fallback = None

    if key == EmailField.alias and isinstance(username := creds.get(UserNameField.alias), str):
        fallback = UserNameField.alias
        retval = username

    elif key == UserNameField.alias and isinstance(email := creds.get(EmailField.alias), str):
        fallback = EmailField.alias
        retval = email

    if retval is not None:
        logger.trace(f"Could not find creds for {key}, using {fallback} as fallback")

    return retval


class CreditCardDict(TypedDict, total=True):
    """Dictionary type for storing credit card information.

    Args:
        card_holder_name: The name of the credit card holder as it appears on the card
        card_number: The credit card number
        card_cvv: The 3 or 4 digit CVV security code on the back of the card
        card_full_expiration: The card's expiration date in MM/YY or MM/YYYY format
    """

    card_holder_name: str
    card_number: str
    card_cvv: str
    card_full_expiration: str


def totp_code(secret: str) -> str:
    """Current code of a TOTP seed: base32, or an otpauth:// URI (its digits, period and algorithm apply)."""
    if secret.startswith("otpauth://"):
        otp = parse_uri(secret)
        if not isinstance(otp, TOTP):
            raise ValueError("Only otpauth://totp URIs are supported for MFA")
        return otp.now()
    return TOTP(secret).now()


def fill_values(action: BaseAction) -> list[str | ValueWithPlaceholder]:
    """Values of a fill-type action that may hold credential placeholders (empty for other actions)."""
    if isinstance(action, FormFillAction):
        return list(action.value.values())
    if isinstance(action, (MultiFactorFillAction, FillAction, FallbackFillAction, SelectDropdownOptionAction)):
        return [action.value]
    return []


class VaultState:
    """Credential tracking and transformations shared by local and remote vaults."""

    def __init__(self):
        """Initialize the vault with an empty dictionary to track retrieved credentials."""
        self._retrieved_credentials: dict[str, CredentialsDict] = {}
        self._allowed_iframe_origins: set[str] = set()

    @property
    def allowed_iframe_origins(self) -> frozenset[str]:
        """Normalized cross-origin iframe origins explicitly permitted to receive login credentials."""
        return frozenset(self._allowed_iframe_origins)

    def allow_iframe_origin(self, origin: str) -> None:
        """Explicitly allow login credentials from this vault to be filled into iframes at `origin`.

        `origin` must be a concrete `http://` or `https://` origin (or URL whose origin will be extracted),
        e.g. `'https://idmsa.apple.com'`. Opaque (`'null'`) and wildcard origins are rejected.
        """
        normalized = normalize_origin(origin)
        if normalized is None:
            raise ValueError(
                f"Invalid iframe origin {origin!r}: expected a concrete http(s) origin such as 'https://auth.example.com'"
            )
        self._allowed_iframe_origins.add(normalized)

    @staticmethod
    def credentials_dict_to_field(dic: CredentialsDict) -> list[CredentialField]:
        """Convert a credentials dictionary to a list of CredentialField objects.

        Args:
            dic: Dictionary containing credential key-value pairs

        Returns:
            List of CredentialField objects

        Raises:
            ValueError: If an invalid credential type is provided or if a value is not a string
        """
        creds: list[CredentialField] = []

        for key, value in dic.items():
            cred_class = CredentialField.registry.get(key)

            if cred_class is None:
                raise ValueError(f"Invalid credential type {key}. Valid types are: {CredentialField.registry.keys()}")

            if not isinstance(value, str):
                raise ValueError(f"Invalid credential type {type(value)}, should be str")

            creds.append(cred_class(value=value))
        return creds

    @staticmethod
    def credential_fields_to_dict(creds: list[CredentialField]) -> CredentialsDict:
        """Convert a list of CredentialField objects to a credentials dictionary.

        Args:
            creds: List of CredentialField objects

        Returns:
            Dictionary containing credential key-value pairs
        """
        dic: CredentialsDict = {}  # pyright: ignore[reportAssignmentType]

        for cred in creds:
            dic[CredentialField.inverse_registry[cred.__class__]] = cred.value

        return dic

    def past_credentials(self) -> dict[str, CredentialsDict]:
        """Get a copy of all previously retrieved credentials.

        Returns:
            Dictionary mapping URLs to their retrieved credentials
        """
        return self._retrieved_credentials.copy()

    @staticmethod
    def patch_structured_completion(
        arg_index: int,
        replacement_map_fn: Callable[..., dict[str, str]],
    ):
        def _patch_structured(
            func: Callable[..., Coroutine[Any, Any, TResponseFormat]],
        ) -> Callable[..., Coroutine[Any, Any, TResponseFormat]]:  # Return an async function
            async def patcher(
                *args: tuple[Any], **kwargs: dict[str, Any]
            ) -> TResponseFormat:  # Make this an async function
                arglist = list(args)
                replacement_map = replacement_map_fn()
                try:
                    original_string = json.dumps(arglist[arg_index], indent=2)
                except Exception as e:
                    raise ValueError(
                        f"Invalid JSON object at index {arg_index} (type={type(arglist[arg_index]).__name__})"
                    ) from e
                og_dict = json.loads(original_string)

                arglist[arg_index] = BaseVault.recursive_replace_mapping(og_dict, replacement_map)  # type: ignore

                retval = await func(*arglist, **kwargs)

                return retval

            return patcher

        return _patch_structured

    @staticmethod
    def recursive_replace_mapping(data: recursive_data, replacement_map: dict[str, str]) -> recursive_data:
        """Recursively replace strings using a mapping dictionary.

        Args:
            data: The input data to process (dict, list, str, or any other type)
            replacement_map: A dictionary mapping strings to their replacements

        Returns:
            The modified data structure with replacements
        """
        if isinstance(data, dict):
            # don't replace in base64
            if "type" in data and data["type"] == "image_url":
                return data  # type: ignore

            # For dictionaries, replace strings in keys and values
            return {
                key: BaseVault.recursive_replace_mapping(value, replacement_map)  # type: ignore
                for key, value in data.items()  # type: ignore
            }
        elif isinstance(data, list):
            # For lists, recursively replace in each element
            return [BaseVault.recursive_replace_mapping(item, replacement_map) for item in data]  # type: ignore
        elif isinstance(data, str):
            # For strings, perform replacements using the mapping
            for old_string, new_string in replacement_map.items():
                data = data.replace(old_string, new_string)

            return data
        else:
            # For other types (int, float, etc.), return as-is
            return data

    def get_replacement_map(self) -> dict[str, str]:
        """Get the current map to replace text from previously used credentials back to their placeholder value.

        Returns:
            Dictionary mapping credential values to their placeholder values
        """
        return {  # pyright: ignore[reportReturnType]
            cred_value: CredentialField.registry[cred_key].placeholder_value
            for creds_dict in self.past_credentials().values()
            for cred_key, cred_value in creds_dict.items()
        }

    def contains_credentials(self, action: BaseAction) -> bool:
        """Check if the action contains credentials.

        A value holds a credential only if it is exactly a placeholder (ignoring surrounding whitespace), or a
        value already replaced by the vault. Only fill-type actions carry credentials.

        Args:
            action: The action to check for credentials

        Returns:
            True if the action contains credential placeholders, False otherwise
        """
        return any(
            isinstance(value, ValueWithPlaceholder) or CredentialField.from_placeholder(value) is not None
            for value in fill_values(action)
        )

    def has_unresolved_placeholders(self, action: BaseAction) -> bool:
        """Check if the action still holds credential placeholders that have not been replaced yet.

        Values already replaced by the vault (`ValueWithPlaceholder`) serialize back to their placeholder,
        so `contains_credentials` is still true for them: they must not be replaced a second time.
        A value is a placeholder only if it is exactly one (ignoring surrounding whitespace): a value that merely
        contains a placeholder (e.g. 'John Doe Corp') is a regular value.
        Only fill-type actions support credential replacement: other actions always return False.
        """
        return any(
            isinstance(value, str) and CredentialField.from_placeholder(value) is not None
            for value in fill_values(action)
        )

    @staticmethod
    def _credentials_from_env(url: str) -> CredentialsDict:
        root_domain = get_root_domain(url)
        url_env = root_domain.replace(".", "_").upper()
        creds: CredentialsDict = {}  # pyright: ignore[reportAssignmentType]
        env_var_names: list[str] = []
        for key in CredentialField.registry.keys():
            env_var = f"{url_env}_{key.upper()}"
            env_var_names.append(env_var)
            env_var = os.getenv(env_var)
            if env_var is not None:
                creds[key] = env_var
        if len(creds) == 0:
            raise ValueError(
                f"No credentials found in the environment for {url}. Please set the following variables: {', '.join(env_var_names)}"
            )
        logger.trace(f"[Vault] add creds from env for {url_env}: {creds.keys()}")
        return creds

    def _mfa_code(self, value: str) -> str:
        """Resolve the stored MFA seed to a code; sources with generated codes override this."""
        return totp_code(value)

    def _track_credentials(self, url: str, credentials: CredentialsDict | None) -> CredentialsDict | None:
        if credentials is None:
            return credentials

        # replace the one time passwords by their actual value
        updated_creds: CredentialsDict = {}  # pyright: ignore[reportAssignmentType]
        for key, cred in credentials.items():
            if CredentialField.registry.get(key) is MFAField:
                actual_val = self._mfa_code(cred)  # pyright: ignore[reportArgumentType]
                updated_creds[key] = actual_val
            else:
                updated_creds[key] = cred

        # If credentials are found, track them
        self._retrieved_credentials[url] = updated_creds

        return updated_creds


class BaseVault(VaultState, ABC):
    """Base class for vault implementations that handle credential storage and retrieval."""

    @abstractmethod
    async def _add_credentials(self, url: str, creds: CredentialsDict) -> None:
        """Store credentials for a given URL.

        Args:
            url: The URL to store credentials for
            creds: Dictionary containing the credentials to store
        """
        pass

    def add_credentials(self, url: str, **kwargs: Unpack[CredentialsDict]) -> None:
        return run_sync(self.add_credentials_async(url, **kwargs))

    @profiler.profiled()
    async def add_credentials_async(self, url: str, **kwargs: Unpack[CredentialsDict]) -> None:
        """Store credentials for a given URL.

        Args:
            url: The URL to store credentials for
            **kwargs: Credential key-value pairs to store

        Raises:
            ValueError: If an invalid MFA secret code is provided
        """
        secret = kwargs.get("mfa_secret")
        if secret is not None:
            try:
                _ = totp_code(secret)
            except Exception as e:
                raise ValueError("Invalid MFA secret code: did you try to store an OTP instead of a secret?") from e

        return await self._add_credentials(url=url, creds=kwargs)

    def set_credit_card(self, **kwargs: Unpack[CreditCardDict]) -> None:
        return run_sync(self.set_credit_card_async(**kwargs))

    @profiler.profiled()
    @abstractmethod
    async def set_credit_card_async(self, **kwargs: Unpack[CreditCardDict]) -> None:
        """Store credit card information (one for the whole vault).

        Args:
            **kwargs: Credit card information to store
        """
        pass

    def get_credit_card(self) -> CreditCardDict:
        return run_sync(self.get_credit_card_async())

    @profiler.profiled()
    @abstractmethod
    async def get_credit_card_async(self) -> CreditCardDict:
        """Retrieve credit card information (one for the whole vault).

        Returns:
            Dictionary containing credit card information
        """
        pass

    def delete_credit_card(self) -> None:
        return run_sync(self.delete_credit_card_async())

    @profiler.profiled()
    @abstractmethod
    async def delete_credit_card_async(self) -> None:
        """Remove saved credit card information."""
        pass

    def delete_credentials(self, url: str) -> None:
        return run_sync(self.delete_credentials_async(url=url))

    @profiler.profiled()
    @abstractmethod
    async def delete_credentials_async(self, url: str) -> None:
        """Remove credentials for a given URL.

        Args:
            url: The URL to remove credentials for
        """
        pass

    def list_credentials(self) -> list[Credential]:
        return run_sync(self.list_credentials_async())

    @profiler.profiled()
    @abstractmethod
    async def list_credentials_async(self) -> list[Credential]:
        """List urls for which we hold credentials.

        Returns:
            List of Credential objects containing URL information
        """
        pass

    def has_credential(self, url: str) -> bool:
        return run_sync(self.has_credential_async(url=url))

    async def has_credential_async(self, url: str) -> bool:
        """Check whether we hold a credential for a given website.

        Args:
            url: The URL to check for credentials

        Returns:
            True if credentials exist for the URL, False otherwise
        """
        current_creds = await self.list_credentials_async()
        urls = {cred.url for cred in current_creds}
        return url in urls

    def add_credentials_from_env(self, url: str) -> None:
        return run_sync(self.add_credentials_from_env_async(url=url))

    async def add_credentials_from_env_async(self, url: str) -> None:
        """Add credentials from environment variables for a given URL.

        You should set the following environment variables for a given URL, i.e github.com:

        GITHUB_COM_EMAIL="user@example.org"
        GITHUB_COM_PASSWORD="mycoolpassword" # pragma: allowlist secret
        GITHUB_COM_USERNAME="cooljohnny1567"
        GITHUB_COM_MFA_SECRET="999779"

        Args:
            url: The URL to add credentials for

        Raises:
            ValueError: If no credentials are found in the environment variables
        """
        await self.add_credentials_async(url=url, **self._credentials_from_env(url))

    def get_credentials(self, url: str) -> CredentialsDict | None:
        return run_sync(self.get_credentials_async(url=url))

    @profiler.profiled()  # noqa: F821
    async def get_credentials_async(self, url: str) -> CredentialsDict | None:
        """Get credentials for a given URL.

        Args:
            url: The URL to get credentials for

        Returns:
            Dictionary containing the credentials for the given URL, or None if no credentials exist
        """
        credentials = await self._get_credentials_impl(url)

        return self._track_credentials(url, credentials)

    @abstractmethod
    async def _get_credentials_impl(self, url: str) -> CredentialsDict | None:
        """Abstract method to be implemented by child classes for actual credential retrieval.

        Args:
            url: The URL to get credentials for

        Returns:
            Dictionary containing the credentials for the given URL, or None if no credentials exist
        """
        pass

    async def _get_credit_card_for_replacement(self, cred_key: str) -> CreditCardDict:
        try:
            card = await self.get_credit_card_async()
        except Exception as e:
            # Never log the exception message: vault backends can echo stored values in their errors
            logger.error(f"Error getting credit card from vault ({type(e).__name__})")
            raise VaultLookupError(cred_key, type(e).__name__) from None
        # tracked like login credentials, so `get_replacement_map()` masks the card values the vault typed
        self._retrieved_credentials[_CREDIT_CARD_KEY] = cast(CredentialsDict, cast(object, dict(card)))
        return card

    async def _get_credentials_for_replacement(self, url: str) -> CredentialsDict:
        try:
            creds_dict = await self.get_credentials_async(url)
        except Exception as e:
            # Never log the exception message: vault backends can echo stored values in their errors
            logger.error(f"Error getting credentials from vault ({type(e).__name__})")
            # Remote vaults raise (e.g. a 404) when they hold no credentials for the URL
            creds_dict = None

        if creds_dict is None:
            raise NoCredentialsFoundError(url)
        return creds_dict

    async def _resolve_credential(self, cred_class: type[CredentialField], url: str) -> str:
        cred_key = cred_class.alias
        creds_dict: CredentialsDict | CreditCardDict
        if cred_class in CARD_FIELDS:
            creds_dict = await self._get_credit_card_for_replacement(cred_key)
        else:
            # Login credentials belong to the site of an http(s) page: a file:, data:, about: or extension page
            # has none, so the vault is never queried for it.
            scheme = urlsplit(url.strip()).scheme.lower()
            if scheme not in _WEB_SCHEMES:
                raise NonWebCredentialPageError(cred_key, scheme)
            creds_dict = await self._get_credentials_for_replacement(url)

        cred_value = get_with_fallback(creds_dict, cred_key)
        if cred_value is None:
            raise MissingCredentialFieldError(cred_key)
        return cred_value

    async def replace_credentials(
        self, action: BaseAction, attrs: LocatorAttributes, snapshot: BrowserSnapshot
    ) -> BaseAction:
        """Replace credentials in the action with actual values from the vault.

        Only values that are exactly a placeholder (ignoring surrounding whitespace) are replaced. Values that were
        already replaced (`ValueWithPlaceholder`) and regular values are left untouched.

        A login placeholder (email, username, password, MFA) or a secret card placeholder (card CVV, card expiration)
        that cannot be resolved raises, so the literal placeholder is never typed into the page. A card holder or
        card number placeholder that cannot be resolved is also an ordinary value (e.g. 'John Doe' or the
        '4242 4242 4242 4242' test card), so it is left untouched and filled as-is.

        Args:
            action: The action to replace credentials in
            attrs: Locator attributes for validation
            snapshot: Browser snapshot containing URL information

        Returns:
            Modified action with replaced credentials

        Raises:
            ValueError: If the action type is not supported
            CredentialReplacementError: If a placeholder other than card holder or card number cannot be replaced
            NoCredentialsFoundError: If the vault has no credentials for the page or the lookup fails (login field)
        """
        # Get credentials for current domain

        if not isinstance(
            action, (MultiFactorFillAction, FillAction, FallbackFillAction, FormFillAction, SelectDropdownOptionAction)
        ):
            raise ValueError(f"Cant put credentials for action type {type(action)}")

        values_to_replace = action.value if isinstance(action, FormFillAction) else {"key": action.value}

        # Every key is checked before any value is resolved: a placeholder under another kind of key fails the action
        # with nothing read from the vault and nothing written into the action, whatever the order of its keys.
        mismatched_plain_text: set[str] = set()
        if isinstance(action, FormFillAction):
            for action_key, original_action_value in values_to_replace.items():
                if isinstance(original_action_value, ValueWithPlaceholder):
                    continue
                cred_class = CredentialField.from_placeholder(original_action_value)
                if cred_class is None:
                    continue
                # A form fill's key names the field its value is typed into, as a single fill's element does: a
                # placeholder under a key of another kind of field is never resolved.
                allowed_keys = FORM_FILL_CREDENTIAL_KEYS.get(cred_class, frozenset())
                if str(action_key) in allowed_keys:
                    continue
                if cred_class in PLAIN_TEXT_PLACEHOLDER_FIELDS:
                    # 'John Doe' as a full name, '4242 4242 4242 4242' as a phone: the ordinary text, never the card
                    mismatched_plain_text.add(str(action_key))
                    continue
                raise FormFillCredentialKeyError(cred_class.alias, str(action_key), allowed_keys)

        for action_key, original_action_value in values_to_replace.items():
            if isinstance(original_action_value, ValueWithPlaceholder):
                # already replaced: replacing again would treat the real value as a placeholder
                continue

            cred_class = CredentialField.from_placeholder(original_action_value)
            if cred_class is None:
                # regular value (e.g. a first name, or a value that merely contains a placeholder): nothing to replace
                continue

            placeholder_value = cred_class.placeholder_value
            cred_key = cred_class.alias

            if str(action_key) in mismatched_plain_text:
                # the ordinary text under a key of another kind of field (checked above)
                continue

            if (
                not isinstance(action, FormFillAction)
                and cred_class in PLAIN_TEXT_PLACEHOLDER_FIELDS
                and not cred_class(value=placeholder_value).validate_element(attrs)
            ):
                # Preserve v2's ordinary-text behavior outside payment inputs.
                continue

            if not isinstance(action, FormFillAction) and cred_class not in CARD_FIELDS and attrs.frame_origins:
                # Refuse cross-origin / opaque iframes before querying the vault so no secret is fetched or typed.
                # Card fields are exempt: credit cards are vault-global and payment widgets (Stripe, Adyen, ...)
                # legitimately live inside cross-origin PCI iframes.
                validate_credential_frame_origins(
                    cred_key=cred_key,
                    page_url=snapshot.metadata.url,
                    frame_origins=attrs.frame_origins,
                    allowed_iframe_origins=self._allowed_iframe_origins,
                )

            # Refuse plain-http pages and frames, for login and card fields alike, before querying the vault so no
            # secret is fetched or typed (form fill only fills the top-level document, whose URL this checks).
            try:
                validate_credential_transport(cred_key, snapshot.metadata.url, attrs.frame_origins)
            except InsecurePageCredentialError:
                if cred_class in PLAIN_TEXT_PLACEHOLDER_FIELDS and not _is_payment_target(
                    action, str(action_key), attrs
                ):
                    # 'John Doe' in a name field, not a payment field: the ordinary text, never the card
                    logger.info(f"[Vault] Page isn't https: {cred_key!r} in a non-payment field is filled as-is")
                    continue
                raise

            try:
                cred_value = await self._resolve_credential(cred_class, snapshot.metadata.url)
            except (CredentialReplacementError, NoCredentialsFoundError) as e:
                if cred_class not in FILLED_AS_IS_WHEN_UNRESOLVED:
                    # Typing the literal placeholder (e.g. into a login form) is never what the caller wants
                    raise
                # Card holder and number placeholders are also ordinary values (e.g. 'John Doe'): type them as-is
                logger.info(
                    f"[Vault] No vault credential for the {cred_key!r} placeholder ({type(e).__name__}), filling the value as-is"
                )
                continue

            cred_instance = cred_class(value=cred_value)
            # validate because element chosen by llm (a form fill's element is checked when it is found, right before
            # typing: `make_form_fill_field_verifiers`)
            if not isinstance(action, FormFillAction) and not cred_instance.validate_element(attrs):
                # A known placeholder targets an element that fails the field's validation
                # (e.g. a password placeholder on a <label> instead of the password input).
                # Raise so the literal placeholder is never typed into the page.
                raise CredentialFieldValidationError(placeholder_value, cred_key, attrs.type, attrs.outerHTML)

            source_url = None if cred_class in CARD_FIELDS else snapshot.metadata.url
            if not isinstance(action, FormFillAction):
                action.value = ValueWithPlaceholder(cred_value, placeholder_value, source_url=source_url)

                # replace fill action if mfa but agent chose the wrong action
                if cred_class is MFAField and isinstance(action, FillAction):
                    action = MultiFactorFillAction(
                        id=action.id,
                        selector=action.selector,
                        value=action.value,
                        clear_before_fill=action.clear_before_fill,
                        press_enter=action.press_enter,
                        text_label=action.text_label,
                        accessible_name=action.accessible_name,
                        timeout=action.timeout,
                    )
            else:
                assert isinstance(action.value, dict)
                action.value[action_key] = ValueWithPlaceholder(cred_value, placeholder_value, source_url=source_url)  # pyright: ignore [reportArgumentType]

        return action
