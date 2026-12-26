"""Login credentials are only filled on https pages, except on localhost and loopback hosts.

Vault backends match login credentials on the site's root domain whatever the scheme, so the check runs in the
shared `BaseVault.replace_credentials` path that every backend goes through. Card fields follow the same rule
(`tests/test_vault_card_transport.py`).
"""

import asyncio

import pytest
from notte_core.actions import FillAction, FormFillAction
from notte_core.credentials import CARD_CVV, CARD_NUMBER, EMAIL, MFA, PASSWORD, USERNAME
from notte_core.credentials.base import LocatorAttributes
from notte_core.errors import CredentialReplacementError, InsecurePageCredentialError

from tests.mock.mock_vault import MockVault
from tests.mock.snapshot_factory import make_snapshot

SECRET_PASSWORD = "Https-Canary-Pw-3c7e"  # pragma: allowlist secret
SECRET_USERNAME = "https-canary-user-9d2a"  # pragma: allowlist secret
SECRET_EMAIL = "https-canary-41f0@example.net"  # pragma: allowlist secret
MFA_SECRET = "JBSWY3DPEHPK3PXP"  # pragma: allowlist secret
PASSWORD_ATTRS = LocatorAttributes(type="password", autocomplete=None, outerHTML='<input type="password">')
EMPTY_ATTRS = LocatorAttributes(type=None, autocomplete=None, outerHTML=None)

LOGIN_PLACEHOLDERS = [EMAIL, USERNAME, PASSWORD, MFA]


class CountingVault(MockVault):
    """Returns the same login credentials for every URL and counts lookups."""

    def __init__(self) -> None:
        super().__init__()
        self.lookups: int = 0

    async def _get_credentials_impl(self, url: str):
        self.lookups += 1
        return {
            "email": SECRET_EMAIL,
            "username": SECRET_USERNAME,
            "password": SECRET_PASSWORD,
            "mfa_secret": MFA_SECRET,
        }


def _fill(vault: MockVault, value: str, url: str, attrs: LocatorAttributes = PASSWORD_ATTRS) -> FillAction:
    action = FillAction(id="I1", value=value)
    replaced = asyncio.run(vault.replace_credentials(action, attrs, make_snapshot(url)))
    assert isinstance(replaced, FillAction)
    return replaced


@pytest.mark.parametrize("placeholder", LOGIN_PLACEHOLDERS)
@pytest.mark.parametrize("url", ["http://example.com/login", "HTTP://Example.COM", "http://intranet.corp:8080/"])
def test_login_credentials_refused_on_http_public_host(placeholder: str, url: str) -> None:
    vault = CountingVault()
    attrs = PASSWORD_ATTRS if placeholder == PASSWORD else EMPTY_ATTRS
    with pytest.raises(InsecurePageCredentialError) as exc_info:
        _ = _fill(vault, placeholder, url, attrs)
    # refused before the vault is queried, so no secret is fetched
    assert vault.lookups == 0
    assert isinstance(exc_info.value, CredentialReplacementError)
    error = exc_info.value
    for message in (error.dev_message, error.agent_message, error.user_message):
        assert "isn't https" in message
        assert "IP address" not in message
        assert SECRET_PASSWORD not in message
        assert "/login" not in message


@pytest.mark.parametrize(
    ("url", "host"),
    [
        # a literal IP is not a loopback address: a public one is anyone's server, and a private one is on a
        # network other devices share (and, in a cloud browser, the hosting provider's network, not yours)
        ("http://8.8.8.8/login", "8.8.8.8"),
        ("http://1.1.1.1:8080/login", "1.1.1.1"),
        ("http://[2606:4700:4700::1111]/login", "[2606:4700:4700::1111]"),
        ("http://10.0.0.5/", "10.0.0.5"),
        ("http://192.168.1.20/admin", "192.168.1.20"),
        ("http://169.254.169.254/", "169.254.169.254"),
        ("http://0.0.0.0:8000/", "0.0.0.0"),
    ],
)
def test_login_credentials_refused_on_http_literal_ip(url: str, host: str) -> None:
    vault = CountingVault()
    with pytest.raises(InsecurePageCredentialError) as exc_info:
        _ = _fill(vault, PASSWORD, url)
    assert exc_info.value.host == host
    assert vault.lookups == 0


def test_form_fill_refused_on_http_public_host() -> None:
    vault = CountingVault()
    action = FormFillAction(value={"email": EMAIL, "current_password": PASSWORD})
    with pytest.raises(InsecurePageCredentialError):
        _ = asyncio.run(vault.replace_credentials(action, EMPTY_ATTRS, make_snapshot("http://example.com")))
    assert vault.lookups == 0


@pytest.mark.parametrize(
    ("url", "host"),
    [("http://evil.com\\@localhost/login", "evil.com"), ("http://evil.com\\@127.0.0.1/", "evil.com")],
)
def test_http_host_is_read_like_a_browser(url: str, host: str) -> None:
    # a naive parser reads the host after the `@`; a browser loads this page from the host before the `\\`
    vault = CountingVault()
    with pytest.raises(InsecurePageCredentialError) as exc_info:
        _ = _fill(vault, EMAIL, url, EMPTY_ATTRS)
    assert exc_info.value.host == host
    assert vault.lookups == 0


@pytest.mark.parametrize("url", ["https://example.com/login", "https://intranet.corp:8443/"])
def test_login_credentials_filled_on_https(url: str) -> None:
    vault = CountingVault()
    replaced = _fill(vault, PASSWORD, url)
    assert replaced.value.get_secret_value() == SECRET_PASSWORD
    assert vault.lookups == 1


@pytest.mark.parametrize(
    "url",
    [
        "http://localhost",
        "http://localhost:3000/login",
        "http://app.localhost:8000/",
        "http://127.0.0.1",
        "http://127.0.0.1:8080/login",
        "http://[::1]:5000/",
        "http://127.10.20.30/",
        "http://[::ffff:127.0.0.1]/",
        "http://LOCALHOST./",
    ],
)
def test_login_credentials_filled_on_http_loopback_host(url: str) -> None:
    vault = CountingVault()
    replaced = _fill(vault, PASSWORD, url)
    assert replaced.value.get_secret_value() == SECRET_PASSWORD


@pytest.mark.parametrize("placeholder", [CARD_NUMBER, CARD_CVV])
def test_card_fields_refused_on_http_too(placeholder: str) -> None:
    vault = CountingVault()
    attrs = LocatorAttributes(
        type="text", autocomplete="cc-number" if placeholder == CARD_NUMBER else "cc-csc", outerHTML=None
    )
    with pytest.raises(InsecurePageCredentialError):
        _ = _fill(vault, placeholder, "http://shop.example.com/checkout", attrs)
    assert vault.lookups == 0
