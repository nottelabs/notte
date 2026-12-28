"""Login credentials are only resolved for http(s) pages, and their site is read from the URL as a browser reads it."""

import asyncio

import pytest
from notte_browser.vault import verify_form_fill_origin
from notte_core.actions import FillAction, FormFillAction
from notte_core.credentials import CARD_CVV, EMAIL, PASSWORD
from notte_core.credentials.base import CredentialsDict, LocatorAttributes
from notte_core.credentials.types import ValueWithPlaceholder
from notte_core.errors import (
    CrossOriginCredentialError,
    InsecurePageCredentialError,
    NoCredentialsFoundError,
    NonWebCredentialPageError,
)
from notte_core.url import get_root_domain

from tests.mock.mock_vault import MockVault
from tests.mock.snapshot_factory import make_snapshot

SECRET_PASSWORD = "scheme-canary-pw-41c7"  # pragma: allowlist secret
PASSWORD_ATTRS = LocatorAttributes(type="password", autocomplete=None, outerHTML='<input type="password">')
EMPTY_ATTRS = LocatorAttributes(type=None, autocomplete=None, outerHTML=None)


class LookupCountingVault(MockVault):
    def __init__(self, creds_by_url: dict[str, CredentialsDict] | None = None) -> None:
        super().__init__(creds_by_url)
        self.lookups: list[str] = []

    async def _get_credentials_impl(self, url: str) -> CredentialsDict | None:
        self.lookups.append(url)
        return await super()._get_credentials_impl(url)


class RootDomainVault(LookupCountingVault):
    """Looks credentials up by root domain, as the hosted vault does."""

    async def _get_credentials_impl(self, url: str) -> CredentialsDict | None:
        self.lookups.append(url)
        for stored, creds in self._creds_by_url.items():
            if get_root_domain(stored) == get_root_domain(url):
                return creds
        return None


NON_WEB_PAGES = [
    "file:///Users/someone/login.html",
    "data:text/html,<input type=password>",
    "chrome-extension://abcdefghijklmnop/popup.html",
    "about:blank",
    "blob:https://github.com/7b6c1c55-1f8f-4f4f-9b5e-1d2f3e4a5b6c",
    "javascript:void(0)",
]


@pytest.mark.parametrize("page_url", NON_WEB_PAGES)
def test_login_credentials_are_refused_on_non_web_pages(page_url: str) -> None:
    # stored under the very URL of the page: still refused, and the vault is never queried
    vault = LookupCountingVault({page_url: {"password": SECRET_PASSWORD}})
    action = FillAction(selector="#pw", value=PASSWORD)
    with pytest.raises(NonWebCredentialPageError) as exc:
        _ = asyncio.run(vault.replace_credentials(action, PASSWORD_ATTRS, make_snapshot(page_url)))
    assert vault.lookups == []
    assert action.value == PASSWORD
    message = " ".join((exc.value.dev_message, exc.value.user_message, exc.value.agent_message))
    assert SECRET_PASSWORD not in message and "Users/someone" not in message


@pytest.mark.parametrize("page_url", NON_WEB_PAGES[:2])
def test_form_fill_login_credentials_are_refused_on_non_web_pages(page_url: str) -> None:
    vault = LookupCountingVault({page_url: {"email": "jane@example.org", "password": SECRET_PASSWORD}})
    action = FormFillAction(value={"email": EMAIL, "current_password": PASSWORD})
    with pytest.raises(NonWebCredentialPageError):
        _ = asyncio.run(vault.replace_credentials(action, EMPTY_ATTRS, make_snapshot(page_url)))
    assert vault.lookups == []


@pytest.mark.parametrize("page_url", ["https://github.com/login", "HTTPS://GitHub.com/"])
def test_login_credentials_resolve_on_https_pages(page_url: str) -> None:
    vault = RootDomainVault({"https://github.com": {"password": SECRET_PASSWORD}})
    replaced = asyncio.run(
        vault.replace_credentials(FillAction(selector="#pw", value=PASSWORD), PASSWORD_ATTRS, make_snapshot(page_url))
    )
    assert isinstance(replaced, FillAction) and isinstance(replaced.value, ValueWithPlaceholder)
    assert replaced.value.get_secret_value() == SECRET_PASSWORD


def test_login_credentials_of_an_https_site_are_refused_on_its_http_pages() -> None:
    # the site's credentials are keyed by root domain whatever the scheme; plain http would send them in clear text
    vault = RootDomainVault({"https://github.com": {"password": SECRET_PASSWORD}})
    with pytest.raises(InsecurePageCredentialError):
        _ = asyncio.run(
            vault.replace_credentials(
                FillAction(selector="#pw", value=PASSWORD), PASSWORD_ATTRS, make_snapshot("http://github.com/login")
            )
        )


def test_card_fields_are_refused_on_non_web_pages() -> None:
    # card fields are vault-global, but only typed into https (or local http) documents: a data: page is not one
    vault = LookupCountingVault()
    action = FillAction(selector="#cvv", value=CARD_CVV)
    with pytest.raises(NonWebCredentialPageError):
        _ = asyncio.run(
            vault.replace_credentials(
                action,
                LocatorAttributes(type="text", autocomplete="cc-csc", outerHTML='<input autocomplete="cc-csc">'),
                make_snapshot("data:text/html,<input autocomplete=cc-csc>"),
            )
        )
    assert action.value == CARD_CVV


def test_a_backslash_host_page_does_not_get_the_credentials_of_the_site_after_the_at_sign() -> None:
    # a browser loads `https://evil.com\@github.com/login` from evil.com: it must not get github.com's credentials
    vault = RootDomainVault({"https://github.com": {"password": SECRET_PASSWORD}})
    with pytest.raises(NoCredentialsFoundError):
        _ = asyncio.run(
            vault.replace_credentials(
                FillAction(selector="#pw", value=PASSWORD),
                PASSWORD_ATTRS,
                make_snapshot("https://evil.com\\@github.com/login"),
            )
        )


@pytest.mark.parametrize("source_url", ["about:blank", "file:///tmp/login.html", "data:text/html,x"])
def test_a_credential_bound_to_a_non_web_url_is_never_filled_even_on_that_url(source_url: str) -> None:
    value = ValueWithPlaceholder(SECRET_PASSWORD, PASSWORD, source_url=source_url)
    action = FormFillAction(value={"current_password": PASSWORD})
    action.value["current_password"] = value  # pyright: ignore[reportArgumentType]
    with pytest.raises(CrossOriginCredentialError) as exc:
        verify_form_fill_origin(action, source_url)
    assert exc.value.in_iframe is False
