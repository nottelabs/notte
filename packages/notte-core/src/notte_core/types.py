import datetime as dt
import json
import os
import re
import warnings
from enum import StrEnum
from pathlib import Path
from types import NoneType
from typing import Annotated, Any, ClassVar, Generic, Literal, Required, Self, cast, get_args

from pydantic import (
    AliasChoices,
    BaseModel,
    ConfigDict,
    Field,
    PrivateAttr,
    RootModel,
    SerializationInfo,
    SerializerFunctionWrapHandler,
    StrictBool,
    ValidationInfo,
    computed_field,
    field_validator,
    model_serializer,
    model_validator,
)
from pydantic.main import IncEx
from pyotp import TOTP
from typing_extensions import NotRequired, TypedDict, TypeVar, deprecated, override

from notte_core.act.types import ActResult as ActResult
from notte_core.act.types import Choice as Choice
from notte_core.actions import ActionUnion as ActionUnion
from notte_core.actions import ActionValidation as ActionValidation
from notte_core.actions import BaseAction as BaseAction
from notte_core.actions import BrowserAction as BrowserAction
from notte_core.actions import InteractionAction as InteractionAction
from notte_core.config import BrowserType as BrowserType
from notte_core.config import PerceptionType as PerceptionType
from notte_core.config import PlaywrightProxySettings as PlaywrightProxySettings
from notte_core.config import config
from notte_core.credentials.base import Credential as Credential
from notte_core.credentials.base import CredentialsDict as CredentialsDict
from notte_core.credentials.base import CreditCardDict as CreditCardDict
from notte_core.data import DataSpace as DataSpace
from notte_core.dom_tree import NodeSelectors as NodeSelectors
from notte_core.observation import ExecutionResult as ExecutionResult
from notte_core.observation import Observation as Observation
from notte_core.schema import convert_response_format_to_pydantic_model
from notte_core.snapshot import TabsData as TabsData

# Re-export FileInfo from notte_core for use in SDK
from notte_core.storage import FileInfo as FileInfo  # noqa: E402
from notte_core.url import (
    PRESIGNED_REDIRECT_REFUSAL,
    get_root_domain,
    presigned_download_refusal,
    redacted_request_error,
)

# ############################################################
# Session Management
# ############################################################


DEFAULT_SESSION_IDLE_TIMEOUT_IN_MINUTES = 3
DEFAULT_SESSION_MAX_DURATION_IN_MINUTES = 15
DEFAULT_MAX_NB_ACTIONS = 100
DEFAULT_LIMIT_LIST_ITEMS = 10

DEFAULT_HEADLESS_VIEWPORT_WIDTH = 1280
DEFAULT_HEADLESS_VIEWPORT_HEIGHT = 1080

DEFAULT_VIEWPORT_WIDTH = config.viewport_width
DEFAULT_VIEWPORT_HEIGHT = config.viewport_height

AspectRatio = Literal["5:4", "16:9"]
DialogPolicy = Literal["auto", "client"]
SessionOs = Literal["windows", "macos", "android"]

DEFAULT_BROWSER_TYPE = config.browser_type
DEFAULT_USER_AGENT = config.user_agent
DEFAULT_CHROME_ARGS = config.chrome_args


class _RawRequestObject(BaseModel):
    """Opt-in raw construction for remote requests; normal construction still validates."""

    _raw_input: bool = PrivateAttr(default=False)

    @classmethod
    def from_raw(cls, data: dict[str, Any]) -> Self:
        result = cls.model_construct(**data)
        # model_construct can invoke model_post_init (e.g. cookie normalization).
        # Restore caller values and unknown fields; the server owns validation.
        result.__dict__.update(data)
        result.__pydantic_fields_set__ = set(data)
        result._raw_input = True
        return result

    @model_serializer(mode="wrap")
    def serialize_raw(self, handler: SerializerFunctionWrapHandler, info: SerializationInfo) -> Any:
        if not self._raw_input:
            return handler(self)
        data = {key: value for key, value in dict(self).items() if key in self.model_fields_set}
        if info.exclude_defaults:
            fields = type(self).model_fields
            data = {
                key: value
                for key, value in data.items()
                if key not in fields or value != fields[key].get_default(call_default_factory=True)
            }
        return RootModel[dict[str, Any]](data).model_dump(
            mode=info.mode,
            include=cast("IncEx | None", info.include),
            exclude=cast("IncEx | None", info.exclude),
            exclude_none=info.exclude_none,
            exclude_unset=info.exclude_unset,
            exclude_defaults=info.exclude_defaults,
            by_alias=info.by_alias,
            context=info.context,
            serialize_as_any=info.serialize_as_any,
            round_trip=info.round_trip,
        )


class SdkRequest(_RawRequestObject):
    # forbid extra fields in request
    model_config: ClassVar[ConfigDict] = ConfigDict(extra="forbid")


class SdkResponse(BaseModel):
    # allow extra fields in response
    pass


class ExecutionResponse(SdkResponse):
    """Used for page operation like setting cookies"""

    success: Annotated[bool, Field(description="Whether the operation was successful")]
    message: Annotated[str, Field(description="A message describing the operation")]


ProxyGeolocationCountryCode = Literal[
    "ad",
    "ae",
    "af",
    "ag",
    "ai",
    "al",
    "am",
    "ao",
    "ar",
    "at",
    "au",
    "aw",
    "az",
    "ba",
    "bb",
    "bd",
    "be",
    "bf",
    "bg",
    "bh",
    "bi",
    "bj",
    "bm",
    "bn",
    "bo",
    "bq",
    "br",
    "bs",
    "bt",
    "bw",
    "by",
    "bz",
    "ca",
    "cd",
    "cg",
    "ch",
    "ci",
    "cl",
    "cm",
    "cn",
    "co",
    "cr",
    "cu",
    "cv",
    "cw",
    "cy",
    "cz",
    "de",
    "dj",
    "dk",
    "dm",
    "do",
    "dz",
    "ec",
    "ee",
    "eg",
    "es",
    "et",
    "fi",
    "fj",
    "fr",
    "ga",
    "gb",
    "gd",
    "ge",
    "gf",
    "gg",
    "gh",
    "gi",
    "gm",
    "gn",
    "gp",
    "gq",
    "gr",
    "gt",
    "gu",
    "gw",
    "gy",
    "hk",
    "hn",
    "hr",
    "ht",
    "hu",
    "id",
    "ie",
    "il",
    "im",
    "in",
    "iq",
    "ir",
    "is",
    "it",
    "je",
    "jm",
    "jo",
    "jp",
    "ke",
    "kg",
    "kh",
    "kn",
    "kr",
    "kw",
    "ky",
    "kz",
    "la",
    "lb",
    "lc",
    "lk",
    "lr",
    "ls",
    "lt",
    "lu",
    "lv",
    "ly",
    "ma",
    "md",
    "me",
    "mf",
    "mg",
    "mk",
    "ml",
    "mm",
    "mn",
    "mo",
    "mq",
    "mr",
    "mt",
    "mu",
    "mv",
    "mw",
    "mx",
    "my",
    "mz",
    "na",
    "nc",
    "ne",
    "ng",
    "ni",
    "nl",
    "no",
    "np",
    "nz",
    "om",
    "pa",
    "pe",
    "pf",
    "pg",
    "ph",
    "pk",
    "pl",
    "pr",
    "ps",
    "pt",
    "py",
    "qa",
    "re",
    "ro",
    "rs",
    "ru",
    "rw",
    "sa",
    "sc",
    "sd",
    "se",
    "sg",
    "si",
    "sk",
    "sl",
    "sm",
    "sn",
    "so",
    "sr",
    "ss",
    "st",
    "sv",
    "sx",
    "sy",
    "sz",
    "tc",
    "tg",
    "th",
    "tj",
    "tm",
    "tn",
    "tr",
    "tt",
    "tw",
    "tz",
    "ua",
    "ug",
    "us",
    "uy",
    "uz",
    "vc",
    "ve",
    "vg",
    "vi",
    "vn",
    "ye",
    "za",
    "zm",
    "zw",
]
"""Literal type alias for all valid proxy geolocation country codes.
Must be kept in sync with ProxyGeolocationCountry enum values.
"""


class ProxyGeolocationCountry(StrEnum):
    ANDORRA = "ad"
    UNITED_ARAB_EMIRATES = "ae"
    AFGHANISTAN = "af"
    ANTIGUA_AND_BARBUDA = "ag"
    ANGUILLA = "ai"
    ALBANIA = "al"
    ARMENIA = "am"
    ANGOLA = "ao"
    ARGENTINA = "ar"
    AUSTRIA = "at"
    AUSTRALIA = "au"
    ARUBA = "aw"
    AZERBAIJAN = "az"
    BOSNIA_AND_HERZEGOVINA = "ba"
    BARBADOS = "bb"
    BANGLADESH = "bd"
    BELGIUM = "be"
    BURKINA_FASO = "bf"
    BULGARIA = "bg"
    BAHRAIN = "bh"
    BURUNDI = "bi"
    BENIN = "bj"
    BERMUDA = "bm"
    BRUNEI = "bn"
    BOLIVIA = "bo"
    CARIBBEAN_NETHERLANDS = "bq"
    BRAZIL = "br"
    BAHAMAS = "bs"
    BHUTAN = "bt"
    BOTSWANA = "bw"
    BELARUS = "by"
    BELIZE = "bz"
    CANADA = "ca"
    DEMOCRATIC_REPUBLIC_OF_THE_CONGO = "cd"
    REPUBLIC_OF_THE_CONGO = "cg"
    SWITZERLAND = "ch"
    COTE_D_IVOIRE = "ci"
    CHILE = "cl"
    CAMEROON = "cm"
    CHINA = "cn"
    COLOMBIA = "co"
    COSTA_RICA = "cr"
    CUBA = "cu"
    CAPE_VERDE = "cv"
    CURACAO = "cw"
    CYPRUS = "cy"
    CZECH_REPUBLIC = "cz"
    GERMANY = "de"
    DJIBOUTI = "dj"
    DENMARK = "dk"
    DOMINICA = "dm"
    DOMINICAN_REPUBLIC = "do"
    ALGERIA = "dz"
    ECUADOR = "ec"
    ESTONIA = "ee"
    EGYPT = "eg"
    SPAIN = "es"
    ETHIOPIA = "et"
    FINLAND = "fi"
    FIJI = "fj"
    FRANCE = "fr"
    GABON = "ga"
    UNITED_KINGDOM = "gb"
    GRENADA = "gd"
    GEORGIA = "ge"
    FRENCH_GUIANA = "gf"
    GUERNSEY = "gg"
    GHANA = "gh"
    GIBRALTAR = "gi"
    GAMBIA = "gm"
    GUINEA = "gn"
    GUADELOUPE = "gp"
    EQUATORIAL_GUINEA = "gq"
    GREECE = "gr"
    GUATEMALA = "gt"
    GUAM = "gu"
    GUINEA_BISSAU = "gw"
    GUYANA = "gy"
    HONG_KONG = "hk"
    HONDURAS = "hn"
    CROATIA = "hr"
    HAITI = "ht"
    HUNGARY = "hu"
    INDONESIA = "id"
    IRELAND = "ie"
    ISRAEL = "il"
    ISLE_OF_MAN = "im"
    INDIA = "in"
    IRAQ = "iq"
    IRAN = "ir"
    ICELAND = "is"
    ITALY = "it"
    JERSEY = "je"
    JAMAICA = "jm"
    JORDAN = "jo"
    JAPAN = "jp"
    KENYA = "ke"
    KYRGYZSTAN = "kg"
    CAMBODIA = "kh"
    SAINT_KITTS_AND_NEVIS = "kn"
    SOUTH_KOREA = "kr"
    KUWAIT = "kw"
    CAYMAN_ISLANDS = "ky"
    KAZAKHSTAN = "kz"
    LAOS = "la"
    LEBANON = "lb"
    SAINT_LUCIA = "lc"
    SRI_LANKA = "lk"
    LIBERIA = "lr"
    LESOTHO = "ls"
    LITHUANIA = "lt"
    LUXEMBOURG = "lu"
    LATVIA = "lv"
    LIBYA = "ly"
    MOROCCO = "ma"
    MOLDOVA = "md"
    MONTENEGRO = "me"
    SAINT_MARTIN = "mf"
    MADAGASCAR = "mg"
    NORTH_MACEDONIA = "mk"
    MALI = "ml"
    MYANMAR = "mm"
    MONGOLIA = "mn"
    MACAO = "mo"
    MARTINIQUE = "mq"
    MAURITANIA = "mr"
    MALTA = "mt"
    MAURITIUS = "mu"
    MALDIVES = "mv"
    MALAWI = "mw"
    MEXICO = "mx"
    MALAYSIA = "my"
    MOZAMBIQUE = "mz"
    NAMIBIA = "na"
    NEW_CALEDONIA = "nc"
    NIGER = "ne"
    NIGERIA = "ng"
    NICARAGUA = "ni"
    NETHERLANDS = "nl"
    NORWAY = "no"
    NEPAL = "np"
    NEW_ZEALAND = "nz"
    OMAN = "om"
    PANAMA = "pa"
    PERU = "pe"
    FRENCH_POLYNESIA = "pf"
    PAPUA_NEW_GUINEA = "pg"
    PHILIPPINES = "ph"
    PAKISTAN = "pk"
    POLAND = "pl"
    PUERTO_RICO = "pr"
    STATE_OF_PALESTINE = "ps"
    PORTUGAL = "pt"
    PARAGUAY = "py"
    QATAR = "qa"
    REUNION = "re"
    ROMANIA = "ro"
    SERBIA = "rs"
    RUSSIA = "ru"
    RWANDA = "rw"
    SAUDI_ARABIA = "sa"
    SEYCHELLES = "sc"
    SUDAN = "sd"
    SWEDEN = "se"
    SINGAPORE = "sg"
    SLOVENIA = "si"
    SLOVAKIA = "sk"
    SIERRA_LEONE = "sl"
    SAN_MARINO = "sm"
    SENEGAL = "sn"
    SOMALIA = "so"
    SURINAME = "sr"
    SOUTH_SUDAN = "ss"
    SAO_TOME_AND_PRINCIPE = "st"
    EL_SALVADOR = "sv"
    SINT_MAARTEN = "sx"
    SYRIA = "sy"
    SWAZILAND = "sz"
    TURKS_AND_CAICOS_ISLANDS = "tc"
    TOGO = "tg"
    THAILAND = "th"
    TAJIKISTAN = "tj"
    TURKMENISTAN = "tm"
    TUNISIA = "tn"
    TURKEY = "tr"
    TRINIDAD_AND_TOBAGO = "tt"
    TAIWAN_PROVINCE = "tw"
    TANZANIA = "tz"
    UKRAINE = "ua"
    UGANDA = "ug"
    UNITED_STATES = "us"
    URUGUAY = "uy"
    UZBEKISTAN = "uz"
    SAINT_VINCENT_AND_THE_GRENADINES = "vc"
    VENEZUELA = "ve"
    BRITISH_VIRGIN_ISLANDS = "vg"
    UNITED_STATES_VIRGIN_ISLANDS = "vi"
    VIETNAM = "vn"
    YEMEN = "ye"
    SOUTH_AFRICA = "za"
    ZAMBIA = "zm"
    ZIMBABWE = "zw"


class NotteProxy(SdkRequest):
    type: Literal["notte"] = "notte"
    id: str | None = None
    country: ProxyGeolocationCountry | None = None
    city: str | None = None
    sticky_session: Annotated[
        str | None,
        Field(
            description=(
                "Keep the session's exit on one residential IP, shared with a proxy gateway credential "
                "minted with the same `sticky_session`. The IP holds while its residential device stays "
                "online and can change without notice; new connections with the same `sticky_session` then "
                "share a new IP. "
                "1-64 letters, digits or hyphens."
            ),
            pattern=r"^[A-Za-z0-9-]{1,64}$",
        ),
    ] = None
    # TODO: enable domainPattern later on
    # domainPattern: str | None = None

    @model_validator(mode="before")
    @classmethod
    def handle_legacy_geolocation(cls, values: Any) -> dict[str, Any]:
        """Handle backward compatibility with old geolocation syntax."""
        if isinstance(values, dict) and "geolocation" in values:
            geolocation: Any = values.pop("geolocation")  # type: ignore[reportUnknownMemberType]
            if isinstance(geolocation, dict):
                # Only set fields if they're not already provided.
                if "country" not in values and "country" in geolocation:
                    values["country"] = geolocation["country"]
                if "city" not in values and "city" in geolocation:
                    values["city"] = geolocation["city"]
        return values  # type: ignore[return-value]

    @model_serializer(mode="wrap")
    def omit_unset_sticky_session(self, handler: SerializerFunctionWrapHandler, info: SerializationInfo) -> Any:
        data: Any = _RawRequestObject.serialize_raw(self, handler, info)
        if not isinstance(data, dict):
            return data
        fields = cast(dict[str, Any], data)
        # APIs that predate `sticky_session` reject it, even as null.
        if "sticky_session" in fields and fields["sticky_session"] is None:
            fields = {key: value for key, value in fields.items() if key != "sticky_session"}
        return fields

    @field_validator("city")
    @classmethod
    def validate_city(cls, value: str | None) -> str | None:
        if value is None:
            return None
        city = value.strip()
        if not city:
            raise ValueError("city must be a non-empty string")
        return city

    @staticmethod
    def _resolve_proxy_id(proxy_id: str | None, kwargs: dict[str, Any]) -> str | None:
        legacy_id = kwargs.pop("id", None)
        if kwargs:
            unexpected = next(iter(kwargs))
            raise TypeError(f"Unexpected keyword argument: {unexpected}")
        if proxy_id is not None and legacy_id is not None:
            raise ValueError("Cannot provide both proxy_id and id")
        return proxy_id if proxy_id is not None else legacy_id

    @classmethod
    @override
    def from_raw(cls, data: dict[str, Any]) -> Self:
        data = dict(data)
        if "country" in data:
            data["country"] = next(
                (item for item in ProxyGeolocationCountry if item == data["country"]), data["country"]
            )
        return super().from_raw(data)

    @staticmethod
    def from_country(
        country: str, proxy_id: str | None = None, sticky_session: str | None = None, **kwargs: Any
    ) -> "NotteProxy":
        data: dict[str, Any] = dict(id=NotteProxy._resolve_proxy_id(proxy_id, kwargs), country=country)
        if sticky_session is not None:
            data["sticky_session"] = sticky_session
        proxy = NotteProxy.from_raw(data)
        proxy._raw_input = False
        return proxy

    @staticmethod
    def from_city(
        city: str, proxy_id: str | None = None, sticky_session: str | None = None, **kwargs: Any
    ) -> "NotteProxy":
        data: dict[str, Any] = dict(id=NotteProxy._resolve_proxy_id(proxy_id, kwargs), city=city)
        if sticky_session is not None:
            data["sticky_session"] = sticky_session
        return NotteProxy.model_construct(**data)


class ExternalProxy(SdkRequest):
    type: Literal["external"] = "external"
    server: str
    username: str | None = None
    password: str | None = None
    bypass: str | None = None

    @staticmethod
    def from_env(suffix: str | None = None) -> "ExternalProxy":
        str_suffix = f"_{suffix}" if suffix is not None else ""
        server = os.getenv(f"PROXY_URL{str_suffix}")
        username = os.getenv(f"PROXY_USERNAME{str_suffix}")
        password = os.getenv(f"PROXY_PASSWORD{str_suffix}")
        bypass = os.getenv(f"PROXY_BYPASS{str_suffix}")
        if server is None:
            raise ValueError(f"PROXY_URL{str_suffix} must be set")
        return ExternalProxy(
            server=server,
            username=username,
            password=password,
            bypass=bypass,
        )


class TailnetProxy(SdkRequest):
    type: Literal["tailnet"] = "tailnet"
    # Leave both unset to use the Tailscale OAuth client connected to your
    # workspace in the Notte console (Settings > Integrations).
    oauth_client_id: str | None = None
    oauth_client_secret: str | None = None
    # Tailnet device to use as an exit node for public traffic, by hostname,
    # MagicDNS name, or Tailscale IP. When unset, only tailnet addresses are
    # routed through the tailnet.
    exit_node: str | None = None


_SECRET_PROXY_HOST_LABEL = re.compile(r"^[^\s/:*?#@\[\]\\.]+$")
# A host preset: a host list Notte maintains, such as `@payments`. The API decides which exist.
_SECRET_PROXY_HOST_PRESET = re.compile(r"^@[a-z0-9-]+(?::[a-z0-9.-]+)?$")


class SecretProxy(SdkRequest):
    """Your own TLS-intercepting proxy that swaps stand-in values for secrets.

    Traffic to `hosts` is routed through this proxy, which decrypts it, replaces the stand-in
    values typed in the browser with the real secrets, and opens its own connection to the
    destination. The proxy must forward that traffic to an exit itself. All other traffic uses
    the session's other proxy entry (or a direct connection when there is none).

    Leave `server` unset to use the workspace's saved secret proxy: the fields you set then
    replace the saved ones for this session.

    At most one `secret` entry is allowed per session, and it cannot be combined with a
    `tailnet` entry.
    """

    # Validation errors must not echo the proxy password or a pasted private key.
    model_config: ClassVar[ConfigDict] = ConfigDict(extra="forbid", hide_input_in_errors=True)

    type: Literal["secret"] = "secret"
    server: Annotated[
        str | None,
        Field(
            description=(
                "The secret proxy, as http://host:port or https://host:port on a public address. "
                "Leave it unset to use the workspace's saved secret proxy."
            )
        ),
    ] = None
    username: Annotated[str | None, Field(description="Basic auth username for the secret proxy.")] = None
    password: Annotated[
        str | None,
        Field(description="Basic auth password for the secret proxy. Never stored or returned.", repr=False),
    ] = None
    ca_certificate: Annotated[
        str | None,
        Field(
            description=(
                "PEM CA certificates the browser trusts for this session: for the secret proxy itself and for "
                "the certificates it presents for `hosts`. At most 16384 bytes; each must be a CA and not "
                "expired. Never include a private key."
            )
        ),
    ] = None
    hosts: Annotated[
        list[str] | None,
        Field(
            description=(
                "Hosts routed through the secret proxy: exact hostnames or a leading '*.' wildcard, without "
                "scheme, path or port, or a host preset Notte maintains, such as '@payments'. A bare '*' is "
                "not allowed. Required with `server`."
            ),
            min_length=1,
        ),
    ] = None

    @field_validator("server")
    @classmethod
    def validate_server(cls, value: str | None) -> str | None:
        if value is None:
            return None
        scheme, separator, rest = value.partition("://")
        if not separator or scheme.lower() not in ("http", "https") or not rest.strip("/"):
            raise ValueError("secret proxy server must be http://host:port or https://host:port")
        return value

    @field_validator("hosts")
    @classmethod
    def validate_hosts(cls, value: list[str] | None) -> list[str] | None:
        for host in value or []:
            stripped = host.strip()
            if _SECRET_PROXY_HOST_PRESET.match(stripped.lower()):
                continue
            name = stripped.removeprefix("*.")
            if not name or not all(_SECRET_PROXY_HOST_LABEL.match(label) for label in name.split(".")):
                raise ValueError(
                    f"secret proxy host {host!r} must be an exact hostname or a leading '*.' wildcard, "
                    + "without a bare '*', scheme, path or port"
                )
        return value

    @field_validator("ca_certificate")
    @classmethod
    def validate_ca_certificate(cls, value: str | None) -> str | None:
        if value is not None and "PRIVATE KEY" in value:
            raise ValueError(
                "ca_certificate contains a private key. Send only the CA certificate, "
                + "and rotate that key: it is no longer secret"
            )
        return value

    @model_validator(mode="after")
    def validate_hosts_with_server(self) -> "SecretProxy":
        if self.server is not None and self.hosts is None:
            raise ValueError("secret proxy hosts are required with server")
        return self


class SecretProxyDict(TypedDict, total=False):
    type: Literal["secret"]
    server: str | None
    username: str | None
    password: str | None
    ca_certificate: str | None
    hosts: list[str] | None


class ExternalProxyDict(TypedDict, total=False):
    type: Literal["external"]
    server: Required[str]
    username: str | None
    password: str | None
    bypass: str | None


class NotteProxyDict(TypedDict, total=False):
    type: Literal["notte"]
    id: str | None
    country: ProxyGeolocationCountry | None
    city: str | None
    sticky_session: str | None


class TailnetProxyDict(TypedDict, total=False):
    type: Literal["tailnet"]
    oauth_client_id: str | None
    oauth_client_secret: str | None
    exit_node: str | None


ProxySettings = Annotated[NotteProxy | ExternalProxy | TailnetProxy | SecretProxy, Field(discriminator="type")]
ProxySettingsDict = Annotated[
    NotteProxyDict | ExternalProxyDict | TailnetProxyDict | SecretProxyDict, Field(discriminator="type")
]


def _read_cookie_file(path: str | Path) -> list[dict[str, Any]]:
    path = Path(path)
    if not path.exists():
        raise FileNotFoundError(f"Cookies file not found at {path}")
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


class Cookie(_RawRequestObject):
    # Allow extra fields to be present in the cookie dict
    model_config: ClassVar[ConfigDict] = ConfigDict(extra="ignore")

    name: str
    value: str
    domain: str
    path: str
    httpOnly: bool
    expirationDate: float | None = None
    hostOnly: bool | None = None
    sameSite: Literal["Lax", "None", "Strict"] | None = None
    secure: bool | None = None
    session: bool | None = None
    storeId: str | None = None
    expires: float | None = Field(default=None)
    partitionKey: str | None = None

    @model_validator(mode="before")
    @classmethod
    def validate_expiration(cls, data: dict[str, Any]) -> dict[str, Any]:
        # Handle either expirationDate or expires being provided
        if data.get("expirationDate") is None and data.get("expires") is not None:
            data["expirationDate"] = float(data["expires"])
        elif data.get("expires") is None and data.get("expirationDate") is not None:
            data["expires"] = float(data["expirationDate"])
        return data

    @override
    def model_post_init(self, __context: Any) -> None:
        # Set expires if expirationDate is provided but expires is not
        if self.expirationDate is not None and self.expires is None:
            self.expires = float(self.expirationDate)
        # Set expirationDate if expires is provided but expirationDate is not
        elif self.expires is not None and self.expirationDate is None:
            self.expirationDate = float(self.expires)

        if self.sameSite is not None:
            self.sameSite = self.sameSite.lower()  # type: ignore
            self.sameSite = self.sameSite[0].upper() + self.sameSite[1:]  # type: ignore

    @staticmethod
    def from_json(path: str | Path) -> list["Cookie"]:
        # Validated: local browsers need the normalized `expires`/`sameSite` values.
        return [Cookie.model_validate(cookie) for cookie in _read_cookie_file(path)]

    @staticmethod
    def dump_json(cookies: list["Cookie"], path: str | Path) -> int:
        warnings.warn(
            "Cookie.dump_json is deprecated and will be removed in the next few weeks. Use json.dump(session.get_cookies(), f) instead.",
            DeprecationWarning,
            stacklevel=2,
        )
        path = Path(path)
        cookies_dump = [cookie.model_dump() for cookie in cookies]
        return path.write_text(json.dumps(cookies_dump), encoding="utf-8")


class SetCookiesRequest(SdkRequest):
    cookies: list[Cookie]

    @staticmethod
    def from_json(path: str | Path) -> "SetCookiesRequest":
        # Raw: the API validates and normalizes cookies sent to a remote session.
        cookies = [Cookie.from_raw(cookie) for cookie in _read_cookie_file(path)]
        return SetCookiesRequest.from_raw(dict(cookies=cookies))


class SetCookiesResponse(SdkResponse):
    success: bool
    message: str


class GetCookiesResponse(SdkResponse):
    cookies: list[Cookie]


class SessionOffsetResponse(SdkResponse):
    offset: Annotated[int, Field(description="Current state of the session trajectory")]


class ReplayResponse(SdkResponse):
    """Response containing presigned URLs for session replay."""

    playlist_content: Annotated[
        str | None, Field(description="HLS playlist content with presigned segment URLs", repr=False)
    ] = None
    mp4_url: Annotated[str | None, Field(description="Presigned URL for MP4 download", repr=False)] = None
    expires_at: Annotated[str | None, Field(description="Expiration time of the presigned URLs")] = None
    mouse_manifest_url: Annotated[str | None, Field(description="Presigned mouse replay manifest URL", repr=False)] = (
        None
    )
    mouse_chunk_urls: Annotated[
        list[str] | None, Field(description="Presigned mouse replay chunk URLs", repr=False)
    ] = None
    mouse_next_offset: Annotated[int | None, Field(description="Next mouse replay pagination offset")] = None
    video_start_ms: Annotated[int | None, Field(description="Video start offset in milliseconds")] = None
    video_duration_ms: Annotated[int | None, Field(description="Video duration in milliseconds")] = None

    def download(self, path: str | Path = "replay.mp4") -> Path:
        """Download the MP4 replay to a local file.

        Args:
            path: Destination file path. Defaults to ``replay.mp4`` in the current directory.

        Returns:
            The resolved path to the downloaded file.

        Raises:
            ValueError: If no ``mp4_url`` is available.
            requests.RequestException: If the download fails, including when the URL is not HTTPS (plain HTTP only
                on a loopback host), holds credentials or answers with a redirect, which is never followed. Its
                message names the URL without its signature.
        """
        if self.mp4_url is None:
            raise ValueError("No mp4_url available for download")

        import requests

        refusal = presigned_download_refusal(self.mp4_url)
        if refusal is not None:
            raise requests.exceptions.InvalidURL(refusal)
        try:
            response = requests.get(self.mp4_url, allow_redirects=False)
            response.raise_for_status()
        except requests.RequestException as error:
            # requests and urllib3 put the whole presigned URL, signature included, in their messages.
            raise redacted_request_error(error, self.mp4_url) from None
        if 300 <= response.status_code < 400:
            raise requests.RequestException(PRESIGNED_REDIRECT_REFUSAL, response=response)
        dest = Path(path)
        _ = dest.write_bytes(response.content)
        return dest


# Profile configuration for sessions (defined before SessionStartRequest)


MAX_PROFILE_INDEXED_DB_RULES = 16
_MAX_PROFILE_INDEXED_DB_STORES = 16
_MAX_PROFILE_INDEXED_DB_KEYS = 64
_MAX_PROFILE_INDEXED_DB_NAME_LENGTH = 256
_MAX_PROFILE_INDEXED_DB_KEY_LENGTH = 1024

_IndexedDbName = Annotated[str, Field(min_length=1, max_length=_MAX_PROFILE_INDEXED_DB_NAME_LENGTH)]
_IndexedDbKey = Annotated[str, Field(max_length=_MAX_PROFILE_INDEXED_DB_KEY_LENGTH)]


class _SdkRequestWithoutNone(SdkRequest):
    """An `SdkRequest` whose dump leaves out its `_omit_none` fields while they are None.

    The profile's `indexed_db` and a rule's `stores` and `keys` are optional, and the API forbids
    unknown fields: a request that does not use them must not send them, even as null.
    """

    _omit_none: ClassVar[frozenset[str]] = frozenset()

    @model_serializer(mode="wrap")
    @override
    def serialize_raw(self, handler: SerializerFunctionWrapHandler, info: SerializationInfo) -> Any:
        data = cast(object, super().serialize_raw(handler, info))
        if not isinstance(data, dict):
            return data
        return {
            key: value
            for key, value in cast(dict[str, Any], data).items()
            if value is not None or key not in self._omit_none
        }


class ProfileIndexedDbRuleDict(TypedDict, total=False):
    """One IndexedDB database a profile save keeps, on one origin. See `ProfileIndexedDbRule`."""

    origin: Required[str]
    database: Required[str]
    stores: list[str] | None
    keys: list[str] | None


class ProfileIndexedDbRule(_SdkRequestWithoutNone):
    """One IndexedDB database a profile save keeps, on one origin.

    Only values that can be written as JSON are saved, and a database whose saved JSON passes 1 MiB
    is not saved. A session that loads the profile writes the saved databases back before the
    site's own code runs.
    """

    _omit_none: ClassVar[frozenset[str]] = frozenset({"stores", "keys"})

    origin: Annotated[
        str,
        Field(
            description=(
                "The site's origin, as the browser shows it in `location.origin`: `https://app.example.com`, "
                "with a port only when it is not the default. No path, query or credentials."
            )
        ),
    ]
    database: Annotated[
        _IndexedDbName,
        Field(description="The IndexedDB database name, exactly as the site opens it with `indexedDB.open`."),
    ]
    stores: Annotated[
        Annotated[list[_IndexedDbName], Field(min_length=1, max_length=_MAX_PROFILE_INDEXED_DB_STORES)] | None,
        Field(
            description=(
                "The object stores of the database whose records to keep. The database's other stores are saved "
                f"empty, so the site still finds them. Omit it to keep every store. At most {_MAX_PROFILE_INDEXED_DB_STORES}."
            )
        ),
    ] = None
    keys: Annotated[
        Annotated[list[_IndexedDbKey], Field(min_length=1, max_length=_MAX_PROFILE_INDEXED_DB_KEYS)] | None,
        Field(
            description=(
                "The keys of the records to keep, each an exact string (not a pattern). Records with other keys, "
                f"or with a key that is not a string, are left out. Omit it to keep every record. At most {_MAX_PROFILE_INDEXED_DB_KEYS}."
            )
        ),
    ] = None


ProfileIndexedDbRules = Annotated[list[ProfileIndexedDbRule], Field(max_length=MAX_PROFILE_INDEXED_DB_RULES)]


class SessionProfileDict(TypedDict, total=False):
    id: Required[str]
    persist: bool
    indexed_db: list[ProfileIndexedDbRule] | list[ProfileIndexedDbRuleDict] | None


class SessionProfile(_SdkRequestWithoutNone):
    _omit_none: ClassVar[frozenset[str]] = frozenset({"indexed_db"})

    id: Annotated[str, Field(description="Profile ID to use for this session")]
    persist: Annotated[bool, Field(description="Whether to save browser state to profile on session close")] = False
    indexed_db: Annotated[
        ProfileIndexedDbRules | None,
        Field(
            description=(
                "IndexedDB databases to save into the profile, on top of the ones Notte saves by default, for sites "
                "that keep their sign-in in IndexedDB. Needs `persist=True`. "
                f"At most {MAX_PROFILE_INDEXED_DB_RULES} entries."
            )
        ),
    ] = None

    @model_validator(mode="after")
    def _indexed_db_needs_persist(self) -> Self:
        if self.indexed_db and not self.persist:
            raise ValueError("indexed_db needs persist=True: the rules apply when the session saves into the profile")
        return self


class _SessionStartRequestDict(TypedDict, total=False):
    """Request dictionary for starting a session.

    Args:
        solve_captchas: Whether to try to automatically solve captchas
        max_duration_minutes: Maximum session lifetime in minutes (absolute maximum).
        idle_timeout_minutes: Idle timeout in minutes. Session closes after this period of inactivity.
        proxies: List of custom proxies to use for the session. If True, the default proxies will be used.
        browser_type: The browser type to use. Can be chromium or chrome.
        user_agent: The user agent to use for the session
        chrome_args: Overwrite the chrome instance arguments
        viewport_width: The width of the viewport
        viewport_height: The height of the viewport
        aspect_ratio: Viewport shape preset ("5:4" or "16:9"). Cannot be combined with viewport_width/viewport_height.
        profile: Browser profile configuration for state persistence.
        auth_ids: Up to 10 unique Managed Auth connection IDs. The API verifies them inline and can return an authenticating session while login continues.
        wait_for_authentication: Defaults to True. The SDK waits for authentication readiness through short API calls before returning from start or entering a context manager. When False, start returns after inline verification; call wait_for_auth() before browser actions if login is pending.
        auth_retry: Number of additional retries for transient managed-auth login failures, from 0 to 2. Each retry verifies the session again before submitting credentials. A blocked connection permits one explicit login attempt.
    """

    solve_captchas: bool
    max_duration_minutes: int
    idle_timeout_minutes: int
    proxies: (
        list[ProxySettings] | list[ProxySettingsDict] | bool | ProxyGeolocationCountry | ProxyGeolocationCountryCode
    )
    user_agent: str | None
    chrome_args: list[str] | None
    viewport_width: int | None
    viewport_height: int | None
    aspect_ratio: AspectRatio | None
    profile: SessionProfileDict | SessionProfile | None
    web_bot_auth: bool
    extra_http_headers: dict[str, str] | None
    vault_id: str | None
    auth_ids: list[str]
    wait_for_authentication: bool


_SESSION_TAGS_MAX_KEYS = 20


class SessionStartRequestDict(_SessionStartRequestDict, total=False):
    browser_type: BrowserType
    record_session: bool
    log_session: bool
    auth_retry: int
    """Public request dictionary for starting a remote session."""

    advanced_stealth: bool
    block_ads: bool
    """Block ads and trackers in managed browsers with Basic filtering. Defaults to True."""
    dialog_policy: DialogPolicy
    """Who answers JavaScript dialogs. "auto" (default): Notte dismisses alert, confirm and prompt and
    accepts beforeunload. "client": your CDP client accepts or dismisses them; Notte dismisses one nobody
    answers within 10 seconds."""
    os: SessionOs | None
    """The operating system the session's browser presents: windows, macos or android. When unset, each session
    gets one at random among those the environment offers. An android session is a phone with a mobile viewport
    and touch input; its viewport comes from the device, so it cannot be combined with viewport_width,
    viewport_height or aspect_ratio."""
    preset_id: str | None
    """A launch preset ID (lp_...) from the console's Launch presets page or POST /launch-presets/recommend: launch
    settings tuned for one site. Settings you pass yourself, and a saved profile's, take precedence. It does not
    navigate or restrict the session. Requires an API environment with launch presets enabled."""


class LocalSessionStartRequestDict(_SessionStartRequestDict, total=False):
    """Request dictionary for starting a browser session on the local machine."""

    browser_type: BrowserType
    headless: bool
    cdp_url: str | None
    """The CDP URL of a running browser to connect to, instead of launching one."""
    dismiss_blocking_dialogs: bool
    """When a click or fill on a selector fails because a dialog the site opened blocks its element (cookie consent,
    terms, sign-in prompt, promo sheet), dismiss the dialog through its own controls and retry the action once: a
    close or decline control first, then Escape, and an accept control only when nothing else closes it. The
    action's result message says what was dismissed. Off by default. Not about JavaScript alert dialogs."""


_SessionBrowserType = TypeVar("_SessionBrowserType", bound=str, default=BrowserType)


class _SessionStartRequest(SdkRequest, Generic[_SessionBrowserType]):
    # Proxy entries carry credentials (a `secret` proxy's password, an `external` proxy's
    # password); validation errors must not echo them.
    model_config: ClassVar[ConfigDict] = ConfigDict(extra="forbid", hide_input_in_errors=True)

    solve_captchas: Annotated[bool, Field(description="Whether to try to automatically solve captchas")] = True

    max_duration_minutes: Annotated[
        int,
        Field(
            description="Maximum session lifetime in minutes (absolute maximum, not affected by activity).",
            gt=0,
            le=24 * 60,
        ),
    ] = DEFAULT_SESSION_MAX_DURATION_IN_MINUTES

    idle_timeout_minutes: Annotated[
        int,
        Field(
            description="Idle timeout in minutes. Session closes after this period of inactivity (resets on each operation).",
            gt=0,
            le=DEFAULT_SESSION_MAX_DURATION_IN_MINUTES * 2,
            validation_alias=AliasChoices(
                "idle_timeout_minutes", "timeout_minutes"
            ),  # Accept both names for backward compatibility
        ),
    ] = DEFAULT_SESSION_IDLE_TIMEOUT_IN_MINUTES

    proxies: Annotated[
        list[ProxySettings] | bool,
        Field(
            description="List of custom proxies to use for the session. If True, the default proxies will be used.",
        ),
    ] = False
    browser_type: Annotated[_SessionBrowserType, Field(description="The browser type to use.")] = cast(
        _SessionBrowserType, DEFAULT_BROWSER_TYPE
    )
    user_agent: Annotated[str | None, Field(description="The user agent to use for the session")] = DEFAULT_USER_AGENT
    chrome_args: Annotated[list[str] | None, Field(description="Overwrite the chrome instance arguments")] = Field(
        default_factory=lambda: DEFAULT_CHROME_ARGS
    )
    viewport_width: Annotated[int | None, Field(description="The width of the viewport")] = DEFAULT_VIEWPORT_WIDTH
    viewport_height: Annotated[int | None, Field(description="The height of the viewport")] = DEFAULT_VIEWPORT_HEIGHT
    aspect_ratio: Annotated[
        AspectRatio | None,
        Field(
            description="Viewport shape preset. When set, the backend fits the largest rectangle of this aspect ratio inside the sampled available screen area. Cannot be combined with explicit viewport_width/viewport_height.",
        ),
    ] = None

    profile: Annotated[
        SessionProfile | None, Field(description="Browser profile configuration for state persistence")
    ] = None

    web_bot_auth: Annotated[bool, Field(description="Whether to use web bot authentication.")] = False

    extra_http_headers: Annotated[
        dict[str, str] | None,
        Field(description="Extra HTTP headers to be sent with every request."),
    ] = None

    vault_id: Annotated[str | None, Field(description="The vault to use for the session")] = None
    auth_ids: Annotated[
        list[str],
        Field(
            max_length=10,
            description=(
                "Managed Auth connection IDs to verify and, when necessary, authenticate "
                "inside this session before it is returned."
            ),
        ),
    ] = Field(default_factory=list)
    wait_for_authentication: Annotated[
        bool,
        Field(
            description=(
                "Whether to wait for Managed Auth before returning the session. Defaults to true. "
                "When true, authentication failure or timeout fails session creation; when false, "
                "authentication continues in the background after the browser is ready."
            )
        ),
    ] = True

    @model_validator(mode="before")
    @classmethod
    def add_timeout_defaults(cls, values: Any) -> Any:
        if isinstance(values, dict):
            if "max_duration_minutes" not in values:
                values["max_duration_minutes"] = DEFAULT_SESSION_MAX_DURATION_IN_MINUTES
        return values  # pyright: ignore[reportUnknownVariableType]

    @model_validator(mode="after")
    def validate_unique_auth_ids(self) -> Self:
        if len(self.auth_ids) != len(set(self.auth_ids)):
            raise ValueError("auth_ids must not contain duplicates")
        return self

    @model_validator(mode="before")
    @classmethod
    def check_aspect_ratio(cls, values: Any) -> Any:
        if not isinstance(values, dict):
            return values
        data = cast(dict[str, Any], values)
        aspect = data.get("aspect_ratio")
        if aspect is None:
            return data
        if data.get("viewport_width") is not None or data.get("viewport_height") is not None:
            raise ValueError("aspect_ratio cannot be set together with viewport_width or viewport_height")
        data["viewport_width"] = None
        data["viewport_height"] = None
        allowed = get_args(AspectRatio)
        if aspect not in allowed:
            raise ValueError(f"Unsupported aspect_ratio {aspect!r}; expected one of {list(allowed)}")
        return data

    def _external_cdp(self) -> bool:
        """Whether the session connects to a browser it did not launch (a local `cdp_url`)."""
        return False

    @model_validator(mode="after")
    def check_viewport(self) -> Self:
        if self._external_cdp():
            if "proxies" not in self.model_fields_set:
                self.proxies = False
            # Configured viewport defaults belong to browsers we create, not an
            # external browser. Keep explicit values for CDP validation below.
            if "viewport_width" not in self.model_fields_set:
                self.viewport_width = None
            if "viewport_height" not in self.model_fields_set:
                self.viewport_height = None
        if (self.viewport_width is None) != (self.viewport_height is None):
            raise ValueError("Both viewport_width and viewport_height must be set together or both must be None")
        return self

    @model_validator(mode="after")
    def check_solve_captchas(self) -> Self:
        if self.browser_type in ("chrome-nightly", "chrome-turbo") and self.solve_captchas and not self.proxies:
            raise ValueError(
                f"`proxies` parameter cannot be falsy when setting `solve_captchas=True` with `browser_type` '{self.browser_type}'."
            )

        return self

    @model_validator(mode="after")
    def validate_timeout_relationship(self) -> Self:
        """
        Validate that idle_timeout_minutes does not exceed max_duration_minutes.

        Raises:
            ValueError: If idle_timeout_minutes > max_duration_minutes.
        """
        if self.idle_timeout_minutes > self.max_duration_minutes:
            raise ValueError(
                f"idle_timeout_minutes ({self.idle_timeout_minutes}) cannot exceed max_duration_minutes ({self.max_duration_minutes})"
            )
        return self

    @field_validator("proxies", mode="before")
    @classmethod
    def validate_str_proxy_settings(cls, value: Any) -> Any:
        if isinstance(value, str):
            return [NotteProxy(country=ProxyGeolocationCountry(value))]
        return value

    @model_validator(mode="after")
    def validate_secret_proxy_combination(self) -> Self:
        if not isinstance(self.proxies, list):
            return self
        proxy_types = [proxy.type for proxy in self.proxies]
        if proxy_types.count("secret") > 1:
            raise ValueError("At most one `secret` proxy is allowed per session")
        if "secret" in proxy_types and "tailnet" in proxy_types:
            raise ValueError("A `secret` proxy cannot be combined with a `tailnet` proxy")
        return self

    @property
    def playwright_proxy(self) -> PlaywrightProxySettings | None:
        if self.proxies is True:
            if config.playwright_proxy is not None:
                return config.playwright_proxy
            # proxy=true => use notte proxy
            base_proxy = NotteProxy()
        elif self.proxies is False or len(self.proxies) == 0:
            return None
        elif len(self.proxies) > 1:
            raise ValueError(f"Multiple proxies are not supported yet. Got {len(self.proxies)} proxies.")
        else:
            base_proxy = self.proxies[0]

        match base_proxy.type:
            case "notte":
                raise NotImplementedError(
                    "Notte proxy only supported in cloud browser sessions. Please use our API to create a session with a proxy or provide an external proxy."
                )
            case "external":
                return PlaywrightProxySettings(
                    server=base_proxy.server,
                    bypass=base_proxy.bypass,
                    username=base_proxy.username,
                    password=base_proxy.password,
                )
            case "tailnet":
                raise NotImplementedError(
                    "Tailnet proxy only supported in cloud browser sessions. Please use our API to create a session with a tailnet proxy."
                )
            case "secret":
                raise NotImplementedError(
                    "Secret proxy only supported in cloud browser sessions. Please use our API to create a session with a secret proxy."
                )
        raise ValueError(f"Unsupported proxy type: {base_proxy.type}")  # pyright: ignore[reportUnreachable]


class SessionStartRequest(_SessionStartRequest[BrowserType]):
    record_session: Annotated[
        StrictBool,
        Field(description="Save session replay. False permanently disables saved replay; Live View remains available."),
    ] = True
    log_session: Annotated[
        StrictBool,
        Field(
            description="Save browser session logs. False permanently disables saved logs, without disabling metering."
        ),
    ] = True

    """Public request for starting a remote Notte browser session."""

    _proxy_shorthand: str | None = PrivateAttr(default=None)

    @classmethod
    def from_data(cls, values: dict[str, Any]) -> "SessionStartRequest":
        data = dict(values)
        if "timeout_minutes" in data:
            _ = data.setdefault("idle_timeout_minutes", data.pop("timeout_minutes"))
        if data.get("headless") is True:
            del data["headless"]
        if isinstance(data.get("profile"), dict):
            data["profile"] = SessionProfile.from_raw(data["profile"])
        proxies = data.get("proxies")
        if isinstance(proxies, str) and proxies in ProxyGeolocationCountry._value2member_map_:
            data["proxies"] = [NotteProxy.from_country(proxies)]
        elif isinstance(proxies, list):
            proxy_models = {
                "notte": NotteProxy,
                "external": ExternalProxy,
                "tailnet": TailnetProxy,
                "secret": SecretProxy,
            }
            data["proxies"] = [
                proxy_models[item["type"]].from_raw(cast(dict[str, Any], item))
                if isinstance(item, dict)
                and isinstance(cast(dict[str, Any], item).get("type"), str)
                and item["type"] in proxy_models
                else item
                for item in cast(list[Any], proxies)
            ]
        supplied = set(data)
        if data.get("aspect_ratio") or data.get("os") == "android":
            _ = data.setdefault("viewport_width", None)
            _ = data.setdefault("viewport_height", None)
        result = cls.from_raw(data)
        result.__pydantic_fields_set__ = supplied
        if isinstance(proxies, str):
            result._proxy_shorthand = proxies
        return result

    def _caller_fields(self, info: SerializationInfo) -> dict[str, Any]:
        fields = type(self).model_fields
        data = {key: value for key, value in dict(self).items() if key in self.model_fields_set or key not in fields}
        if self._proxy_shorthand is not None and "proxies" in data:
            data["proxies"] = self._proxy_shorthand
        # A remote start sends only the caller's fields: the API applies the profile's saved
        # settings, then its own defaults. Nothing of the local configuration is sent.
        if info.exclude_defaults:
            data = {
                key: value
                for key, value in data.items()
                if key not in fields or value != fields[key].get_default(call_default_factory=True)
            }
        if isinstance(info.context, dict) and cast(dict[str, Any], info.context).get("wire"):
            data = {
                key: value
                for key, value in data.items()
                if value is not None or key not in fields or type(None) not in get_args(fields[key].annotation)
            }
        return RootModel[dict[str, Any]](data).model_dump(
            mode=info.mode,
            include=cast("IncEx | None", info.include),
            exclude=cast("IncEx | None", info.exclude),
            exclude_none=info.exclude_none,
            exclude_unset=info.exclude_unset,
            exclude_defaults=info.exclude_defaults,
            by_alias=info.by_alias,
            context=cast(Any, info.context),
            serialize_as_any=info.serialize_as_any,
            round_trip=info.round_trip,
        )

    auth_retry: int = Field(default=0, ge=0, le=2)
    block_ads: Annotated[
        bool,
        Field(
            description=(
                "Block ads and trackers in managed browsers using Basic filtering. Set false to disable. "
                "Does not configure externally supplied CDP browsers."
            ),
        ),
    ] = True

    dialog_policy: Annotated[
        DialogPolicy,
        Field(
            description=(
                "Who answers JavaScript dialogs (alert, confirm, prompt, beforeunload). `auto` (default): Notte "
                "answers them, dismissing alert, confirm and prompt and accepting beforeunload. `client`: Notte "
                "leaves them for your CDP client to accept or dismiss, and dismisses one nobody answers within "
                "10 seconds."
            ),
        ),
    ] = "auto"

    proxies: Annotated[
        list[ProxySettings] | bool,
        Field(
            description="List of custom proxies to use for the session. If True, the default proxies will be used.",
        ),
    ] = True

    advanced_stealth: Annotated[
        bool,
        Field(
            description=(
                "Enable Notte's highest-fidelity browser environment for sites with sophisticated bot detection. "
                "Available to approved workspaces."
            )
        ),
    ] = False

    os: Annotated[
        SessionOs | None,
        Field(
            description=(
                "The operating system the session's browser presents: windows, macos or android. When unset, "
                "each session gets one at random among those the environment offers. An android session is a "
                "phone with a mobile viewport and touch input; its viewport comes from the device, so it cannot "
                "be combined with viewport_width, viewport_height or aspect_ratio."
            )
        ),
    ] = None

    preset_id: Annotated[
        str | None,
        Field(
            description=(
                "A launch preset ID (lp_...) from the console's Launch presets page or POST /launch-presets/recommend: "
                "launch settings tuned for one site. Settings you pass yourself, and a saved profile's, take "
                "precedence. It does not navigate or restrict the session."
            ),
            max_length=64,
        ),
    ] = None

    @model_serializer(mode="wrap")
    def omit_disabled_advanced_stealth(
        self, handler: SerializerFunctionWrapHandler, info: SerializationInfo
    ) -> dict[str, Any]:
        data = self._caller_fields(info) if self._raw_input else cast(dict[str, Any], handler(self))
        # Enabled capture is the default in both API generations. Sending it
        # explicitly would make an otherwise ordinary start fail on older APIs.
        for name in ("record_session", "log_session"):
            if data.get(name) is True:
                data.pop(name)
        if self._raw_input:
            return data
        if not self.advanced_stealth:
            data.pop("advanced_stealth", None)
        # Older APIs reject the field, so a start without one leaves it out.
        if self.os is None:
            data.pop("os", None)
        if self.preset_id is None:
            data.pop("preset_id", None)
        if not self.auth_ids:
            data.pop("auth_retry", None)
        # Let the API apply its default so ordinary starts also work with older APIs.
        for name in ("block_ads", "dialog_policy"):
            if name not in self.model_fields_set:
                data.pop(name, None)
        return data

    @model_validator(mode="before")
    @classmethod
    def handle_legacy_headless(cls, values: Any) -> Any:
        """Keep old SDKs working without exposing remote browser launch mode."""
        if not isinstance(values, dict):
            return values
        data = dict(cast(dict[str, Any], values))
        if "headless" not in data:
            return data
        headless = data.pop("headless")
        if headless is not True:
            raise ValueError(
                "Remote `headless=False` is no longer supported. "
                + "`headless=True` sessions still include session replays and access to the live viewer."
            )
        return data

    @model_validator(mode="before")
    @classmethod
    def check_android_viewport(cls, values: Any) -> Any:
        if not isinstance(values, dict):
            return values
        data = cast(dict[str, Any], values)
        if data.get("os") != "android":
            return data
        # An Android session's viewport comes from its device, so the configured
        # viewport defaults do not apply to it.
        explicit = [
            name for name in ("viewport_width", "viewport_height", "aspect_ratio") if data.get(name) is not None
        ]
        if explicit:
            raise ValueError(
                f"os='android' cannot be set together with {', '.join(explicit)}: the viewport comes from the device"
            )
        # A copy: the caller's dictionary keeps its own keys.
        return {**data, "viewport_width": None, "viewport_height": None}


class LocalSessionStartRequest(_SessionStartRequest[BrowserType]):
    """Request for starting a browser session on the local machine."""

    headless: Annotated[bool, Field(description="Whether to run the local browser in headless mode.")] = config.headless
    dismiss_blocking_dialogs: Annotated[
        bool,
        Field(
            description=(
                "When a click or fill on a selector fails because a dialog the site opened blocks its element "
                "(cookie consent, terms, sign-in prompt, promo sheet), dismiss the dialog through its own controls "
                "and retry the action once: a close or decline control first, then Escape, and an accept control "
                "only when nothing else closes it. The action's result message says what was dismissed."
            )
        ),
    ] = False
    cdp_url: Annotated[
        str | None, Field(description="The CDP URL of a running browser to connect to, instead of launching one.")
    ] = config.cdp_url

    @override
    def _external_cdp(self) -> bool:
        return self.cdp_url is not None

    @model_validator(mode="after")
    def validate_cdp_url_constraints(self) -> Self:
        """
        Validate that browser settings are left to the external CDP provider.

        Raises:
            ValueError: If cdp_url is provided with browser settings that must be configured by the provider.
        """
        if self.cdp_url is not None:
            if self.proxies:
                raise ValueError("Proxies must be configured by the external CDP provider, not by Notte")
            if self.user_agent is not None:
                raise ValueError(
                    "When cdp_url is provided, user_agent must be None. Set the user agent with your external session CDP provider."
                )
            if self.chrome_args is not None:
                raise ValueError(
                    "When cdp_url is provided, chrome_args must be None. Set the chrome arguments with your external session CDP provider."
                )
            if self.viewport_width is not None:
                raise ValueError(
                    "When cdp_url is provided, viewport_width must be None. Set the viewport width with your external session CDP provider."
                )
            if self.viewport_height is not None:
                raise ValueError(
                    "When cdp_url is provided, viewport_height must be None. Set the viewport height with your external session CDP provider."
                )
        return self

    @model_validator(mode="after")
    def validate_local_cdp_headless(self) -> "LocalSessionStartRequest":
        if self.cdp_url is not None and not self.headless:
            raise ValueError(
                "When cdp_url is provided, headless must be True. "
                + "Headed mode (headless=False) only works with a locally launched browser."
            )
        return self


class ListRequestDict(TypedDict, total=False):
    only_active: bool
    page_size: int
    page: int


class ListRequest(SdkRequest):
    only_active: bool = True
    page_size: int = DEFAULT_LIMIT_LIST_ITEMS
    page: int = 1


class SessionListRequestDict(ListRequestDict, total=False):
    """Session list filters.

    Args:
        include_system: Include internal sessions whose response has ``system_hidden=True``.
        tags: Only sessions with every one of these tags (exact match).
    """

    include_system: bool | None
    tags: dict[str, str] | None


class SessionListRequest(ListRequest):
    include_system: Annotated[
        bool | None,
        Field(description="Include internal sessions whose response has system_hidden=True."),
    ] = None
    tags: Annotated[
        dict[str, str] | None,
        Field(
            description=(
                "Only sessions with every one of these tags, sent as `tags[<key>]=<value>`. "
                "Exact match; several keys must all match."
            ),
            max_length=_SESSION_TAGS_MAX_KEYS,
        ),
    ] = None


class ManagedAuthOperation(SdkResponse):
    id: str
    connection_id: str
    session_id: str | None = None
    source: str
    status: Literal["pending", "running", "succeeded", "failed", "cancelled"]
    phase: str
    attempt: int = 0
    auth_retry: int = 0
    authenticated: bool | None = None
    failure_code: str | None = None
    error: str | None = None
    deadline: dt.datetime


class SessionAuthResponse(SdkResponse):
    session_id: str
    status: Literal["authenticating", "active", "failed", "closed"]
    operations: list[ManagedAuthOperation] = Field(default_factory=list)
    error: str | None = None


class ManagedAuthRunResponse(SdkResponse):
    operation_id: str | None = None
    authenticated: bool | None = None
    connection_id: str
    status: str
    message: str


def _drop_duration_format(schema: dict[str, Any]) -> None:
    """Strip the `duration` format assertion from a `timedelta` field's JSON schema.

    Pydantic annotates `timedelta` as `{"type": "string", "format": "duration"}`.
    JSON Schema defines that format as the ABNF in RFC 3339 Appendix A, whose
    `dur-second = 1*DIGIT "S"` rule allows integer components only. We serialize
    with sub-second precision (`PT41.286072S`), which is valid ISO 8601 but not
    valid per that grammar, so validators that assert formats reject an otherwise
    correct payload. The wire value is unchanged; only the format claim is dropped.
    """
    _ = schema.pop("format", None)


class SecretProxySummary(SdkResponse):
    """The session's `secret` proxy entry, without its credentials or certificates."""

    server: Annotated[str, Field(description="URL of the secret proxy.")]
    hosts: Annotated[list[str], Field(description="Hosts routed through the secret proxy.")]
    ca_sha256: Annotated[
        list[str],
        Field(description="SHA-256 fingerprints (hex) of the trusted CA certificates."),
    ] = Field(default_factory=list)


class SessionWarning(SdkResponse):
    code: Annotated[str, Field(description="Stable machine-readable warning code.")]
    message: Annotated[str, Field(description="Human-readable explanation of the warning.")]


class SessionResponse(SdkResponse):
    record_session: bool = Field(default=True, description="Whether saved session replay is enabled. Defaults to true.")
    log_session: bool = Field(
        default=True, description="Whether saved browser session logs are enabled. Defaults to true."
    )
    # Preserve unknown response fields so legacy wire metadata such as
    # ``headless`` remains available without becoming part of current schemas.
    model_config: ClassVar[ConfigDict] = ConfigDict(extra="allow")
    session_id: Annotated[
        str,
        Field(
            description=(
                "The ID of the session (created or existing). "
                "Use this ID to interact with the session for the next operation."
            )
        ),
    ]
    idle_timeout_minutes: Annotated[
        int,
        Field(
            description="Session idle timeout in minutes. Will timeout if now() > last access time + idle_timeout_minutes",
            validation_alias=AliasChoices("idle_timeout_minutes", "timeout_minutes"),
        ),
    ]
    max_duration_minutes: Annotated[
        int,
        Field(
            description="Session max duration in minutes. Will timeout if now() > creation time + max_duration_minutes",
            default=DEFAULT_SESSION_MAX_DURATION_IN_MINUTES,
        ),
    ]
    created_at: Annotated[dt.datetime, Field(description="Session creation time")]
    closed_at: Annotated[dt.datetime | None, Field(description="Session closing time")] = None
    last_accessed_at: Annotated[dt.datetime, Field(description="Last access time")]
    duration: Annotated[
        dt.timedelta,
        Field(description="Session duration", json_schema_extra=_drop_duration_format),
    ] = Field(default_factory=lambda: dt.timedelta(0))
    status: Annotated[
        Literal["active", "authenticating", "closed", "error", "timed_out", "paused"],
        Field(description="Session status"),
    ]
    close_reason: Annotated[
        Literal["manual", "idle_timeout", "max_duration", "error", "unknown"] | None,
        Field(description="Reason the session closed, if it is no longer active"),
    ] = None
    steps: Annotated[list[dict[str, Any]], Field(description="Steps of the session", repr=False)] = Field(
        default_factory=lambda: []
    )

    # TODO: discuss if this is the best way to handle errors
    error: Annotated[str | None, Field(description="Error message if the operation failed to complete")] = None
    proxies: Annotated[
        bool,
        Field(
            description="Whether proxies were used for the session. True if any proxy was applied during session creation."
        ),
    ] = False
    secret_proxy: Annotated[
        SecretProxySummary | None,
        Field(description="The session's secret proxy, when one was configured. Credentials are never returned."),
    ] = None
    # remaining args
    browser_type: BrowserType = "chromium"
    network_request_bytes: Annotated[int, Field(description="Total byte usage for network requests.")] = 0
    network_response_bytes: Annotated[int, Field(description="Total byte usage for network responses.")] = 0
    user_agent: Annotated[str | None, Field(description="The user agent to use for the session")] = None
    viewport_width: Annotated[int | None, Field(description="The width of the viewport")] = None
    viewport_height: Annotated[int | None, Field(description="The height of the viewport")] = None

    @property
    def headless(self) -> bool:
        """Legacy launch metadata retained for old session-status consumers."""
        extra = self.__pydantic_extra__
        return True if extra is None else bool(extra.get("headless", True))

    solve_captchas: Annotated[bool | NoneType, Field(description="Whether to solve captchas.")] = None
    cdp_url: Annotated[str | None, Field(description="The URL to connect to the CDP server.")] = None
    playwright_url: Annotated[
        str | None,
        Field(
            description=(
                "The WebSocket URL for Playwright's chromium.connect(), when supported by the server. "
                "Requires a matching Playwright client version. This is a live browser connection, not a replay URL."
            )
        ),
    ] = None
    viewer_url: Annotated[str | None, Field(description="The remote session viewer URL.")] = None
    web_bot_auth: Annotated[bool, Field(description="Whether to use web bot authentication.")] = False
    auth_ids: Annotated[
        list[str],
        Field(description="Managed Auth connection IDs attached to this session."),
    ] = []
    system_hidden: Annotated[
        bool,
        Field(
            description=(
                "Whether this session is an internal system run. Internal system runs are omitted "
                "from session.list() unless include_system=True is requested."
            )
        ),
    ] = False
    pausable: Annotated[
        bool,
        Field(
            description="Whether the session can be paused now (POST /sessions/{session_id}/pause). Only in a status read."
        ),
    ] = False
    started_without_proxy: Annotated[
        bool,
        Field(
            description=(
                "True when the session asked for the default managed proxy, none was available, and it started "
                "without a proxy instead (its traffic leaves from Notte's own IP addresses). A workspace turns "
                "this fallback off in Settings > Proxies; its starts then fail instead."
            )
        ),
    ] = False
    warnings: Annotated[
        list[SessionWarning],
        Field(
            description=(
                "Conditions the session started with that the caller should know about, such as "
                "`PROXY_UNAVAILABLE_NO_PROXY_FALLBACK` when no managed proxy was available and the session "
                "runs without one."
            )
        ),
    ] = Field(default_factory=list)
    tags: Annotated[
        dict[str, str],
        Field(description="The tags the session started with (`tags` on session start). Empty when it has none."),
    ] = Field(default_factory=dict)

    @field_validator("closed_at", mode="before")
    @classmethod
    def validate_closed_at(cls, value: dt.datetime | None, info: Any) -> dt.datetime | None:
        data = info.data
        if data.get("status") == "closed" and value is None:
            raise ValueError("closed_at must be provided if status is closed")
        return value

    @field_validator("duration", mode="before")
    @classmethod
    def compute_duration(cls, value: dt.timedelta | None, info: Any) -> dt.timedelta:
        data = info.data
        if value is not None:
            return value
        if data.get("status") == "closed" and data.get("closed_at") is not None:
            return data["closed_at"] - data["created_at"]
        return dt.datetime.now(dt.timezone.utc) - data["created_at"]

    @computed_field
    @property
    @deprecated("Use idle_timeout_minutes instead. Kept for backward compatibility.")
    def timeout_minutes(self) -> int:
        """Deprecated: Use idle_timeout_minutes instead. Kept for backward compatibility."""
        return self.idle_timeout_minutes


class SessionStopRequestDict(TypedDict, total=False):
    close_reason: Literal["manual", "error"]


class SessionStopRequest(BaseModel):
    close_reason: Annotated[
        Literal["manual", "error"],
        Field(description="Reason supplied by the client when stopping the session"),
    ] = "manual"


class FileSource(StrEnum):
    USER_UPLOAD = "user_upload"
    SESSION_DOWNLOAD = "session_download"


class SessionFile(BaseModel):
    id: str
    session_id: str
    filename: str
    mime_type: str
    size: int
    checksum: str
    created_at: dt.datetime
    expires_at: dt.datetime
    source: FileSource
    browser_download_id: Annotated[
        str | None,
        Field(
            description=(
                "The browser's id for the download this file came from: Chrome's download guid, which a CDP client "
                "reads from `Browser.downloadWillBegin`. Null for files that did not come from a browser download."
            )
        ),
    ] = None


class ListFilesResponse(SdkResponse):
    """Legacy file-list response retained for import compatibility."""

    files: Annotated[list[FileInfo], Field(description="List of files with metadata")]


class SessionFilesPage(SdkResponse):
    files: Annotated[list[SessionFile], Field(description="List of non-expired session files")]
    total: int
    limit: int
    offset: int


class FileUploadResponse(SdkResponse):
    success: Annotated[bool, Field(description="Whether the upload was successful")]


class FileLinkResponse(SdkResponse):
    url: Annotated[str, Field(description="URL to download file from")]


class DownloadFileRequest(SdkRequest):
    filename: Annotated[str, Field(description="Name of file to download")]


# ############################################################
# Session debug endpoints
# ############################################################


class TabSessionDebugRequest(SdkRequest):
    tab_idx: int


# ############################################################
# Session steps (GET /sessions/{session_id}/steps)
# ############################################################


class SessionStepsRequest(SdkRequest):
    cursor: Annotated[
        str | None,
        Field(
            description=(
                "Opaque cursor from a previous page's `next_cursor`. Omit it for the first page. "
                "A 400 response means the cursor is no longer valid: restart from the first page."
            )
        ),
    ] = None
    limit: Annotated[int | None, Field(description="Maximum number of steps in the page.")] = None


class SessionStepsResponse(SdkResponse):
    # Each step has the shape of an item of `SessionResponse.steps`.
    steps: Annotated[list[dict[str, Any]], Field(description="Steps of the session, in order")] = Field(
        default_factory=lambda: []
    )
    next_cursor: Annotated[
        str | None,
        Field(description="Cursor of the next page, passed back as is; null on the last page."),
    ] = None


class TabSessionDebugResponse(SdkResponse):
    metadata: TabsData
    debug_url: str
    ws_url: str


class WebSocketUrls(SdkRequest):
    cdp: Annotated[str, Field(description="WebSocket URL to connect using CDP protocol")]
    recording: Annotated[str, Field(description="WebSocket URL for live session recording (screenshot stream)")]
    logs: Annotated[str, Field(description="WebSocket URL for live logs (obsveration / actions events)")]


class SessionDebugResponse(SdkResponse):
    debug_url: str
    ws: WebSocketUrls
    tabs: list[TabSessionDebugResponse]


class SessionDebugRecordingEvent(SdkResponse):
    """Model for events that can be sent over the recording WebSocket"""

    # "observation", "execution_result", "screenshot" or "error". Kept as a plain string (and `data` falls
    # back to a dict) so that events from older servers, such as agent steps, still parse.
    type: str
    data: Observation | ExecutionResult | dict[str, Any] | str
    timestamp: dt.datetime = Field(default_factory=lambda: dt.datetime.now(dt.timezone.utc))

    @staticmethod
    def session_closed() -> "SessionDebugRecordingEvent":
        return SessionDebugRecordingEvent(
            type="error",
            data="Session closed by user. No more actions will be recorded.",
        )


# ############################################################
# Vaults
# ############################################################


class VaultCreateRequestDict(TypedDict, total=False):
    """Request dictionary for creating a new vault."""

    name: str


class VaultCreateRequest(SdkRequest):
    name: Annotated[str, Field(description="Name of the vault")] = "default"


class ListCredentialsRequestDict(TypedDict, total=False):
    """Request dictionary for listing credentials."""

    pass


class ListCredentialsRequest(SdkRequest):
    pass


class ListCredentialsResponse(SdkResponse):
    credentials: Annotated[list[Credential], Field(description="URLs for which we hold credentials")]


class VaultListRequestDict(ListRequestDict, total=False):
    """Request dictionary for listing vaults."""

    pass


class VaultListRequest(ListRequest):
    pass


class AddCredentialsRequestDict(CredentialsDict, total=True):
    """Request dictionary for adding credentials.

    Args:
        url: The URL to add credentials for
    """

    url: str


def validate_url(value: str | None) -> str | None:
    if value is None:
        return None
    domain_url = get_root_domain(value)
    if len(domain_url) == 0:
        raise ValueError(f"Invalid URL: {value}. Please provide a valid URL with a domain name.")
    return domain_url


class AddCredentialsRequest(SdkRequest):
    url: str
    credentials: Annotated[CredentialsDict, Field(description="Credentials to add")]

    @field_validator("url", mode="before")
    @classmethod
    def validate_url(cls, value: str | None) -> str | None:
        return validate_url(value)

    @field_validator("credentials", mode="after")
    @classmethod
    def check_email_and_username(cls, value: CredentialsDict) -> CredentialsDict:
        username = value.get("username")
        email = value.get("email")

        if username is not None and email is not None:
            raise ValueError("Can only set either username or email")

        if username is None and email is None:
            raise ValueError("Need to have either username or email set")

        secret = value.get("mfa_secret")
        if secret is not None:
            try:
                _ = TOTP(secret).now()
            except Exception:
                raise ValueError("Invalid MFA secret code: did you try to store an OTP instead of a secret?")

        return value

    @classmethod
    def from_dict(cls, dic: AddCredentialsRequestDict) -> "AddCredentialsRequest":
        return AddCredentialsRequest(
            url=dic["url"],
            credentials={key: value for key, value in dic.items() if key != "url"},  # pyright: ignore[reportArgumentType]
        )


class AddCredentialsResponse(SdkResponse):
    status: Annotated[str, Field(description="Status of the created credentials")]


class GetCredentialsRequestDict(TypedDict, total=False):
    """Request dictionary for getting credentials.

    Args:
        url: The URL to get credentials for
    """

    url: str


class GetCredentialsRequest(SdkRequest):
    url: str

    @field_validator("url", mode="before")
    @classmethod
    def validate_url(cls, value: str | None) -> str | None:
        return validate_url(value)


class GetCredentialsResponse(SdkResponse):
    credentials: Annotated[CredentialsDict, Field(description="Retrieved credentials")]

    @field_validator("credentials", mode="after")
    @classmethod
    def check_email_and_username(cls, value: CredentialsDict, info: ValidationInfo) -> CredentialsDict:
        if isinstance(info.context, dict) and cast(dict[str, Any], info.context).get("sdk_response"):
            return value
        username = value.get("username")
        email = value.get("email")

        if username is not None and email is not None:
            raise ValueError("Can only set either username or email")

        if username is None and email is None:
            raise ValueError("Need to have either username or email set")

        return value


class DeleteCredentialsRequestDict(TypedDict, total=False):
    """Request dictionary for deleting credentials.

    Args:
        url: The URL to delete credentials for
    """

    url: str


class DeleteCredentialsRequest(SdkRequest):
    url: str

    @field_validator("url", mode="before")
    @classmethod
    def validate_url(cls, value: str | None) -> str | None:
        return validate_url(value)


class DeleteCredentialsResponse(SdkResponse):
    status: Annotated[Literal["success", "failure"], Field(description="Status of the deletion")]
    message: Annotated[str, Field(description="Message of the deletion")] = "Credentials deleted successfully"


class DeleteVaultRequestDict(TypedDict, total=False):
    """Request dictionary for deleting a vault."""

    pass


class DeleteVaultRequest(SdkRequest):
    pass


class DeleteVaultResponse(SdkResponse):
    status: Annotated[Literal["success", "failure"], Field(description="Status of the deletion")]
    message: Annotated[str, Field(description="Message of the deletion")] = "Vault deleted successfully"


class AddCreditCardRequestDict(CreditCardDict, total=True):
    """Request dictionary for adding a credit card."""

    pass


class AddCreditCardRequest(SdkRequest):
    credit_card: Annotated[CreditCardDict, Field(description="Credit card to add")]

    @classmethod
    def from_dict(cls, dic: AddCreditCardRequestDict) -> "AddCreditCardRequest":
        return AddCreditCardRequest(credit_card=dic)


class AddCreditCardResponse(SdkResponse):
    status: Annotated[str, Field(description="Status of the created credit card")]


class GetCreditCardRequestDict(TypedDict, total=False):
    """Request dictionary for getting a credit card."""

    pass


class GetCreditCardRequest(SdkRequest):
    pass


class GetCreditCardResponse(SdkResponse):
    credit_card: Annotated[CreditCardDict, Field(description="Retrieved credit card")]


class DeleteCreditCardRequestDict(TypedDict, total=False):
    """Request dictionary for deleting a credit card."""

    pass


class DeleteCreditCardRequest(SdkRequest):
    pass


class DeleteCreditCardResponse(SdkResponse):
    status: Annotated[Literal["success", "failure"], Field(description="Status of the deletion")]
    message: Annotated[str, Field(description="Message of the deletion")] = "Credit card deleted successfully"


# ############################################################
# Browser Profiles
# ############################################################


class ProfileCreateRequestDict(TypedDict, total=False):
    """Request dictionary for creating a new profile."""

    name: str


class ProfileCreateRequest(SdkRequest):
    name: Annotated[str | None, Field(description="Name of the profile")] = None


class ProfileNotteProxy(NotteProxy):
    """A Notte proxy saved in a profile's session config."""


class ProfileSessionConfig(SdkResponse):
    """Session start settings saved on a profile. A session started with the profile applies them by default."""

    proxies: Annotated[
        Annotated[list[ProfileNotteProxy], Field(max_length=1)] | bool | None,
        Field(
            description=(
                "The Notte proxy to use, or true/false to enable or disable the default proxies. "
                "External proxies cannot be saved on a profile."
            )
        ),
    ] = None
    browser_type: Annotated[Literal["chromium", "chrome"] | None, Field(description="The browser type to use.")] = None
    solve_captchas: Annotated[bool | None, Field(description="Whether to try to automatically solve captchas")] = None
    block_ads: Annotated[bool | None, Field(description="Whether to block ads and trackers")] = None
    user_agent: Annotated[str | None, Field(description="The user agent to use for the session")] = None
    viewport_width: Annotated[int | None, Field(description="The width of the viewport")] = None
    viewport_height: Annotated[int | None, Field(description="The height of the viewport")] = None
    idle_timeout_minutes: Annotated[
        int | None, Field(description="Idle timeout in minutes (resets on each operation).")
    ] = None
    max_duration_minutes: Annotated[int | None, Field(description="Maximum session lifetime in minutes.")] = None
    start_url: Annotated[
        str | None,
        Field(description="An http(s) URL the session opens in its first tab before the start returns."),
    ] = None


class ProfileSessionConfigResponse(SdkResponse):
    profile_id: str
    session_config: Annotated[
        ProfileSessionConfig | None,
        Field(description="The session config saved on the profile, or null when none is saved"),
    ] = None


class ProfileResponse(SdkResponse):
    profile_id: Annotated[str, Field(description="Profile ID (format: notte-profile-{16 hex chars})")]
    name: Annotated[str | None, Field(description="Profile name")]
    created_at: Annotated[dt.datetime, Field(description="Profile creation timestamp")]
    updated_at: Annotated[dt.datetime, Field(description="Profile last update timestamp")]
    persisted_domains: Annotated[
        list[str],
        Field(description="List of domains with persisted browser state (cookies, localStorage, sessionStorage)"),
    ] = Field(default_factory=list)
    session_config: Annotated[
        ProfileSessionConfig | None,
        Field(
            description=(
                "The session settings saved on the profile, which a session started with it applies by default, "
                "or null when none are saved."
            )
        ),
    ] = None


class ProfileListRequestDict(TypedDict, total=False):
    """Request dictionary for listing profiles."""

    page: int
    page_size: int
    name: str


class ProfileListRequest(SdkRequest):
    page: Annotated[int, Field(description="Page number")] = 1
    page_size: Annotated[int, Field(description="Number of items per page")] = 20
    name: Annotated[str | None, Field(description="Filter profiles by name")] = None


# ############################################################
# Persona
# ############################################################


class PersonaCreateRequestDict(TypedDict, total=False):
    """Request dictionary for creating a new persona."""

    create_vault: bool
    create_phone_number: bool
    email_provider: Literal["notte", "agentmail", "resend"]
    name: str | None
    email_domain: str | None


class PersonaCreateRequest(SdkRequest):
    email_provider: Annotated[
        Literal["notte", "agentmail", "resend"],
        Field(
            description="Provider hosting the persona mailbox: notte, agentmail, or resend (external inboxes are receive only)"
        ),
    ] = "notte"
    create_vault: Annotated[bool, Field(description="Whether to create a vault for the persona")] = False
    create_phone_number: Annotated[bool, Field(description="Whether to create a phone number for the persona")] = False
    name: Annotated[str | None, Field(description="Display name of the persona")] = None
    email_domain: Annotated[
        str | None,
        Field(
            description="Domain of the persona's email address, for the `notte` provider only. Defaults to the standard domain. Any other domain must be one Notte has enabled; other values are refused with the list of allowed domains."
        ),
    ] = None


class PersonaResponse(SdkResponse):
    email_provider: Annotated[
        Literal["notte", "agentmail", "resend"], Field(description="Provider hosting the persona mailbox")
    ] = "notte"
    persona_id: Annotated[str, Field(description="ID of the created persona")]
    status: Annotated[str, Field(description="Status of the persona (active, closed)")]
    first_name: Annotated[str, Field(description="First name of the persona")]
    last_name: Annotated[str, Field(description="Last name of the persona")]
    email: Annotated[str, Field(description="Readable email alias of the persona")]
    internal_email: Annotated[str, Field(description="Internal UUID-backed email address of the persona")]
    vault_id: Annotated[str | None, Field(description="ID of the vault")]
    phone_number: Annotated[str | None, Field(description="Phone number of the persona (optional)")]
    name: Annotated[str | None, Field(description="Display name of the persona")] = None
    created_at: Annotated[dt.datetime, Field(description="Creation date")]


class DeletePersonaResponse(SdkResponse):
    status: Annotated[Literal["success", "failure"], Field(description="Status of the deletion")]
    message: Annotated[str, Field(description="Message of the deletion")] = "Persona deleted successfully"


class MessageReadRequestDict(TypedDict, total=False):
    """Request dictionary for reading emails.

    Args:
        limit: Max number of emails to return
        timedelta: Return only emails that are not older than `timedelta`
        unread_only: Return only previously unread emails
    """

    limit: int
    timedelta: dt.timedelta | None
    only_unread: bool


class MessageReadRequest(SdkRequest):
    limit: Annotated[int, Field(description="Max number of emails to return")] = DEFAULT_LIMIT_LIST_ITEMS
    timedelta: Annotated[
        dt.timedelta | None, Field(description="Return only emails that are not older than `timedelta`")
    ] = None
    only_unread: Annotated[bool, Field(description="Return only previously unread emails")] = False


class EmailAttachment(SdkResponse):
    filename: Annotated[str, Field(description="Filename, as the sender named it")]
    content_type: Annotated[str, Field(description="MIME type, as the sender declared it")]
    size_bytes: Annotated[int, Field(description="Size in bytes")]
    download_url: Annotated[str, Field(description="Signed download URL, valid for one hour")]


class EmailResponse(SdkResponse):
    subject: Annotated[str, Field(description="Subject of the email")]
    email_id: Annotated[str, Field(description="Email UUID")]
    created_at: Annotated[dt.datetime, Field(description="Creation date")]
    sender_email: Annotated[str | None, Field(description="Email address of the sender")]
    sender_name: Annotated[str | None, Field(description="Name (if available) of the sender")]
    text_content: Annotated[
        str | None, Field(description="Raw textual body, can be uncorrelated with html content")
    ] = None
    html_content: Annotated[str | None, Field(description="HTML body, can be uncorrelated with raw content")] = None
    attachments: Annotated[
        list[EmailAttachment], Field(description="Files attached to the email, with short-lived download URLs")
    ] = Field(default_factory=list)
    read: Annotated[bool, Field(description="Whether the email was read before this request")]

    def links(self) -> list[str]:
        if self.text_content is None:
            return []
        # Match all URLs in the text, including those in markdown links and plain text
        url_pattern = r"https?://[^\s\]\)]+"
        return re.findall(url_pattern, self.text_content)


class SMSResponse(SdkResponse):
    body: Annotated[str, Field(description="SMS message body")]
    sms_id: Annotated[str, Field(description="SMS UUID")]
    created_at: Annotated[dt.datetime, Field(description="Creation date")]
    sender: Annotated[str | None, Field(description="SMS sender phone number")]
    read: Annotated[bool, Field(description="Whether the message was read before this request")]


class CreatePhoneNumberRequestDict(TypedDict, total=False):
    """Request dictionary for virtual number operations."""

    pass


class CreatePhoneNumberRequest(SdkRequest):
    pass


class CreatePhoneNumberResponse(SdkResponse):
    phone_number: Annotated[str, Field(description="The phone number that was created")]
    status: Annotated[str, Field(description="Status of the created virtual number")]


class DeletePhoneNumberResponse(SdkResponse):
    status: Annotated[Literal["success", "failure"], Field(description="Status of the deletion")]
    message: Annotated[str, Field(description="Message of the deletion")] = "Phone number deleted successfully"


class PersonaListRequestDict(ListRequestDict, total=False):
    """Request dictionary for listing personas."""

    pass


class PersonaListRequest(ListRequest):
    pass


# ############################################################
# Environment endpoints
# ############################################################


class PaginationParamsDict(TypedDict, total=False):
    """Request dictionary for pagination parameters.

    Args:
        min_nb_actions: The minimum number of actions to list before stopping. If not provided, the listing will continue until the maximum number of actions is reached.
        max_nb_actions: The maximum number of actions to list after which the listing will stop. Used when min_nb_actions is not provided.
    """

    min_nb_actions: int | None
    max_nb_actions: int


class PaginationParams(SdkRequest):
    min_nb_actions: Annotated[
        int | None,
        Field(
            description=(
                "The minimum number of actions to list before stopping. "
                "If not provided, the listing will continue until the maximum number of actions is reached."
            ),
        ),
    ] = None
    max_nb_actions: Annotated[
        int,
        Field(
            description=(
                "The maximum number of actions to list after which the listing will stop. "
                "Used when min_nb_actions is not provided."
            ),
        ),
    ] = DEFAULT_MAX_NB_ACTIONS


class ObserveRequest(PaginationParams):
    # Deprecated in the schema only: `Field(deprecated=...)` would warn on every attribute read, even when unset.
    instructions: Annotated[
        str | None,
        Field(
            description=(
                "Deprecated: removed on December 1, 2026. Additional instructions to use for the observation. "
                + "Instead, use session.act() on a local session of the Python SDK, which picks the action and runs it, "
                + "or call observe() without instructions and pick from the returned actions. "
                + "See https://docs.notte.cc/features/sessions/observe-migration"
            ),
            json_schema_extra={"deprecated": True},
        ),
    ] = None
    perception_type: Annotated[
        PerceptionType | None,
        Field(
            description=(
                "Whether to run with fast or deep perception. `deep` is deprecated and removed on "
                + "December 1, 2026; use `fast` (the default). See https://docs.notte.cc/features/sessions/observe-migration"
            )
        ),
    ] = None


class ObserveRequestDict(PaginationParamsDict, total=False):
    """Request dictionary for observation operations.

    Args:
        url: The URL to observe. If not provided, uses the current page URL.
        instructions: Deprecated, removed on December 1, 2026. Additional instructions to use for the observation.
        perception_type: `"fast"` (the default) or `"deep"`. `"deep"` is deprecated, removed on December 1, 2026.
    """

    instructions: str | None
    perception_type: PerceptionType | None


class ScrapeMarkdownParamsDict(TypedDict, total=False):
    """Request dictionary for scraping parameters.

    Args:
        scrape_links: Whether to scrape links from the page. Links are scraped by default.
        scrape_images: Whether to scrape images from the page. Images are not scraped by default.
        only_main_content: Whether to only scrape the main content of the page. If True, navbars, footers, etc. are excluded.
        use_link_placeholders: Whether to use link/image placeholders to reduce the number of tokens in the prompt and hallucinations.
        model: The LLM used to extract structured data when `instructions` or `response_format` is set. Defaults to the platform model.
    """

    selector: str | None
    scrape_links: bool
    scrape_images: bool
    only_main_content: bool
    use_link_placeholders: bool
    model: str | None


class ScrapeStructuredParamsDict(TypedDict, total=False):
    """Request dictionary for scraping parameters.

    Args:
        response_format: The response format to use for the scrape. You can use a Pydantic model or a JSON Schema dict.
        instructions: Additional instructions to use for the scrape.
    """


class ScrapeParamsDict(ScrapeMarkdownParamsDict, ScrapeStructuredParamsDict, total=False):
    ignored_tags: list[str] | None
    response_format: type[BaseModel] | None
    instructions: str | None


class ScrapeRequestDict(ScrapeParamsDict, total=False):
    """Request dictionary for scraping operations."""

    pass


class ScrapeParams(SdkRequest):
    selector: Annotated[
        str | None,
        Field(
            description="Playwright selector to scope the scrape to. Only content inside this selector will be scraped."
        ),
    ] = None

    scrape_links: Annotated[
        bool,
        Field(description="Whether to scrape links from the page. Links are scraped by default."),
    ] = True

    scrape_images: Annotated[
        bool,
        Field(description="Whether to scrape images from the page. Images are scraped by default."),
    ] = False

    ignored_tags: Annotated[list[str] | None, Field(description="HTML tags to ignore from the page")] = None

    only_main_content: Annotated[
        bool,
        Field(
            description=(
                "Whether to only scrape the main content of the page. If True, navbars, footers, etc. are excluded."
            ),
        ),
    ] = False

    response_format: Annotated[
        type[BaseModel] | None,
        Field(
            description="The response format to use for the scrape. You can use a Pydantic model or a JSON Schema dict (cf. https://docs.pydantic.dev/latest/concepts/json_schema/#generating-json-schema.)"
        ),
    ] = None

    instructions: Annotated[
        str | None,
        Field(
            description="Additional instructions to use for the scrape. E.g. 'Extract only the title, date and content of the articles.'"
        ),
    ] = None

    model: Annotated[
        str | None,
        Field(
            description="The LLM used to extract structured data when `instructions` or `response_format` is set, e.g. 'vertex_ai/gemini-3.5-flash'. Defaults to the platform model."
        ),
    ] = None

    use_link_placeholders: Annotated[
        bool,
        Field(
            description="Whether to use link/image placeholders to reduce the number of tokens in the prompt and hallucinations. However this is an experimental feature and might not work as expected."
        ),
    ] = False

    def requires_schema(self) -> bool:
        return self.response_format is not None or self.instructions is not None

    def removed_tags(self) -> list[str]:
        tags = self.ignored_tags.copy() if self.ignored_tags is not None else []
        if not self.scrape_links:
            tags.append("a")
        if not self.scrape_images:
            tags.append("img")
        return tags

    @field_validator("response_format", mode="before")
    @classmethod
    def convert_response_format(cls, value: dict[str, Any] | type[BaseModel] | None) -> type[BaseModel] | None:
        """
        Creates a Pydantic model from a given JSON Schema.

        Args:
            schema_name: The name of the model to be created.
            schema_json: The JSON Schema definition.

        Returns:
            The dynamically created Pydantic model class.
        """
        return convert_response_format_to_pydantic_model(value)

    @override
    def model_dump_json(self, *args: Any, **kwargs: Any) -> str:
        dump = self.model_dump(*args, **kwargs)
        if (
            "response_format" in dump
            and isinstance(self.response_format, type)
            and issubclass(self.response_format, BaseModel)  # pyright: ignore[reportUnnecessaryIsInstance]
        ):
            dump["response_format"] = self.response_format.model_json_schema()
        return json.dumps(dump)


class ScrapeRequest(ScrapeParams):
    pass


class ExecutionRequestDict(TypedDict, total=False):
    """Request dictionary for step operations.

    Args:
        type: The type of action to execute (e.e "click", "fill", etc.)
        id: The ID of the action to execute. Required for step type actions.
        value: The value to input for form actions.
        enter: Whether to press enter after inputting the value.
        action: The action to execute. Cannot be used together with action_id, value, or enter.
    """

    type: str
    id: str | None
    value: str | int | None
    enter: bool | None
    selector: str | NodeSelectors | None


class ExecutionRequest(SdkRequest):
    type: Annotated[str, Field(description="The type of action to execute")]
    id: Annotated[str | None, Field(description="The ID of the action to execute")] = None

    value: Annotated[str | int | None, Field(description="The value to input for form actions")] = None

    enter: Annotated[
        bool | None,
        Field(description="Whether to press enter after inputting the value"),
    ] = None

    selector: Annotated[
        NodeSelectors | None, Field(description="The dom selector to use to find the element to interact with")
    ] = None

    @field_validator("selector", mode="before")
    @classmethod
    def convert_selector(cls, value: str | NodeSelectors | None) -> NodeSelectors | None:
        if value is None:
            return None
        if isinstance(value, str):
            return NodeSelectors.from_unique_selector(value)
        return value

    @field_validator("type", mode="after")
    @classmethod
    def verify_type(cls, value: Any) -> Any:
        valid_keys = BaseAction.ACTION_REGISTRY.keys()
        if value not in valid_keys:
            raise ValueError(f"Invalid action type '{value}'. Valid types are: {valid_keys}")
        return value

    @staticmethod
    def get_action(
        action: ActionUnion | dict[str, Any] | None, data: ExecutionRequestDict | None = None
    ) -> ActionUnion:
        # if provided, return the action
        if isinstance(action, BaseAction):
            # already a valid action
            return action
        if isinstance(action, dict):
            if "selector" in action and "id" not in action:
                action["id"] = ""  # TODO: find a better way to handle this
            return ActionValidation.model_validate({"action": action}).action
        if data is None and action is None:
            raise ValueError("No action provided")

        # otherwise, convert data to action
        action = ExecutionRequest.model_validate(data)
        # otherwise, convert current object to action
        if action.type in BrowserAction.BROWSER_ACTION_REGISTRY:
            return BrowserAction.from_param(action.type, action.value)

        if (action.id is None or action.id == "") and action.selector is None:
            raise ValueError(f"Action '{action.type}' need to provided an action_id or a selector")
        return InteractionAction.from_param(
            action_type=action.type, value=action.value, id=action.id, selector=action.selector
        )


ObserveResponse = Observation
ScrapeResponse = DataSpace


class CaptchaStatus(BaseModel):
    """One page-scoped CAPTCHA solve; polling never starts another attempt."""

    captcha_id: str
    page_id: str
    generation: int
    state: Literal["solving", "solved", "failed", "cancelled"]
    retry_after_ms: int = 1000
    message: str = ""
    cancel_reason: str | None = None
    challenge_type: str | None = None
    challenge_state: Literal["interstitial", "captcha", "banned"] | None = None
    # Why a `failed` solve failed. `rejected`: the site rejected the delivered answer and showed the
    # CAPTCHA again (`code: "captcha_rejected"`). Kept open so a reason added later still parses.
    failure_reason: str | None = None


class ExecutionResultResponse(ExecutionResult):
    captcha: CaptchaStatus | None = None
    action_executed: bool | None = None
    code: str | None = None


class CaptchaExecuteParams(BaseModel):
    captcha_id: str | None = None
    captcha_timeout_seconds: float = Field(default=180, gt=0, allow_inf_nan=False)
    target_page_id: str | None = None
    target_generation: int | None = None


# `act()` / `choose()` / `check()` of a cloud session (`POST /sessions/{id}/page/act`, `page/choose`, `page/check`).


class ActRequest(BaseModel):
    """One step of a natural-language instruction: observe the page, pick one action, run it."""

    instruction: str = Field(min_length=1, description='What to do, e.g. "accept the cookies".')
    variables: dict[str, str] | None = Field(
        default=None,
        description="Values for `{{name}}` placeholders in typed text, substituted after the model call: "
        + "they never reach a model.",
    )
    dry_run: bool = Field(default=False, description='Choose the action without running it (`status="proposed"`).')
    min_confidence: float = Field(
        default=0.0, ge=0.0, le=1.0, description='Below this decider confidence nothing runs (`status="blocked"`).'
    )


class ActRequestDict(TypedDict, total=False):
    """Request dictionary for `act()` on a cloud session (`ActRequest`)."""

    instruction: Required[str]
    variables: dict[str, str] | None
    dry_run: bool
    min_confidence: float


class ChooseRequest(BaseModel):
    """Pick one of `options` about the current page."""

    question: str = Field(min_length=1)
    options: list[str] | dict[str, str] = Field(
        description="The options, or a mapping from option key to a description of the option."
    )


class ChooseRequestDict(TypedDict, total=False):
    """Request dictionary for `choose()` on a cloud session (`ChooseRequest`)."""

    question: Required[str]
    options: Required[list[str] | dict[str, str]]


class CheckRequest(BaseModel):
    """A yes/no question about the current page."""

    question: str = Field(min_length=1)


class CheckRequestDict(TypedDict, total=False):
    """Request dictionary for `check()` on a cloud session (`CheckRequest`)."""

    question: Required[str]


class CheckResponse(BaseModel):
    probability: float = Field(description="The probability (0 to 1) that the statement or question holds.")


class ParameterInfo(BaseModel):
    """Information about a parameter of a function's `run` entrypoint."""

    name: str
    type: str | None = None
    default: str | None = None


# ############################################################
# Function endpoints
# ############################################################


# Function request dictionaries
class CreateFunctionRequestDict(TypedDict, total=True):
    """Request dictionary for creating a function.

    Args:
        path: The path to the function to upload.
        sdk_generation: The Notte SDK release the code runs with: `v19` (notte 1.9) or `v110` (notte 1.10). Python only. Without it, the uploading client's SDK version decides. `v110` code is checked for APIs notte 1.10 removed.
        project: The name of the function project to create the function in, matched ignoring case. The workspace's project of that name is created when it has none. Without it the function is in no project.
    """

    path: Required[str]
    name: NotRequired[str | None]
    description: NotRequired[str | None]
    shared: NotRequired[bool]
    sdk_generation: NotRequired[Literal["v19", "v110"] | None]
    project: NotRequired[str | None]


class UpdateFunctionRequestDict(TypedDict):
    """Request dictionary for updating a function.

    Args:
        path: The path to the function to upload.
        function_id: The ID of the function to update.
        version: The version of the function to update.
        sdk_generation: The Notte SDK release the code runs with: `v19` (notte 1.9) or `v110` (notte 1.10). Python only. Without it, the uploading client's SDK version decides. `v110` code is checked for APIs notte 1.10 removed.
    """

    path: str
    version: NotRequired[str | None]
    sdk_generation: NotRequired[Literal["v19", "v110"] | None]


class GetFunctionRequestDict(TypedDict, total=False):
    """Request dictionary for getting a function.

    Args:
        function_id: The ID of the function to get.
        version: The version of the function to get.
    """

    version: str | None
    function_run_id: str | None


class ListFunctionsRequestDict(ListRequestDict, total=False):
    """Request dictionary for listing functions.

    Args:
        only_active: Whether to only list active functions.
        page: The page number to list functions for.
        page_size: The number of functions to list per page.
    """

    pass


FunctionRuntime = Literal["standard", "extended"]
# The SDK a function's code was written for: Python 1.9 (`v19`), Python 1.10 (`v110`) or TypeScript (`node110`).
FunctionSdkGeneration = Literal["v19", "v110", "node110"]


class RunFunctionRequestDict(TypedDict, total=False):
    """Request dictionary for running a function.

    Args:
        version: The version of the function to run.
        local: Whether to run the function locally.
    """

    function_id: str | None
    variables: dict[str, Any]
    stream: bool
    runtime: FunctionRuntime | None


class RunFunctionRequest(SdkRequest):
    function_id: Annotated[
        str | None,
        Field(
            description="The ID of the function to run. Optional: the path already names it.",
            validation_alias=AliasChoices("workflow_id", "function_id"),
        ),
    ] = None
    variables: Annotated[dict[str, Any], Field(description="The variables to run the function with")]
    runtime: Annotated[
        FunctionRuntime | None, Field(description="Override the saved function runtime; omit to inherit its default")
    ] = None
    stream: Annotated[bool, Field(description="Whether to stream logs, or only return final response")] = True


# Function request models
class CreateFunctionRequest(SdkRequest):
    path: Annotated[
        str,
        Field(description="The path to the function code to upload"),
    ]
    name: Annotated[str | None, Field(description="The name of the function")] = None
    description: Annotated[str | None, Field(description="The description of the function")] = None
    shared: Annotated[bool, Field(description="Whether the function is public and shared with other users")] = False
    sdk_generation: Annotated[
        Literal["v19", "v110"] | None,
        Field(
            description="The Notte SDK release the code runs with: `v19` (notte 1.9) or `v110` (notte 1.10). Python only. Without it, the uploading client's SDK version decides. `v110` code is checked for APIs notte 1.10 removed."
        ),
    ] = None
    project: Annotated[
        str | None,
        Field(
            description="The name of the function project to create the function in, matched ignoring case. The workspace's project of that name is created when it has none. Without it the function is in no project."
        ),
    ] = None


class ForkFunctionRequest(SdkRequest):
    function_id: Annotated[
        str,
        Field(
            description="The ID of the function to fork", validation_alias=AliasChoices("workflow_id", "function_id")
        ),
    ]


class GetFunctionResponse(SdkResponse):
    default_runtime: FunctionRuntime = "standard"
    sdk_generation: FunctionSdkGeneration = "v19"
    upload_sdk_version: str | None = None
    function_id: Annotated[
        str, Field(description="The ID of the function", validation_alias=AliasChoices("workflow_id", "function_id"))
    ]
    variables: Annotated[list[ParameterInfo] | None, Field(description="The variables to run the function with")] = None
    created_at: Annotated[dt.datetime, Field(description="The creation time of the function")]
    updated_at: Annotated[dt.datetime, Field(description="The last update time of the function")]
    latest_version: Annotated[str, Field(description="The version of the function")]
    versions: Annotated[list[str], Field(description="The versions of the function")]
    status: Annotated[str, Field(description="The status of the function")]
    name: Annotated[str | None, Field(description="The name of the function")] = None
    description: Annotated[str | None, Field(description="The description of the function")] = None
    slug: Annotated[
        str | None,
        Field(
            description="The function's short name, unique across all functions: it runs at https://functions.notte.cc/<slug>. Assigned at creation and renamable. Null for a function that has none."
        ),
    ] = None
    shared: Annotated[bool, Field(description="Whether the function is public and can beshared with other users")] = (
        False
    )
    reference_workflow_id: Annotated[
        str | None,
        Field(
            description="The ID of the reference function (i.e whether the function was forked from another function or not)"
        ),
    ] = None
    deletion_protected: Annotated[
        bool,
        Field(description="Whether the function is protected from deletion. It must be turned off before a delete."),
    ] = False
    expected_errors: Annotated[
        list[str],
        Field(description="Exception class names whose runs end rejected (an expected error) instead of failed."),
    ] = Field(default_factory=list)


class GetFunctionWithLinkResponse(GetFunctionResponse, FileLinkResponse):
    pass


class UpdateFunctionRequest(SdkRequest):
    path: Annotated[
        str,
        Field(description="The path to the function code to upload"),
    ]
    version: Annotated[str | None, Field(description="The version of the function to update")] = None
    sdk_generation: Annotated[
        Literal["v19", "v110"] | None,
        Field(
            description="The Notte SDK release the code runs with: `v19` (notte 1.9) or `v110` (notte 1.10). Python only. Without it, the uploading client's SDK version decides. `v110` code is checked for APIs notte 1.10 removed."
        ),
    ] = None


class GetFunctionRequest(SdkRequest):
    version: Annotated[str | None, Field(description="The version of the function to get")] = None
    function_run_id: Annotated[str | None, Field(description="The run whose pinned function code to download")] = None


class DeleteFunctionResponse(SdkResponse):
    status: Annotated[Literal["success", "failure"], Field(description="The status of the deletion")]
    message: Annotated[str, Field(description="The message of the deletion")]


class ListFunctionsRequest(ListRequest):
    pass


class ListFunctionsResponse(SdkResponse):
    items: Annotated[list[GetFunctionResponse], Field(description="The functions")]
    page: Annotated[int, Field(description="Current page number")]
    page_size: Annotated[int, Field(description="Number of items per page")]
    has_next: Annotated[bool, Field(description="Whether there are more pages")]
    has_previous: Annotated[bool, Field(description="Whether there are previous pages")]


# ############################################################
# Function run endpoints
# ############################################################


class CreateFunctionRunRequestDict(TypedDict, total=False):
    version: str | None


class CreateFunctionRunRequest(SdkRequest):
    version: Annotated[
        str | None,
        Field(description="The saved version of the function to run. Omit to run the latest version."),
    ] = None


class StartFunctionRunRequest(SdkRequest):
    function_id: Annotated[
        str,
        Field(
            description="The ID of the function",
            validation_alias=AliasChoices("workflow_id", "function_id"),
            exclude=True,
        ),
    ]
    function_run_id: Annotated[
        str | None,
        Field(
            description="The ID of the function run",
            validation_alias=AliasChoices("workflow_run_id", "function_run_id"),
            exclude=True,
        ),
    ] = None
    variables: Annotated[dict[str, Any] | None, Field(description="The variables to run the function with")] = None
    runtime: Annotated[
        FunctionRuntime | None, Field(description="Override the saved function runtime; omit to inherit its default")
    ] = None
    stream: Annotated[bool, Field(description="Whether to stream logs, or only return final response")] = False

    # The IDs above are excluded from the body: the API reads them from these keys.
    @computed_field
    @property
    def workflow_id(self) -> str:
        return self.function_id

    @computed_field
    @property
    def workflow_run_id(self) -> str | None:
        return self.function_run_id


# `rejected`: the function raised an `ExpectedFunctionError` (notte_sdk.errors), a deliberate
# refusal rather than a failure. It is terminal, like `closed` and `failed`.
FunctionRunStatus = Literal["closed", "active", "failed", "rejected"]


class FunctionRunResponse(SdkResponse):
    function_id: Annotated[
        str, Field(description="The ID of the function", validation_alias=AliasChoices("workflow_id", "function_id"))
    ]
    function_run_id: Annotated[
        str,
        Field(
            description="The ID of the function run",
            validation_alias=AliasChoices("workflow_run_id", "function_run_id"),
        ),
    ]
    session_id: Annotated[str | None, Field(description="The ID of the session")]
    result: Annotated[Any, Field(description="The result of the function run")]
    status: Annotated[
        FunctionRunStatus, Field(description="The status of the function run (closed, active, failed, rejected)")
    ]
    error: Annotated[
        dict[str, Any] | None,
        Field(description="How the function's exception was classified, for failed and rejected runs"),
    ] = None


class GetFunctionRunResponse(SdkResponse):
    artifact_sdk_generation: FunctionSdkGeneration = "v19"
    sdk_generation: FunctionSdkGeneration = "v19"
    function_id: Annotated[
        str, Field(description="The ID of the function", validation_alias=AliasChoices("workflow_id", "function_id"))
    ]
    function_run_id: Annotated[
        str,
        Field(
            description="The ID of the function run",
            validation_alias=AliasChoices("workflow_run_id", "function_run_id"),
        ),
    ]
    created_at: dt.datetime
    updated_at: dt.datetime
    status: FunctionRunStatus
    session_id: Annotated[str | None, Field(description="The ID of the session")] = None
    logs: Annotated[list[str], Field(description="The logs of the function run")] = Field(default_factory=list)
    variables: Annotated[dict[str, Any] | None, Field(description="The variables of the function run")] = Field(
        default_factory=dict
    )
    result: Annotated[str | None, Field(description="The result of the function run (if any)")] = None
    error: Annotated[
        dict[str, Any] | None,
        Field(description="How the function's exception was classified, for failed and rejected runs"),
    ] = None
    local: Annotated[bool, Field(description="Whether the function has been run locally or on the cloud")] = False


class FunctionRunListItemResponse(SdkResponse):
    """Lightweight function run metadata returned by list endpoints."""

    function_id: Annotated[
        str, Field(description="The ID of the function", validation_alias=AliasChoices("workflow_id", "function_id"))
    ]
    function_run_id: Annotated[
        str,
        Field(
            description="The ID of the function run",
            validation_alias=AliasChoices("workflow_run_id", "function_run_id"),
        ),
    ]
    created_at: dt.datetime
    updated_at: dt.datetime
    status: FunctionRunStatus
    session_id: Annotated[str | None, Field(description="The ID of the session")] = None
    local: Annotated[bool, Field(description="Whether the function has been run locally or on the cloud")] = False


class FunctionRunUpdateRequestDict(TypedDict, total=False):
    session_id: str | None
    logs: list[str] | None
    variables: dict[str, Any] | None
    result: Any | None
    status: FunctionRunStatus


class FunctionRunUpdateRequest(SdkRequest):
    session_id: Annotated[str | None, Field(description="The ID of the session")] = None
    logs: Annotated[list[str] | None, Field(description="The logs of the function run")] = None
    variables: Annotated[dict[str, Any] | None, Field(description="The variables of the function run")] = None
    result: Annotated[Any | None, Field(description="The result of the function run")] = None
    status: Annotated[FunctionRunStatus, Field(description="The status of the function run")]


class CreateFunctionRunResponse(SdkResponse):
    function_id: Annotated[
        str, Field(description="The ID of the function", validation_alias=AliasChoices("workflow_id", "function_id"))
    ]
    function_run_id: Annotated[
        str,
        Field(
            description="The ID of the function run",
            validation_alias=AliasChoices("workflow_run_id", "function_run_id"),
        ),
    ]
    created_at: dt.datetime
    status: Literal["created"] = "created"


class UpdateFunctionRunResponse(SdkResponse):
    function_id: Annotated[
        str, Field(description="The ID of the function", validation_alias=AliasChoices("workflow_id", "function_id"))
    ]
    function_run_id: Annotated[
        str,
        Field(
            description="The ID of the function run",
            validation_alias=AliasChoices("workflow_run_id", "function_run_id"),
        ),
    ]
    updated_at: dt.datetime
    status: Literal["updated", "stopped"] = "updated"
    error: Annotated[
        dict[str, Any] | None,
        Field(description="How the function's exception was classified, for failed and rejected runs"),
    ] = None


class ListFunctionRunsRequestDict(ListRequestDict, total=False):
    pass


class ListFunctionRunsRequest(ListRequest):
    pass


class ListFunctionRunsResponse(SdkResponse):
    items: Annotated[list[FunctionRunListItemResponse], Field(description="The function runs")]
    page: Annotated[int, Field(description="Current page number")]
    page_size: Annotated[int, Field(description="Number of items per page")]
    has_next: Annotated[bool, Field(description="Whether there are more pages")]
    has_previous: Annotated[bool, Field(description="Whether there are previous pages")]


# Generated by scripts/generate_types_all.py: public names defined here and `import X as X` re-exports.
# A star import of this module must not re-export the modules and helpers it imports (os, json, Path, ...).
__all__ = [
    "ActRequest",
    "ActRequestDict",
    "ActResult",
    "ActionUnion",
    "ActionValidation",
    "AddCredentialsRequest",
    "AddCredentialsRequestDict",
    "AddCredentialsResponse",
    "AddCreditCardRequest",
    "AddCreditCardRequestDict",
    "AddCreditCardResponse",
    "AspectRatio",
    "BaseAction",
    "BrowserAction",
    "BrowserType",
    "CaptchaExecuteParams",
    "CaptchaStatus",
    "CheckRequest",
    "CheckRequestDict",
    "CheckResponse",
    "Choice",
    "ChooseRequest",
    "ChooseRequestDict",
    "Cookie",
    "CreateFunctionRequest",
    "CreateFunctionRequestDict",
    "CreateFunctionRunRequest",
    "CreateFunctionRunRequestDict",
    "CreateFunctionRunResponse",
    "CreatePhoneNumberRequest",
    "CreatePhoneNumberRequestDict",
    "CreatePhoneNumberResponse",
    "Credential",
    "CredentialsDict",
    "CreditCardDict",
    "DEFAULT_BROWSER_TYPE",
    "DEFAULT_CHROME_ARGS",
    "DEFAULT_HEADLESS_VIEWPORT_HEIGHT",
    "DEFAULT_HEADLESS_VIEWPORT_WIDTH",
    "DEFAULT_LIMIT_LIST_ITEMS",
    "DEFAULT_MAX_NB_ACTIONS",
    "DEFAULT_SESSION_IDLE_TIMEOUT_IN_MINUTES",
    "DEFAULT_SESSION_MAX_DURATION_IN_MINUTES",
    "DEFAULT_USER_AGENT",
    "DEFAULT_VIEWPORT_HEIGHT",
    "DEFAULT_VIEWPORT_WIDTH",
    "DataSpace",
    "DeleteCredentialsRequest",
    "DeleteCredentialsRequestDict",
    "DeleteCredentialsResponse",
    "DeleteCreditCardRequest",
    "DeleteCreditCardRequestDict",
    "DeleteCreditCardResponse",
    "DeleteFunctionResponse",
    "DeletePersonaResponse",
    "DeletePhoneNumberResponse",
    "DeleteVaultRequest",
    "DeleteVaultRequestDict",
    "DeleteVaultResponse",
    "DialogPolicy",
    "DownloadFileRequest",
    "EmailAttachment",
    "EmailResponse",
    "ExecutionRequest",
    "ExecutionRequestDict",
    "ExecutionResponse",
    "ExecutionResult",
    "ExecutionResultResponse",
    "ExternalProxy",
    "ExternalProxyDict",
    "FileInfo",
    "FileLinkResponse",
    "FileSource",
    "FileUploadResponse",
    "ForkFunctionRequest",
    "FunctionRunListItemResponse",
    "FunctionRunResponse",
    "FunctionRunStatus",
    "FunctionRunUpdateRequest",
    "FunctionRunUpdateRequestDict",
    "FunctionRuntime",
    "FunctionSdkGeneration",
    "GetCookiesResponse",
    "GetCredentialsRequest",
    "GetCredentialsRequestDict",
    "GetCredentialsResponse",
    "GetCreditCardRequest",
    "GetCreditCardRequestDict",
    "GetCreditCardResponse",
    "GetFunctionRequest",
    "GetFunctionRequestDict",
    "GetFunctionResponse",
    "GetFunctionRunResponse",
    "GetFunctionWithLinkResponse",
    "InteractionAction",
    "ListCredentialsRequest",
    "ListCredentialsRequestDict",
    "ListCredentialsResponse",
    "ListFilesResponse",
    "ListFunctionRunsRequest",
    "ListFunctionRunsRequestDict",
    "ListFunctionRunsResponse",
    "ListFunctionsRequest",
    "ListFunctionsRequestDict",
    "ListFunctionsResponse",
    "ListRequest",
    "ListRequestDict",
    "LocalSessionStartRequest",
    "LocalSessionStartRequestDict",
    "MAX_PROFILE_INDEXED_DB_RULES",
    "ManagedAuthOperation",
    "ManagedAuthRunResponse",
    "MessageReadRequest",
    "MessageReadRequestDict",
    "NodeSelectors",
    "NotteProxy",
    "NotteProxyDict",
    "Observation",
    "ObserveRequest",
    "ObserveRequestDict",
    "ObserveResponse",
    "PaginationParams",
    "PaginationParamsDict",
    "ParameterInfo",
    "PerceptionType",
    "PersonaCreateRequest",
    "PersonaCreateRequestDict",
    "PersonaListRequest",
    "PersonaListRequestDict",
    "PersonaResponse",
    "PlaywrightProxySettings",
    "ProfileCreateRequest",
    "ProfileCreateRequestDict",
    "ProfileIndexedDbRule",
    "ProfileIndexedDbRuleDict",
    "ProfileIndexedDbRules",
    "ProfileListRequest",
    "ProfileListRequestDict",
    "ProfileNotteProxy",
    "ProfileResponse",
    "ProfileSessionConfig",
    "ProfileSessionConfigResponse",
    "ProxyGeolocationCountry",
    "ProxyGeolocationCountryCode",
    "ProxySettings",
    "ProxySettingsDict",
    "ReplayResponse",
    "RunFunctionRequest",
    "RunFunctionRequestDict",
    "SMSResponse",
    "ScrapeMarkdownParamsDict",
    "ScrapeParams",
    "ScrapeParamsDict",
    "ScrapeRequest",
    "ScrapeRequestDict",
    "ScrapeResponse",
    "ScrapeStructuredParamsDict",
    "SdkRequest",
    "SdkResponse",
    "SecretProxy",
    "SecretProxyDict",
    "SecretProxySummary",
    "SessionAuthResponse",
    "SessionDebugRecordingEvent",
    "SessionDebugResponse",
    "SessionFile",
    "SessionFilesPage",
    "SessionListRequest",
    "SessionListRequestDict",
    "SessionOffsetResponse",
    "SessionOs",
    "SessionProfile",
    "SessionProfileDict",
    "SessionResponse",
    "SessionStartRequest",
    "SessionStartRequestDict",
    "SessionStepsRequest",
    "SessionStepsResponse",
    "SessionStopRequest",
    "SessionStopRequestDict",
    "SessionWarning",
    "SetCookiesRequest",
    "SetCookiesResponse",
    "StartFunctionRunRequest",
    "TabSessionDebugRequest",
    "TabSessionDebugResponse",
    "TabsData",
    "TailnetProxy",
    "TailnetProxyDict",
    "UpdateFunctionRequest",
    "UpdateFunctionRequestDict",
    "UpdateFunctionRunResponse",
    "VaultCreateRequest",
    "VaultCreateRequestDict",
    "VaultListRequest",
    "VaultListRequestDict",
    "WebSocketUrls",
    "validate_url",
]
