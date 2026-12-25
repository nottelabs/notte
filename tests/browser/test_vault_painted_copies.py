"""A masked screenshot shows no pixel the page draws from a secret's text, wherever its CSS draws it: text shadows,
strokes, filters, reflections, view transitions and the backdrops of elements and pseudo-elements can paint copies of
a field's text outside the field's box."""

from collections.abc import Awaitable, Callable
from io import BytesIO
from typing import cast

import notte_browser.vault as vault_module
import pytest
from notte_browser.driver import Page
from notte_browser.session import NotteSession
from notte_browser.vault import VaultSecretsScreenshotMask
from patchright.async_api import Page as PatchrightPage
from PIL import Image
from playwright.async_api import async_playwright as stock_async_playwright

from tests.mock.mock_vault import MockVault

NOTE = "s3cr3t-recovery-phrase"  # pragma: allowlist secret
SECRETS = {NOTE: "{{note}}"}

# The secret and every copy the page draws of it are green: the mask must leave no green pixel.
GREEN = "#00ff00"
SHADOW = f"text-shadow:{GREEN} 420px 120px 0"
DROP = f"filter:drop-shadow(420px 120px 0 {GREEN})"
_BOX = f"position:absolute;left:20px;top:20px;width:220px;height:30px;margin:0;border:0;padding:0;background:transparent;color:{GREEN};font-size:14px"
EDITOR = f'<div id="f" contenteditable="true" style="{_BOX};{{style}}">{NOTE}</div>'
INPUT = f'<input id="f" value="{NOTE}" style="{_BOX};{{style}}">'
TEXTAREA = f'<textarea id="f" style="{_BOX};resize:none;{{style}}">{NOTE}</textarea>'
OFFSET_FILTER = (
    '<svg width="0" height="0" style="position:absolute"><filter id="o" x="0" y="0" width="1000" height="600"'
    ' filterUnits="userSpaceOnUse"><feOffset dx="420" dy="120" result="a"/><feMerge><feMergeNode in="SourceGraphic"/>'
    '<feMergeNode in="a"/></feMerge></filter></svg>'
)


_FULL = "position:absolute;left:0;top:0;width:900px;height:400px;margin:0;padding:0"
# A pseudo-element over most of the page that draws the `#o` offset of what lies behind it.
_PSEUDO_BACKDROP = f"content:'';{_FULL};backdrop-filter:url(#o)"


def _in(style: str, inner: str) -> str:
    return f'<div style="{style}">{inner}</div>'


VARIANTS: dict[str, str] = {
    "editor text-shadow": EDITOR.format(style=SHADOW),
    "inherited text-shadow": _in(SHADOW, EDITOR.format(style="")),
    "child text-shadow": f'<div id="f" contenteditable="true" style="{_BOX}"><span style="{SHADOW}">{NOTE}</span></div>',
    "first-line text-shadow": f"<style>#f::first-line{{{SHADOW}}}</style>" + EDITOR.format(style=""),
    "selection text-shadow": f"<style>#f::selection{{{SHADOW}}}</style>"
    + EDITOR.format(style="")
    + '<script>const r = document.createRange(); r.selectNodeContents(document.getElementById("f"));'
    + " getSelection().addRange(r);</script>",
    "input text-shadow": INPUT.format(style=SHADOW),
    "textarea text-shadow": TEXTAREA.format(style=f"overflow:visible;{SHADOW}"),
    "editor drop-shadow": EDITOR.format(style=DROP),
    "input drop-shadow": INPUT.format(style=DROP),
    "ancestor drop-shadow": _in(DROP, EDITOR.format(style="")),
    "child drop-shadow": f'<div id="f" contenteditable="true" style="{_BOX}"><span style="{DROP}">{NOTE}</span></div>',
    "shadow host drop-shadow": f'<div id="h">{EDITOR.format(style="")}</div><script>'
    + 'document.getElementById("h").attachShadow({ mode: "open" }).innerHTML ='
    + f" '<div style=\"{DROP}\"><slot></slot></div>';</script>",
    "input reflection": INPUT.format(style="-webkit-box-reflect:below 200px"),
    "ancestor reflection": _in(
        "position:absolute;left:0;top:0;width:300px;height:80px;-webkit-box-reflect:right 300px", INPUT.format(style="")
    ),
    # reflected 15 heights below the field: y=500..530, inside the 600px viewport
    "percentage reflection": INPUT.format(style="-webkit-box-reflect:below 1500%"),
    "reflection of overflowing content": '<div style="position:absolute;left:20px;top:300px;width:1px;height:1px;'
    + '-webkit-box-reflect:below 0">'
    + f'<input value="{NOTE}" style="position:absolute;left:0;top:100px;width:220px;height:30px;border:0;'
    + f'background:transparent;color:{GREEN}"></div>',
    "blurred text-shadow": EDITOR.format(style=f"text-shadow:{GREEN} 0 0 60px;font-size:40px;white-space:nowrap"),
    "slotted editor text": f'<div id="f" contenteditable="true" style="{_BOX}">{NOTE}</div><script>'
    + 'document.getElementById("f").attachShadow({ mode: "open" }).innerHTML ='
    + f" '<div style=\"{DROP}\"><slot></slot></div>';</script>",
    "positioned shadow wrapper escaping a clip": f'<div id="f" contenteditable="true" style="{_BOX};overflow:hidden">'
    + f'{NOTE}</div><script>document.getElementById("f").attachShadow({{ mode: "open" }}).innerHTML ='
    + " '<div style=\"position:fixed;left:20px;top:400px\"><slot></slot></div>';</script>",
    "svg filter": OFFSET_FILTER + _in("filter:url(#o)", INPUT.format(style="")),
    "scaled text-shadow": _in(
        "transform:scale(1, 4);transform-origin:0 0", EDITOR.format(style=f"text-shadow:{GREEN} 0 60px 0")
    ),
    "skewed text-shadow": _in(
        "position:absolute;left:300px;top:0;transform:skewX(-45deg);transform-origin:0 0",
        EDITOR.format(style=f"text-shadow:{GREEN} 0 60px 0"),
    ),
    "zoomed text-shadow": _in("zoom:4", EDITOR.format(style=f"text-shadow:{GREEN} 0 60px 0")),
    "rotated drop-shadow": _in(
        f"position:absolute;left:300px;top:200px;transform:rotate(90deg);filter:drop-shadow(200px 0 0 {GREEN})",
        INPUT.format(style=""),
    ),
    "clip margin": f'<div id="f" contenteditable="true" style="{_BOX};overflow:clip;overflow-clip-margin:300px;'
    + f'white-space:nowrap;font-size:40px">{NOTE}</div>',
    "backdrop svg filter": OFFSET_FILTER
    + INPUT.format(style="")
    + '<div style="position:absolute;left:0;top:0;width:900px;height:400px;backdrop-filter:url(#o)"></div>',
    # pseudo-elements filtering their backdrop, drawn after the field: their boxes cannot be read
    "before backdrop svg filter": OFFSET_FILTER
    + INPUT.format(style="")
    + f"<style>#g::before{{{_PSEUDO_BACKDROP}}}</style>"
    + '<div id="g"></div>',
    "after backdrop svg filter": OFFSET_FILTER
    + INPUT.format(style="")
    + f"<style>#g::after{{{_PSEUDO_BACKDROP}}}</style>"
    + '<div id="g"></div>',
    "editor's own after backdrop": OFFSET_FILTER
    + f"<style>#f::after{{{_PSEUDO_BACKDROP}}}</style>"
    + EDITOR.format(style=""),
    "dialog backdrop": OFFSET_FILTER
    + INPUT.format(style="")
    + "<style>dialog::backdrop{backdrop-filter:url(#o)}</style>"
    + '<dialog id="d" style="margin:0;left:900px;top:500px;width:10px;height:10px;padding:0"></dialog>'
    + '<script>document.getElementById("d").showModal();</script>',
    "popover backdrop": OFFSET_FILTER
    + INPUT.format(style="")
    + "<style>[popover]::backdrop{backdrop-filter:url(#o)}</style>"
    + '<div id="p" popover style="margin:0;left:900px;top:500px;width:10px;height:10px;padding:0"></div>'
    + '<script>document.getElementById("p").showPopover();</script>',
    "picker icon backdrop": OFFSET_FILTER
    + INPUT.format(style="")
    + f"<style>select{{appearance:base-select}}#s::picker-icon{{{_PSEUDO_BACKDROP}}}</style>"
    + f'<select id="s" style="{_FULL};background:transparent;border:0"><option>a</option></select>',
    "scroll marker backdrop": OFFSET_FILTER
    + INPUT.format(style="")
    + f"<style>#m{{scroll-marker-group:after;overflow:auto;{_FULL};height:20px}}"
    + f"#m>div::scroll-marker{{{_PSEUDO_BACKDROP};display:block}}</style>"
    + '<div id="m"><div>a</div></div>',
    "scroll marker group backdrop": OFFSET_FILTER
    + INPUT.format(style="")
    + f"<style>#m{{scroll-marker-group:after;overflow:auto;{_FULL};height:20px}}#m>div::scroll-marker{{content:'.'}}"
    + "#m::scroll-marker-group{backdrop-filter:url(#o);position:absolute;left:0;top:0;width:900px;height:400px}</style>"
    + '<div id="m"><div>a</div></div>',
    "column scroll marker backdrop": OFFSET_FILTER
    + INPUT.format(style="")
    + f"<style>#m{{columns:2;scroll-marker-group:after;overflow:auto;{_FULL}}}"
    + f"#m::column::scroll-marker{{{_PSEUDO_BACKDROP}}}</style>"
    + '<div id="m">aa bb cc</div>',
    # a `<details>` element draws its content, the field included, in its `::details-content`
    "details content drop-shadow": f"<style>#d::details-content{{{DROP}}}</style>"
    + '<details open id="d" style="position:absolute;left:0;top:0;margin:0">'
    + f'<summary style="height:0;overflow:hidden">s</summary>{INPUT.format(style="")}</details>',
    "details content reflection": "<style>#d::details-content{-webkit-box-reflect:below 200px}</style>"
    + '<details open id="d" style="position:absolute;left:0;top:0;margin:0">'
    + f'<summary style="height:0;overflow:hidden">s</summary>{INPUT.format(style="")}</details>',
    # the new snapshot of the page, moved: the field is laid out where it was
    "view transition": "<style>::view-transition-group(*),::view-transition-old(*),::view-transition-new(*)"
    + "{animation-duration:1000s}::view-transition-new(root){animation:none;transform:translate(420px,120px)}"
    + "::view-transition-old(root){animation:none;opacity:0}</style>"
    + INPUT.format(style="")
    # started once the page has drawn a frame, so the browser does not skip it; `_leaks` waits until its
    # pseudo-elements draw
    + "<script>window.ready = new Promise((done) => requestAnimationFrame(() => {"
    + ' const t = document.startViewTransition(() => { document.body.dataset.state = "new"; });'
    + " t.ready.then(() => requestAnimationFrame(() => requestAnimationFrame(done)), done);"
    + " }));</script>",
    # a miter join reaches up to twice the stroke's width past the glyph
    "editor text stroke": EDITOR.format(style=f"-webkit-text-stroke:60px {GREEN};white-space:nowrap"),
    "iframe drop-shadow": _in(
        DROP,
        '<iframe style="position:absolute;left:20px;top:20px;width:260px;height:60px;border:0" srcdoc=\''
        + f'<body style="margin:0"><input value="{NOTE}" style="width:220px;height:30px;border:0;background:transparent;'
        + f"color:{GREEN}\"></body>'></iframe>",
    ),
}


def _vault(monkeypatch: pytest.MonkeyPatch) -> MockVault:
    vault = MockVault()
    monkeypatch.setattr(vault, "get_replacement_map", lambda: dict(SECRETS))
    return vault


def _green(raw: bytes, *, outside: tuple[int, int, int, int] | None = None) -> int:
    """Green pixels, or only those outside the box `(left, top, right, bottom)`."""
    with Image.open(BytesIO(raw)) as img:
        rgb = img.convert("RGB")
        width = rgb.width
        return sum(
            1
            for i, (r, g, b) in enumerate(rgb.getdata())
            if g > 150
            and r < 110
            and b < 110
            and (
                outside is None or not (outside[0] <= i % width < outside[2] and outside[1] <= i // width < outside[3])
            )
        )


# Where most variants lay the field out (`_BOX`): their copy must show outside it.
FIELD_BOX = (20, 20, 240, 50)
# The field's box as the page lays it out (transforms and zoom included, shadows and filters not), rounded outward.
FIELD_BOX_JS = """() => {
    const r = document.querySelector('input, textarea, [contenteditable], iframe').getBoundingClientRect();
    return [Math.floor(r.left), Math.floor(r.top), Math.ceil(r.right), Math.ceil(r.bottom)];
}"""
# A form field clips its text and its text shadows to its box: these draw no copy outside it.
CLIPPED_BY_THE_FIELD = {"input text-shadow", "textarea text-shadow"}
# Pseudo-element text shadows: not every platform paints them, so their copy may be missing from the raw screenshot.
PAINTED_ON_SOME_PLATFORMS = {"first-line text-shadow", "selection text-shadow"}


def _page(body: str) -> str:
    return f'<html><body style="margin:0;background:#ffffff">{body}</body></html>'


async def _drawn(page: Page) -> None:
    """Wait until a page that starts drawing late (a view transition) says it is ready, in the page's own world:
    Patchright evaluates in an isolated world unless told not to, and stock Playwright in the page's."""
    if type(page).__module__.startswith("patchright."):
        _ = await cast(PatchrightPage, page).evaluate("() => window.ready", isolated_context=False)
    else:
        _ = await page.evaluate("() => window.ready")


async def _leaks(
    mask: VaultSecretsScreenshotMask, page: Page, set_content: Callable[[str], Awaitable[None]]
) -> dict[str, int]:
    """The variants whose masked screenshot still shows green pixels, with their count."""
    leaks: dict[str, int] = {}
    no_copy: set[str] = set()
    for name, body in VARIANTS.items():
        await set_content(_page(body))
        await _drawn(page)
        raw = await page.screenshot(type="png")
        own = cast(tuple[int, int, int, int], tuple(await page.evaluate(FIELD_BOX_JS)))
        if _green(raw, outside=own) == 0:
            no_copy.add(name)
        shot = await mask.capture(page, lambda locators: page.screenshot(mask=locators, type="png"))
        if green := _green(shot):
            leaks[name] = green
    # each variant paints a copy of the secret outside the field's box (the box alone would leave it), except the
    # fields that clip their own shadows, kept to show the mask still covers them, and pseudo-element shadows, which
    # some platforms do not paint (headless Chromium on Linux draws no `::first-line` text shadow)
    assert CLIPPED_BY_THE_FIELD <= no_copy <= CLIPPED_BY_THE_FIELD | PAINTED_ON_SOME_PLATFORMS, no_copy
    return leaks


@pytest.mark.asyncio
async def test_screenshot_masks_every_copy_the_page_paints(monkeypatch: pytest.MonkeyPatch) -> None:
    # Patchright reads the page from its isolated world
    async with NotteSession(headless=True, vault=_vault(monkeypatch)) as session:
        page = session.window.page
        mask = session.window.screenshot_mask
        assert isinstance(mask, VaultSecretsScreenshotMask)
        await page.set_viewport_size({"width": 1000, "height": 600})
        assert await _leaks(mask, page, page.set_content) == {}


@pytest.mark.asyncio
async def test_stock_playwright_screenshot_masks_every_copy_the_page_paints(monkeypatch: pytest.MonkeyPatch) -> None:
    # stock Playwright Chromium reads the page from a CDP isolated world
    mask = VaultSecretsScreenshotMask(_vault(monkeypatch))
    async with stock_async_playwright() as p:
        browser = await p.chromium.launch(channel="chromium", headless=True)
        try:
            page = await browser.new_page(viewport={"width": 1000, "height": 600})

            async def set_content(html: str) -> None:
                await page.set_content(html)

            assert await _leaks(mask, page, set_content) == {}  # pyright: ignore[reportArgumentType]
        finally:
            await browser.close()


# Styles that draw no copy of a field far away keep its mask close: a card's soft shadow grows it by a few pixels, a
# color filter not at all, so the content next to it (a blue box) stays visible.
KEEP = "position:absolute;left:20px;top:70px;width:220px;height:30px;margin:0;border:0;padding:0;background:#0000ff"
PLAIN_PAGES = {
    "card shadow": _in(
        "filter:drop-shadow(0 2px 4px rgba(0,0,0,.2))", INPUT.format(style="") + f'<div style="{KEEP}"></div>'
    ),
    "dark mode": _in("filter:invert(1) hue-rotate(180deg)", INPUT.format(style="") + f'<div style="{KEEP}"></div>'),
    # a frosted pseudo-element over the page: its spread is 3 * 2 px
    "frosted pseudo-element": INPUT.format(style="")
    + f'<div style="{KEEP}"></div>'
    + "<style>#g::before{content:'';position:fixed;inset:0;backdrop-filter:blur(2px)}</style><div id=\"g\"></div>",
    "frosted dialog backdrop": INPUT.format(style="")
    + f'<div style="{KEEP}"></div>'
    + "<style>dialog::backdrop{background:transparent;backdrop-filter:blur(2px)}</style>"
    + '<dialog id="d" style="margin:0;left:900px;top:500px;width:10px;height:10px;padding:0;border:0"></dialog>'
    + '<script>document.getElementById("d").showModal();</script>',
}


@pytest.mark.asyncio
async def test_screenshot_mask_stays_close_to_a_field_with_plain_effects(monkeypatch: pytest.MonkeyPatch) -> None:
    mask = VaultSecretsScreenshotMask(_vault(monkeypatch))
    async with stock_async_playwright() as p:
        browser = await p.chromium.launch(channel="chromium", headless=True)
        try:
            page = await browser.new_page(viewport={"width": 1000, "height": 600})
            for name, body in PLAIN_PAGES.items():
                await page.set_content(_page(body))
                raw = await page.screenshot(type="png")
                shot = await mask.capture(page, lambda locators: page.screenshot(mask=locators, type="png"))  # pyright: ignore[reportArgumentType]
                with Image.open(BytesIO(raw)) as before, Image.open(BytesIO(shot)) as after:
                    changed = sum(
                        1 for a, b in zip(before.convert("RGB").getdata(), after.convert("RGB").getdata()) if a != b
                    )
                # the field's own box, grown by at most the shadow's reach (2 + 3 * 4 px on each side)
                assert changed <= (220 + 2 * 14) * (30 + 2 * 14), name
                assert _green(shot) == 0, name
        finally:
            await browser.close()


# A filter that moves no pixel: only the budget can make the mask cover the whole screenshot.
_TILE = "position:absolute;left:{left}px;top:{top}px;width:20px;height:20px;backdrop-filter:brightness(1)"
BACKDROP_TILES = {
    "elements": "".join(
        f'<div style="{_TILE.format(left=(i % 50) * 20, top=(i // 50) * 20)}"></div>' for i in range(1500)
    ),
    # each pseudo-element counts as one backdrop too
    "pseudo-elements": "<style>.t::before{content:'';position:absolute;inset:0;backdrop-filter:brightness(1)}</style>"
    + "".join(
        f'<div class="t" style="position:absolute;left:{(i % 50) * 20}px;top:{(i // 50) * 20}px;width:20px;'
        + 'height:20px"></div>'
        for i in range(1500)
    ),
}


@pytest.mark.asyncio
@pytest.mark.parametrize("kind", list(BACKDROP_TILES))
async def test_screenshot_mask_covers_everything_past_the_backdrop_budget(
    monkeypatch: pytest.MonkeyPatch, kind: str
) -> None:
    # past `MAX_BACKDROPS` the read stops measuring backdrops and the mask covers the whole screenshot, so many of them
    # cannot make every read slow
    tiles = BACKDROP_TILES[kind]
    mask = VaultSecretsScreenshotMask(_vault(monkeypatch))
    async with stock_async_playwright() as p:
        browser = await p.chromium.launch(channel="chromium", headless=True)
        try:
            page = await browser.new_page(viewport={"width": 1000, "height": 600})
            await page.set_content(_page(INPUT.format(style="") + tiles))
            shot = await mask.capture(page, lambda locators: page.screenshot(mask=locators, type="png"))  # pyright: ignore[reportArgumentType]
            with Image.open(BytesIO(shot)) as img:
                pixels = list(img.convert("RGB").getdata())
            assert all(r > 200 and b > 200 and g < 60 for r, g, b in pixels)
        finally:
            await browser.close()


@pytest.mark.asyncio
async def test_screenshot_mask_covers_everything_past_the_highlight_budget(monkeypatch: pytest.MonkeyPatch) -> None:
    # past `MAX_HIGHLIGHTS` custom highlights an editor's text is taken to reach anywhere, not read once per highlight
    highlights = (
        "<script>const r = document.createRange(); r.selectNodeContents(document.getElementById('f'));"
        + " for (let i = 0; i < 500; i++) CSS.highlights.set(`h${i}`, new Highlight(r));</script>"
    )
    mask = VaultSecretsScreenshotMask(_vault(monkeypatch))
    async with stock_async_playwright() as p:
        browser = await p.chromium.launch(channel="chromium", headless=True)
        try:
            page = await browser.new_page(viewport={"width": 1000, "height": 600})
            await page.set_content(_page(EDITOR.format(style="") + highlights))
            shot = await mask.capture(page, lambda locators: page.screenshot(mask=locators, type="png"))  # pyright: ignore[reportArgumentType]
            with Image.open(BytesIO(shot)) as img:
                pixels = list(img.convert("RGB").getdata())
            assert all(r > 200 and b > 200 and g < 60 for r, g, b in pixels)
        finally:
            await browser.close()


# Counts every read the page's own world can see of its layout and styles.
COUNT_PAGE_READS = """<script>
    window.reads = 0;
    for (const [owner, name] of [
        [Element.prototype, "getBoundingClientRect"], [Element.prototype, "getClientRects"],
        [Range.prototype, "getBoundingClientRect"], [Range.prototype, "getClientRects"], [window, "getComputedStyle"],
    ]) {
        const read = owner[name];
        owner[name] = function (...args) { window.reads++; return read.apply(this, args); };
    }
</script>"""


@pytest.mark.asyncio
async def test_firefox_screenshot_with_a_secret_on_screen_is_masked_everywhere(monkeypatch: pytest.MonkeyPatch) -> None:
    # Firefox reads fields from Playwright's utility world, which cannot measure where the page draws them, and the
    # page's own world could return false measurements: a secret on screen masks the whole screenshot, and the scan
    # makes no read the page can see. Stock Playwright Chromium on that path, with its public APIs only.
    monkeypatch.setattr(vault_module, "_is_playwright_chromium", lambda _frame: False)  # pyright: ignore[reportUnknownLambdaType]
    mask = VaultSecretsScreenshotMask(_vault(monkeypatch))
    async with stock_async_playwright() as p:
        browser = await p.chromium.launch(channel="chromium", headless=True)
        try:
            page = await browser.new_page(viewport={"width": 1000, "height": 600})

            async def set_content(html: str) -> None:
                await page.set_content(html)

            assert await _leaks(mask, page, set_content) == {}  # pyright: ignore[reportArgumentType]

            secret_pages = {
                "field": INPUT.format(style=""),
                "empty editor box": EDITOR.format(style="height:0;white-space:nowrap"),
                "frame": f'<iframe srcdoc="<input value={NOTE}>"></iframe>',
            }
            for name, body in secret_pages.items():
                await page.set_content(_page(COUNT_PAGE_READS + body + f'<div style="{KEEP}"></div>'))
                shot = await mask.capture(page, lambda locators: page.screenshot(mask=locators, type="png"))
                with Image.open(BytesIO(shot)) as img:
                    assert img.convert("RGB").getcolors() == [(1000 * 600, (255, 0, 255))], name
                assert await page.evaluate("() => window.reads") == 0, name

            # no secret on screen: nothing is masked
            public = f'<input value="public" style="{_BOX}"><iframe srcdoc="<input value=public>"></iframe>'
            await page.set_content(_page(COUNT_PAGE_READS + public))
            shot = await mask.capture(page, lambda locators: page.screenshot(mask=locators, type="png"))
            assert _green(shot) > 0
            assert await page.evaluate("() => window.reads") == 0
        finally:
            await browser.close()


OTHER_NOTE = "x9y8z7-unrelatedphrase"  # pragma: allowlist secret


@pytest.mark.asyncio
async def test_masked_screenshots_of_two_secrets_are_identical(monkeypatch: pytest.MonkeyPatch) -> None:
    # Two vault secrets of the same length, in a monospace font, lay out the same: every pixel outside the mask that
    # differs between their masked screenshots was drawn from the secret, however faint (a blur tail on white).
    assert len(OTHER_NOTE) == len(NOTE)
    vault = MockVault()
    monkeypatch.setattr(vault, "get_replacement_map", lambda: {NOTE: "{{note}}", OTHER_NOTE: "{{other}}"})
    mask = VaultSecretsScreenshotMask(vault)
    style = "font-family:monospace;font-size:40px;white-space:nowrap"
    pages = {
        "blurred text-shadow": f'<div id="f" contenteditable="true" style="{_BOX};{style};'
        + f'text-shadow:{GREEN} 0 0 60px">{{note}}</div>',
        "blurred drop-shadow": f'<div id="f" contenteditable="true" style="{_BOX};{style};'
        + f'filter:drop-shadow(200px 60px 20px {GREEN})">{{note}}</div>',
        "blurred ancestor": f'<div style="filter:blur(6px)"><div id="f" contenteditable="true" style="{_BOX};{style}">'
        + "{note}</div></div>",
        # an offset backdrop copies the field up to its own edge (x = 520, cutting the copy), then a blurred backdrop
        # drawn in front of it, though earlier in the document, spreads that copy past the edge
        "blurred backdrop over an offset backdrop": OFFSET_FILTER
        + f'<input id="f" value="{{note}}" style="{_BOX};font-family:monospace">'
        + '<div style="position:absolute;left:0;top:0;width:900px;height:400px;z-index:2;backdrop-filter:blur(8px)">'
        + "</div>"
        + '<div style="position:absolute;left:0;top:0;width:520px;height:400px;z-index:1;backdrop-filter:url(#o)">'
        + "</div>",
    }
    async with stock_async_playwright() as p:
        browser = await p.chromium.launch(channel="chromium", headless=True)
        try:
            page = await browser.new_page(viewport={"width": 1000, "height": 600})
            for name, body in pages.items():
                raws: list[bytes] = []
                shots: list[bytes] = []
                for note in (NOTE, OTHER_NOTE):
                    await page.set_content(_page(body.format(note=note)))
                    raws.append(await page.screenshot(type="png"))
                    shots.append(await mask.capture(page, lambda locators: page.screenshot(mask=locators, type="png")))  # pyright: ignore[reportArgumentType]
                # unmasked, the two secrets draw differently
                assert raws[0] != raws[1], name
                with Image.open(BytesIO(shots[0])) as a, Image.open(BytesIO(shots[1])) as b:
                    differing = sum(1 for x, y in zip(a.convert("RGB").getdata(), b.convert("RGB").getdata()) if x != y)
                assert differing == 0, name
        finally:
            await browser.close()


@pytest.mark.asyncio
async def test_screenshot_mask_of_a_clipping_editor_with_a_shadow_wrapper_is_its_box(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # an editor that clips both axes keeps its text inside its box when its open shadow root wraps the text in an
    # element that is not positioned: the mask is the editor's box, nothing more
    body = (
        f'<div id="f" contenteditable="true" style="{_BOX};overflow:hidden">{NOTE}</div><script>'
        + 'document.getElementById("f").attachShadow({ mode: "open" }).innerHTML ='
        + " '<div style=\"padding-top:400px\"><slot></slot></div>';</script>"
    )
    mask = VaultSecretsScreenshotMask(_vault(monkeypatch))
    async with stock_async_playwright() as p:
        browser = await p.chromium.launch(channel="chromium", headless=True)
        try:
            page = await browser.new_page(viewport={"width": 1000, "height": 600})
            await page.set_content(_page(body))
            shot = await mask.capture(page, lambda locators: page.screenshot(mask=locators, type="png"))  # pyright: ignore[reportArgumentType]
            with Image.open(BytesIO(shot)) as img:
                rgb = img.convert("RGB")
                magenta = [i for i, (r, g, b) in enumerate(rgb.getdata()) if r > 200 and b > 200 and g < 60]
                xs = {i % rgb.width for i in magenta}
                ys = {i // rgb.width for i in magenta}
            assert (min(xs), min(ys), max(xs) + 1, max(ys) + 1) == FIELD_BOX
            assert len(magenta) == 220 * 30
        finally:
            await browser.close()
