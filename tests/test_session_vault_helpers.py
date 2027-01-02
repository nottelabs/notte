import asyncio
from typing import Any

import pytest
from notte_browser.session import NotteSession
from notte_browser.vault import VaultSecretsScreenshotMask
from notte_browser.window import ScreenshotMask
from notte_core.actions import FillAction, FormFillAction, MultiFactorFillAction
from notte_core.credentials import EMAIL, MFA, PASSWORD, USERNAME
from notte_core.credentials.base import LocatorAttributes
from notte_core.credentials.types import ValueWithPlaceholder
from notte_core.errors import CredentialFieldValidationError, MissingCredentialFieldError

from tests.mock.mock_vault import MockVault
from tests.mock.snapshot_factory import make_snapshot
from tests.mock.web_page import WEB_PAGE_URL, serve_page
from tests.test_session_persona_helpers import StubPersona


class FakeWindow:
    def __init__(self, url: str) -> None:
        self.url = url

    async def snapshot(self):
        return make_snapshot(self.url)


class NoopLocateSession(NotteSession):
    async def locate(self, action):
        return None


def test_session_vault_replaces_form_fill_placeholders() -> None:
    vault = MockVault({"https://example.com": {"email": "real@example.com", "password": "s3cr3t"}})
    session = NotteSession(vault=vault)
    session.snapshot = make_snapshot("https://example.com")

    action = FormFillAction(value={"email": EMAIL, "current_password": PASSWORD})
    updated = asyncio.run(session._action_with_vault(action))

    assert isinstance(updated.value["email"], ValueWithPlaceholder)
    assert updated.value["email"].get_secret_value() == "real@example.com"
    assert str(updated.value["email"]) == EMAIL
    assert isinstance(updated.value["current_password"], ValueWithPlaceholder)
    assert updated.value["current_password"].get_secret_value() == "s3cr3t"


def test_session_vault_refreshes_snapshot_from_window() -> None:
    vault = MockVault({"https://example.com": {"username": "fresh-user"}})
    session = NotteSession(vault=vault)
    session._window = FakeWindow("https://example.com")  # pyright: ignore[reportAttributeAccessIssue]

    action = FormFillAction(value={"username": USERNAME})
    updated = asyncio.run(session._action_with_vault(action))

    assert session.snapshot.metadata.url == "https://example.com"
    assert isinstance(updated.value["username"], ValueWithPlaceholder)
    assert updated.value["username"].get_secret_value() == "fresh-user"


def test_session_vault_uses_fresh_snapshot_instead_of_stale_snapshot() -> None:
    vault = MockVault(
        {
            "https://old.example.com": {"username": "stale-user"},
            "https://example.com": {"username": "fresh-user"},
        }
    )
    session = NotteSession(vault=vault)
    session.snapshot = make_snapshot("https://old.example.com")
    session._window = FakeWindow("https://example.com")  # pyright: ignore[reportAttributeAccessIssue]

    action = FormFillAction(value={"username": USERNAME})
    updated = asyncio.run(session._action_with_vault(action))

    assert session.snapshot.metadata.url == "https://example.com"
    assert isinstance(updated.value["username"], ValueWithPlaceholder)
    assert updated.value["username"].get_secret_value() == "fresh-user"


def test_session_set_vault_enables_credential_replacement() -> None:
    """Test that set_vault() enables credential replacement for actions."""
    vault = MockVault({"https://example.com": {"email": "test@test.com", "password": "pw123"}})
    session = NotteSession()  # No vault initially
    session.snapshot = make_snapshot("https://example.com")

    # Without vault, action should pass through unchanged
    action = FormFillAction(value={"email": EMAIL})
    unchanged = asyncio.run(session._action_with_vault(action))
    assert unchanged.value["email"] == EMAIL  # Still a placeholder string

    # After setting vault, credentials should be replaced
    session.set_vault(vault)
    updated = asyncio.run(session._action_with_vault(action))
    assert isinstance(updated.value["email"], ValueWithPlaceholder)
    assert updated.value["email"].get_secret_value() == "test@test.com"


def test_session_vault_ignores_non_fill_actions() -> None:
    """Test that non-fill actions pass through without credential replacement."""
    from notte_core.actions import ClickAction, GotoAction

    vault = MockVault({"https://example.com": {"email": "test@test.com", "password": "pw123"}})
    session = NotteSession(vault=vault)
    session.snapshot = make_snapshot("https://example.com")

    # ClickAction should pass through unchanged
    click = ClickAction(id="B1")
    click_result = asyncio.run(session._action_with_vault(click))
    assert click_result is click  # Same object, unchanged

    # GotoAction should pass through unchanged
    goto = GotoAction(url="https://example.com")
    goto_result = asyncio.run(session._action_with_vault(goto))
    assert goto_result is goto  # Same object, unchanged


def test_session_vault_action_without_placeholders_passes_through() -> None:
    """Test that fill actions without credential placeholders pass through unchanged."""
    vault = MockVault({"https://example.com": {"email": "test@test.com", "password": "pw"}})
    session = NotteSession(vault=vault)
    session.snapshot = make_snapshot("https://example.com")

    # Action with regular values (not credential placeholders like EMAIL, PASSWORD)
    action = FormFillAction(value={"first_name": "John", "city": "New York"})
    result = asyncio.run(session._action_with_vault(action))
    # Should pass through unchanged since no placeholders
    assert result is action


def test_session_vault_preserves_selector_when_fill_mfa_becomes_multi_factor_fill() -> None:
    mfa_secret = "AAAAAAAAAAAA"  # pragma: allowlist secret
    vault = MockVault({"https://example.com": {"email": "test@test.com", "password": "pw", "mfa_secret": mfa_secret}})
    session = NoopLocateSession(vault=vault)
    session.snapshot = make_snapshot("https://example.com")

    action = FillAction(selector='internal:role=textbox[name="Enter code"i]', value=MFA)
    updated = asyncio.run(session._action_with_vault(action))

    assert isinstance(updated, MultiFactorFillAction)
    assert updated.id == ""
    assert updated.selector is not None
    assert updated.selector.playwright_selector == 'internal:role=textbox[name="Enter code"i]'
    assert isinstance(updated.value, ValueWithPlaceholder)
    assert len(updated.value.get_secret_value()) == 6
    assert updated.value.get_secret_value().isdigit()


class MaskableWindow(FakeWindow):
    def __init__(self, url: str, screenshot_mask: ScreenshotMask | None = None) -> None:
        super().__init__(url)
        self.screenshot_mask: ScreenshotMask | None = screenshot_mask


def _session_with_window(window: MaskableWindow, **kwargs: Any) -> NotteSession:
    return NotteSession(window=window, **kwargs)  # pyright: ignore[reportArgumentType]


def test_session_without_vault_installs_no_screenshot_mask() -> None:
    window = MaskableWindow("https://example.com")
    _ = _session_with_window(window)
    assert window.screenshot_mask is None


def test_session_vault_masks_screenshots() -> None:
    vault = MockVault({"https://example.com": {"email": "real@example.com"}})
    window = MaskableWindow("https://example.com")
    _ = _session_with_window(window, vault=vault)

    assert isinstance(window.screenshot_mask, VaultSecretsScreenshotMask)
    assert window.screenshot_mask.vault is vault


def test_session_set_vault_toggles_screenshot_mask() -> None:
    vault = MockVault({"https://example.com": {"email": "real@example.com"}})
    window = MaskableWindow("https://example.com")
    session = _session_with_window(window)
    assert window.screenshot_mask is None

    session.set_vault(vault)
    assert isinstance(window.screenshot_mask, VaultSecretsScreenshotMask)
    assert window.screenshot_mask.vault is vault

    session.set_vault(None)
    assert window.screenshot_mask is None


def test_session_persona_vault_masks_screenshots() -> None:
    vault = MockVault({"https://example.com": {"email": "real@example.com"}})
    window = MaskableWindow("https://example.com")
    session = _session_with_window(window)

    session.attach_persona(StubPersona(emails=[], sms=[], vault=vault))

    assert isinstance(window.screenshot_mask, VaultSecretsScreenshotMask)
    assert window.screenshot_mask.vault is vault


def test_session_persona_without_vault_installs_no_screenshot_mask() -> None:
    window = MaskableWindow("https://example.com")
    _ = _session_with_window(window, persona=StubPersona(emails=[], sms=[]))
    assert window.screenshot_mask is None


def test_session_vault_keeps_custom_screenshot_mask() -> None:
    custom_mask = ScreenshotMask()
    window = MaskableWindow("https://example.com", screenshot_mask=custom_mask)
    session = _session_with_window(window, vault=MockVault())
    assert window.screenshot_mask is custom_mask

    session.set_vault(None)
    assert window.screenshot_mask is custom_mask


def test_session_vault_rejects_credential_for_unvalidated_element() -> None:
    """A password must not be typed (as its placeholder) into an element that is not a password field."""
    vault = MockVault({"https://example.com": {"email": "test@test.com", "password": "pw"}})
    session = NoopLocateSession(vault=vault)
    session.snapshot = make_snapshot("https://example.com")

    with pytest.raises(CredentialFieldValidationError):
        _ = asyncio.run(session._action_with_vault(FillAction(selector="#name", value=PASSWORD)))


def test_session_vault_rejects_credential_missing_from_vault() -> None:
    vault = MockVault({"https://example.com": {"email": "test@test.com"}})
    session = NoopLocateSession(vault=vault)
    session.snapshot = make_snapshot("https://example.com")

    with pytest.raises(MissingCredentialFieldError):
        _ = asyncio.run(session._action_with_vault(FillAction(selector="#pw", value=PASSWORD)))


def test_session_vault_form_fill_keeps_plain_values_next_to_credentials() -> None:
    vault = MockVault({"https://example.com": {"email": "real@example.com"}})
    session = NotteSession(vault=vault)
    session.snapshot = make_snapshot("https://example.com")

    action = FormFillAction(value={"email": EMAIL, "city": "Paris"})
    updated = asyncio.run(session._action_with_vault(action))

    assert isinstance(updated.value["email"], ValueWithPlaceholder)
    assert updated.value["email"].get_secret_value() == "real@example.com"
    assert updated.value["city"] == "Paris"


def test_session_vault_only_matches_whole_placeholder_values() -> None:
    vault = MockVault({"https://example.com": {"email": "real@example.com", "password": "pw"}})
    session = NoopLocateSession(vault=vault)
    session.snapshot = make_snapshot("https://example.com")

    # Placeholders inside other text, or in fields other than the value, are not credentials.
    for action in (
        FillAction(selector="#msg", value=f"Hi John Doe, use {PASSWORD} or 999779"),
        FillAction(id="I999779", value="hello"),
        FormFillAction(value={"full_name": "John Doe Jr", "city": "user@example.org street"}),
    ):
        assert not vault.contains_credentials(action)
        assert asyncio.run(session._action_with_vault(action)) is action

    # A plain-text placeholder is typed as given outside a payment field.
    plain = FillAction(selector="#name", value="John Doe")
    assert asyncio.run(session._action_with_vault(plain)) is plain
    assert plain.value == "John Doe"

    # Whole-value placeholders still resolve.
    email = asyncio.run(session._action_with_vault(FillAction(selector="#email", value=EMAIL)))
    assert isinstance(email.value, ValueWithPlaceholder)
    assert email.value.get_secret_value() == "real@example.com"


def test_password_placeholder_on_invalid_element_raises() -> None:
    """A password sentinel typed into a non-password element (e.g. a <label>) must raise instead
    of silently no-op'ing. Otherwise the literal placeholder string is typed into the field."""
    vault = MockVault({"https://example.com": {"username": "real_user", "password": "s3cr3t"}})
    snapshot = make_snapshot("https://example.com")

    # Mimics the locator attrs you get when targeting a <label> instead of <input type="password">:
    # the type attribute is None because <label> has no type.
    label_attrs = LocatorAttributes(type=None, autocomplete=None, outerHTML="<label>Password</label>")
    action = FillAction(id="M2", value=PASSWORD)

    with pytest.raises(CredentialFieldValidationError) as exc_info:
        asyncio.run(vault.replace_credentials(action, label_attrs, snapshot))

    # Error message should name the credential and hint at the wrong-element cause, without the secret
    assert "password" in exc_info.value.dev_message
    assert PASSWORD in exc_info.value.dev_message
    assert "tag='label'" in exc_info.value.dev_message
    for message in (exc_info.value.dev_message, exc_info.value.agent_message, exc_info.value.user_message):
        assert "s3cr3t" not in message

    # The action value must not have been replaced: the caller decides whether to recover.
    assert action.value == PASSWORD


def test_password_placeholder_on_password_input_substitutes() -> None:
    """Happy path: when the targeted element really is type=password, substitution proceeds."""
    vault = MockVault({"https://example.com": {"username": "real_user", "password": "s3cr3t"}})
    snapshot = make_snapshot("https://example.com")

    input_attrs = LocatorAttributes(
        type="password", autocomplete="current-password", outerHTML='<input type="password">'
    )
    action = FillAction(id="I2", value=PASSWORD)
    updated = asyncio.run(vault.replace_credentials(action, input_attrs, snapshot))

    assert isinstance(updated.value, ValueWithPlaceholder)
    assert updated.value.get_secret_value() == "s3cr3t"


def test_username_placeholder_unaffected_by_validation_change() -> None:
    """UserNameField.validate_element returns True unconditionally, so username substitution
    still works even when targeting a non-input wrapper. This pins the asymmetric design that
    only PasswordField (and other typed fields) gates on element type."""
    vault = MockVault({"https://example.com": {"username": "real_user", "password": "s3cr3t"}})
    snapshot = make_snapshot("https://example.com")

    label_attrs = LocatorAttributes(type=None, autocomplete=None, outerHTML="<label>Username</label>")
    action = FillAction(id="M1", value=USERNAME)
    updated = asyncio.run(vault.replace_credentials(action, label_attrs, snapshot))

    assert isinstance(updated.value, ValueWithPlaceholder)
    assert updated.value.get_secret_value() == "real_user"


def test_session_action_with_vault_propagates_validation_error() -> None:
    """The session-level catch must not swallow CredentialFieldValidationError, otherwise the
    placeholder is typed into the page despite the raise."""
    vault = MockVault({"https://example.com": {"username": "u", "password": "p"}})

    # locate() returns None, so replace_credentials runs against empty LocatorAttributes
    # (type=None), which fails the PasswordField check.
    session = NoopLocateSession(vault=vault)
    session.snapshot = make_snapshot("https://example.com")

    action = FillAction(id="M2", value=PASSWORD)
    with pytest.raises(CredentialFieldValidationError):
        asyncio.run(session._action_with_vault(action))


def test_credential_validation_error_omits_element_html() -> None:
    outer_html = '<input type="text" name="pw" value="prefilled-secret" data-token="abc123">'
    error = CredentialFieldValidationError(PASSWORD, "password", "text", outer_html)

    for message in (error.dev_message, error.agent_message, error.user_message):
        assert "prefilled-secret" not in message
        assert "abc123" not in message
    assert "tag='input'" in error.dev_message
    assert "type='text'" in error.dev_message


LOGIN_PAGE = """
<form>
    <label for="user">Username</label>
    <input id="user" type="text" />
    <label id="pw-label" for="pw">Password</label>
    <input id="pw" type="password" />
</form>
"""


@pytest.mark.asyncio
async def test_session_password_placeholder_on_label_is_not_typed_into_page() -> None:
    """Filling a <label> retargets to its associated input in the browser, so without the
    validation error the literal password placeholder would be typed into the password field."""
    vault = MockVault({WEB_PAGE_URL: {"username": "real_user", "password": "s3cr3t"}})
    async with NotteSession(headless=True, vault=vault) as session:
        await serve_page(session.window.page, LOGIN_PAGE)

        result = await session.aexecute(type="fill", selector="#pw-label", value=PASSWORD, raise_on_failure=False)

        assert result.success is False
        assert isinstance(result.exception, CredentialFieldValidationError)
        assert "s3cr3t" not in result.message
        assert await session.window.page.input_value("#pw") == ""

        with pytest.raises(CredentialFieldValidationError):
            _ = await session.aexecute(type="fill", selector="#pw-label", value=PASSWORD, raise_on_failure=True)
        assert await session.window.page.input_value("#pw") == ""


@pytest.mark.asyncio
async def test_session_password_placeholder_on_password_input_types_secret() -> None:
    vault = MockVault({WEB_PAGE_URL: {"username": "real_user", "password": "s3cr3t"}})
    async with NotteSession(headless=True, vault=vault) as session:
        await serve_page(session.window.page, LOGIN_PAGE)

        username = await session.aexecute(type="fill", selector="#user", value=USERNAME, raise_on_failure=True)
        password = await session.aexecute(type="fill", selector="#pw", value=PASSWORD, raise_on_failure=True)

        assert username.success is True
        assert password.success is True
        assert await session.window.page.input_value("#user") == "real_user"
        assert await session.window.page.input_value("#pw") == "s3cr3t"


def test_screenshot_mask_keeps_typed_secrets_after_the_vault_is_detached_or_replaced() -> None:
    vault = MockVault({"https://example.com": {"email": "real@example.com"}})
    window = MaskableWindow("https://example.com")
    session = _session_with_window(window, vault=vault)
    # what `aexecute` records before the vault types a value
    session._act_history.privacy.remember_secrets({"real@example.com": EMAIL})  # pyright: ignore[reportPrivateUsage]

    session.set_vault(None)
    mask = window.screenshot_mask
    assert isinstance(mask, VaultSecretsScreenshotMask) and mask.vault is None
    assert mask._secrets()  # pyright: ignore[reportPrivateUsage]

    other = MockVault({"https://other.example": {"email": "other@example.com"}})
    session.set_vault(other)
    mask = window.screenshot_mask
    assert isinstance(mask, VaultSecretsScreenshotMask) and mask.vault is other
    assert mask.remembered is not None and "real@example.com" in mask.remembered()


def test_a_vault_mask_the_caller_installed_stays_through_actions_and_vault_changes() -> None:
    vault = MockVault({"https://example.com": {"email": "real@example.com"}})
    window = MaskableWindow("https://example.com")
    session = _session_with_window(window, vault=vault)
    callers = VaultSecretsScreenshotMask(MockVault({"https://example.com": {"email": "other@example.com"}}))
    window.screenshot_mask = callers

    # what `aexecute` does once it recorded the values it types
    session._sync_screenshot_mask()  # pyright: ignore[reportPrivateUsage]
    assert window.screenshot_mask is callers
    session.set_vault(None)
    assert window.screenshot_mask is callers
    session.set_vault(vault)
    assert window.screenshot_mask is callers
