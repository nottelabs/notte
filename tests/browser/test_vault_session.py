from io import BytesIO

import pytest
from notte_browser.session import NotteSession
from notte_browser.vault import VaultSecretsScreenshotMask
from notte_core.actions import FillAction
from notte_core.credentials import EMAIL, PASSWORD
from notte_core.errors import CredentialFieldValidationError
from PIL import Image

from tests.mock.mock_vault import MockVault
from tests.mock.web_page import WEB_PAGE_URL, serve_page

SECRET_EMAIL = "real-user@example.com"  # pragma: allowlist secret
SECRET_PASSWORD = "s3cr3t-pw"  # pragma: allowlist secret
PAGE = '<html><body><input id="email" type="email"><input id="other" type="text" value="public"></body></html>'


@pytest.mark.asyncio
async def test_vault_secret_typed_into_page_is_masked_in_screenshots() -> None:
    vault = MockVault({WEB_PAGE_URL: {"email": SECRET_EMAIL}})
    async with NotteSession(headless=True, vault=vault) as session:
        # The mask is installed on the window created by `astart`.
        mask = session.window.screenshot_mask
        assert isinstance(mask, VaultSecretsScreenshotMask)

        await serve_page(session.window.page, PAGE)
        result = await session.aexecute(FillAction(selector="#email", value=EMAIL), raise_on_failure=True)
        assert result.success
        assert await session.window.page.locator("#email").input_value() == SECRET_EMAIL

        masked = await mask.mask(session.window.page)
        assert len(masked) == 1
        assert await masked[0].get_attribute("id") == "email"

        # Explicit screenshots go through the masked Playwright path and are recorded in the trajectory.
        screenshot = await session.ascreenshot()
        assert session.trajectory.last_screenshot is screenshot


@pytest.mark.asyncio
async def test_session_without_vault_has_no_screenshot_mask() -> None:
    async with NotteSession(headless=True) as session:
        assert session.window.screenshot_mask is None


@pytest.mark.asyncio
async def test_unvalidated_vault_credential_fails_without_typing_the_placeholder() -> None:
    vault = MockVault({WEB_PAGE_URL: {"email": SECRET_EMAIL, "password": SECRET_PASSWORD}})
    async with NotteSession(headless=True, vault=vault) as session:
        await serve_page(session.window.page, PAGE)
        # `#other` is a plain text input, not a password field.
        result = await session.aexecute(FillAction(selector="#other", value=PASSWORD), raise_on_failure=False)

        assert not result.success
        assert isinstance(result.exception, CredentialFieldValidationError)
        value = await session.window.page.locator("#other").input_value()
        assert value == "public"
        assert PASSWORD not in value and SECRET_PASSWORD not in value


@pytest.mark.asyncio
async def test_plain_text_that_looks_like_a_placeholder_is_typed_as_given() -> None:
    vault = MockVault({WEB_PAGE_URL: {"email": SECRET_EMAIL, "password": SECRET_PASSWORD}})
    async with NotteSession(headless=True, vault=vault) as session:
        await serve_page(session.window.page, PAGE)
        other = session.window.page.locator("#other")

        # "John Doe" is the cardholder placeholder, but `#other` is no payment field.
        result = await session.aexecute(FillAction(selector="#other", value="John Doe"), raise_on_failure=True)
        assert result.success
        assert await other.input_value() == "John Doe"

        # Text merely containing placeholders is never a credential request.
        text = f"Hi John Doe, your code is 999779, reply to {EMAIL}"
        result = await session.aexecute(FillAction(selector="#other", value=text), raise_on_failure=True)
        assert result.success
        assert await other.input_value() == text

        # A value that is exactly a placeholder still resolves from the vault.
        result = await session.aexecute(FillAction(selector="#email", value=EMAIL), raise_on_failure=True)
        assert result.success
        assert await session.window.page.locator("#email").input_value() == SECRET_EMAIL


HIDDEN_IFRAMES_PAGE = (
    '<html><body style="margin:0;background:#ffffff"><input id="email" type="email" '
    'style="width:180px;height:36px;border:0;background:#00ff00;color:#00ff00">'
    '<iframe style="display:none" srcdoc="<p>hidden</p>"></iframe>'
    '<iframe width="0" height="0" style="border:0" srcdoc="<p>zero</p>"></iframe>'
    "</body></html>"
)


@pytest.mark.asyncio
async def test_hidden_iframes_do_not_break_the_masked_screenshot() -> None:
    # A hidden iframe (display:none or 0x0, common for tracking) reports a 0x0 viewport. The mask only uses
    # the top frame's viewport, so a child frame's must not fail the masked screenshot.
    vault = MockVault({WEB_PAGE_URL: {"email": SECRET_EMAIL}})
    async with NotteSession(headless=True, vault=vault) as session:
        mask = session.window.screenshot_mask
        assert isinstance(mask, VaultSecretsScreenshotMask)

        await serve_page(session.window.page, HIDDEN_IFRAMES_PAGE)
        result = await session.aexecute(FillAction(selector="#email", value=EMAIL), raise_on_failure=True)
        assert result.success
        assert len(session.window.page.frames) == 3

        screenshot = await session.ascreenshot()
        # The input is still painted over with the mask color: no green left, a 180x36 magenta box.
        with Image.open(BytesIO(screenshot.raw)) as img:
            pixels = list(img.convert("RGB").getdata())
        green = sum(1 for r, g, b in pixels if g > 200 and r < 60 and b < 60)
        magenta = sum(1 for r, g, b in pixels if r > 200 and b > 200 and g < 60)
        assert green == 0
        assert magenta > 5000


# The document is editable through `document.designMode`: `#pw` has no `contenteditable` attribute, but the fill path
# types into it because the browser reports it editable.
DESIGN_MODE_PAGE = (
    '<html><body style="margin:0;background:#ffffff">'
    '<div id="pw" type="password" tabindex="0" '
    'style="width:220px;height:36px;background:#00ff00;color:#00ff00;font-size:20px">x</div>'
    '<script>document.designMode = "on";</script>'
    "</body></html>"
)


@pytest.mark.asyncio
async def test_vault_secret_typed_into_a_design_mode_document_is_masked() -> None:
    vault = MockVault({WEB_PAGE_URL: {"password": SECRET_PASSWORD}})
    async with NotteSession(headless=True, vault=vault) as session:
        mask = session.window.screenshot_mask
        assert isinstance(mask, VaultSecretsScreenshotMask)

        page = session.window.page
        await serve_page(page, DESIGN_MODE_PAGE)
        assert await page.evaluate("document.designMode") == "on"
        assert await page.locator("[contenteditable]").count() == 0
        result = await session.aexecute(FillAction(selector="#pw", value=PASSWORD), raise_on_failure=True)
        assert result.success
        assert SECRET_PASSWORD in (await page.locator("#pw").text_content() or "")

        # the whole document is the editor
        masked = await mask.mask(page)
        assert [await locator.evaluate("el => el === document.documentElement") for locator in masked] == [True]

        # The whole document is the editor, so it is painted over, `#pw` with it.
        screenshot = await session.ascreenshot()
        with Image.open(BytesIO(screenshot.raw)) as img:
            pixels = list(img.convert("RGB").getdata())
        green = sum(1 for r, g, b in pixels if g > 200 and r < 60 and b < 60)
        magenta = sum(1 for r, g, b in pixels if r > 200 and b > 200 and g < 60)
        assert green == 0
        assert magenta >= 220 * 36
