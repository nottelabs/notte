"""Screenshots and observations hide a vault secret the page holds split over several fields: a code typed one digit
per box, a card number in four boxes of four digits. No field holds the secret, but the fields read together do."""

import re
from collections.abc import AsyncIterator
from io import BytesIO

import pytest
import pytest_asyncio
from notte_browser.session import NotteSession
from notte_browser.vault import VaultSecretsScreenshotMask
from PIL import Image

from tests.mock.mock_vault import MockVault

MFA = "482913"
MFA_PLACEHOLDER = "[MfaPlaceholder]"
CARD = "4111111111111111"
CARD_PLACEHOLDER = "[CardNumberPlaceholder]"
SECRETS = {MFA: MFA_PLACEHOLDER, CARD: CARD_PLACEHOLDER}

# Fields holding a part of a secret are green: the mask paints them magenta. Unrelated fields are blue and stay visible.
_BOX = "display:block;margin:4px;width:220px;height:30px;border:0;padding:0;background:#00ff00;color:#00ff00;font-size:12px"
_KEEP = "display:block;margin:4px;width:220px;height:30px;border:0;padding:0;background:#0000ff;color:#0000ff;font-size:12px"
_OTP = "".join(f'<input id="otp-{i}" type="text" maxlength="1" inputmode="numeric" style="{_BOX}">' for i in range(6))
# a hidden input between two boxes, which shows nothing
_OTP = _OTP.replace('<input id="otp-3"', '<input type="hidden" value="csrf-token"><input id="otp-3"')
_CARD = "".join(f'<input id="card-{i}" type="tel" maxlength="4" style="{_BOX}">' for i in range(4))
PAGE = f"""<html><body style="margin:0;background:#ffffff">
<input id="name" value="Jane Doe" style="{_KEEP}">
{_OTP}
{_CARD}
<input id="cvc" style="{_KEEP}">
<script>
  // what the vault typed, one part per field (the page moves the focus to the next box)
  "{MFA}".split("").forEach((digit, i) => {{ document.getElementById(`otp-${{i}}`).value = digit; }});
  "{CARD}".match(/.{{4}}/g).forEach((group, i) => {{ document.getElementById(`card-${{i}}`).value = group; }});
  document.getElementById("cvc").value = "123";
</script>
</body></html>"""
MASKED_IDS = [f"otp-{i}" for i in range(6)] + [f"card-{i}" for i in range(4)]


def _vault(monkeypatch: pytest.MonkeyPatch) -> MockVault:
    vault = MockVault()
    monkeypatch.setattr(vault, "get_replacement_map", lambda: dict(SECRETS))
    return vault


def _colors(raw: bytes) -> tuple[int, int, int]:
    with Image.open(BytesIO(raw)) as img:
        pixels = list(img.convert("RGB").getdata())
    green = sum(1 for r, g, b in pixels if g > 200 and r < 60 and b < 60)
    blue = sum(1 for r, g, b in pixels if b > 200 and r < 60 and g < 60)
    magenta = sum(1 for r, g, b in pixels if r > 200 and b > 200 and g < 60)
    return green, blue, magenta


@pytest_asyncio.fixture(loop_scope="function")
async def session(monkeypatch: pytest.MonkeyPatch) -> AsyncIterator[NotteSession]:
    async with NotteSession(headless=True, vault=_vault(monkeypatch)) as session:
        yield session


@pytest.mark.asyncio
async def test_screenshot_masks_a_secret_split_over_fields(session: NotteSession) -> None:
    page = session.window.page
    await page.set_content(PAGE)
    mask = session.window.screenshot_mask
    assert isinstance(mask, VaultSecretsScreenshotMask)
    locators = await mask.mask(page)
    assert [await locator.get_attribute("id") for locator in locators] == MASKED_IDS

    shot = await mask.capture(page, lambda locators: page.screenshot(mask=locators, type="png"))
    green, blue, magenta = _colors(shot)
    # every field holding a part of a secret is painted over; the unrelated ones stay visible
    assert green == 0
    assert magenta >= len(MASKED_IDS) * 200 * 25
    assert blue >= 2 * 200 * 25


@pytest.mark.asyncio
async def test_screenshot_masks_an_iframe_holding_a_secret_split_over_fields(session: NotteSession) -> None:
    page = session.window.page
    frame_page = PAGE.replace('"', "&quot;")
    await page.set_content(
        f'<html><body style="margin:0;background:#ffffff">'
        f'<iframe srcdoc="{frame_page}" style="border:0;width:300px;height:700px"></iframe></body></html>'
    )
    frame = page.frames[1]
    await frame.wait_for_function(f"document.getElementById('card-3').value === '{CARD[-4:]}'")
    mask = session.window.screenshot_mask
    assert isinstance(mask, VaultSecretsScreenshotMask)
    shot = await mask.capture(page, lambda locators: page.screenshot(mask=locators, type="png"))
    green, blue, _magenta = _colors(shot)
    # the whole iframe is painted over
    assert green == 0 and blue == 0


@pytest.mark.asyncio
async def test_observation_masks_a_secret_split_over_fields(session: NotteSession) -> None:
    page = session.window.page
    url = "https://vault-split.example/"
    _ = await page.route(url, lambda route: route.fulfill(body=PAGE, content_type="text/html"))
    _ = await page.goto(url)
    obs = await session.aobserve()
    values = [state.value for state in obs.element_states.values() if state.value is not None]
    assert values == ["Jane Doe", *[MFA_PLACEHOLDER] * 6, *[CARD_PLACEHOLDER] * 4, "123"]
    # the page description renders the same masked values
    description = obs.space.description
    assert description.count(f'value="{MFA_PLACEHOLDER}"') == 6
    assert description.count(f'value="{CARD_PLACEHOLDER}"') == 4
    assert re.search(r'value="(\d|4111|1111)"', description) is None
    assert 'value="Jane Doe"' in description and 'value="123"' in description


# fields between two boxes of the code: a text field, a checked checkbox (its value reads "on") and an ARIA slider
_BETWEEN = (
    f'<input id="note" value="x" style="{_KEEP}">'
    '<input id="remember" type="checkbox" checked>'
    '<div id="level" role="slider" aria-valuenow="5" aria-valuemin="0" aria-valuemax="9" tabindex="0">level</div>'
)
PAGE_WITH_FIELDS_BETWEEN = PAGE.replace('<input id="otp-2"', f'{_BETWEEN}<input id="otp-2"')


@pytest.mark.asyncio
async def test_screenshot_masks_a_split_secret_with_fields_between_its_parts(session: NotteSession) -> None:
    page = session.window.page
    await page.set_content(PAGE_WITH_FIELDS_BETWEEN)
    mask = session.window.screenshot_mask
    assert isinstance(mask, VaultSecretsScreenshotMask)
    locators = await mask.mask(page)
    assert [await locator.get_attribute("id") for locator in locators] == MASKED_IDS

    shot = await mask.capture(page, lambda locators: page.screenshot(mask=locators, type="png"))
    green, blue, magenta = _colors(shot)
    assert green == 0
    assert magenta >= len(MASKED_IDS) * 200 * 25
    # the name, the note and the CVC stay visible
    assert blue >= 3 * 200 * 25


@pytest.mark.asyncio
async def test_observation_masks_a_split_secret_with_fields_between_its_parts(session: NotteSession) -> None:
    page = session.window.page
    url = "https://vault-split.example/"
    _ = await page.route(url, lambda route: route.fulfill(body=PAGE_WITH_FIELDS_BETWEEN, content_type="text/html"))
    _ = await page.goto(url)
    obs = await session.aobserve()
    values = [state.value for state in obs.element_states.values() if state.value is not None]
    assert values.count(MFA_PLACEHOLDER) == 6 and values.count(CARD_PLACEHOLDER) == 4
    assert "x" in values
    assert not any(value in values for value in MFA)
    description = obs.space.description
    assert description.count(f'value="{MFA_PLACEHOLDER}"') == 6
    assert description.count(f'value="{CARD_PLACEHOLDER}"') == 4
    assert re.search(r'value="(\d|4111|1111)"', description) is None
    assert 'value="x"' in description
