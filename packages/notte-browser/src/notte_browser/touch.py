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
# The share of the viewport a swipe keeps away from each edge
SWIPE_MARGIN = 0.1

_touch_pages: WeakKeyDictionary[Page, bool] = WeakKeyDictionary()
_sessions: WeakKeyDictionary[Page, CDPSession] = WeakKeyDictionary()


class _Rect(TypedDict):
    left: float
    top: float
    width: float
    height: float


class _FramePoint(TypedDict):
    """A point of an element in its frame's viewport, with the element's bounding box there (None when the point is
    in the page's viewport already)."""

    x: float
    y: float
    rect: _Rect | None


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


async def _with_finger_down(page: Page, at: Point, gesture: Callable[[], Awaitable[None]]) -> None:
    """Put a finger down at `at`, run `gesture` (which moves it and waits), then lift it. A gesture cut short (an
    error, a cancellation) ends with a touch cancel: a finger left down would turn the next touch into a second one."""
    await _touch(page, "touchStart", at)
    try:
        await gesture()
    except BaseException:
        with suppress(Exception):
            await asyncio.shield(_touch(page, "touchCancel", None))
        raise
    await _touch(page, "touchEnd", None)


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
    finger the touch slop further than it scrolls, and stays `SWIPE_MARGIN` away from the edges of the viewport: a
    long scroll takes several swipes. Empty when there is no room for a swipe."""
    width, height = await page.evaluate(_VIEWPORT)
    scale = await page.evaluate(_PAGE_SCALE)
    slop = TOUCH_SLOP_DIP / (scale if scale > 0 else 1)
    low, high = height * SWIPE_MARGIN, height * (1 - SWIPE_MARGIN)
    x = width / 2 if at is None else at[0]
    direction = 1 if delta > 0 else -1
    if at is None:
        room = high - low
    else:
        # the finger starts on what it scrolls, and moves toward the edge it goes to
        room = (at[1] - low) if delta > 0 else (high - at[1])
    if room <= slop + 1 or delta == 0:
        return []
    count = math.ceil(abs(delta) / (room - slop))
    travel = abs(delta) / count + slop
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
    """Tap the element (of `page`) once it can be tapped (`js/tap_point.js`): scrolled into view, visible, still, and hit at
    its point rather than something covering it. Raises the driver's timeout when it cannot be within `timeout_ms`,
    as a click does; a tap that started is finished whatever the time."""
    loop = asyncio.get_running_loop()
    deadline = loop.time() + timeout_ms / 1000
    reason = "not found"
    while True:
        left_ms = (deadline - loop.time()) * 1000
        if left_ms <= 0:
            raise DriverTimeoutError(f"Timeout {timeout_ms:.0f}ms exceeded while waiting to tap the element: {reason}")
        try:
            await target.scroll_into_view_if_needed(timeout=max(1.0, left_ms))
            found: _FramePoint | str = await target.evaluate(_TAP_POINT)
            if not isinstance(found, str):
                point = await _in_page(target, found)
                if point is not None:
                    await tap(page, point)
                    return
                found = "hidden"
        except DriverTimeoutError:
            raise
        except Error as error:
            if isinstance(target, ElementHandle):
                raise
            # the locator finds no element for now (a re-render): looked for again
            found = type(error).__name__
        reason = found
        await asyncio.sleep(min(_TAP_RETRY_S, max(0.0, deadline - loop.time())))


async def swipe_point(target: ElementHandle, delta: float) -> Point | None:
    """Where a swipe scrolls the scroll container `target` itself by `delta` (`js/swipe_point.js`), in the page's
    viewport. None when no point of it in view does: it is covered, out of view, or a scroll container inside it
    would take the swipe."""
    found: _FramePoint | None = await target.evaluate(_SWIPE_POINT, delta)
    return None if found is None else await _in_page(target, found)


async def _in_page(target: Locator | ElementHandle, found: _FramePoint) -> Point | None:
    """`found`, a point of `target` in its frame, in the page's viewport: frames are placed (and scaled) where the
    driver's bounding box of the element puts them. None when the element no longer has a box."""
    rect = found["rect"]
    if rect is None:
        return (found["x"], found["y"])
    box = await target.bounding_box()
    if box is None:
        return None
    scale_x = box["width"] / rect["width"] if rect["width"] > 0 else 1
    scale_y = box["height"] / rect["height"] if rect["height"] > 0 else 1
    return (box["x"] + (found["x"] - rect["left"]) * scale_x, box["y"] + (found["y"] - rect["top"]) * scale_y)


async def click_or_tap(page: Page, target: Locator | ElementHandle, timeout_ms: float) -> None:
    """Click `target` (an element of `page`) with the pointer, or tap it on a touch page."""
    if await is_touch_page(page):
        await tap_element(page, target, timeout_ms)
        return
    await target.click(timeout=timeout_ms)
    # the driver moved the pointer onto the element
    notify_pointer_moved(page, None)
