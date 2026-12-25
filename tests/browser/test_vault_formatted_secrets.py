"""Screenshots and observations hide a vault secret the page reformatted, and the secret in a textarea or an
editable element, not only an `<input>` holding it exactly."""

from collections.abc import AsyncIterator
from io import BytesIO

import pytest
import pytest_asyncio
from notte_browser.driver import Page
from notte_browser.session import NotteSession
from notte_browser.vault import VaultSecretsScreenshotMask
from PIL import Image
from playwright.async_api import async_playwright as stock_async_playwright

from tests.mock.mock_vault import MockVault

CARD = "4111111111111111"
CARD_PLACEHOLDER = "[CardNumberPlaceholder]"
NOTE = "s3cr3t-recovery-phrase"  # pragma: allowlist secret
SECRETS = {CARD: CARD_PLACEHOLDER, NOTE: "{{note}}"}

_BOX = "display:block;margin:4px;width:220px;height:30px;border:0;padding:0;background:#00ff00;color:#00ff00;font-size:12px"
# Masked elements are green: the mask paints them magenta. Unrelated values are blue and stay visible.
_KEEP = "display:block;margin:4px;width:220px;height:30px;border:0;padding:0;background:#0000ff;color:#0000ff;font-size:12px"
PAGE = f"""<html><body style="margin:0;background:#ffffff">
<div id="host"></div>
<div id="rich" contenteditable="true" style="{_BOX}">{NOTE}</div>
<input id="spaced" value="4111 1111 1111 1111" style="{_BOX}">
<input id="dashed" value="4111-1111-1111-1111" style="{_BOX}">
<textarea id="area" style="{_BOX};resize:none">{NOTE}</textarea>
<input id="other-card" value="4111 1111 1111 1112" style="{_KEEP}">
<textarea id="other-area" style="{_KEEP};resize:none">public notes</textarea>
<div id="other-rich" contenteditable="true" style="{_KEEP}">hello</div>
<script>
  // a shadow root before the secrets: Playwright lists its fields after the host's light-DOM children
  const root = document.getElementById("host").attachShadow({{ mode: "open" }});
  root.innerHTML = '<input id="shadow-other" value="shadow public" style="{_KEEP}"><slot></slot>';
  document.getElementById("host").innerHTML = '<textarea id="light-child" style="{_BOX}">{NOTE}</textarea>';
</script>
</body></html>"""
MASKED_IDS = ["light-child", "rich", "spaced", "dashed", "area"]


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


async def _assert_masked(mask: VaultSecretsScreenshotMask, page: Page) -> None:
    locators = await mask.mask(page)
    assert [await locator.get_attribute("id") for locator in locators] == MASKED_IDS

    shot = await mask.capture(page, lambda locators: page.screenshot(mask=locators, type="png"))
    green, blue, magenta = _colors(shot)
    # every element holding a secret is painted over; the unrelated ones stay visible
    assert green == 0
    assert magenta >= len(MASKED_IDS) * 200 * 25
    assert blue >= 4 * 200 * 25


@pytest_asyncio.fixture(loop_scope="function")
async def session(monkeypatch: pytest.MonkeyPatch) -> AsyncIterator[NotteSession]:
    async with NotteSession(headless=True, vault=_vault(monkeypatch)) as session:
        await session.window.page.set_content(PAGE)
        yield session


@pytest.mark.asyncio
async def test_screenshot_masks_formatted_secrets_textarea_and_contenteditable(session: NotteSession) -> None:
    mask = session.window.screenshot_mask
    assert isinstance(mask, VaultSecretsScreenshotMask)
    await _assert_masked(mask, session.window.page)


@pytest.mark.asyncio
async def test_stock_playwright_screenshot_masks_formatted_secrets(monkeypatch: pytest.MonkeyPatch) -> None:
    # stock Playwright Chromium reads the page from a CDP isolated world
    mask = VaultSecretsScreenshotMask(_vault(monkeypatch))
    async with stock_async_playwright() as p:
        browser = await p.chromium.launch(channel="chromium", headless=True)
        try:
            page = await browser.new_page()
            await page.set_content(PAGE)
            await _assert_masked(mask, page)  # pyright: ignore[reportArgumentType]
        finally:
            await browser.close()


# An element editable through `document.designMode`, with no `contenteditable` attribute.
DESIGN_MODE_PAGE = f"""<html><body style="margin:0;background:#ffffff">
<div id="design" style="{_BOX}">{NOTE}</div>
<script>document.designMode = "on";</script>
</body></html>"""


@pytest.mark.asyncio
async def test_stock_playwright_screenshot_masks_a_design_mode_document(monkeypatch: pytest.MonkeyPatch) -> None:
    mask = VaultSecretsScreenshotMask(_vault(monkeypatch))
    async with stock_async_playwright() as p:
        browser = await p.chromium.launch(channel="chromium", headless=True)
        try:
            page = await browser.new_page()
            await page.set_content(DESIGN_MODE_PAGE)
            assert await page.locator("[contenteditable]").count() == 0
            locators = await mask.mask(page)  # pyright: ignore[reportArgumentType]
            assert "design" in [await locator.get_attribute("id") for locator in locators]

            shot = await mask.capture(page, lambda locators: page.screenshot(mask=locators, type="png"))  # pyright: ignore[reportArgumentType]
            green, _blue, magenta = _colors(shot)
            assert green == 0
            assert magenta >= 200 * 25
        finally:
            await browser.close()


# A form whose controls are named after the DOM properties a walk reads: they shadow the form's own properties.
CLOBBER_PAGE = f"""<html><body style="margin:0;background:#ffffff">
<form id="login">
  <input id="secret-first" value="{NOTE}" style="{_BOX}">
  <input name="firstElementChild" value="public" style="{_KEEP}">
  <input name="nextElementSibling" value="public" style="{_KEEP}">
  <input name="matches" value="public" style="{_KEEP}">
  <input name="shadowRoot" value="public" style="{_KEEP}">
  <input name="getBoundingClientRect" value="public" style="{_KEEP}">
</form>
<div id="after" contenteditable="true" style="{_BOX}">{NOTE}</div>
</body></html>"""

# An editable element narrower than the secret it shows, whose text overflows its box.
OVERFLOW_PAGE = f"""<html><body style="margin:0;background:#ffffff">
<div id="narrow" contenteditable="true" style="display:block;margin:4px;width:20px;height:30px;border:0;padding:0;
  overflow:visible;white-space:nowrap;color:#00ff00;font-size:40px;line-height:30px;font-family:monospace">{NOTE}</div>
</body></html>"""


async def _stock_page_capture(monkeypatch: pytest.MonkeyPatch, content: str) -> tuple[int, int, int]:
    mask = VaultSecretsScreenshotMask(_vault(monkeypatch))
    async with stock_async_playwright() as p:
        browser = await p.chromium.launch(channel="chromium", headless=True)
        try:
            page = await browser.new_page()
            await page.set_content(content)
            shot = await mask.capture(page, lambda locators: page.screenshot(mask=locators, type="png"))  # pyright: ignore[reportArgumentType]
            return _colors(shot)
        finally:
            await browser.close()


@pytest.mark.asyncio
async def test_screenshot_masks_secrets_in_a_form_with_clobbering_controls(session: NotteSession) -> None:
    page = session.window.page
    await page.set_content(CLOBBER_PAGE)
    mask = session.window.screenshot_mask
    assert isinstance(mask, VaultSecretsScreenshotMask)
    shot = await mask.capture(page, lambda locators: page.screenshot(mask=locators, type="png"))
    green, blue, magenta = _colors(shot)
    assert green == 0
    assert magenta >= 2 * 200 * 25
    assert blue >= 5 * 200 * 25


@pytest.mark.asyncio
async def test_stock_playwright_screenshot_masks_secrets_in_a_form_with_clobbering_controls(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    green, blue, magenta = await _stock_page_capture(monkeypatch, CLOBBER_PAGE)
    assert green == 0
    assert magenta >= 2 * 200 * 25
    assert blue >= 5 * 200 * 25


@pytest.mark.asyncio
async def test_screenshot_masks_secret_text_overflowing_an_editable_element(session: NotteSession) -> None:
    page = session.window.page
    await page.set_content(OVERFLOW_PAGE)
    mask = session.window.screenshot_mask
    assert isinstance(mask, VaultSecretsScreenshotMask)
    shot = await mask.capture(page, lambda locators: page.screenshot(mask=locators, type="png"))
    green, _blue, magenta = _colors(shot)
    # the glyphs drawn outside the 20px box are painted over too
    assert green == 0
    assert magenta > 20 * 30


@pytest.mark.asyncio
async def test_stock_playwright_screenshot_masks_secret_text_overflowing_an_editable_element(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    green, _blue, magenta = await _stock_page_capture(monkeypatch, OVERFLOW_PAGE)
    assert green == 0
    assert magenta > 20 * 30


# A scrolled editor holding a secret, with most of its text hidden below its box, above an unrelated control.
SCROLLED_PAGE = f"""<html><body style="margin:0;background:#ffffff">
<div id="editor" contenteditable="true" style="display:block;margin:4px;width:220px;height:60px;border:0;padding:0;
  overflow:auto;color:#00ff00;background:#00ff00;font-size:12px;line-height:20px">{NOTE}{"<br>more" * 50}</div>
<div id="below" style="{_KEEP}"></div>
</body></html>"""


@pytest.mark.asyncio
async def test_screenshot_mask_stops_at_a_scrolled_editor_box(session: NotteSession) -> None:
    page = session.window.page
    await page.set_content(SCROLLED_PAGE)
    mask = session.window.screenshot_mask
    assert isinstance(mask, VaultSecretsScreenshotMask)
    shot = await mask.capture(page, lambda locators: page.screenshot(mask=locators, type="png"))
    green, blue, _magenta = _colors(shot)
    # the editor is painted over; the control below it, which its hidden text would cover, stays visible
    assert green == 0
    assert blue >= 200 * 25


@pytest.mark.asyncio
async def test_stock_playwright_screenshot_mask_stops_at_a_scrolled_editor_box(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    green, blue, _magenta = await _stock_page_capture(monkeypatch, SCROLLED_PAGE)
    assert green == 0
    assert blue >= 200 * 25


# The secret is in a child paragraph of a scrolled editor, hidden below its box where the control below it is.
SCROLLED_CHILD_PAGE = f"""<html><body style="margin:0;background:#ffffff">
<div id="editor" contenteditable="true" style="display:block;margin:4px;width:220px;height:60px;border:0;padding:0;
  overflow:auto;color:#00ff00;background:#00ff00;font-size:12px;line-height:20px">
{'<p style="margin:0">more</p>' * 3}<p id="hidden" style="margin:0">{NOTE}</p>{'<p style="margin:0">more</p>' * 20}
</div>
<div id="below" style="{_KEEP}"></div>
</body></html>"""


@pytest.mark.asyncio
async def test_screenshot_mask_of_a_child_paragraph_stops_at_its_editor_box(session: NotteSession) -> None:
    page = session.window.page
    await page.set_content(SCROLLED_CHILD_PAGE)
    mask = session.window.screenshot_mask
    assert isinstance(mask, VaultSecretsScreenshotMask)
    shot = await mask.capture(page, lambda locators: page.screenshot(mask=locators, type="png"))
    green, blue, _magenta = _colors(shot)
    # the editor is painted over up to its box; the hidden paragraph's own box would cover the control below
    assert green == 0
    assert blue >= 200 * 25


@pytest.mark.asyncio
async def test_stock_playwright_screenshot_mask_of_a_child_paragraph_stops_at_its_editor_box(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    green, blue, _magenta = await _stock_page_capture(monkeypatch, SCROLLED_CHILD_PAGE)
    assert green == 0
    assert blue >= 200 * 25


# A `display: contents` editor lays out no box, and its `overflow` would clip its text extent to nothing: its child
# keeps its own mask.
CONTENTS_EDITOR_PAGE = f"""<html><body style="margin:0;background:#ffffff">
<div id="contents" contenteditable="true" style="display:contents;overflow:hidden">
  <div id="child" style="{_BOX}">{NOTE}</div>
</div>
</body></html>"""


@pytest.mark.asyncio
async def test_screenshot_masks_the_child_of_a_display_contents_editor(session: NotteSession) -> None:
    page = session.window.page
    await page.set_content(CONTENTS_EDITOR_PAGE)
    mask = session.window.screenshot_mask
    assert isinstance(mask, VaultSecretsScreenshotMask)
    shot = await mask.capture(page, lambda locators: page.screenshot(mask=locators, type="png"))
    green, _blue, magenta = _colors(shot)
    assert green == 0
    assert magenta >= 200 * 25


@pytest.mark.asyncio
async def test_stock_playwright_screenshot_masks_the_child_of_a_display_contents_editor(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    green, _blue, magenta = await _stock_page_capture(monkeypatch, CONTENTS_EDITOR_PAGE)
    assert green == 0
    assert magenta >= 200 * 25


# An editor at the top of a shadow root whose host is an editor too. The host's text does not include the shadow
# root's, so the inner editor needs its own mask.
SHADOW_EDITOR_PAGE = f"""<html><body style="margin:0;background:#ffffff">
<div id="host" contenteditable="true" style="display:block;margin:4px;color:#0000ff">public</div>
<script>
  {{
    // in a block: the fixture's first page declared a global `root`
    const root = document.getElementById("host").attachShadow({{ mode: "open" }});
    root.innerHTML = '<div id="inner" contenteditable="true" style="{_BOX}">{NOTE}</div><slot></slot>';
  }}
</script>
</body></html>"""


@pytest.mark.asyncio
async def test_screenshot_masks_an_editor_at_the_top_of_a_shadow_root(session: NotteSession) -> None:
    page = session.window.page
    await page.set_content(SHADOW_EDITOR_PAGE)
    mask = session.window.screenshot_mask
    assert isinstance(mask, VaultSecretsScreenshotMask)
    assert [await locator.get_attribute("id") for locator in await mask.mask(page)] == ["inner"]
    shot = await mask.capture(page, lambda locators: page.screenshot(mask=locators, type="png"))
    green, _blue, magenta = _colors(shot)
    assert green == 0
    assert magenta >= 200 * 25


@pytest.mark.asyncio
async def test_stock_playwright_screenshot_masks_an_editor_at_the_top_of_a_shadow_root(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    green, _blue, magenta = await _stock_page_capture(monkeypatch, SHADOW_EDITOR_PAGE)
    assert green == 0
    assert magenta >= 200 * 25


# Editors whose text escapes a clip: a narrow editor in an absolutely positioned popup inside a short scrolling
# wrapper (the popup's containing block is the body, so the wrapper does not clip it), and a scrolling editor holding
# an absolutely positioned line that escapes the editor itself.
ESCAPING_PAGE = f"""<html><body style="margin:0;background:#ffffff">
<div style="height:100px;width:300px;overflow:auto">
  <div style="position:absolute;top:150px;left:0">
    <div id="popup-editor" contenteditable="true" style="width:20px;height:30px;overflow:visible;white-space:nowrap;
      color:#00ff00;font-size:40px;line-height:30px;font-family:monospace">{NOTE}</div>
  </div>
</div>
<div id="escaping" contenteditable="true" style="position:absolute;top:250px;left:0;width:220px;height:30px;
  overflow:hidden;background:#00ff00;color:#00ff00">
  <span style="position:absolute;top:40px;left:0;white-space:nowrap;font-size:40px;font-family:monospace">{NOTE}</span>
</div>
</body></html>"""


@pytest.mark.asyncio
async def test_screenshot_masks_editor_text_that_escapes_a_clip(session: NotteSession) -> None:
    page = session.window.page
    await page.set_content(ESCAPING_PAGE)
    mask = session.window.screenshot_mask
    assert isinstance(mask, VaultSecretsScreenshotMask)
    shot = await mask.capture(page, lambda locators: page.screenshot(mask=locators, type="png"))
    green, _blue, _magenta = _colors(shot)
    assert green == 0


@pytest.mark.asyncio
async def test_stock_playwright_screenshot_masks_editor_text_that_escapes_a_clip(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    green, _blue, _magenta = await _stock_page_capture(monkeypatch, ESCAPING_PAGE)
    assert green == 0


@pytest.mark.asyncio
async def test_observation_masks_a_formatted_card_number(session: NotteSession) -> None:
    page = session.window.page
    url = "https://vault-formatted.example/"
    _ = await page.route(url, lambda route: route.fulfill(body=PAGE, content_type="text/html"))
    _ = await page.goto(url)
    obs = await session.aobserve()
    states = obs.model_dump_json(include={"element_states"})
    assert "4111 1111 1111 1111" not in states
    assert "4111-1111-1111-1111" not in states
    assert NOTE not in states
    assert CARD_PLACEHOLDER in states
    # unrelated values are kept
    assert "4111 1111 1111 1112" in states


# A card number the page rewrote with slashes, full-width digits and zero-width spaces after it was typed.
FULL_WIDTH_CARD = "".join(chr(0xFF10 + int(digit)) for digit in CARD)
ZWSP_CARD = "\u200b".join(CARD)
REWRITTEN_PAGE = f"""<html><head><meta charset="utf-8"></head><body style="margin:0;background:#ffffff">
<input id="slashed" value="4111/1111/1111/1111" style="{_BOX}">
<input id="full-width" value="{FULL_WIDTH_CARD}" style="{_BOX}">
<input id="zero-width" style="{_BOX}">
<input id="other-card" value="4111/1111/1111/1112" style="{_KEEP}">
<script>document.getElementById("zero-width").value = "{ZWSP_CARD}";</script>
</body></html>"""


@pytest.mark.asyncio
async def test_screenshot_masks_a_card_rewritten_with_slashes_full_width_or_zero_width_characters(
    session: NotteSession,
) -> None:
    page = session.window.page
    await page.set_content(REWRITTEN_PAGE)
    mask = session.window.screenshot_mask
    assert isinstance(mask, VaultSecretsScreenshotMask)
    locators = await mask.mask(page)
    assert [await locator.get_attribute("id") for locator in locators] == ["slashed", "full-width", "zero-width"]
    shot = await mask.capture(page, lambda locators: page.screenshot(mask=locators, type="png"))
    green, blue, magenta = _colors(shot)
    assert green == 0
    assert magenta >= 3 * 200 * 25
    assert blue >= 200 * 25


@pytest.mark.asyncio
async def test_observation_masks_a_card_rewritten_with_slashes_full_width_or_zero_width_characters(
    session: NotteSession,
) -> None:
    page = session.window.page
    url = "https://vault-rewritten.example/"
    _ = await page.route(url, lambda route: route.fulfill(body=REWRITTEN_PAGE, content_type="text/html"))
    _ = await page.goto(url)
    obs = await session.aobserve()
    states = obs.model_dump_json(include={"element_states"})
    for shown in ("4111/1111/1111/1111", FULL_WIDTH_CARD, ZWSP_CARD):
        assert shown not in states
        assert shown not in obs.space.description
    assert states.count(CARD_PLACEHOLDER) == 3
    # an unrelated card is kept
    assert "4111/1111/1111/1112" in states


# The page shows what was typed in another letter case: a field that uppercases its value, an editor that lowercases it.
UPPER_NOTE = NOTE.upper()
SWAPPED_NOTE = NOTE.swapcase().replace("-", " ")
OTHER_UPPER = "S3CR3T-RECOVERY-CODE"
CASE_CHANGED_PAGE = f"""<html><body style="margin:0;background:#ffffff">
<input id="upper" value="{UPPER_NOTE}" style="{_BOX}">
<div id="swapped" contenteditable="true" style="{_BOX}">{SWAPPED_NOTE}</div>
<input id="other-upper" value="{OTHER_UPPER}" style="{_KEEP}">
</body></html>"""


@pytest.mark.asyncio
async def test_screenshot_masks_a_secret_shown_in_another_letter_case(session: NotteSession) -> None:
    page = session.window.page
    await page.set_content(CASE_CHANGED_PAGE)
    mask = session.window.screenshot_mask
    assert isinstance(mask, VaultSecretsScreenshotMask)
    locators = await mask.mask(page)
    assert [await locator.get_attribute("id") for locator in locators] == ["upper", "swapped"]
    shot = await mask.capture(page, lambda locators: page.screenshot(mask=locators, type="png"))
    green, blue, magenta = _colors(shot)
    assert green == 0
    assert magenta >= 2 * 200 * 25
    assert blue >= 200 * 25


@pytest.mark.asyncio
async def test_observation_masks_a_secret_shown_in_another_letter_case(session: NotteSession) -> None:
    page = session.window.page
    url = "https://vault-case-changed.example/"
    _ = await page.route(url, lambda route: route.fulfill(body=CASE_CHANGED_PAGE, content_type="text/html"))
    _ = await page.goto(url)
    obs = await session.aobserve()
    states = obs.model_dump_json(include={"element_states"})
    for shown in (UPPER_NOTE, SWAPPED_NOTE):
        assert shown not in states
        assert shown not in obs.space.description
    assert states.count("{{note}}") == 2
    # other letters are not the secret, whatever their case
    assert OTHER_UPPER in states


# The page shows the card with characters that render as nothing or as blank space between its digits: Hangul
# fillers (letters, `Lo`) and a variation selector (a mark), and repeats it in its own text after a filler.
FILLER_CARD = "\u3164".join(CARD)
GROUP_FILLER_CARD = "\u115f".join(["4111", "1111", "1111", "1111"])
SELECTOR_CARD = "\ufe0f".join(CARD)
OTHER_FILLER_CARD = "\u3164".join("4111111111111112")
FILLER_TEXT = "Paid with \uffa04111 1111 1111 1111\uffa0 today"
FILLER_PAGE = f"""<html><head><meta charset="utf-8"></head><body style="margin:0;background:#ffffff">
<input id="filler" style="{_BOX}">
<input id="group-filler" style="{_BOX}">
<input id="selector" style="{_BOX}">
<input id="other-card" style="{_KEEP}">
<p id="review">{FILLER_TEXT}</p>
<script>
  document.getElementById("filler").value = "{FILLER_CARD}";
  document.getElementById("group-filler").value = "{GROUP_FILLER_CARD}";
  document.getElementById("selector").value = "{SELECTOR_CARD}";
  document.getElementById("other-card").value = "{OTHER_FILLER_CARD}";
</script>
</body></html>"""


@pytest.mark.asyncio
async def test_screenshot_masks_a_card_shown_with_characters_that_render_as_nothing(session: NotteSession) -> None:
    page = session.window.page
    await page.set_content(FILLER_PAGE)
    mask = session.window.screenshot_mask
    assert isinstance(mask, VaultSecretsScreenshotMask)
    locators = await mask.mask(page)
    assert [await locator.get_attribute("id") for locator in locators] == ["filler", "group-filler", "selector"]
    shot = await mask.capture(page, lambda locators: page.screenshot(mask=locators, type="png"))
    green, blue, magenta = _colors(shot)
    assert green == 0
    assert magenta >= 3 * 200 * 25
    assert blue >= 200 * 25


@pytest.mark.asyncio
async def test_observation_masks_a_card_shown_with_characters_that_render_as_nothing(session: NotteSession) -> None:
    page = session.window.page
    url = "https://vault-filler.example/"
    _ = await page.route(url, lambda route: route.fulfill(body=FILLER_PAGE, content_type="text/html"))
    _ = await page.goto(url)
    obs = await session.aobserve()
    states = obs.model_dump_json(include={"element_states"})
    for shown in (FILLER_CARD, GROUP_FILLER_CARD, SELECTOR_CARD):
        assert shown not in states
        assert shown not in obs.space.description
    assert states.count(CARD_PLACEHOLDER) == 3
    # the page's own text repeating it after a filler, which is no letter before it
    assert "4111 1111 1111 1111" not in obs.space.description
    # an unrelated card is kept
    assert OTHER_FILLER_CARD in states


# The page echoes the secret with letters swapped for their lookalikes from another script: Cyrillic `с` and `е`,
# Greek `ο` in a field, Cyrillic capitals in an uppercased one, and the same in its own text. On screen it reads as
# the secret.
LOOKALIKE_NOTE = "s3\u0441r3t-r\u0435c\u03bfvery-phrase"
UPPER_LOOKALIKE_NOTE = "S3\u0421R3T-R\u0415C\u039fVERY-PHRASE"
OTHER_LOOKALIKE_NOTE = "s3\u0441r3t-r\u0435c\u03bfvery-code"
LOOKALIKE_PAGE = f"""<html><head><meta charset="utf-8"></head><body style="margin:0;background:#ffffff">
<input id="lookalike" value="{LOOKALIKE_NOTE}" style="{_BOX}">
<input id="upper-lookalike" value="{UPPER_LOOKALIKE_NOTE}" style="{_BOX}">
<input id="other-note" value="{OTHER_LOOKALIKE_NOTE}" style="{_KEEP}">
<p id="echo">Your phrase is {LOOKALIKE_NOTE}.</p>
</body></html>"""


@pytest.mark.asyncio
async def test_screenshot_masks_a_secret_shown_with_lookalike_letters(session: NotteSession) -> None:
    page = session.window.page
    await page.set_content(LOOKALIKE_PAGE)
    mask = session.window.screenshot_mask
    assert isinstance(mask, VaultSecretsScreenshotMask)
    locators = await mask.mask(page)
    assert [await locator.get_attribute("id") for locator in locators] == ["lookalike", "upper-lookalike"]
    shot = await mask.capture(page, lambda locators: page.screenshot(mask=locators, type="png"))
    green, blue, magenta = _colors(shot)
    assert green == 0
    assert magenta >= 2 * 200 * 25
    assert blue >= 200 * 25


@pytest.mark.asyncio
async def test_observation_masks_a_secret_shown_with_lookalike_letters(session: NotteSession) -> None:
    page = session.window.page
    url = "https://vault-lookalike.example/"
    _ = await page.route(url, lambda route: route.fulfill(body=LOOKALIKE_PAGE, content_type="text/html"))
    _ = await page.goto(url)
    obs = await session.aobserve()
    states = obs.model_dump_json(include={"element_states"})
    for shown in (LOOKALIKE_NOTE, UPPER_LOOKALIKE_NOTE):
        assert shown not in states
        assert shown not in obs.space.description
    assert states.count("{{note}}") == 2
    assert "Your phrase is {{note}}." in obs.space.description
    # another value written with the same lookalikes is not the secret
    assert OTHER_LOOKALIKE_NOTE in states
