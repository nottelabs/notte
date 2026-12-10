"""Input on touch pages, as a phone gives it: a tap for a click, a swipe for a scroll, a drag of the finger for a
drag, and no hover.

A page takes touch when its primary pointer is coarse and it reports touch points (`is_touch_page`), as a mobile
browser's pages do. A desktop with a touchscreen keeps a fine primary pointer: its pages keep the mouse.

Touches go to the browser through CDP (`Input.dispatchTouchEvent`), which Chromium turns into the events of a phone:
pointer events of type "touch", touch events, then the compatibility mouse events and the click of a tap, or a
scroll for a swipe. The driver's own `tap` needs a context created with `has_touch`, which a browser connected over
CDP does not have, and sends its touches without a hold. The contact size and force of a touch are left to the
browser."""

import asyncio
import math
import random
from collections.abc import Awaitable, Callable
from contextlib import suppress
from typing import Literal, TypedDict
from weakref import WeakKeyDictionary

from notte_core.logging import logger

from notte_browser.action_hooks import Point, notify_pointer_moved
from notte_browser.driver import CDPSession, ElementHandle, Error, Locator, Page
from notte_browser.driver import TimeoutError as DriverTimeoutError
from notte_browser.js import script

_IS_TOUCH_PAGE = "() => matchMedia('(pointer: coarse)').matches && navigator.maxTouchPoints > 0"
# Page-side implementation: js/tap_point.js
_TAP_POINT = script("tap_point.js")
# Page-side implementation: js/swipe_point.js
_SWIPE_POINT = script("swipe_point.js")
_FRAME_SCROLL_CLIP = script("frame_scroll_clip.js")
_FRAME_SCROLL_HIT = script("frame_scroll_hit.js")
# The visual viewport, in the coordinates touches are sent in
_VIEWPORT = "() => visualViewport ? [visualViewport.width, visualViewport.height] : [innerWidth, innerHeight]"
# How many CSS pixels of the page a DIP is (the pinch zoom of a page without a viewport meta tag)
_PAGE_SCALE = "() => visualViewport ? visualViewport.scale : 1"

# How long a finger rests on the screen in a tap (s)
TAP_HOLD_S = (0.065, 0.090)
# Between the taps of a double tap (s)
TAP_GAP_S = (0.09, 0.14)
# How often a tap's target is looked at again while it cannot be tapped (s)
_TAP_RETRY_S = 0.1
# How far a finger moves (DIP) before the browser takes it for a scroll: that much of a swipe scrolls nothing
TOUCH_SLOP_DIP = 15
# Between two moves of a finger (s): a frame
SWIPE_STEP_S = 0.016
# A swipe's duration (s): the base, and per CSS pixel moved, up to the cap
SWIPE_BASE_S = 0.18
SWIPE_PER_PX_S = 0.0005
SWIPE_MAX_S = 0.5
# How long the finger rests at the end of a swipe before it lifts (s): lifted while moving, it flings the page further
SWIPE_REST_S = (0.06, 0.09)
# The share of the viewport a swipe in the middle of the viewport keeps away from each edge, and the smaller one a swipe
# that starts on a given point (a scroll container near the top or bottom) keeps
SWIPE_MARGIN = 0.1
SWIPE_EDGE_MARGIN = 0.02
# The most swipes one scroll takes, whatever size the page reports: a longer scroll stops after them
MAX_SWIPES = 10

_touch_pages: WeakKeyDictionary[Page, bool] = WeakKeyDictionary()
_sessions: WeakKeyDictionary[Page, CDPSession] = WeakKeyDictionary()


class _FramePoint(TypedDict):
    """A point in a frame's viewport."""

    x: float
    y: float


async def is_touch_page(page: Page) -> bool:
    """Whether `page` takes touch input (see the module): read once per page. A page that cannot answer (it is
    navigating) is asked again at the next action. Only Chromium pages are touch pages: the touches go through CDP."""
    known = _touch_pages.get(page)
    if known is not None:
        return known
    browser = page.context.browser
    if browser is not None and browser.browser_type.name != "chromium":
        _touch_pages[page] = False
        return False
    try:
        touch = bool(await page.evaluate(_IS_TOUCH_PAGE))
    except Error as error:
        logger.debug(f"Could not tell whether the page takes touch: {type(error).__name__}")
        return False
    _touch_pages[page] = touch
    return touch


async def _session(page: Page) -> CDPSession:
    session = _sessions.get(page)
    if session is None:
        session = await page.context.new_cdp_session(page)
        _sessions[page] = session
    return session


_TouchType = Literal["touchStart", "touchMove", "touchEnd", "touchCancel"]


async def _touch(page: Page, kind: _TouchType, at: Point | None) -> None:
    points = [] if at is None else [{"x": at[0], "y": at[1]}]
    session = await _session(page)
    try:
        _ = await session.send(  # pyright: ignore [reportUnknownMemberType, reportUnknownVariableType]
            "Input.dispatchTouchEvent", {"type": kind, "touchPoints": points}
        )
    except Error:
        # a session that went with its target is not used again
        _ = _sessions.pop(page, None)
        raise


# What a phone's soft keyboard reports for its keys: the text comes through the input method, and the key events
# around it carry no key or code of their own
SOFT_KEY = "Unidentified"
SOFT_KEY_CODE = 229


async def soft_key_up(page: Page) -> None:
    """Release a key of a phone's soft keyboard on `page`'s focused element: the `keyup` that follows the text it
    committed, with key "Unidentified", keyCode 229 and no code."""
    session = await _session(page)
    try:
        _ = await session.send(  # pyright: ignore [reportUnknownMemberType, reportUnknownVariableType]
            "Input.dispatchKeyEvent",
            {"type": "keyUp", "key": SOFT_KEY, "windowsVirtualKeyCode": SOFT_KEY_CODE},
        )
    except Error:
        # a session that went with its target is not used again
        _ = _sessions.pop(page, None)
        raise


async def _with_finger_down(page: Page, at: Point, gesture: Callable[[], Awaitable[None]]) -> None:
    """Put a finger down at `at`, run `gesture` (which moves it and waits), then lift it. A gesture cut short (an
    error, a cancellation) ends with a touch cancel, even while the browser has not acknowledged the start or the end
    yet: a finger left down would turn the next touch into a second one."""
    try:
        await _touch(page, "touchStart", at)
        await gesture()
        await _touch(page, "touchEnd", None)
    except BaseException:
        with suppress(Exception):
            await asyncio.shield(_touch(page, "touchCancel", None))
        raise


async def tap(page: Page, at: Point, *, count: int = 1) -> None:
    """Tap `at` (viewport coordinates, CSS pixels) `count` times: a finger held for a moment, with no move."""
    for index in range(count):
        if index > 0:
            await asyncio.sleep(random.uniform(*TAP_GAP_S))
        await _with_finger_down(page, at, lambda: asyncio.sleep(random.uniform(*TAP_HOLD_S)))


def _ease_out(t: float) -> float:
    return 1 - (1 - t) ** 3


async def drag(page: Page, start: Point, end: Point, *, steps: int | None = None, hold_ms: float = 0) -> None:
    """Move a finger from `start` to `end` (viewport coordinates), easing out, and lift it once it rests. `steps`
    moves (one per frame when None), after a hold of `hold_ms` at the start."""
    distance = math.dist(start, end)
    if steps is None:
        duration = min(SWIPE_MAX_S, SWIPE_BASE_S + distance * SWIPE_PER_PX_S)
        steps = max(2, round(duration / SWIPE_STEP_S))

    async def move() -> None:
        if hold_ms > 0:
            await asyncio.sleep(hold_ms / 1000)
        for index in range(1, steps + 1):
            progress = _ease_out(index / steps)
            at = (start[0] + (end[0] - start[0]) * progress, start[1] + (end[1] - start[1]) * progress)
            await _touch(page, "touchMove", at)
            await asyncio.sleep(SWIPE_STEP_S)
        await asyncio.sleep(random.uniform(*SWIPE_REST_S))

    await _with_finger_down(page, start, move)


async def swipe_plan(page: Page, delta: float, at: Point | None = None) -> list[tuple[Point, Point]]:
    """The swipes that scroll the content under `at` (the middle of the viewport when None) by `delta` CSS pixels
    (positive scrolls down: the finger moves up), as (start, end) pairs of viewport coordinates. Each one moves the
    finger the touch slop further than it scrolls, and stays `SWIPE_MARGIN` (`SWIPE_EDGE_MARGIN` from a given point)
    away from the edges of the viewport: a long scroll takes several swipes, `MAX_SWIPES` at most. Empty when there
    is no room for a swipe."""
    width, height = await page.evaluate(_VIEWPORT)
    scale = await page.evaluate(_PAGE_SCALE)
    slop = TOUCH_SLOP_DIP / (scale if scale > 0 else 1)
    margin = SWIPE_MARGIN if at is None else SWIPE_EDGE_MARGIN
    low, high = height * margin, height * (1 - margin)
    x = width / 2 if at is None else at[0]
    direction = 1 if delta > 0 else -1
    if at is None:
        room = high - low
    else:
        # the finger starts on what it scrolls, and moves toward the edge it goes to
        room = (at[1] - low) if delta > 0 else (high - at[1])
    if room <= slop + 1 or delta == 0:
        return []
    count = min(MAX_SWIPES, math.ceil(abs(delta) / (room - slop)))
    travel = min(abs(delta) / count, room - slop) + slop
    if at is None:
        middle = height / 2
        start_y = middle + direction * travel / 2
    else:
        start_y = at[1]
    end_y = start_y - direction * travel
    return [((x, start_y), (x, end_y))] * count


async def swipe(page: Page, delta: float, at: Point | None = None) -> bool:
    """Scroll by `delta` CSS pixels with swipes (`swipe_plan`). False when there is no room for one."""
    plan = await swipe_plan(page, delta, at)
    for start, end in plan:
        await drag(page, start, end)
    return len(plan) > 0


async def tap_element(page: Page, target: Locator | ElementHandle, timeout_ms: float) -> None:
    """Tap the element (of `page`) once it can be tapped: scrolled into view, enabled, visible, still, and hit at its
    point rather than something covering it, in its own frame and in each frame above it (`js/tap_point.js`). Raises
    the driver's timeout when it cannot be within `timeout_ms`, as a click does; a tap that started is finished."""
    loop = asyncio.get_running_loop()
    deadline = loop.time() + timeout_ms / 1000
    reason = "not found"
    while True:
        left_ms = (deadline - loop.time()) * 1000
        timed_out = DriverTimeoutError(
            f"Timeout {timeout_ms:.0f}ms exceeded while waiting to tap the element: {reason}"
        )
        if left_ms <= 0:
            raise timed_out
        # the whole look at the element is bounded, not each call: the time left is kept for the caller's fallback
        scope = asyncio.timeout_at(deadline)
        try:
            async with scope:
                found = await _tap_point(target, left_ms)
        except TimeoutError:
            if not scope.expired():
                raise
            raise timed_out from None
        except DriverTimeoutError:
            raise timed_out from None
        except Error as error:
            if isinstance(target, ElementHandle):
                raise
            # the locator finds no element for now (a re-render): looked for again
            found = type(error).__name__
        if not isinstance(found, str):
            await tap(page, found)
            return
        reason = found
        await asyncio.sleep(min(_TAP_RETRY_S, max(0.0, deadline - loop.time())))


async def _tap_point(target: Locator | ElementHandle, timeout_ms: float) -> Point | str:
    """Where to tap `target` in the page's viewport, or why it cannot be tapped now."""
    await target.scroll_into_view_if_needed(timeout=timeout_ms)
    enabled = await (target.is_enabled(timeout=timeout_ms) if isinstance(target, Locator) else target.is_enabled())
    if not enabled:
        return "disabled"
    found: _FramePoint | str = await target.evaluate(_TAP_POINT)
    if isinstance(found, str):
        return found
    point = await _in_page(target, found)
    return "covered" if point is None else point


async def swipe_point(page: Page, target: ElementHandle, delta: float) -> Point | None:
    """Where a swipe scrolls the scroll container `target` (of `page`) itself by `delta` (`js/swipe_point.js`), in
    the page's viewport, with room for the finger to move (`swipe_plan`). None when no point of it in view does: it
    is covered, out of view, a scroll container inside it would take the swipe, or it is too close to the edge."""
    found: list[_FramePoint] = await target.evaluate(_SWIPE_POINT, delta)
    for candidate in found:
        point = await _in_page(target, candidate)
        if point is not None and await swipe_plan(page, delta, point):
            return point
    return None


async def _in_page(target: Locator | ElementHandle, found: _FramePoint) -> Point | None:
    """`found`, a point of `target` in its frame's viewport, in the page's viewport: carried up through each frame
    above it (`js/frame_scroll_clip.js`). None when a frame above does not show it, or something of the parent
    document covers the frame there (`js/frame_scroll_hit.js`)."""
    element = await target.element_handle() if isinstance(target, Locator) else target
    try:
        frame = await element.owner_frame()
    finally:
        if element is not target:
            with suppress(Error):
                await element.dispose()
    x, y = found["x"], found["y"]
    while frame is not None and frame.parent_frame is not None:
        owner = await frame.frame_element()
        try:
            clip: dict[str, float] | None = await owner.evaluate(_FRAME_SCROLL_CLIP)
            if clip is None:
                return None
            x, y = clip["originX"] + x * clip["scaleX"], clip["originY"] + y * clip["scaleY"]
            if not (clip["left"] <= x < clip["right"] and clip["top"] <= y < clip["bottom"]):
                return None
            if not await owner.evaluate(_FRAME_SCROLL_HIT, {"x": x, "y": y}):
                return None
        finally:
            with suppress(Error):
                await owner.dispose()
        frame = frame.parent_frame
    return (x, y)


async def click_or_tap(page: Page, target: Locator | ElementHandle, timeout_ms: float) -> None:
    """Click `target` (an element of `page`) with the pointer, or tap it on a touch page."""
    if await is_touch_page(page):
        await tap_element(page, target, timeout_ms)
        return
    await target.click(timeout=timeout_ms)
    # the driver moved the pointer onto the element
    notify_pointer_moved(page, None)
