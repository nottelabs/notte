"""Actions on touch pages (a mobile session's) give a phone's input: a tap for a click, a swipe for a scroll, no
hover, no select-all shortcut. Desktop pages keep the mouse, and these tests check that too.

A page takes touch the way a mobile session's pages do: the browser emulates a phone over CDP (device metrics with
`mobile`, touch emulation), without a context created with `has_touch`.
"""

import asyncio
from collections.abc import AsyncIterator
from typing import cast

import pytest
import pytest_asyncio
from notte_browser import touch as touch_module
from notte_browser.driver import Page
from notte_browser.execution import _ActionBudget, _clear_focused_field  # pyright: ignore [reportPrivateUsage]
from notte_browser.form_filling import FormFiller
from notte_browser.session import NotteSession
from notte_browser.touch import MAX_SWIPES, TOUCH_SLOP_DIP, is_touch_page, swipe_plan, tap
from notte_core.actions import (
    CheckAction,
    ClickAction,
    FallbackFillAction,
    FillAction,
    MouseClickAction,
    MouseDragAction,
    MouseMoveAction,
    ScrollDownAction,
    ScrollUpAction,
    SelectDropdownOptionAction,
)

VIEWPORT_META = '<meta name="viewport" content="width=device-width, initial-scale=1">'
# Every input event the page sees, recorded on the DOM: the driver evaluates in an isolated world, which does not see
# the page's globals.
RECORDER = """
<script>
  const events = [];
  const types = ['pointerover', 'pointerdown', 'pointermove', 'pointerup', 'pointercancel', 'touchstart', 'touchmove',
    'touchend', 'touchcancel', 'mouseover', 'mousemove', 'mousedown', 'mouseup', 'click', 'wheel', 'keydown'];
  for (const type of types) {
    document.addEventListener(type, (event) => {
      events.push({type, pointer: event.pointerType || '', key: event.key || '', time: event.timeStamp,
        trusted: event.isTrusted, id: event.target && event.target.id || ''});
      document.documentElement.dataset.events = JSON.stringify(events);
    }, {capture: true, passive: true});
  }
</script>
"""
BUTTON_PAGE = f"""{VIEWPORT_META}
<style>body {{ margin: 0 }} #b {{ position: absolute; left: 100px; top: 300px; width: 120px; height: 40px }}</style>
<button id="b" onclick="document.body.dataset.clicked = Number(document.body.dataset.clicked || 0) + 1">Go</button>
{RECORDER}"""
SCROLL_PAGE = f"""{VIEWPORT_META}
<style>body {{ margin: 0 }} #content {{ height: 6000px }}</style>
<div id="content">Long page</div>
{RECORDER}"""
# a page whose document does not scroll: only the panel at the top does, away from the middle of the viewport
PANEL_PAGE = f"""{VIEWPORT_META}
<style>
  html, body {{ margin: 0; height: 100%; overflow: hidden }}
  #panel {{ height: 250px; overflow: auto }}
  #panel > div {{ height: 3000px }}
</style>
<div id="panel"><div>Panel</div></div>
{RECORDER}"""

Event = dict[str, str | float | bool]


async def emulate_phone(page: Page) -> None:
    """A phone's screen and touch, as a mobile session applies them to its pages over CDP."""
    session = await page.context.new_cdp_session(page)
    _ = await session.send(  # pyright: ignore [reportUnknownMemberType, reportUnknownVariableType]
        "Emulation.setDeviceMetricsOverride", {"width": 412, "height": 915, "deviceScaleFactor": 2.625, "mobile": True}
    )
    _ = await session.send(  # pyright: ignore [reportUnknownMemberType, reportUnknownVariableType]
        "Emulation.setTouchEmulationEnabled", {"enabled": True, "maxTouchPoints": 5}
    )


@pytest_asyncio.fixture(loop_scope="function")
async def phone() -> AsyncIterator[NotteSession]:
    async with NotteSession(headless=True) as session:
        await emulate_phone(session.window.page)
        yield session


@pytest_asyncio.fixture(loop_scope="function")
async def desktop() -> AsyncIterator[NotteSession]:
    async with NotteSession(headless=True) as session:
        yield session


async def events(session: NotteSession) -> list[Event]:
    recorded: list[Event] = await session.window.page.evaluate(
        "() => JSON.parse(document.documentElement.dataset.events || '[]')"
    )
    return recorded


def types(recorded: list[Event]) -> list[str]:
    return [str(event["type"]) for event in recorded]


def pointer_types(recorded: list[Event]) -> set[str]:
    return {str(event["pointer"]) for event in recorded if str(event["type"]).startswith("pointer")}


def scrolled_about(moved: float, expected: float) -> bool:
    """Whether a touch scroll moved about the amount asked. A busy browser applies a swipe unevenly, either way (CI
    runs with parallel browsers scrolled 682 px for 640 and 2516 px for 2500; a throttled local run, 583 px for 640):
    the tolerance is a tenth of the amount, 8 px at least. The swipe geometry itself, touch slop included, is checked
    exactly by the plan test below."""
    return abs(moved - expected) <= max(8.0, expected / 10)


async def scroll_top(session: NotteSession, selector: str | None = None) -> float:
    if selector is None:
        return await session.window.page.evaluate("() => scrollY")
    return await session.window.page.locator(selector).evaluate("el => el.scrollTop")


@pytest.mark.asyncio
async def test_touch_is_read_from_the_page_once(phone: NotteSession, desktop: NotteSession) -> None:
    await phone.window.page.set_content(BUTTON_PAGE)
    assert await is_touch_page(phone.window.page)
    assert not await is_touch_page(desktop.window.page)
    # read once per page: what the page reports later does not change it
    session = await phone.window.page.context.new_cdp_session(phone.window.page)
    _ = await session.send(  # pyright: ignore [reportUnknownMemberType, reportUnknownVariableType]
        "Emulation.setTouchEmulationEnabled", {"enabled": False}
    )
    assert await is_touch_page(phone.window.page)


@pytest.mark.asyncio
async def test_a_click_is_a_tap_on_a_touch_page(phone: NotteSession) -> None:
    await phone.window.page.set_content(BUTTON_PAGE)
    result = await phone.aexecute(ClickAction(selector="#b"), raise_on_failure=True)
    assert result.success
    assert await phone.window.page.evaluate("() => document.body.dataset.clicked") == "1"

    recorded = await events(phone)
    assert pointer_types(recorded) == {"touch"}
    assert all(event["trusted"] for event in recorded)
    # a phone's tap: no pointer moves to the element first, no wheel, the compatibility mouse events after the touch
    order = types(recorded)
    assert order.index("pointerdown") < order.index("touchstart") < order.index("pointerup") < order.index("touchend")
    assert order.index("touchend") < order.index("mousedown") < order.index("mouseup") < order.index("click")
    assert "pointermove" not in order and "wheel" not in order
    assert "mousemove" not in order[: order.index("touchend")]
    [down] = [event for event in recorded if event["type"] == "pointerdown"]
    [up] = [event for event in recorded if event["type"] == "pointerup"]
    # the finger rests on the screen for a moment
    assert float(up["time"]) - float(down["time"]) >= 60


@pytest.mark.asyncio
async def test_a_click_stays_a_mouse_click_on_a_desktop_page(desktop: NotteSession) -> None:
    await desktop.window.page.set_content(BUTTON_PAGE)
    result = await desktop.aexecute(ClickAction(selector="#b"), raise_on_failure=True)
    assert result.success

    recorded = await events(desktop)
    assert not [name for name in types(recorded) if name.startswith("touch")]
    assert pointer_types(recorded) == {"mouse"}


@pytest.mark.asyncio
async def test_a_tap_lands_on_a_page_laid_out_wider_than_the_phone(phone: NotteSession) -> None:
    # Without a viewport meta tag, a phone lays the page out 980 CSS pixels wide and shows it zoomed out: the tap
    # goes to the element at the same coordinates as the driver's clicks.
    page = """<button id="b" style="position: absolute; left: 850px; top: 1200px; width: 100px; height: 60px"
      onclick="document.body.dataset.clicked = 1">Far</button><div style="height: 4000px"></div>"""
    await phone.window.page.set_content(page)
    assert await phone.window.page.evaluate("() => innerWidth") > 900
    _ = await phone.aexecute(ClickAction(selector="#b"), raise_on_failure=True)
    assert await phone.window.page.evaluate("() => document.body.dataset.clicked") == "1"


@pytest.mark.asyncio
async def test_a_tap_lands_inside_a_frame(phone: NotteSession) -> None:
    frame = (
        "<button id='inner' style='margin: 150px 0 0 60px' onclick='parent.document.body.dataset.clicked = 1'>"
        + "In frame</button>"
    )
    page = f"""{VIEWPORT_META}<div style="height: 200px"></div>
    <iframe id="f" style="width: 300px; height: 300px; border: 0; margin-left: 40px" srcdoc="{frame}"></iframe>"""
    await phone.window.page.set_content(page)
    await phone.window.page.frame_locator("#f").locator("#inner").wait_for()
    _ = await phone.aexecute(
        ClickAction(selector="#f >> internal:control=enter-frame >> #inner"), raise_on_failure=True
    )
    assert await phone.window.page.evaluate("() => document.body.dataset.clicked") == "1"


@pytest.mark.asyncio
async def test_a_covered_element_falls_back_to_a_script_tap(phone: NotteSession) -> None:
    page = BUTTON_PAGE.replace(
        "</style>", "#veil { position: fixed; inset: 0; z-index: 10; background: rgba(0, 0, 0, 0.3) }</style>"
    ).replace("<button", '<div id="veil"></div><button')
    await phone.window.page.set_content(page)
    result = await phone.aexecute(ClickAction(selector="#b", timeout=2000), raise_on_failure=False)
    assert result.success, result.message
    assert await phone.window.page.evaluate("() => document.body.dataset.clicked") == "1"
    # the click sent from a script is a tap's too
    on_button = [event for event in await events(phone) if event["id"] == "b"]
    assert on_button and not any(event["trusted"] for event in on_button)
    assert pointer_types(on_button) == {"touch"}
    assert "touchstart" in types(on_button)


@pytest.mark.asyncio
async def test_a_tap_cut_short_is_cancelled(phone: NotteSession, monkeypatch: pytest.MonkeyPatch) -> None:
    page = phone.window.page
    await page.set_content(BUTTON_PAGE)
    # a hold long enough to cancel the tap once the page has seen its start, however slow the machine
    monkeypatch.setattr(touch_module, "TAP_HOLD_S", (5.0, 5.0))
    task = asyncio.ensure_future(tap(page, (160, 320)))
    try:
        async with asyncio.timeout(5):
            while "touchstart" not in types(await events(phone)):
                await asyncio.sleep(0.01)
    finally:
        _ = task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task
    await asyncio.sleep(0.2)
    order = types(await events(phone))
    assert "touchstart" in order and "touchcancel" in order
    assert "click" not in order
    # the next tap is a single finger again
    monkeypatch.undo()
    await tap(page, (160, 320))
    assert await page.evaluate("() => document.body.dataset.clicked") == "1"


@pytest.mark.asyncio
@pytest.mark.parametrize("amount", [None, 300, 2500])
async def test_a_scroll_is_a_swipe_on_a_touch_page(phone: NotteSession, amount: int | None) -> None:
    await phone.window.page.set_content(SCROLL_PAGE)
    height: float = await phone.window.page.evaluate("() => innerHeight")
    _ = await phone.aexecute(ScrollDownAction(amount=amount), raise_on_failure=True)
    expected = int(height * 0.7) if amount is None else amount
    # the swipes scroll about the amount asked: the touch slop is part of the finger's travel
    assert scrolled_about(await scroll_top(phone), expected)

    order = types(await events(phone))
    assert "wheel" not in order
    assert "touchmove" in order and "pointercancel" in order

    before = await scroll_top(phone)
    _ = await phone.aexecute(ScrollUpAction(amount=200), raise_on_failure=True)
    assert scrolled_about(before - await scroll_top(phone), 200)


@pytest.mark.asyncio
async def test_a_scroll_stays_a_wheel_on_a_desktop_page(desktop: NotteSession) -> None:
    await desktop.window.page.set_content(SCROLL_PAGE)
    _ = await desktop.aexecute(ScrollDownAction(amount=300), raise_on_failure=True)
    order = types(await events(desktop))
    assert "wheel" in order
    assert not [name for name in order if name.startswith("touch")]


@pytest.mark.asyncio
async def test_a_swipe_reaches_the_scroll_container_away_from_the_middle(phone: NotteSession) -> None:
    await phone.window.page.set_content(PANEL_PAGE)
    _ = await phone.aexecute(ScrollDownAction(amount=150), raise_on_failure=True)
    assert scrolled_about(await scroll_top(phone, "#panel"), 150)
    assert "wheel" not in types(await events(phone))


@pytest.mark.asyncio
async def test_a_targeted_scroll_is_a_swipe_on_a_touch_page(phone: NotteSession) -> None:
    await phone.window.page.set_content(PANEL_PAGE)
    _ = await phone.aexecute(ScrollDownAction(selector="#panel", amount=120), raise_on_failure=True)
    assert scrolled_about(await scroll_top(phone, "#panel"), 120)
    order = types(await events(phone))
    assert "touchmove" in order and "wheel" not in order


@pytest.mark.asyncio
async def test_the_swipe_plan_accounts_for_the_slop_and_the_viewport() -> None:
    class FakePage:
        def __init__(self, scale: float) -> None:
            self.scale: float = scale

        async def evaluate(self, expression: str) -> list[float] | float:
            return [400.0, 800.0] if "width" in expression else self.scale

    page = cast(Page, cast(object, FakePage(1.0)))
    [(start, end)] = await swipe_plan(page, 300)
    # the finger moves up (the content scrolls down) by the amount and the slop, around the middle
    assert start[1] - end[1] == pytest.approx(300 + TOUCH_SLOP_DIP)
    assert (start[1] + end[1]) / 2 == pytest.approx(400)
    # a scroll longer than the room between the margins takes several swipes of the same length
    plan = await swipe_plan(page, -1500)
    assert len(plan) == 3
    assert all(end[1] - start[1] == pytest.approx(500 + TOUCH_SLOP_DIP) for start, end in plan)
    # a zoomed-out page counts the slop in its own CSS pixels
    zoomed = cast(Page, cast(object, FakePage(0.5)))
    [(start, end)] = await swipe_plan(zoomed, 100)
    assert start[1] - end[1] == pytest.approx(100 + 2 * TOUCH_SLOP_DIP)
    # from a given point, the finger moves toward the edge the content comes from
    [(start, end)] = await swipe_plan(page, 100, (50, 300))
    assert start == (50, 300) and end[1] == pytest.approx(300 - 100 - TOUCH_SLOP_DIP)
    assert await swipe_plan(page, 100, (50, 25)) == []
    # a scroll however long (a page that reports a huge height) takes a bounded number of full swipes
    plan = await swipe_plan(page, 10_000_000)
    assert len(plan) == MAX_SWIPES
    assert all(start[1] - end[1] == pytest.approx(640) for start, end in plan)


@pytest.mark.asyncio
async def test_coordinate_actions_are_touches_on_a_touch_page(phone: NotteSession) -> None:
    page = phone.window.page
    await page.set_content(f"{VIEWPORT_META}<div style='height: 3000px; touch-action: none' id='area'></div>{RECORDER}")
    _ = await phone.aexecute(MouseMoveAction(x=100, y=100), raise_on_failure=True)
    # a finger off the screen goes unseen
    assert await events(phone) == []

    _ = await phone.aexecute(MouseClickAction(x=100, y=100), raise_on_failure=True)
    order = types(await events(phone))
    assert order.count("touchstart") == 1 and "click" in order and "wheel" not in order

    _ = await phone.aexecute(
        MouseDragAction(from_x=100, from_y=400, to_x=300, to_y=400, steps=8), raise_on_failure=True
    )
    recorded = await events(phone)
    assert types(recorded).count("touchmove") >= 8
    assert pointer_types(recorded) == {"touch"}


@pytest.mark.asyncio
async def test_fields_are_cleared_without_a_select_all_shortcut(phone: NotteSession) -> None:
    page = phone.window.page
    await page.set_content(f"{VIEWPORT_META}<input id='f' value='old text'>{RECORDER}")
    _ = await phone.aexecute(FallbackFillAction(selector="#f", value="new"), raise_on_failure=True)
    assert await page.locator("#f").input_value() == "new"
    keys = [str(event["key"]) for event in await events(phone) if event["type"] == "keydown"]
    assert "Control" not in keys and "Meta" not in keys
    assert keys[0] == "Backspace"


@pytest.mark.asyncio
async def test_a_contenteditable_is_cleared_without_a_select_all_shortcut(phone: NotteSession) -> None:
    page = phone.window.page
    await page.set_content(f"{VIEWPORT_META}<div id='e' contenteditable><p>One</p><p>Two</p></div>{RECORDER}")
    locator = page.locator("#e")
    await locator.focus()
    deadline = asyncio.get_running_loop().time() + 5
    await _clear_focused_field(phone.window, locator, _ActionBudget(deadline))
    assert (await locator.inner_text()).strip() == ""
    keys = [str(event["key"]) for event in await events(phone)]
    assert "Control" not in keys and "Meta" not in keys


@pytest.mark.asyncio
async def test_a_checkbox_is_checked_with_a_tap(phone: NotteSession) -> None:
    page = phone.window.page
    await page.set_content(f"{VIEWPORT_META}<input type='checkbox' id='c' style='width: 30px; height: 30px'>{RECORDER}")
    _ = await phone.aexecute(CheckAction(selector="#c", value=True), raise_on_failure=True)
    assert await page.locator("#c").is_checked()
    # already checked: nothing is tapped
    _ = await phone.aexecute(CheckAction(selector="#c", value=True), raise_on_failure=True)
    assert types(await events(phone)).count("touchstart") == 1
    _ = await phone.aexecute(CheckAction(selector="#c", value=False), raise_on_failure=True)
    assert not await page.locator("#c").is_checked()
    assert pointer_types(await events(phone)) == {"touch"}


@pytest.mark.asyncio
async def test_a_custom_dropdown_is_opened_and_chosen_with_taps(phone: NotteSession) -> None:
    page = phone.window.page
    await page.set_content(f"""{VIEWPORT_META}
    <div id="menu" role="combobox" onclick="document.getElementById('list').hidden = false">Pick</div>
    <ul id="list" role="listbox" hidden>
      <li role="option" onclick="document.body.dataset.picked = this.textContent">Red</li>
      <li role="option" onclick="document.body.dataset.picked = this.textContent">Blue</li>
    </ul>{RECORDER}""")
    _ = await phone.aexecute(SelectDropdownOptionAction(selector="#menu", value="Blue"), raise_on_failure=True)
    assert await page.evaluate("() => document.body.dataset.picked") == "Blue"
    recorded = await events(phone)
    assert types(recorded).count("touchstart") == 2
    assert pointer_types(recorded) == {"touch"}


@pytest.mark.asyncio
async def test_form_filling_does_not_hover_on_a_touch_page(phone: NotteSession) -> None:
    page = phone.window.page
    await page.set_content(f"{VIEWPORT_META}<form><input id='email' name='email' type='email'></form>{RECORDER}")
    filled = await FormFiller(page)._fill_input_field(  # pyright: ignore [reportPrivateUsage]
        page.locator("#email"), "email", "a@b.co"
    )
    assert filled
    order = types(await events(phone))
    assert not [name for name in order if name.startswith(("pointer", "mouse"))]


@pytest.mark.asyncio
async def test_a_frame_covered_in_the_page_is_not_tapped_through(phone: NotteSession) -> None:
    # The element is in view in its frame, but an overlay of the page covers the frame: a tap would land on the
    # overlay. The click falls back to the script tap of the element instead.
    frame = "<button id='inner' onclick='parent.document.body.dataset.clicked = 1'>In frame</button>"
    page = f"""{VIEWPORT_META}<iframe id="f" style="width: 300px; height: 200px; border: 0" srcdoc="{frame}"></iframe>
    <div id="veil" style="position: fixed; inset: 0; background: rgba(0, 0, 0, 0.3)"></div>{RECORDER}"""
    await phone.window.page.set_content(page)
    await phone.window.page.frame_locator("#f").locator("#inner").wait_for()
    result = await phone.aexecute(
        ClickAction(selector="#f >> internal:control=enter-frame >> #inner", timeout=2000), raise_on_failure=False
    )
    assert result.success, result.message
    assert await phone.window.page.evaluate("() => document.body.dataset.clicked") == "1"
    assert not [event for event in await events(phone) if event["id"] == "veil"]


@pytest.mark.asyncio
async def test_a_tap_waits_for_the_control_to_be_enabled(phone: NotteSession) -> None:
    page = phone.window.page
    await page.set_content(f"""{VIEWPORT_META}
    <button id="menu" disabled onclick="document.getElementById('list').hidden = false">Pick</button>
    <ul id="list" role="listbox" hidden>
      <li role="option" onclick="document.body.dataset.picked = this.textContent">Blue</li>
    </ul>
    <script>setTimeout(() => document.getElementById('menu').disabled = false, 500)</script>{RECORDER}""")
    _ = await phone.aexecute(SelectDropdownOptionAction(selector="#menu", value="Blue"), raise_on_failure=True)
    assert await page.evaluate("() => document.body.dataset.picked") == "Blue"


@pytest.mark.asyncio
async def test_a_touch_cancelled_before_its_start_is_acknowledged_is_ended(monkeypatch: pytest.MonkeyPatch) -> None:
    sent: list[str] = []
    stalled = asyncio.Event()

    class StalledSession:
        async def send(self, _method: str, params: dict[str, str]) -> dict[str, str]:
            sent.append(params["type"])
            if params["type"] == "touchStart":
                stalled.set()
                await asyncio.Event().wait()
            return {}

    async def session(_page: Page) -> StalledSession:
        return StalledSession()

    monkeypatch.setattr(touch_module, "_session", session)
    task = asyncio.ensure_future(tap(cast(Page, cast(object, object())), (10, 10)))
    _ = await stalled.wait()
    _ = task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task
    assert sent == ["touchStart", "touchCancel"]


@pytest.mark.asyncio
async def test_a_targeted_swipe_avoids_a_nested_scroller_at_the_center(phone: NotteSession) -> None:
    page = f"""{VIEWPORT_META}
    <style>
      html, body {{ margin: 0; height: 100%; overflow: hidden }}
      #panel {{ height: 400px; overflow: auto; position: relative }}
      #nested {{ position: sticky; top: 150px; height: 100px; overflow: auto }}
      #nested > div, #panel > .long {{ height: 3000px }}
    </style>
    <div id="panel"><div id="nested"><div>Nested</div></div><div class="long">Panel</div></div>
    {RECORDER}"""
    await phone.window.page.set_content(page)
    _ = await phone.aexecute(ScrollDownAction(selector="#panel", amount=120), raise_on_failure=True)
    assert scrolled_about(await scroll_top(phone, "#panel"), 120)
    assert await scroll_top(phone, "#nested") == 0
    assert "touchmove" in types(await events(phone))


@pytest.mark.asyncio
async def test_a_targeted_swipe_starts_where_the_finger_has_room(phone: NotteSession) -> None:
    # The panel's center is too close to the top of the viewport for a finger to move up past the touch slop: the
    # swipe starts lower in the panel.
    page = f"""{VIEWPORT_META}
    <style>
      html, body {{ margin: 0; height: 100%; overflow: hidden }}
      #panel {{ height: 150px; overflow: auto }}
      #panel > div {{ height: 3000px }}
    </style>
    <div id="panel"><div>Panel</div></div>
    {RECORDER}"""
    await phone.window.page.set_content(page)
    _ = await phone.aexecute(ScrollDownAction(selector="#panel", amount=60), raise_on_failure=True)
    assert scrolled_about(await scroll_top(phone, "#panel"), 60)
    assert "touchmove" in types(await events(phone))


@pytest.mark.asyncio
@pytest.mark.parametrize("canceled", ["touchstart", "touchend"])
async def test_a_script_tap_canceled_by_the_page_does_not_click(phone: NotteSession, canceled: str) -> None:
    # A widget that acts on the touch and cancels it, so that the browser sends no mouse events and no click after
    # it: the script tap of a covered widget does the same.
    page = BUTTON_PAGE.replace(
        "</style>", "#veil { position: fixed; inset: 0; z-index: 10; background: rgba(0, 0, 0, 0.3) }</style>"
    ).replace(
        "<button",
        f'<div id="veil"></div><button on{canceled}="event.preventDefault(); document.body.dataset.touched = 1"',
    )
    await phone.window.page.set_content(page)
    result = await phone.aexecute(ClickAction(selector="#b", timeout=2000), raise_on_failure=False)
    assert result.success, result.message
    assert await phone.window.page.evaluate("() => document.body.dataset.touched") == "1"
    assert await phone.window.page.evaluate("() => document.body.dataset.clicked") is None
    on_button = [event for event in await events(phone) if event["id"] == "b"]
    # the script tap's events, not a tap through the veil
    assert on_button and not any(event["trusted"] for event in on_button)
    assert canceled in types(on_button)
    assert not [name for name in types(on_button) if name.startswith("mouse") or name == "click"]


@pytest.mark.asyncio
async def test_a_checkbox_is_tapped_once_it_is_enabled(phone: NotteSession) -> None:
    page = phone.window.page
    await page.set_content(f"""{VIEWPORT_META}<input type='checkbox' id='c' disabled style='width: 30px; height: 30px'>
    <script>setTimeout(() => document.getElementById('c').disabled = false, 500)</script>{RECORDER}""")
    _ = await phone.aexecute(CheckAction(selector="#c", value=True), raise_on_failure=True)
    assert await page.locator("#c").is_checked()


@pytest.mark.asyncio
async def test_a_swipe_reaches_a_short_scroll_container_at_the_top(phone: NotteSession) -> None:
    # the container's center is close to the top of the viewport: the swipe from it still has room
    await phone.window.page.set_content(PANEL_PAGE.replace("height: 250px", "height: 150px"))
    _ = await phone.aexecute(ScrollDownAction(amount=40), raise_on_failure=True)
    assert scrolled_about(await scroll_top(phone, "#panel"), 40)
    assert "wheel" not in types(await events(phone))


@pytest.mark.asyncio
async def test_form_filling_does_not_type_into_a_hidden_field_on_a_touch_page(phone: NotteSession) -> None:
    page = phone.window.page
    page.set_default_timeout(1000)
    await page.set_content(f"{VIEWPORT_META}<form><input id='email' name='email' type='email' hidden></form>")
    filled = await FormFiller(page)._fill_input_field(  # pyright: ignore [reportPrivateUsage]
        page.locator("#email"), "email", "a@b.co"
    )
    assert not filled
    assert await page.locator("#email").input_value() == ""


# The key events a field gets, as "type:key:keyCode:code:trusted", recorded on the DOM
KEY_RECORDER = """<script>
const keys = [];
for (const type of ["keydown", "keyup"]) {
  document.addEventListener(type, (event) => {
    keys.push([type, event.key, event.keyCode, event.code, event.isTrusted].join(":"));
    document.documentElement.dataset.keys = JSON.stringify(keys);
  }, true);
}
</script>"""


async def keys_seen(session: NotteSession) -> list[str]:
    return await session.window.page.evaluate("() => JSON.parse(document.documentElement.dataset.keys || '[]')")


@pytest.mark.asyncio
async def test_a_fill_ends_with_a_soft_keyboard_key_on_a_touch_page(phone: NotteSession) -> None:
    await phone.window.page.set_content(f"{VIEWPORT_META}<input id='f'>{KEY_RECORDER}")
    _ = await phone.aexecute(FillAction(selector="#f", value="probe"), raise_on_failure=True)
    assert await phone.window.page.locator("#f").input_value() == "probe"
    # a phone's soft keyboard names none of its keys: no "e", no "KeyE"
    assert await keys_seen(phone) == ["keyup:Unidentified:229::true"]


@pytest.mark.asyncio
async def test_a_fill_ends_with_its_last_key_on_a_desktop_page(desktop: NotteSession) -> None:
    await desktop.window.page.set_content(f"<input id='f'>{KEY_RECORDER}")
    _ = await desktop.aexecute(FillAction(selector="#f", value="probe"), raise_on_failure=True)
    assert await keys_seen(desktop) == ["keyup:e:69:KeyE:true"]
