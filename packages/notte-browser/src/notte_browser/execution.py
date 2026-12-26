import asyncio
import re
import time
from collections.abc import Awaitable, Callable, Collection
from contextlib import suppress
from typing import Literal, TypedDict

from notte_core.actions import (
    BaseAction,
    BrowserAction,
    CaptchaSolveAction,
    CheckAction,
    ClickAction,
    CloseTabAction,
    CompletionAction,
    DownloadFileAction,
    EvaluateJsAction,
    FallbackFillAction,
    FillAction,
    FormFillAction,
    GoBackAction,
    GoForwardAction,
    GotoAction,
    GotoNewTabAction,
    HelpAction,
    InteractionAction,
    MouseClickAction,
    MouseDragAction,
    MouseMoveAction,
    MultiFactorFillAction,
    PressKeyAction,
    # ReadFileAction,
    ReloadAction,
    ScrollDownAction,
    ScrollUpAction,
    SelectDropdownOptionAction,
    SwitchTabAction,
    UploadFileAction,
    WaitAction,
    # WriteFileAction,
)
from notte_core.config import config
from notte_core.credentials import PASSWORD as _PASSWORD_PLACEHOLDER
from notte_core.credentials.base import CARD_FIELDS, CredentialField
from notte_core.credentials.types import ValueWithPlaceholder, get_str_value
from notte_core.dom_tree import DomNode, NodeSelectors
from notte_core.errors import (
    ActionExecutionError,
    FileChooserOpenedError,
    NotteBaseError,
    NotteTimeoutError,
    SnapshotProcessingError,
    TextNotKeptError,
)
from notte_core.logging import logger
from notte_core.profiling import profiler
from notte_core.snapshot import BrowserSnapshot
from notte_core.storage import BaseStorage

from notte_browser.action_hooks import (
    Point,
    active_action_hooks,
    notify_pointer_moved,
    run_after_navigation,
    run_before_click,
)
from notte_browser.captcha import solve_captcha
from notte_browser.click_input import ClickInputReporter, click_was_delivered
from notte_browser.dialogs import Dismissal, blocked_by_dialog, dismiss_blocking_dialogs, retries_after_dismissal
from notte_browser.dom.locate import locate_element, selectors_through_shadow_dom
from notte_browser.dom.parsing import parse_dom
from notte_browser.driver import (
    ElementHandle,
    Error,
    FileChooser,
    Frame,
    JSHandle,
    Locator,
    Page,
)
from notte_browser.errors import (
    InvalidLocatorRuntimeError,
    NoHistoryEntryError,
    PlaywrightTimeoutError,
    ScrollActionFailedError,
    capture_playwright_errors,
)
from notte_browser.files import download_file, upload_file
from notte_browser.form_filling import FormFiller
from notte_browser.js import script
from notte_browser.resolution import resolve_selectors
from notte_browser.settle import LONG_GRACE_MS, PageSettle
from notte_browser.touch import click_or_tap, drag, is_touch_page, soft_key_up, swipe, swipe_point, tap, tap_element
from notte_browser.vault import make_form_fill_field_verifiers, verify_form_fill_origin
from notte_browser.window import BrowserWindow

_BLUR_ACTIVE_ELEMENT = script("blur_active_element.js")
_IS_DISABLED = script("is_disabled.js")
# Page-side implementation: js/synthetic_click.js. The click sent from a script when the pointer could not click the
# element (covered, hidden or never still) within its share of the timeout: the events of a click, not `el.click()`
_SYNTHETIC_CLICK = script("synthetic_click.js")
# Page-side implementation: js/in_the_way.js
_IN_THE_WAY = script("in_the_way.js")
# how long the look at what is in the way of a failed action may take (s): it only adds to a failure's message
_IN_THE_WAY_S = 1.0
# how often a disabled control is looked at again
_ENABLED_POLL_S = 0.1
_SELECT_HIDDEN_OPTION = script("select_hidden_option.js")
_PASTE_TEXT = script("paste_text.js")
# Page-side implementation: js/file_input_clicks.js
_FILE_INPUT_CLICKS = script("file_input_clicks.js")
# How long a click waits for the report of its input after the driver returned (s). A page listener that stops
# `pointerdown` before the click's own keeps it from ever coming.
_CLICK_INPUT_REPORT_S = 1.0
# Budget a click keeps for itself after its `before_click` hook (ms), besides the share held for its JS fallback
_CLICK_AFTER_HOOK_MS = 1000
# Page-side implementation: js/click_blocker.js
_CLICK_BLOCKER = script("click_blocker.js")
# A pointer click is tried in slices: the first one alone covers a click that lands once an animation ends; after
# each later one the element is looked at (`_pointer_click`).
_CLICK_FIRST_SLICE_MS = 600
_CLICK_SLICE_MS = 500
# A click falls back to a script click once the element has stayed hidden, covered or out of the viewport the same way
# for this long, while nothing happened on the page for this long: a lasting cover, not a moment's.
_CLICK_BLOCKED_MS = 1000
_CLICK_BLOCKED_IDLE_MS = 500
# A request in flight for this long (s) no longer counts as something happening: the page keeps it open.
_CLICK_BLOCKED_REQUEST_S = 5.0

# how long nothing has happened on the page (ms), None while something is in progress (`PageSettle.idle_ms`)
IdleCheck = Callable[[], Awaitable[float | None]]


class _BlockedState(TypedDict):
    reason: Literal["ok", "hidden", "outside", "covered", "detached"]
    same_ms: float


def text_contains_tabs(text: str) -> bool:
    """
    Determine if a given text has significant indentation patterns.

    Args:
        text (str): The text to analyze

    Returns:
        bool: True if the text has significant indentation patterns, False otherwise
    """
    if not text or text.isspace():
        return False

    # Split into lines and remove empty lines
    lines = [line for line in text.split("\n") if line.strip()]
    if not lines:
        return False

    # Count lines with leading whitespace or tabs
    indented_lines: int = sum(1 for line in lines if line.startswith((" ", "\t")))

    return indented_lines >= 1


def platform_control_key() -> Literal["Meta", "Control"]:
    """
    Returns the platform-specific control key modifier.

    Returns:
        Literal["Meta", "Control"]: "Meta" for macOS (Darwin), "Control" for other platforms
    """
    import platform

    return "Meta" if platform.system() == "Darwin" else "Control"


# Page-side implementation: js/scroll_tracker.js
_SCROLL_TRACKER = script("scroll_tracker.js")

# Page-side implementation: js/scroll_boundary.js
_SCROLL_BOUNDARY = script("scroll_boundary.js")

# Page-side implementation: js/largest_scroller.js
_LARGEST_SCROLLER = script("largest_scroller.js")
_FRAME_SCROLL_CLIP = script("frame_scroll_clip.js")
_FRAME_SCROLL_HIT = script("frame_scroll_hit.js")

# A scroll that has not started `SCROLL_START_MS` after the wheel failed; one that started has ended once its
# position is the same `SCROLL_STABLE_MS` apart (a smooth scroll, a scroll-snap), at most `SCROLL_CAP_MS` after it.
SCROLL_START_MS = 200
SCROLL_STABLE_MS = 50
SCROLL_POLL_MS = 25
SCROLL_CAP_MS = 1_000


async def _scroll_ended(
    read: Callable[[], Awaitable[tuple[bool, list[list[float | None]]]]], *, deadline: float | None = None
) -> bool:
    """Whether a scroll happened, once it has ended or failed to start. `read` returns whether the scroll started,
    and the positions it moves."""
    loop = asyncio.get_running_loop()
    start = loop.time()
    last: list[list[float | None]] | None = None
    stable_since = start
    scrolled = False
    scope = asyncio.timeout_at(deadline if deadline is not None else start + SCROLL_CAP_MS / 1000)
    try:
        async with scope:
            while True:
                scrolled, positions = await read()
                now = loop.time()
                if positions != last:
                    last, stable_since = positions, now
                elapsed_ms = (now - start) * 1000
                if scrolled and (now - stable_since) * 1000 >= SCROLL_STABLE_MS:
                    return True
                if (not scrolled and elapsed_ms >= SCROLL_START_MS) or elapsed_ms >= SCROLL_CAP_MS:
                    return scrolled
                await asyncio.sleep(SCROLL_POLL_MS / 1000)
    except TimeoutError:
        if not scope.expired():
            raise
        return scrolled


def _scroll_context_disappeared(frame: Frame, error: Error) -> bool:
    return frame.is_detached() or any(
        message in str(error).lower()
        for message in (
            "execution context was destroyed",
            "cannot find context with specified id",
            "frame was detached",
        )
    )


# Page-side implementation: js/move_caret_to_end.js
_MOVE_CARET_TO_END = script("move_caret_to_end.js")

# Page-side implementation: js/focus_editing_host.js
_FOCUS_EDITING_HOST = script("focus_editing_host.js")

# Page-side implementation: js/select_contents.js
_SELECT_CONTENTS = script("select_contents.js")

# Page-side implementation: js/select_focused_contents.js
_SELECT_FOCUSED_CONTENTS = script("select_focused_contents.js")

_IS_TEXT_FORM_CONTROL = "(el) => el instanceof HTMLInputElement || el instanceof HTMLTextAreaElement"

# Page-side implementation: js/typed_value.js
_TYPED_VALUE = script("typed_value.js")
# Page-side implementations: js/typed_field.js and js/leave_typed_field.js (`_finish_typing`)
_TYPED_FIELD = script("typed_field.js")
_LEAVE_TYPED_FIELD = script("leave_typed_field.js")
# The characters whose key a fill releases after inserting a text that ends with one: the printable characters of the
# US layout Playwright's keyboard knows. A text that ends with another character (a newline, an accented letter) gets
# no key: its key differs by layout, or acts (Enter).
_KEY_UP_CHARACTERS = frozenset(chr(code) for code in range(0x20, 0x7F))
# The delay between the keys of the typing that follows a fill the field did not keep
_FILL_FALLBACK_KEY_DELAY_MS = 50
# How long the value read after a task is waited for. Chrome can hold back the timers of a hidden tab (up to a
# minute): the value is then read as it is.
_LATE_VALUE_READ_S = 1.0
# The most digits a mask may put before the typed number: a fixed country code ("+1 (415) 555-0123" for "4155550123")
_MASK_PREFIX_DIGITS = 3
# How long the field that replaced the filled one is looked up (it is already on the page: see `_read_back`)
_REPLACED_FIELD_TIMEOUT_MS = 1000
# What a field the page re-rendered keeps, and another field does not share
_FIELD_IDENTITY = (
    "(el) => [el.localName, el.type || '', el.id, el.name || '', el.getAttribute('aria-label') || '',"
    " el.placeholder || '', el.autocomplete || '']"
)
# the parts of `_FIELD_IDENTITY` that name a field (id, name, label, placeholder): one of them must be set to follow it
_NAMING_IDENTITY = (2, 3, 4, 5)

# Page-side implementation: js/find_dropdown_option.js
_FIND_DROPDOWN_OPTION = script("find_dropdown_option.js")


async def _scroll_container_point(window: BrowserWindow, delta: int) -> tuple[float, float] | None:
    """Where to send a wheel that should scroll by `delta`: the center of the visible part of the scroll container with
    the largest visible area that can still move that way (`js/largest_scroller.js`), in the page or one of its frames,
    in page coordinates. None when there is none. Frames are clipped by each parent document's viewport and ancestors."""
    page = window.page
    best: tuple[float, float, float] | None = None
    for frame in page.frames:
        parents: list[tuple[ElementHandle, tuple[float, float], tuple[float, float]]] = []
        try:
            origin, scale = (0.0, 0.0), (1.0, 1.0)
            if frame is page.main_frame:
                clip = None
            else:
                width, height = await page.evaluate("() => [window.innerWidth, window.innerHeight]")
                clip = {"left": 0.0, "top": 0.0, "right": float(width), "bottom": float(height)}
                ancestors: list[Frame] = []
                ancestor = frame
                while ancestor.parent_frame is not None:
                    ancestors.append(ancestor)
                    ancestor = ancestor.parent_frame
                for ancestor in reversed(ancestors):
                    element = await ancestor.frame_element()
                    parents.append((element, origin, scale))
                    visible = await element.evaluate(_FRAME_SCROLL_CLIP)
                    if visible is None:
                        clip["right"] = clip["left"]
                        break
                    for edge in ("left", "top", "right", "bottom"):
                        axis = 0 if edge in ("left", "right") else 1
                        intersect = max if edge in ("left", "top") else min
                        clip[edge] = intersect(clip[edge], origin[axis] + visible[edge] * scale[axis])
                    origin = (origin[0] + visible["originX"] * scale[0], origin[1] + visible["originY"] * scale[1])
                    scale = (scale[0] * visible["scaleX"], scale[1] * visible["scaleY"])
                if clip["right"] <= clip["left"] or clip["bottom"] <= clip["top"]:
                    continue
                # Convert the visible intersection in page coordinates into this frame's coordinates.
                clip = {
                    "left": (clip["left"] - origin[0]) / scale[0],
                    "top": (clip["top"] - origin[1]) / scale[1],
                    "right": (clip["right"] - origin[0]) / scale[0],
                    "bottom": (clip["bottom"] - origin[1]) / scale[1],
                }
            found = await frame.evaluate(_LARGEST_SCROLLER, {"delta": delta, "clip": clip})
            if found is None:
                continue
            candidate = (
                origin[0] + found["x"] * scale[0],
                origin[1] + found["y"] * scale[1],
                found["area"] * scale[0] * scale[1],
            )
            if best is not None and candidate[2] <= best[2]:
                continue
            for element, parent_origin, parent_scale in parents:
                point = {
                    "x": (candidate[0] - parent_origin[0]) / parent_scale[0],
                    "y": (candidate[1] - parent_origin[1]) / parent_scale[1],
                }
                if not await element.evaluate(_FRAME_SCROLL_HIT, point):
                    break
            else:
                best = candidate
        except Error as error:
            if not _scroll_context_disappeared(frame, error):
                raise
            continue
        finally:
            for element, _, _ in parents:
                with suppress(Error):
                    await element.dispose()
    return None if best is None else (best[0], best[1])


# How early before its deadline a Playwright timeout can arrive: the driver's timers count whole milliseconds, and
# one was seen 0.6 ms early on a loaded machine. A step that keeps part of the budget for a fallback times out at
# least a fifth of the action's timeout before the deadline (20 ms for a 100 ms action), and catches its own timeout.
_DRIVER_TIMER_EARLY_S = 0.01


class _ActionBudget:
    """What is left of an action's timeout, as a Playwright `timeout=` (milliseconds, never 0 = infinite)."""

    def __init__(self, deadline: float) -> None:
        self._deadline: float = deadline  # event loop time, in seconds

    def remaining_ms(self, keep_ms: float = 0) -> float:
        """Remaining budget, minus `keep_ms` held back for a later step (e.g. a fallback)."""
        remaining = (self._deadline - asyncio.get_running_loop().time()) * 1000
        return max(1.0, remaining - keep_ms)


async def _clear_focused_field(window: BrowserWindow, locator: Locator, budget: _ActionBudget) -> None:
    """Clear the field that has the focus in the frame of `locator`: select its text, then Backspace."""
    if await is_touch_page(window.page):
        # a phone's keyboard has no select-all shortcut: the text is selected as the field's own menu would
        await locator.evaluate(_SELECT_FOCUSED_CONTENTS, timeout=budget.remaining_ms())
    else:
        await window.page.keyboard.press(key=f"{platform_control_key()}+A")
    await window.short_wait()
    await window.page.keyboard.press(key="Backspace")
    await window.short_wait()


_NON_TEXT_INPUT_TYPES = "'checkbox','radio','button','submit','reset','image','file','hidden','range','color'"
_VERIFIED_READBACK_TIMEOUT_S = 2.0

_FIND_VERIFIED_ELEMENT_JS = f"""function fieldIdentity(el) {{
    return [
        el.localName || (el.tagName ? el.tagName.toLowerCase() : ''),
        el.type || '',
        el.id || '',
        el.getAttribute ? (el.getAttribute('name') || '') : '',
        el.getAttribute ? (el.getAttribute('aria-label') || '') : '',
        el.getAttribute ? (el.getAttribute('placeholder') || '') : '',
        el.getAttribute ? (el.getAttribute('autocomplete') || '') : '',
    ];
}}
function hasNamingIdentity(identity) {{
    return Boolean(identity && (identity[2] || identity[3] || identity[4] || identity[5]));
}}
function sameIdentity(a, b) {{
    return a.length === b.length && a.every((v, i) => v === b[i]);
}}
function findVerifiedElementWithStatus(el, root, identity) {{
    if (el && el.isConnected) {{
        if (!root || el.getRootNode() === root) return {{ el, ambiguous: false, removed: false }};
        return {{ el: null, ambiguous: false, removed: false }};
    }}
    if (!root || typeof root.querySelectorAll !== 'function' || !hasNamingIdentity(identity)) {{
        return {{ el: null, ambiguous: false, removed: true }};
    }}
    const tag = identity[0];
    if (!tag) return {{ el: null, ambiguous: false, removed: true }};
    const matches = [...root.querySelectorAll(tag)].filter(
        (n) => n.isConnected && sameIdentity(fieldIdentity(n), identity)
    );
    if (matches.length === 1) return {{ el: matches[0], ambiguous: false, removed: false }};
    return {{ el: null, ambiguous: matches.length > 1, removed: matches.length === 0 }};
}}
function findVerifiedElement(el, root, identity) {{
    return findVerifiedElementWithStatus(el, root, identity).el;
}}
function readLiveValue(live, isEditable) {{
    if (!live || !live.isConnected) return null;
    return isEditable ? (live.textContent || '') : String(live.value ?? '');
}}
function isElementVisible(node, win) {{
    if (!node || !node.isConnected) return false;
    if (typeof node.checkVisibility === 'function' && !node.checkVisibility({{ checkOpacity: false, checkVisibilityCSS: true }})) {{
        return false;
    }}
    const style = win && typeof win.getComputedStyle === 'function' ? win.getComputedStyle(node) : null;
    if (style && (style.display === 'none' || style.visibility === 'hidden' || style.visibility === 'collapse')) {{
        return false;
    }}
    const rect = node.getBoundingClientRect();
    return rect.width > 0 && rect.height > 0;
}}
function isWritableInRoot(node, doc, root, isTextControl, requireVisible, win) {{
    if (!node || !node.isConnected || node.ownerDocument !== doc || node.getRootNode() !== root) return false;
    if (requireVisible && !isElementVisible(node, win)) return false;
    if (isTextControl) {{
        const tag = node.tagName ? node.tagName.toLowerCase() : '';
        if (tag !== 'input' && tag !== 'textarea') return false;
        if (node.disabled || node.readOnly) return false;
        if (tag === 'input' && [{_NON_TEXT_INPUT_TYPES}].includes(String(node.type || 'text').toLowerCase())) {{
            return false;
        }}
        return true;
    }}
    return Boolean(node.isContentEditable);
}}
function hasActiveFocus(doc, node) {{
    if (!doc || !doc.hasFocus()) return false;
    let active = doc.activeElement;
    while (active && active.shadowRoot && active.shadowRoot.activeElement) {{
        active = active.shadowRoot.activeElement;
    }}
    return active === node;
}}
function keyEventInit(ch, touch) {{
    if (touch) {{
        return {{ key: 'Unidentified', code: '', keyCode: 229, which: 229, bubbles: true, composed: true, cancelable: true }};
    }}
    let keyCode = 0;
    let code = '';
    if (ch && ch.length === 1) {{
        const upper = ch.toUpperCase();
        const cc = upper.charCodeAt(0);
        if (cc >= 65 && cc <= 90) {{
            keyCode = cc;
            code = 'Key' + upper;
        }} else if (cc >= 48 && cc <= 57) {{
            keyCode = cc;
            code = 'Digit' + ch;
        }} else if (ch === ' ') {{
            keyCode = 32;
            code = 'Space';
        }}
    }}
    return {{ key: ch, code, keyCode, which: keyCode, bubbles: true, composed: true, cancelable: true }};
}}"""

_WRITE_VERIFIED_FIELD_JS = f"""(el, args) => {{
    {_FIND_VERIFIED_ELEMENT_JS}
    if (!el.isConnected) return {{ ok: false, expected: null, actual: null, live: null, root: null }};
    const doc = el.ownerDocument;
    const win = doc && doc.defaultView;
    const root = el.getRootNode();
    if (!doc || !root) return {{ ok: false, expected: null, actual: null, live: null, root: null }};
    const identity = fieldIdentity(el);
    const tag = identity[0];
    if (tag === 'input' || tag === 'textarea') {{
        if (!isWritableInRoot(el, doc, root, true, args.requireVisible, win)) {{
            return {{ ok: false, expected: null, actual: null, live: null, root: null }};
        }}
        const proto = tag === 'textarea'
            ? (win && win.HTMLTextAreaElement && win.HTMLTextAreaElement.prototype)
            : (win && win.HTMLInputElement && win.HTMLInputElement.prototype);
        const setter = proto ? Object.getOwnPropertyDescriptor(proto, 'value')?.set : null;
        const next = args.clear ? args.text : String(el.value ?? '') + args.text;
        el.focus();
        if (!isWritableInRoot(el, doc, root, true, args.requireVisible, win) || !hasActiveFocus(doc, el)) {{
            return {{ ok: false, expected: null, actual: null, live: null, root: null }};
        }}
        if (setter) setter.call(el, next);
        else el.value = next;
        el.dispatchEvent(new InputEvent('input', {{ bubbles: true, composed: true, data: args.text, inputType: 'insertText' }}));
        const live = findVerifiedElement(el, root, identity);
        return {{
            ok: true,
            expected: next,
            actual: readLiveValue(live, false),
            live,
            doc,
            root,
            identity,
            isEditable: false,
        }};
    }}
    if (el.isContentEditable) {{
        if (!isWritableInRoot(el, doc, root, false, args.requireVisible, win)) {{
            return {{ ok: false, expected: null, actual: null, live: null, root: null }};
        }}
        const next = args.clear ? args.text : (el.textContent || '') + args.text;
        el.focus();
        if (!isWritableInRoot(el, doc, root, false, args.requireVisible, win) || !hasActiveFocus(doc, el)) {{
            return {{ ok: false, expected: null, actual: null, live: null, root: null }};
        }}
        el.textContent = next;
        el.dispatchEvent(new InputEvent('input', {{ bubbles: true, composed: true, data: args.text, inputType: 'insertText' }}));
        const live = findVerifiedElement(el, root, identity);
        return {{
            ok: true,
            expected: next,
            actual: readLiveValue(live, true),
            live,
            doc,
            root,
            identity,
            isEditable: true,
        }};
    }}
    return {{ ok: false, expected: null, actual: null, live: null, root: null }};
}}"""

_READ_VERIFIED_WRITE_RESULT_JS = f"""(r) => {{
    {_FIND_VERIFIED_ELEMENT_JS}
    if (!r || !r.root) return null;
    const live = findVerifiedElement(r.live, r.root, r.identity);
    r.live = live;
    return readLiveValue(live, r.isEditable);
}}"""

_CLEAR_VERIFIED_FOR_RETYPE_JS = f"""(r, args) => {{
    {_FIND_VERIFIED_ELEMENT_JS}
    if (!r || !r.root || !r.doc) return {{ ok: false, reason: 'detached' }};
    const doc = r.doc;
    const win = doc.defaultView;
    const live = findVerifiedElement(r.live, r.root, r.identity);
    if (!live) return {{ ok: false, reason: 'detached' }};
    r.live = live;
    if (!isElementVisible(live, win)) return {{ ok: false, reason: 'not_visible' }};
    const tag = live.tagName ? live.tagName.toLowerCase() : '';
    const isTextControl = tag === 'input' || tag === 'textarea';
    if (!isWritableInRoot(live, doc, r.root, isTextControl, args.requireVisible, win)) {{
        return {{ ok: false, reason: 'unsupported' }};
    }}
    live.focus();
    if (!isWritableInRoot(live, doc, r.root, isTextControl, args.requireVisible, win)) {{
        return {{ ok: false, reason: args.requireVisible && !isElementVisible(live, win) ? 'not_visible' : 'unsupported' }};
    }}
    if (!hasActiveFocus(doc, live)) return {{ ok: false, reason: 'unfocused' }};
    if (isTextControl) {{
        const proto = tag === 'textarea'
            ? (win && win.HTMLTextAreaElement && win.HTMLTextAreaElement.prototype)
            : (win && win.HTMLInputElement && win.HTMLInputElement.prototype);
        const setter = proto ? Object.getOwnPropertyDescriptor(proto, 'value')?.set : null;
        if (setter) setter.call(live, '');
        else live.value = '';
        live.dispatchEvent(new InputEvent('input', {{ bubbles: true, composed: true, data: null, inputType: 'deleteContentBackward' }}));
    }} else {{
        live.textContent = '';
        live.dispatchEvent(new InputEvent('input', {{ bubbles: true, composed: true, data: null, inputType: 'deleteContentBackward' }}));
    }}
    r.live = findVerifiedElement(live, r.root, r.identity);
    return {{ ok: Boolean(r.live), reason: r.live ? '' : 'detached' }};
}}"""

_RETYPE_VERIFIED_CHAR_JS = f"""(r, args) => {{
    {_FIND_VERIFIED_ELEMENT_JS}
    if (!r || !r.root || !r.doc) return false;
    const doc = r.doc;
    const win = doc.defaultView;
    const live = findVerifiedElement(r.live, r.root, r.identity);
    if (!live) return false;
    r.live = live;
    const tag = live.tagName ? live.tagName.toLowerCase() : '';
    const isTextControl = tag === 'input' || tag === 'textarea';
    const isEditable = !isTextControl && Boolean(live.isContentEditable);
    if (!isTextControl && !isEditable) return false;
    if (!isWritableInRoot(live, doc, r.root, isTextControl, args.requireVisible, win)) return false;
    if (!hasActiveFocus(doc, live)) return false;
    const notCanceled = live.dispatchEvent(new KeyboardEvent('keydown', keyEventInit(args.ch, false)));
    if (notCanceled) {{
        if (!isWritableInRoot(live, doc, r.root, isTextControl, args.requireVisible, win)) return false;
        if (!hasActiveFocus(doc, live)) return false;
        if (isTextControl) {{
            const proto = tag === 'textarea'
                ? (win && win.HTMLTextAreaElement && win.HTMLTextAreaElement.prototype)
                : (win && win.HTMLInputElement && win.HTMLInputElement.prototype);
            const setter = proto ? Object.getOwnPropertyDescriptor(proto, 'value')?.set : null;
            const next = String(live.value ?? '') + args.ch;
            if (setter) setter.call(live, next);
            else live.value = next;
        }} else {{
            live.textContent = (live.textContent || '') + args.ch;
        }}
        live.dispatchEvent(new InputEvent('input', {{ bubbles: true, composed: true, data: args.ch, inputType: 'insertText' }}));
    }}
    const liveAfterInput = findVerifiedElement(live, r.root, r.identity);
    if (liveAfterInput && liveAfterInput.isConnected) {{
        liveAfterInput.dispatchEvent(new KeyboardEvent('keyup', keyEventInit(args.ch, args.touch)));
    }}
    r.live = findVerifiedElement(liveAfterInput || live, r.root, r.identity);
    return true;
}}"""

_FINISH_VERIFIED_TYPING_JS = f"""(r, args) => {{
    {_FIND_VERIFIED_ELEMENT_JS}
    const getTypedState = {_TYPED_FIELD};
    const leaveTypedField = {_LEAVE_TYPED_FIELD};
    if (!r || !r.root) return;
    let current = findVerifiedElement(r.live, r.root, r.identity);
    if (!current) {{
        r.live = null;
        return;
    }}
    r.live = current;
    let state = getTypedState(current);
    if (!state.typed) {{
        if (state.connected && !state.suggests) {{
            current.dispatchEvent(new Event('change', {{ bubbles: true }}));
            r.live = findVerifiedElement(current, r.root, r.identity);
        }}
        return;
    }}
    if (!state.focused) return;
    if (args.key !== null) {{
        const beforeKeyup = current;
        current.dispatchEvent(new KeyboardEvent('keyup', keyEventInit(args.key, args.touch)));
        current = findVerifiedElement(current, r.root, r.identity);
        if (!current) {{
            r.live = null;
            return;
        }}
        const replacedOnKeyup = current !== beforeKeyup;
        r.live = current;
        state = getTypedState(current);
        if (!state.connected) return;
        if (!replacedOnKeyup && !state.focused) return;
    }}
    if (state.suggests) return;
    current.dispatchEvent(new Event('change', {{ bubbles: true }}));
    current = findVerifiedElement(current, r.root, r.identity);
    if (!current) {{
        r.live = null;
        return;
    }}
    r.live = current;
    leaveTypedField(current);
    r.live = findVerifiedElement(current, r.root, r.identity);
}}"""

_INIT_VERIFIED_TYPING_STATE_JS = f"""(el) => {{
    {_FIND_VERIFIED_ELEMENT_JS}
    if (!el.isConnected) return null;
    const doc = el.ownerDocument;
    const win = doc && doc.defaultView;
    const root = el.getRootNode();
    if (!doc || !win || !root) return null;
    const identity = fieldIdentity(el);
    const tag = identity[0];
    const isEditable = !(tag === 'input' || tag === 'textarea') && Boolean(el.isContentEditable);
    const initialValue = (tag === 'input' || tag === 'textarea')
        ? String(el.value ?? '')
        : (isEditable ? (el.textContent || '') : '');
    return {{
        el,
        doc,
        root,
        identity,
        isEditable,
        initialValue,
        stayedOnInitial: true,
        lastTarget: el,
        lastRoot: root,
        lastIdentity: identity,
        lastIsEditable: isEditable,
        touched: [],
    }};
}}"""

_TYPE_VERIFIED_CHAR_JS = f"""(state, args) => {{
    {_FIND_VERIFIED_ELEMENT_JS}
    // A box of the same split control as the checked one: an input of the same type in the same form (or the same
    // parent outside a form), each box limited by `maxlength`, the checked box too short for the whole value, and the
    // box marked as part of the same control: the same autocomplete token or a card hint in its own attributes. Any
    // other field (a postcode, a PIN next to the boxes) is not followed: the fill stops with an error instead.
    function isSplitSibling(ref, el, total) {{
        if (!ref || !el || ref.localName !== 'input' || el.localName !== 'input') return false;
        if (String(ref.type || 'text').toLowerCase() !== String(el.type || 'text').toLowerCase()) return false;
        if (!(ref.maxLength > 0 && ref.maxLength < total && el.maxLength > 0)) return false;
        if (ref.form !== el.form) return false;
        if (ref.form === null && ref.parentElement !== el.parentElement) return false;
        const attr = (node, name) => String(node.getAttribute(name) || '').trim().toLowerCase();
        const autocomplete = attr(el, 'autocomplete');
        if (autocomplete && autocomplete !== 'off' && autocomplete === attr(ref, 'autocomplete')) return true;
        const hints = ['id', 'name', 'autocomplete', 'aria-label', 'placeholder'].map((name) => attr(el, name)).join(' ');
        return /(^|[^a-z])(cc|ccnum|ccnumber|pan)([^a-z]|$)|card/.test(hints);
    }}
    if (!state || !state.doc || !state.doc.defaultView) {{
        return {{ ok: false, expected: null, actual: null, stayedOnInitial: true, wrote: false, ambiguous: false }};
    }}
    const doc = state.doc;
    const win = doc.defaultView;
    const liveEl = findVerifiedElement(state.el, state.root, state.identity);
    if (!liveEl) {{
        return {{ ok: false, expected: null, actual: null, stayedOnInitial: state.stayedOnInitial, wrote: false, ambiguous: false }};
    }}
    state.el = liveEl;
    if (args.index === 0) {{
        liveEl.focus();
    }}
    if (!doc.hasFocus()) {{
        return {{ ok: false, expected: null, actual: null, stayedOnInitial: state.stayedOnInitial, wrote: false, ambiguous: false }};
    }}
    let active = doc.activeElement;
    while (active && active.shadowRoot && active.shadowRoot.activeElement) {{
        active = active.shadowRoot.activeElement;
    }}
    if (!active) {{
        return {{ ok: false, expected: null, actual: null, stayedOnInitial: state.stayedOnInitial, wrote: false, ambiguous: false }};
    }}
    let target = liveEl;
    if (active === liveEl) {{
        target = liveEl;
    }} else if (args.index > 0 && args.allowSameDoc) {{
        const activeTag = active.tagName ? active.tagName.toLowerCase() : '';
        if (activeTag === 'iframe' || activeTag === 'frame') {{
            return {{ ok: false, expected: null, actual: null, stayedOnInitial: state.stayedOnInitial, wrote: false, ambiguous: false }};
        }}
        if (activeTag !== 'input' && activeTag !== 'textarea' && !active.isContentEditable) {{
            return {{ ok: false, expected: null, actual: null, stayedOnInitial: state.stayedOnInitial, wrote: false, ambiguous: false }};
        }}
        if (args.splitBoxesOnly && !isSplitSibling(liveEl, active, args.total)) {{
            return {{ ok: false, expected: null, actual: null, stayedOnInitial: state.stayedOnInitial, wrote: false, ambiguous: false }};
        }}
        target = active;
        state.stayedOnInitial = false;
    }} else {{
        return {{ ok: false, expected: null, actual: null, stayedOnInitial: state.stayedOnInitial, wrote: false, ambiguous: false }};
    }}
    // Leaving a box of a split card control commits it, as a person's blur would: `change` on the box just filled.
    const previous = state.lastTarget;
    if (
        args.splitBoxesOnly && previous && previous !== target && previous.isConnected
        && state.touched.some((b) => b.el === previous)
    ) {{
        previous.dispatchEvent(new Event('change', {{ bubbles: true }}));
        if (!hasActiveFocus(doc, target)) {{
            return {{ ok: false, expected: null, actual: null, stayedOnInitial: state.stayedOnInitial, wrote: false, ambiguous: false }};
        }}
    }}
    const startedOnInitial = target === liveEl;
    const targetRoot = startedOnInitial ? state.root : target.getRootNode();
    const targetIdentity = startedOnInitial ? state.identity : fieldIdentity(target);
    let tag = targetIdentity[0];
    let isTextControl = tag === 'input' || tag === 'textarea';
    let isEditable = !isTextControl && Boolean(target.isContentEditable);
    if (!isTextControl && !isEditable) {{
        return {{ ok: false, expected: null, actual: null, stayedOnInitial: state.stayedOnInitial, wrote: false, ambiguous: false }};
    }}
    let touchedEntry = state.touched.find((b) => b.el === target);
    if (!touchedEntry && hasNamingIdentity(targetIdentity)) {{
        const detachedMatches = state.touched.filter(
            (b) => (!b.el || !b.el.isConnected) && b.root === targetRoot && sameIdentity(b.identity, targetIdentity)
        );
        if (detachedMatches.length === 1 && targetRoot && typeof targetRoot.querySelectorAll === 'function' && tag) {{
            const liveMatches = [...targetRoot.querySelectorAll(tag)].filter(
                (n) => n.isConnected && sameIdentity(fieldIdentity(n), targetIdentity)
            );
            if (liveMatches.length === 1 && liveMatches[0] === target) {{
                touchedEntry = detachedMatches[0];
            }}
        }}
    }}
    const expectedForBox = touchedEntry
        ? (touchedEntry.expected + args.ch)
        : ((startedOnInitial && args.index === 0) ? ((args.clear ? '' : state.initialValue) + args.ch) : args.ch);
    if (!isWritableInRoot(target, doc, targetRoot, isTextControl, false, win) || !hasActiveFocus(doc, target)) {{
        return {{ ok: false, expected: null, actual: null, stayedOnInitial: state.stayedOnInitial, wrote: false, ambiguous: false, removed: false }};
    }}
    let currentVal = isTextControl ? String(target.value ?? '') : (target.textContent || '');
    // A box entered for the first time is replaced by the first accepted character, as `expectedForBox` assumes: every
    // box of a split card control, or a box that selected its whole content on focus. A rejected key leaves it intact.
    let replaceOnWrite = false;
    if (!touchedEntry && !startedOnInitial && isTextControl && currentVal.length > 0) {{
        let wholeSelected = false;
        try {{
            wholeSelected = target.selectionStart === 0 && target.selectionEnd === currentVal.length;
        }} catch (e) {{
            wholeSelected = false;
        }}
        replaceOnWrite = Boolean(args.splitBoxesOnly) || wholeSelected;
    }}
    if (args.index === 0 && args.clear && currentVal.length > 0) {{
        if (!isWritableInRoot(target, doc, targetRoot, isTextControl, false, win) || !hasActiveFocus(doc, target)) {{
            return {{ ok: false, expected: null, actual: null, stayedOnInitial: state.stayedOnInitial, wrote: false, ambiguous: false, removed: false }};
        }}
        if (isTextControl) {{
            const proto = tag === 'textarea'
                ? (win.HTMLTextAreaElement && win.HTMLTextAreaElement.prototype)
                : (win.HTMLInputElement && win.HTMLInputElement.prototype);
            const setter = proto ? Object.getOwnPropertyDescriptor(proto, 'value')?.set : null;
            if (setter) setter.call(target, '');
            else target.value = '';
        }} else {{
            target.textContent = '';
        }}
        target.dispatchEvent(new InputEvent('input', {{ bubbles: true, composed: true, data: null, inputType: 'deleteContentBackward' }}));
        const liveAfterClear = findVerifiedElement(target, targetRoot, targetIdentity);
        if (!liveAfterClear) {{
            return {{ ok: false, expected: null, actual: null, stayedOnInitial: state.stayedOnInitial, wrote: false, ambiguous: false, removed: false }};
        }}
        if (startedOnInitial) {{
            state.el = liveAfterClear;
        }}
        target = liveAfterClear;
        tag = target.tagName ? target.tagName.toLowerCase() : '';
        isTextControl = tag === 'input' || tag === 'textarea';
        isEditable = !isTextControl && Boolean(target.isContentEditable);
        if (!isTextControl && !isEditable) {{
            return {{ ok: false, expected: null, actual: null, stayedOnInitial: state.stayedOnInitial, wrote: false, ambiguous: false, removed: false }};
        }}
        if (!isWritableInRoot(target, doc, targetRoot, isTextControl, false, win) || !hasActiveFocus(doc, target)) {{
            return {{ ok: false, expected: null, actual: null, stayedOnInitial: state.stayedOnInitial, wrote: false, ambiguous: false, removed: false }};
        }}
    }}
    if (!isWritableInRoot(target, doc, targetRoot, isTextControl, false, win) || !hasActiveFocus(doc, target)) {{
        return {{ ok: false, expected: null, actual: null, stayedOnInitial: state.stayedOnInitial, wrote: false, ambiguous: false, removed: false }};
    }}
    const notCanceled = target.dispatchEvent(new KeyboardEvent('keydown', keyEventInit(args.ch, false)));
    let wrote = false;
    if (notCanceled) {{
        if (!isWritableInRoot(target, doc, targetRoot, isTextControl, false, win) || !hasActiveFocus(doc, target)) {{
            return {{ ok: false, expected: null, actual: null, stayedOnInitial: state.stayedOnInitial, wrote: false, ambiguous: false, removed: false }};
        }}
        if (isTextControl) {{
            const proto = tag === 'textarea'
                ? (win.HTMLTextAreaElement && win.HTMLTextAreaElement.prototype)
                : (win.HTMLInputElement && win.HTMLInputElement.prototype);
            const setter = proto ? Object.getOwnPropertyDescriptor(proto, 'value')?.set : null;
            const nextVal = (replaceOnWrite ? '' : String(target.value ?? '')) + args.ch;
            if (setter) setter.call(target, nextVal);
            else target.value = nextVal;
        }} else {{
            target.textContent = (target.textContent || '') + args.ch;
        }}
        wrote = true;
        target.dispatchEvent(new InputEvent('input', {{ bubbles: true, composed: true, data: args.ch, inputType: 'insertText' }}));
    }}
    const liveAfterInput = findVerifiedElement(target, targetRoot, targetIdentity);
    let lastKnown = liveAfterInput || target;
    if (liveAfterInput && liveAfterInput.isConnected) {{
        liveAfterInput.dispatchEvent(new KeyboardEvent('keyup', keyEventInit(args.ch, args.touch)));
    }}
    const liveAfterKeyup = findVerifiedElement(lastKnown, targetRoot, targetIdentity);
    if (liveAfterKeyup) lastKnown = liveAfterKeyup;
    if (args.isLast && liveAfterKeyup && liveAfterKeyup.isConnected) {{
        liveAfterKeyup.dispatchEvent(new Event('change', {{ bubbles: true }}));
    }}
    const finalStatus = findVerifiedElementWithStatus(lastKnown, targetRoot, targetIdentity);
    const finalLive = finalStatus.el;
    if (finalLive) lastKnown = finalLive;
    if (startedOnInitial) {{
        state.el = lastKnown;
    }}
    state.lastTarget = lastKnown;
    state.lastRoot = targetRoot;
    state.lastIdentity = targetIdentity;
    state.lastIsEditable = isEditable;
    if (touchedEntry) {{
        touchedEntry.el = lastKnown;
        touchedEntry.expected = expectedForBox;
    }} else {{
        state.touched.push({{
            el: lastKnown,
            root: targetRoot,
            identity: targetIdentity,
            isEditable,
            expected: expectedForBox,
        }});
    }}
    return {{
        ok: true,
        expected: expectedForBox,
        actual: readLiveValue(finalLive, isEditable),
        stayedOnInitial: state.stayedOnInitial,
        wrote,
        ambiguous: finalStatus.ambiguous,
        removed: finalStatus.removed,
    }};
}}"""

_READ_VERIFIED_TYPING_STATE_JS = f"""(state) => {{
    {_FIND_VERIFIED_ELEMENT_JS}
    if (!state || !state.lastRoot) return {{ actual: null, ambiguous: false, removed: true, stayedOnInitial: true, boxes: [] }};
    if (!state.stayedOnInitial && Array.isArray(state.touched) && state.touched.length > 0) {{
        const boxes = state.touched.map((b) => {{
            const status = findVerifiedElementWithStatus(b.el, b.root, b.identity);
            return {{
                expected: b.expected,
                actual: readLiveValue(status.el, b.isEditable),
                ambiguous: status.ambiguous,
                removed: status.removed,
            }};
        }});
        const lastBox = boxes[boxes.length - 1];
        return {{
            actual: lastBox ? lastBox.actual : null,
            ambiguous: lastBox ? lastBox.ambiguous : false,
            removed: lastBox ? lastBox.removed : true,
            stayedOnInitial: false,
            boxes,
        }};
    }}
    const status = findVerifiedElementWithStatus(state.el, state.root, state.identity);
    return {{
        actual: readLiveValue(status.el, state.isEditable),
        ambiguous: status.ambiguous,
        removed: status.removed,
        stayedOnInitial: true,
        boxes: [],
    }};
}}"""


def _mfa_value_kept(expected: str, actual: str) -> bool:
    """Whether an MFA/OTP field holds `expected`: exact match or equal alphanumerics (ignoring separators), never allowing extra prefix or suffix digits."""
    if actual == expected:
        return True
    expected_alnum = _alphanumerics(expected)
    actual_alnum = _alphanumerics(actual)
    return len(expected_alnum) > 0 and actual_alnum == expected_alnum


def _verified_value_kept(expected: str, actual: str, *, exact: bool, mfa: bool = False) -> bool:
    if exact:
        return actual == expected
    if mfa:
        return _mfa_value_kept(expected, actual)
    return _field_keeps(expected, actual)


def _is_navigation_error(window: BrowserWindow, start_url: str, exc: Error) -> bool:
    msg = str(exc)
    return (
        window.page.url != start_url
        or "Execution context was destroyed" in msg
        or "Cannot find context with specified id" in msg
        or "Frame was detached" in msg
    )


async def _read_verified_write_result(
    window: BrowserWindow,
    write_handle: JSHandle,
    *,
    start_url: str,
    yield_timer: bool = False,
) -> tuple[bool, str | None]:
    """Read back the verified write result with a bounded deadline.

    Returns `(navigated, actual)`. Only treats confirmed navigation as `(True, None)`.
    """
    if yield_timer:
        await asyncio.sleep(0.01)
    try:
        async with asyncio.timeout(_VERIFIED_READBACK_TIMEOUT_S):
            actual: str | None = await write_handle.evaluate(_READ_VERIFIED_WRITE_RESULT_JS)
        return False, actual
    except TimeoutError as exc:
        raise ActionExecutionError(
            "fill", window.page.url, reason="Timed out verifying field value after typing"
        ) from exc
    except Error as exc:
        if _is_navigation_error(window, start_url, exc):
            return True, None
        raise ActionExecutionError("fill", window.page.url, reason="Failed to verify field value after typing") from exc


async def _finish_verified_typing(
    window: BrowserWindow,
    write_handle: JSHandle,
    text: str,
    *,
    start_url: str,
    last_key: bool,
) -> bool:
    """Dispatch the final keyup, change, and blur events inside the verified document, following replacements.

    Returns `True` if the page navigated while finishing typing, `False` otherwise.
    """
    key: str | None = text[-1] if (last_key and text[-1:] in _KEY_UP_CHARACTERS) else None
    try:
        async with asyncio.timeout(_VERIFIED_READBACK_TIMEOUT_S):
            touch = await is_touch_page(window.page)
            await write_handle.evaluate(_FINISH_VERIFIED_TYPING_JS, {"key": key, "touch": touch})
        return False
    except TimeoutError as exc:
        raise ActionExecutionError(
            "fill", window.page.url, reason="Timed out finishing typing events on verified field"
        ) from exc
    except Error as exc:
        if _is_navigation_error(window, start_url, exc):
            return True
        raise ActionExecutionError(
            "fill", window.page.url, reason="Failed finishing typing events on verified field"
        ) from exc


async def _retype_verified_field(
    window: BrowserWindow,
    write_handle: JSHandle,
    text: str,
    *,
    start_url: str,
    exact: bool,
    require_visible: bool,
) -> bool:
    """Retry typing `text` key by key inside the verified document when a masked input rejects bulk replacement.

    Returns `True` if the page navigated during or after typing, `False` if the value was verified in place.
    """
    logger.info("The field did not keep the filled text: typing it key by key")
    touch = await is_touch_page(window.page)
    try:
        cleared: dict[str, bool | str] = await write_handle.evaluate(
            _CLEAR_VERIFIED_FOR_RETYPE_JS, {"requireVisible": require_visible}
        )
    except Error as exc:
        raise ActionExecutionError(
            "fill", window.page.url, reason="Target element detached or its document navigated before typing"
        ) from exc
    if not cleared.get("ok"):
        reason = (
            "The field is not visible"
            if cleared.get("reason") == "not_visible"
            else "Target element lost focus or detached before typing"
        )
        raise ActionExecutionError("fill", window.page.url, reason=reason)
    for ch in text:
        try:
            typed_ok: bool = await write_handle.evaluate(
                _RETYPE_VERIFIED_CHAR_JS, {"ch": ch, "touch": touch, "requireVisible": require_visible}
            )
        except Error as exc:
            raise ActionExecutionError(
                "fill", window.page.url, reason="Target element detached or its document navigated before typing"
            ) from exc
        if not typed_ok:
            raise ActionExecutionError(
                "fill", window.page.url, reason="Target element lost focus or detached before typing"
            )
        await window.page.wait_for_timeout(_FILL_FALLBACK_KEY_DELAY_MS)
    navigated, retype_actual = await _read_verified_write_result(
        window, write_handle, start_url=start_url, yield_timer=True
    )
    if navigated:
        return True
    if retype_actual is None or not _verified_value_kept(text, retype_actual, exact=exact):
        raise _not_kept(window, retype_actual or "")
    return False


async def _write_verified_field(
    window: BrowserWindow,
    field: ElementHandle,
    text: str,
    *,
    clear: bool,
    exact: bool = False,
    require_visible: bool = False,
) -> None:
    """Write `text` directly inside `field`'s verified document without touching page keyboard focus."""
    start_url = window.page.url
    try:
        write_handle = await field.evaluate_handle(
            _WRITE_VERIFIED_FIELD_JS, {"text": text, "clear": clear, "requireVisible": require_visible}
        )
    except Error as exc:
        raise ActionExecutionError(
            "fill", window.page.url, reason="Target element detached or its document navigated before typing"
        ) from exc
    try:
        try:
            async with asyncio.timeout(_VERIFIED_READBACK_TIMEOUT_S):
                meta: dict[str, bool | str | None] = await write_handle.evaluate(
                    "(r) => ({ ok: r.ok, expected: r.expected, actual: r.actual })"
                )
        except TimeoutError as exc:
            raise ActionExecutionError(
                "fill", window.page.url, reason="Timed out verifying field value after typing"
            ) from exc
        except Error as exc:
            if _is_navigation_error(window, start_url, exc):
                return
            raise ActionExecutionError(
                "fill", window.page.url, reason="Failed to verify field value after typing"
            ) from exc
        if not meta.get("ok"):
            raise ActionExecutionError(
                "fill", window.page.url, reason="Target element cannot take input in its verified document"
            )
        expected = meta.get("expected")
        raw_actual = meta.get("actual")
        actual: str | None = raw_actual if isinstance(raw_actual, str) else None
        if isinstance(expected, str):
            navigated, settled_actual = await _read_verified_write_result(
                window, write_handle, start_url=start_url, yield_timer=True
            )
            if navigated:
                return
            actual = settled_actual
        retyped = False
        if isinstance(expected, str) and (actual is None or not _verified_value_kept(expected, actual, exact=exact)):
            if clear and len(text) > 0 and "\t" not in text and actual is not None:
                if await _retype_verified_field(
                    window, write_handle, text, start_url=start_url, exact=exact, require_visible=require_visible
                ):
                    return
                retyped = True
            else:
                raise _not_kept(window, actual or "")

        if await _finish_verified_typing(window, write_handle, text, start_url=start_url, last_key=not retyped):
            return

        if isinstance(expected, str):
            navigated, post_actual = await _read_verified_write_result(
                window, write_handle, start_url=start_url, yield_timer=False
            )
            if navigated:
                return
            if post_actual is None or not _verified_value_kept(expected, post_actual, exact=exact):
                raise _not_kept(window, post_actual or "")
    finally:
        with suppress(Error):
            await write_handle.dispose()


async def _type_verified_field_chars(
    window: BrowserWindow,
    field: ElementHandle,
    text: str,
    *,
    clear: bool,
    delay_ms: float,
    allow_same_document_input: bool,
    exact: bool = False,
    mfa: bool = False,
    settle: bool = False,
    allow_removal_on_last: bool = False,
    split_boxes_only: bool = False,
) -> None:
    """Atomically verify focus/document and write each character inside `field`'s verified document.

    With `allow_same_document_input`, the characters follow the focus to another field of the verified document;
    `split_boxes_only` limits that to the other boxes of a split control the verified field belongs to.
    """
    if len(text) == 0:
        if clear:
            await _write_verified_field(window, field, "", clear=True, exact=exact)
        if settle:
            await window.short_wait()
        return
    start_url = window.page.url
    touch = await is_touch_page(window.page)
    try:
        state_handle = await field.evaluate_handle(_INIT_VERIFIED_TYPING_STATE_JS)
    except Error as exc:
        raise ActionExecutionError(
            "fill", window.page.url, reason="Target element detached or its document navigated before typing"
        ) from exc
    try:
        initial_value: str | None = await state_handle.evaluate("(s) => (s ? s.initialValue : null)")
        if initial_value is None:
            raise ActionExecutionError(
                "fill", window.page.url, reason="Target element detached or its document navigated before typing"
            )
        prefix = "" if clear else initial_value
        last_expected = ""
        last_wrote = False
        last_index = len(text) - 1
        for index, ch in enumerate(text):
            is_last = index == last_index
            try:
                result: dict[str, bool | str | None] = await state_handle.evaluate(
                    _TYPE_VERIFIED_CHAR_JS,
                    {
                        "ch": ch,
                        "index": index,
                        "clear": clear,
                        "allowSameDoc": allow_same_document_input,
                        "splitBoxesOnly": split_boxes_only,
                        "total": len(text),
                        "isLast": is_last,
                        "touch": touch,
                    },
                )
            except Error as exc:
                raise ActionExecutionError(
                    "fill", window.page.url, reason="Target element detached or its document navigated before typing"
                ) from exc
            if not result.get("ok"):
                raise ActionExecutionError(
                    "fill", window.page.url, reason="Target element lost focus or detached before typing"
                )
            stayed_on_initial = bool(result.get("stayedOnInitial"))
            wrote = bool(result.get("wrote"))
            ambiguous = bool(result.get("ambiguous"))
            removed = bool(result.get("removed"))
            last_wrote = wrote
            expected = (prefix + text[: index + 1]) if stayed_on_initial else result.get("expected")
            actual = result.get("actual")
            if isinstance(expected, str):
                last_expected = expected
            if isinstance(expected, str):
                if actual is None:
                    if not (allow_removal_on_last and is_last and wrote and removed and not ambiguous):
                        raise _not_kept(window, "")
                elif not isinstance(actual, str) or not _verified_value_kept(expected, actual, exact=exact, mfa=mfa):
                    raise _not_kept(window, actual if isinstance(actual, str) else "")
            if delay_ms > 0:
                await window.page.wait_for_timeout(delay_ms)
        if settle:
            await window.short_wait()
        try:
            async with asyncio.timeout(_VERIFIED_READBACK_TIMEOUT_S):
                settled: dict[
                    str, bool | str | list[dict[str, bool | str | None]] | None
                ] = await state_handle.evaluate(_READ_VERIFIED_TYPING_STATE_JS)
        except TimeoutError as exc:
            raise ActionExecutionError(
                "fill", window.page.url, reason="Timed out verifying field value after typing"
            ) from exc
        except Error as exc:
            if _is_navigation_error(window, start_url, exc):
                return
            raise ActionExecutionError(
                "fill", window.page.url, reason="Failed to verify field value after typing"
            ) from exc
        stayed_on_initial = bool(settled.get("stayedOnInitial"))
        boxes = settled.get("boxes")
        if not stayed_on_initial and isinstance(boxes, list) and len(boxes) > 0:
            if (
                allow_removal_on_last
                and last_wrote
                and all(
                    box.get("actual") is None and bool(box.get("removed")) and not bool(box.get("ambiguous"))
                    for box in boxes
                )
            ):
                return
            for box in boxes:
                box_expected = box.get("expected")
                box_actual = box.get("actual")
                if not isinstance(box_actual, str):
                    raise _not_kept(window, "")
                if isinstance(box_expected, str) and not _verified_value_kept(
                    box_expected, box_actual, exact=exact, mfa=mfa
                ):
                    raise _not_kept(window, box_actual)
            return
        settled_actual = settled.get("actual")
        settled_ambiguous = bool(settled.get("ambiguous"))
        settled_removed = bool(settled.get("removed"))
        if settled_actual is None:
            if allow_removal_on_last and last_wrote and settled_removed and not settled_ambiguous:
                return
            raise _not_kept(window, "")
        settled_expected = (prefix + text) if stayed_on_initial else last_expected
        if not isinstance(settled_actual, str) or not _verified_value_kept(
            settled_expected, settled_actual, exact=exact, mfa=mfa
        ):
            raise _not_kept(window, settled_actual if isinstance(settled_actual, str) else "")
    finally:
        with suppress(Error):
            await state_handle.dispose()


async def _select_custom_dropdown_option(
    window: BrowserWindow,
    page: Page,
    target: Locator | ElementHandle,
    value: str,
    budget: _ActionBudget,
    *,
    quote: bool = True,
) -> None:
    """Open a non-`<select>` dropdown and click the option matching `value`."""
    try:
        await click_or_tap(page, target, budget.remaining_ms())
    except Exception as e:
        raise ActionExecutionError("select_dropdown", window.page.url, reason="Invalid selector") from e
    # The options may render a little after the click (animation, lazy list).
    deadline = asyncio.get_running_loop().time() + min(budget.remaining_ms(), 2000) / 1000
    while True:
        if isinstance(target, ElementHandle):
            handle = await target.evaluate_handle(_FIND_DROPDOWN_OPTION, value)
        else:
            handle = await target.evaluate_handle(_FIND_DROPDOWN_OPTION, value, timeout=budget.remaining_ms())
        try:
            option = handle.as_element()
            if option is not None:
                await click_or_tap(page, option, budget.remaining_ms())
                return
        finally:
            with suppress(Error):  # the click may have navigated away
                await handle.dispose()
        if asyncio.get_running_loop().time() >= deadline:
            reason = (
                f"No dropdown option matches {value!r}" if quote else "No dropdown option matches the selected value"
            )
            raise ActionExecutionError("select_dropdown", window.page.url, reason=reason)
        await window.page.wait_for_timeout(100)


async def _select_hidden_native_option(
    window: BrowserWindow,
    target: Locator | ElementHandle,
    value: str,
    budget: _ActionBudget,
    *,
    quote: bool = True,
) -> None:
    """Select `value` in a `<select>` the page hides behind its own widget (Bootstrap, select2, chosen): Playwright
    waits for a select to be visible, and such a select never is. The option is set in the page
    (`js/select_hidden_option.js`) once the select is enabled and has it (a dependent select gets both late); its
    input and change events let the widget follow."""
    while not (
        await target.evaluate(_SELECT_HIDDEN_OPTION, value)
        if isinstance(target, ElementHandle)
        else await target.evaluate(_SELECT_HIDDEN_OPTION, value, timeout=budget.remaining_ms())
    ):
        if budget.remaining_ms() <= 1:
            reason = (
                f"The hidden select is disabled or has no option {value!r}"
                if quote
                else "The hidden select is disabled or has no matching option"
            )
            raise ActionExecutionError("select_dropdown", window.page.url, reason=reason)
        await window.page.wait_for_timeout(min(100, budget.remaining_ms()))


async def _append_text(window: BrowserWindow, locator: Locator, text: str, timeout: float) -> None:
    """Type `text` after the element's current content instead of replacing it."""
    if await locator.evaluate(_IS_TEXT_FORM_CONTROL, timeout=timeout):
        existing = await locator.input_value(timeout=timeout)
        field = await locator.element_handle(timeout=timeout)
        handles = [field]
        try:
            await field.fill(existing + text, timeout=timeout, force=True)
            # the page may have replaced the field as it got the text: that one is left
            _, field = await _read_back(field, locator, handles)
            await _finish_typing(window, locator, field, text, handles, last_key=True)
        finally:
            for handle in handles:
                with suppress(Error):  # the fill may have navigated away
                    await handle.dispose()
        return
    # contenteditable and other editable elements
    await locator.focus(timeout=timeout)
    await locator.evaluate(_MOVE_CARET_TO_END, timeout=timeout)
    await window.page.keyboard.insert_text(text)


def _alphanumerics(text: str) -> str:
    """The letters and digits of `text`, case-folded: what a mask that formats it keeps."""
    return "".join(char for char in text.casefold() if char.isalnum())


def _field_keeps(text: str, value: str) -> bool:
    """Whether a text field whose value is `value` holds the typed `text`: as typed, or as a mask formats it
    ("(415) 555-0123" or "+1 415 555 0123" for "4155550123", "SW1A 1AA" for "sw1a1aa"). A field that drops a typed
    country code keeps "+1 415 555 0123" as "4155550123"."""
    if value == text:
        return True
    typed, kept = _alphanumerics(text), _alphanumerics(value)
    if len(typed) == 0 or len(kept) == 0:
        return False
    if kept == typed:
        return True
    if not (typed.isdigit() and kept.isdigit()):
        return False
    if kept.endswith(typed):
        # a mask with a fixed prefix
        return len(kept) - len(typed) <= _MASK_PREFIX_DIGITS
    return text.lstrip().startswith("+") and typed.endswith(kept) and len(typed) - len(kept) <= _MASK_PREFIX_DIGITS


async def _typed_value(field: ElementHandle) -> str | None:
    """The value of a text field once a mask has run (`js/typed_value.js`), None for other elements."""
    try:
        return await asyncio.wait_for(field.evaluate(_TYPED_VALUE, True), _LATE_VALUE_READ_S)
    except asyncio.TimeoutError:
        return await field.evaluate(_TYPED_VALUE, False)


async def _read_back(
    field: ElementHandle, locator: Locator, handles: list[ElementHandle]
) -> tuple[str | None, ElementHandle]:
    """The value the field holds after a fill (`_typed_value`), and the field it was read from. None when it cannot be
    checked, and the fill is then taken as done (as before the read-back): another element than a text field, a
    fill that navigated (an OTP form that goes on at its last digit), or a page that replaced the field with one the
    selector does not find as a single element with the same identity (`_FIELD_IDENTITY`). A field the page replaced
    is read where the selector now finds it: the element act filled, removed from the page, would still hold the
    text. Another field the selector now finds (the next input for `input:nth-of-type(1)`) is never read or typed
    into: a field without an id, name, label or placeholder is not followed, as two such fields of one type look
    the same."""
    try:
        if await field.evaluate("(el) => el.isConnected"):
            return await _typed_value(field), field
        identity: list[str] = await field.evaluate(_FIELD_IDENTITY)
    except Error:
        # the document is gone: the fill navigated
        return None, field
    if not any(identity[index] for index in _NAMING_IDENTITY):
        return None, field
    try:
        if await locator.count() != 1:
            return None, field
        replacement = await locator.element_handle(timeout=_REPLACED_FIELD_TIMEOUT_MS)
        handles.append(replacement)
        if await replacement.evaluate(_FIELD_IDENTITY) != identity:
            return None, field
        return await _typed_value(replacement), replacement
    except Error:
        return None, field


def _may_quote(action: InteractionAction, page_text: str, secrets: Collection[str]) -> bool:
    """Whether the message of a failed `action` may quote the name of what is in the way, given `page_text`: all the
    text of the dialog or element that name is taken from. Never for an
    action that types a credential: a page can write what was typed into its own text, and a credential must not
    reach a message that is logged and kept. Once the session knows a protected value, later page text
    is omitted too: a page can echo only a fragment or a transformation of that value."""
    value = getattr(action, "value", None)
    if secrets or isinstance(value, ValueWithPlaceholder):
        return False
    # whitespace as the page's text has it once cleaned: single spaces
    typed = " ".join(value.split()).casefold() if isinstance(value, str) else ""
    return not typed or typed not in page_text.casefold()


async def _in_the_way(located: list[Locator], action: InteractionAction, secrets: Collection[str]) -> str:
    """What is in the way of a failed action on the element `located` (`_interact`), for its message
    (`js/in_the_way.js`): `: a dialog covers the element: "Sign in to continue"`, `: an element covers the element:
    <div#banner> We use cookies...` or `: the element is inert`. Empty when nothing is found, or when the page cannot
    be asked (it navigated, the element is gone) within `_IN_THE_WAY_S`. An element that was never located, or a
    locator that finds none (an action that timed out waiting for it), is not waited for. The page's text is left
    out when the action typed a credential or the text holds what it typed (`_may_quote`).

    Only called once the action's timeout no longer applies (`execute_interaction_action`): a look inside it could
    be cut by the deadline, and the timeout would then replace the failure."""
    if not located:
        return ""
    try:
        async with asyncio.timeout(_IN_THE_WAY_S):
            if await located[0].count() != 1:
                return ""
            found: dict[str, str] | None = await located[0].evaluate(_IN_THE_WAY)
            target = await located[0].evaluate_handle("el => el")
            try:
                element = target.as_element()
                if element is not None:
                    frame = await element.owner_frame()
                    point: list[float] = await element.evaluate(
                        "el => { const r = el.getBoundingClientRect(); return [r.left+r.width/2, r.top+r.height/2] }"
                    )
                    while frame is not None and frame.parent_frame is not None:
                        parent = frame.parent_frame
                        owner = await frame.frame_element()
                        try:
                            transform = await owner.evaluate(_FRAME_SCROLL_CLIP)
                            if transform is None:
                                break
                            point = [
                                transform["originX"] + point[0] * transform["scaleX"],
                                transform["originY"] + point[1] * transform["scaleY"],
                            ]
                            if not (
                                transform["left"] <= point[0] < transform["right"]
                                and transform["top"] <= point[1] < transform["bottom"]
                            ):
                                break
                            obstruction: dict[str, str] | None = await owner.evaluate(_IN_THE_WAY, point)
                            if obstruction is not None:
                                found = obstruction
                        finally:
                            await _dispose_handle(owner)
                        frame = parent
            finally:
                await _dispose_handle(target)
    except (Error, TimeoutError):
        return ""
    if found is None:
        return ""
    # the uncut text the name comes from: a name cut to a few words could show the start of a typed value
    quoted = _may_quote(action, f"{found.get('name', '')} {found.get('text', '')}", secrets)
    match found["kind"]:
        case "dialog":
            return f': a dialog covers the element: "{found["name"]}"' if quoted else ": a dialog covers the element"
        case "element":
            return f": an element covers the element{': ' + found['name'] if quoted else ''}"
        case _:
            return ": the element is inert"


async def _timeout_reason(
    located: list[Locator], action: InteractionAction, secrets: Collection[str], start_url: str
) -> str:
    """Why an action on the element `located` timed out, for its message: what is in the element's way
    (`_in_the_way`), or `: no element matches the selector` when the page the action started on, still at the URL
    `start_url`, has no element the selector matches (a selector written for another layout of the page, such as its
    desktop layout on a phone-sized viewport). Empty when neither is found within `_IN_THE_WAY_S`, which both looks
    share. A page that navigated meanwhile, before or during the look, keeps the plain message: the element may have
    been on the page the action started on."""
    deadline = asyncio.get_running_loop().time() + _IN_THE_WAY_S
    in_the_way = await _in_the_way(located, action, secrets)
    if in_the_way or not located or located[0].page.url != start_url:
        return in_the_way
    try:
        async with asyncio.timeout_at(deadline):
            if await located[0].count() == 0 and located[0].page.url == start_url:
                return ": no element matches the selector"
    except (Error, TimeoutError):
        pass
    return ""


class _InTheWay(Exception):
    """A failure of an action on a located element whose message should end with what is in the element's way
    (`_in_the_way`), raised inside the action's timeout. `error` builds the failure from that suffix, which
    `execute_interaction_action` looks up once the timeout no longer applies.

    `retryable`: a dialog can be dismissed and the action sent again (`execute`). True for a refusal before any input
    reached the page; a field that did not keep the typed text took input, so it is retryable only when a dialog
    already blocked it before the input (the dialog is not the input's result)."""

    def __init__(self, error: Callable[[str], ActionExecutionError], *, retryable: bool = True) -> None:
        super().__init__()
        self.error: Callable[[str], ActionExecutionError] = error
        self.retryable: bool = retryable


def _not_kept(window: BrowserWindow, value: str) -> _InTheWay:
    # the text is not quoted: it can be a secret
    reason = "The field stayed empty after typing" if value == "" else "The field holds other text than the typed text"
    url = window.page.url
    return _InTheWay(lambda in_the_way: TextNotKeptError(url, reason=reason + in_the_way), retryable=False)


async def _retype(
    window: BrowserWindow,
    locator: Locator,
    field: ElementHandle,
    text: str,
    budget: _ActionBudget,
    handles: list[ElementHandle],
) -> ElementHandle:
    """Type `text` key by key into a text field that did not keep it when set at once, and fail when the field does
    not keep it either. Returns the field that holds the text (the page's replacement of `field`, when it replaced
    it)."""
    logger.info("The field did not keep the filled text: typing it key by key")
    try:
        # a forced fill does not wait for a field that is not shown yet: its text went nowhere
        await field.wait_for_element_state("visible", timeout=budget.remaining_ms())
    except PlaywrightTimeoutError as e:
        raise ActionExecutionError("fill", window.page.url, reason="The field is not visible") from e
    # selected without a select-all shortcut, which a mask that refuses letter keys refuses too
    await field.select_text(force=True, timeout=budget.remaining_ms())
    await window.page.keyboard.press("Backspace")
    await field.type(text, delay=_FILL_FALLBACK_KEY_DELAY_MS, timeout=budget.remaining_ms())
    value, field = await _read_back(field, locator, handles)
    if value is not None and not _field_keeps(text, value):
        raise _not_kept(window, value)
    return field


async def _check_kept(
    window: BrowserWindow,
    locator: Locator,
    field: ElementHandle,
    text: str,
    budget: _ActionBudget,
    handles: list[ElementHandle],
) -> tuple[ElementHandle, bool]:
    """After `text` replaced the value of `field` at once (a fill or a paste): type it key by key when the field did
    not keep it. Returns the field that holds the text (the page's replacement of `field`, when it replaced it) and
    whether it was typed into. A text with a tab is not typed (Tab would move the focus): the fill fails."""
    value, field = await _read_back(field, locator, handles)
    if value is None or _field_keeps(text, value):
        return field, False
    if "\t" in text:
        raise _not_kept(window, value)
    return await _retype(window, locator, field, text, budget, handles), True


async def _finish_typing(
    window: BrowserWindow,
    locator: Locator,
    field: ElementHandle,
    text: str,
    handles: list[ElementHandle],
    *,
    last_key: bool,
) -> None:
    """Send the page what it sees of a person who typed `text` into `field` and that a fill does not send: the
    release of the last key (`last_key`, for a text inserted at once), then the field's `change`, `blur` and
    `focusout` as the field is left (`js/leave_typed_field.js`). The fill keeps the focus in the field, so a page
    that enables its submit button from a `keyup`, `change` or `blur` handler kept it disabled.

    Only for a text input or textarea the field still has the focus of (`js/typed_field.js`): an input whose value
    Playwright sets (a date) got `input` and `change` from it, a contenteditable host has no `change`, and a page that
    moved the focus left the field itself. A field that shows suggestions (a combobox, an autocomplete, a datalist)
    gets the key but is not left: leaving it would close the list the next action picks from. Its `change` comes as
    a person picks a suggestion or clicks on."""
    try:
        state: dict[str, bool] = await field.evaluate(_TYPED_FIELD)
    except Error:
        # the document is gone: the fill navigated (an OTP form that goes on at its last digit), and left the field
        return
    if not (state["focused"] and state["typed"]):
        return
    if last_key and text[-1:] in _KEY_UP_CHARACTERS:
        # the key's down and its input are the inserted text: the page reads its `keyup` only. A phone's soft keyboard
        # names none of its keys
        if await is_touch_page(window.page):
            await soft_key_up(window.page)
        else:
            await window.page.keyboard.up(text[-1])
        try:
            # its `keyup` handler can open suggestions, move the focus on, or replace the field
            state = await field.evaluate(_TYPED_FIELD)
            if not state["connected"]:
                # the replacement, followed as a fill follows it (`_read_back`), is the field left
                _, field = await _read_back(field, locator, handles)
                state = await field.evaluate(_TYPED_FIELD)
        except Error:
            # the key navigated: the field is gone with its document
            return
        if not state["focused"]:
            return
    if state["suggests"]:
        return
    try:
        _ = await field.evaluate(_LEAVE_TYPED_FIELD)
    except Error:
        # the key navigated: the field is gone with its document
        return


async def _fill(window: BrowserWindow, locator: Locator, text: str, budget: _ActionBudget) -> None:
    """Replace the element's value with `text`. A text field that does not keep the text, as a masked input that
    refuses a value set at once (Playwright inserts the whole text in one input event, without key events), is then
    typed into key by key. It fails when the field does not keep the text either way."""
    # The element, not its selector: typing can change the page so that the selector no longer finds the field (an
    # address autocomplete in a checkout frame did), and reading it back would wait for it until the timeout.
    field = await locator.element_handle(timeout=budget.remaining_ms())
    handles = [field]
    try:
        # `force` (skip actionability checks) is what every default fill used before `clear_before_fill` stopped
        # being passed as `force`.
        await field.fill(text, timeout=budget.remaining_ms(), force=True)
        field, retyped = await _check_kept(window, locator, field, text, budget, handles)
        # typed key by key, the field got every key
        await _finish_typing(window, locator, field, text, handles, last_key=not retyped)
    finally:
        for handle in handles:
            with suppress(Error):  # the fill may have navigated away
                await handle.dispose()


_SLIDER_VALUE = script("slider_value.js")
# the most keys pressed to move a slider to a value
MAX_SLIDER_KEYS = 200
# how long the update of a key is waited for (a slider that re-renders) before the key is taken as doing nothing
SLIDER_KEY_WAIT_MS = 500
# the keys that move a slider up and down, tried in this order. A pair that moves the other way is swapped (a
# reversed or right-to-left slider)
_SLIDER_KEYS = (("PageUp", "PageDown"), ("ArrowUp", "ArrowDown"), ("ArrowRight", "ArrowLeft"))
_NUMBER = re.compile(r"[-+]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][-+]?\d+)?")


async def _move_slider(
    window: BrowserWindow, locator: Locator, value: str, slider: dict[str, float | None], budget: _ActionBudget
) -> None:
    """Move an ARIA slider or spinbutton (`role="slider"` / `role="spinbutton"`, which `fill` cannot set) to the number
    in `value` with its keyboard, as https://www.w3.org/WAI/ARIA/apg/patterns/slider/ and
    https://www.w3.org/WAI/ARIA/apg/patterns/spinbutton/ define it: Home / End for its ends, Page Up / Down while they
    do not go past the value, then the arrows, reading `aria-valuenow` after each key. A value between two steps
    ends on the closest step. `slider` is what `slider_value.js` read."""
    match = _NUMBER.search(value.replace(",", ""))
    if match is None:
        raise ActionExecutionError("fill", window.page.url, reason=f"A slider takes a number, not {value!r}")
    now, low, high = slider["now"], slider["min"], slider["max"]
    if now is None:
        raise ActionExecutionError("fill", window.page.url, reason="The slider has no aria-valuenow")
    target = float(match.group())
    if low is not None:
        target = max(target, low)
    if high is not None:
        target = min(target, high)

    def reached(current: float) -> bool:
        return abs(current - target) <= 1e-9 * max(1.0, abs(target))

    async def press(key: str, before: float) -> float:
        # the locator focuses the slider it finds now: one that re-renders can replace its element
        await locator.press(key, timeout=budget.remaining_ms())
        deadline = time.monotonic() + min(SLIDER_KEY_WAIT_MS, budget.remaining_ms()) / 1000
        while True:
            state = await locator.evaluate(_SLIDER_VALUE, timeout=budget.remaining_ms())
            after = None if state is None else state["now"]
            if after is None:
                raise ActionExecutionError("fill", window.page.url, reason="The slider lost its aria-valuenow")
            if after != before or time.monotonic() >= deadline:
                return after
            await asyncio.sleep(0.05)

    if not reached(now) and target in (low, high):
        now = await press("Home" if target == low else "End", now)
    moved = False
    for page_keys, (increase, decrease) in zip((True, False, False), _SLIDER_KEYS):
        swapped = False
        for _ in range(MAX_SLIDER_KEYS):
            if reached(now):
                return
            up = target > now
            after = await press(increase if up else decrease, now)
            if after == now:
                # this pair does nothing (or no more): try the next one
                break
            moved = True
            if (after > now) != up:
                if swapped:
                    break
                # this pair moves the other way
                increase, decrease, swapped = decrease, increase, True
                now = after
                continue
            if (after > target) == up and not reached(after):
                if page_keys:
                    # Page Up / Down went past the value: the arrows come back from there
                    now = after
                    break
                # between two steps: the closer one
                if abs(after - target) > abs(now - target):
                    _ = await press(decrease if up else increase, after)
                return
            now = after
        else:
            if reached(now):
                return
            raise ActionExecutionError(
                "fill", window.page.url, reason=f"The slider did not reach {value!r} in {MAX_SLIDER_KEYS} keys"
            )
    if not reached(now):
        reason = "The slider does not move with its keyboard" if not moved else f"The slider did not reach {value!r}"
        raise ActionExecutionError("fill", window.page.url, reason=reason)


async def _scroll_target(
    window: BrowserWindow, action: ScrollUpAction | ScrollDownAction, *, touch: bool = False
) -> None:
    assert action.selector is not None
    locator = window.page.locator(action.selector)
    target = await locator.evaluate_handle(
        "element => element === document.documentElement ? document.scrollingElement : element",
        timeout=config.timeout_action_ms,
    )
    try:
        amount = action.amount
        if amount is None:
            amount = int(await target.evaluate("element => element.clientHeight") * 0.7)
        delta = -amount if isinstance(action, ScrollUpAction) else amount
        if delta == 0 or await target.evaluate(_SCROLL_BOUNDARY, delta):
            logger.info("Scroll target is already at its boundary; no movement needed.")
            return
        before = await target.evaluate("element => element.scrollTop")

        async def read() -> tuple[bool, list[list[float | None]]]:
            position: float = await target.evaluate("element => element.scrollTop")
            return position != before, [[position]]

        # A touch page is swiped where the container itself takes the swipe (`swipe_point`).
        element = target.as_element()
        point = await swipe_point(window.page, element, delta) if element is not None and touch else None
        if point is None or not (await swipe(window.page, delta, point) and await _scroll_ended(read)):
            # Address the container directly: a wheel at its center can hit a nested
            # scroller, and hovering an offscreen target can move its parents.
            await target.evaluate("(element, delta) => element.scrollBy({top: delta, behavior: 'instant'})", delta)

        deadline = asyncio.get_running_loop().time() + SCROLL_CAP_MS / 1000
        if not await _scroll_ended(read, deadline=deadline):
            scope = asyncio.timeout_at(deadline)
            try:
                async with scope:
                    boundary = await target.evaluate(_SCROLL_BOUNDARY, delta)
            except TimeoutError as error:
                if not scope.expired():
                    raise
                raise ScrollActionFailedError() from error
            if not boundary:
                raise ScrollActionFailedError()
    finally:
        with suppress(Error):
            await target.dispose()


async def _viewport_point(window: BrowserWindow, action: BaseAction, x: float, y: float) -> Point:
    """`(x, y)` checked against the viewport: a point outside it would send the pointer nowhere on the page."""
    size = window.page.viewport_size
    if size is None:
        width, height = await window.page.evaluate("[window.innerWidth, window.innerHeight]")
    else:
        width, height = size["width"], size["height"]
    # the viewport spans [0, width) x [0, height): x == width is already past its last pixel
    if x >= width or y >= height:
        raise ActionExecutionError(
            action.type,
            window.page.url,
            reason=f"point ({x:g}, {y:g}) is outside the {width}x{height} viewport: take a screenshot and use its "
            + "coordinates, or scroll the target into view first",
        )
    return (x, y)


async def _pointer_gesture(window: BrowserWindow, action: MouseClickAction | MouseMoveAction | MouseDragAction) -> None:
    """Pointer input at viewport coordinates, for what has no element to target: canvas, WebGL and 3D scenes,
    sliders drawn by scripts. The pointer stays where the gesture ends, as a user's would.

    On a touch page, a left click is a tap and a left drag moves a finger; a move does nothing, as a finger that does
    not touch the screen goes unseen."""
    mouse = window.page.mouse
    if await is_touch_page(window.page):
        match action:
            case MouseClickAction(x=x, y=y, button="left", click_count=click_count):
                await tap(window.page, await _viewport_point(window, action, x, y), count=click_count)
                return
            case MouseDragAction(from_x=from_x, from_y=from_y, to_x=to_x, to_y=to_y, steps=steps, button="left"):
                start = await _viewport_point(window, action, from_x, from_y)
                end = await _viewport_point(window, action, to_x, to_y)
                await drag(window.page, start, end, steps=steps, hold_ms=action.hold_ms)
                return
            case MouseMoveAction(x=x, y=y):
                _ = await _viewport_point(window, action, x, y)
                logger.info("A touch page has no pointer to move: the move does nothing")
                return
            case _:
                # the other buttons have no touch gesture
                pass
    match action:
        case MouseClickAction(x=x, y=y, button=button, click_count=click_count):
            point = await _viewport_point(window, action, x, y)
            await mouse.move(*point)
            notify_pointer_moved(window.page, point)
            await mouse.click(*point, button=button, click_count=click_count)
        case MouseMoveAction(x=x, y=y, from_x=from_x, from_y=from_y, steps=steps):
            end = await _viewport_point(window, action, x, y)
            if from_x is not None and from_y is not None:
                start = await _viewport_point(window, action, from_x, from_y)
                await mouse.move(*start)
                notify_pointer_moved(window.page, start)
            await mouse.move(*end, steps=steps)
            notify_pointer_moved(window.page, end)
        case MouseDragAction(from_x=from_x, from_y=from_y, to_x=to_x, to_y=to_y, steps=steps, button=button):
            start = await _viewport_point(window, action, from_x, from_y)
            end = await _viewport_point(window, action, to_x, to_y)
            await mouse.move(*start)
            notify_pointer_moved(window.page, start)
            await mouse.down(button=button)
            try:
                if action.hold_ms > 0:
                    await window.page.wait_for_timeout(action.hold_ms)
                await mouse.move(*end, steps=steps)
                notify_pointer_moved(window.page, end)
            finally:
                # a button left down would turn every later pointer action into a drag
                await mouse.up(button=button)


# Records whether the document goes through its own history (a `pushState` or hash entry) until disposed
_WATCH_POPSTATE = """() => {
    const watch = {moved: false};
    const onPopstate = () => { watch.moved = true };
    addEventListener('popstate', onPopstate, {once: true});
    watch.dispose = () => removeEventListener('popstate', onPopstate);
    return watch;
}"""


async def _traverse_history(window: BrowserWindow, operation: Literal["back", "forward"]) -> None:
    """Go back or forward in the tab's history. Fails when the tab has no page there (a tab opened by a link has no
    previous page): the browser then loads nothing, and the URL and the document stay the same."""
    url = window.page.url
    try:
        watch = await window.page.evaluate_handle(_WATCH_POPSTATE)
    except Error:
        # navigating already: the traversal is not checked
        watch = None
    try:
        await window.goto_and_wait(operation=operation, wait_until="commit")
        if watch is None or window.goto_response is not None or window.page.url != url:
            return
        try:
            moved = await watch.evaluate("watch => watch.moved")
        except Error:
            # another document replaced the watched one
            return
        if not moved:
            raise NoHistoryEntryError(operation)
    finally:
        if watch is not None:
            with suppress(Error):
                await watch.evaluate("watch => watch.dispose()")
            with suppress(Error):
                await watch.dispose()


def _can_create_tab(action: BaseAction) -> bool:
    """
    Check if an action can potentially create a new browser tab.
    Only actions that can open links or navigate can create tabs.
    """
    match action:
        case ClickAction() | GotoAction() | GotoNewTabAction() | PressKeyAction() | MouseClickAction():
            # these actions can potentially create a new tab
            # click -> button can open in new tab (target="_blank")
            # goto -> navigation can potentially open in new tab
            # goto_new_tab -> explicitly creates a new tab
            # press_key -> pressing a key can potentially open a new tab (i.e press enter to submit a form)
            return True
        case _:
            return False


def _settles(action: BaseAction) -> bool:
    """Whether the page's reaction to an action is waited for (`notte_browser.settle`): the actions that can start
    a navigation, a goto that waits for the page's load (the default), and a scroll (what it loads)."""
    if isinstance(action, GotoAction):
        return _settled_goto(action)
    return isinstance(
        action,
        (
            InteractionAction,
            PressKeyAction,
            GoBackAction,
            GoForwardAction,
            ReloadAction,
            ScrollUpAction,
            ScrollDownAction,
            MouseClickAction,
            MouseDragAction,
        ),
    )


async def _log_stalled_goto(window: BrowserWindow, action: GotoAction) -> None:
    """A goto's page that has not loaded once its `timeout_goto_ms` is spent is used as it is: logs what it still
    waited for (`BrowserWindow.describe_stalled_load`). A loaded page that keeps a request open is not logged."""
    ready_state = await window.document_ready_state()
    if ready_state == "complete":
        return
    logger.warning(
        f"Goto for url={action.url!r} did not load within {config.timeout_goto_ms} ms; continuing with the page as it "
        + f"is (document {ready_state or 'unknown'}, {window.describe_requests_in_flight()})"
    )


def _settled_goto(action: GotoAction) -> bool:
    """A goto that waits for the load (the default): its page is waited for like a click's new page. With another
    `wait_until`, it waits for that event, then sleeps as before."""
    return action.wait_until in (None, "load")


def waits_for_reaction(action: BaseAction) -> bool:
    """Whether `execute` waits for the page's reaction to `action` whatever it is (`_settle`). After the other
    actions, it waits only for a navigation they started."""
    return isinstance(action, (ClickAction, PressKeyAction, GoBackAction, GoForwardAction, ReloadAction)) or (
        isinstance(action, InteractionAction) and action.press_enter is True
    )


async def _settle(
    settle: PageSettle, action: BaseAction, url: str, *, verbose: bool, new_document: bool = False
) -> None:
    """Until the page has reacted to `action`, which ran on `url`."""
    match action:
        # a new page is waited for until its requests are done (the network going idle), whatever submitted it
        case ClickAction() | PressKeyAction() | InteractionAction(press_enter=True):
            await settle.wait(grace_ms=LONG_GRACE_MS, document="requests")
        case GotoAction():
            # what the page fetches after its load is waited for, instead of a fixed sleep
            await settle.wait(
                grace_ms=LONG_GRACE_MS,
                document="requests",
                new_document=new_document,
                url_changed=not new_document and settle.page.url != url,
            )
        case ScrollUpAction() | ScrollDownAction():
            # the scroll has ended: what it starts loading right away (more items, lazy content) is waited for
            await settle.wait()
        case MouseClickAction() | MouseDragAction():
            # a canvas click can open a link, a drag can load what it reveals: like a scroll, that is waited for
            await settle.wait()
        case GoBackAction() | GoForwardAction():
            await settle.wait(document="loaded")
        case ReloadAction():
            await settle.wait(document="requests")
        case InteractionAction() if settle.page.url != url:
            if verbose:
                logger.info(f"🪦 Page navigation detected for action {action.id}, waiting for the page to settle")
            await settle.wait(grace_ms=0, document="requests")
        case _:
            pass


@profiler.profiled("BrowserController.execute_browser_action", service_name="execution")
async def execute_browser_action(
    window: BrowserWindow,
    action: BaseAction,
    *,
    verbose: bool = False,
    prev_snapshot: BrowserSnapshot | None = None,
) -> bool:
    match action:
        case FormFillAction(value=value):
            verify_form_fill_origin(action, window.page.url)
            fallback_url = prev_snapshot.metadata.url if prev_snapshot is not None else window.page.url
            field_verifiers = make_form_fill_field_verifiers(action, (), fallback_url)

            exact_password_fields = {
                str(k)
                for k, v in value.items()
                if isinstance(v, ValueWithPlaceholder) and v.placeholder_value == _PASSWORD_PLACEHOLDER
            }

            async def _write_form_credential(handle: ElementHandle, field_type: str, text: str) -> None:
                await _write_verified_field(
                    window, handle, text, clear=True, exact=field_type in exact_password_fields, require_visible=True
                )

            protected_fields = [str(k) for k, v in value.items() if isinstance(v, ValueWithPlaceholder)]
            form_filler = FormFiller(window.page)
            unpacked_values = {k: get_str_value(v) for k, v in value.items()}
            fill_results = await form_filler.fill_form(
                unpacked_values,
                field_verifiers=field_verifiers,
                verified_input_writer=_write_form_credential,
                protected_fields=protected_fields,
            )
            if not any(isinstance(field, Locator) for field in fill_results.values()):
                statuses = ", ".join(f"{key}: {status}" for key, status in fill_results.items())
                raise ActionExecutionError(
                    action.type, window.page.url, reason=f"no form field could be filled ({statuses})"
                )

        case CaptchaSolveAction(captcha_type=_):
            _ = await solve_captcha(window, action)
        case GotoAction(url=url, wait_until=wait_until):
            # the load is waited for by `execute`, which settles the page
            await window.goto(url, wait_until="commit" if _settled_goto(action) else wait_until)
        case GotoNewTabAction(url=url):
            new_page = await window.page.context.new_page()
            window.page = new_page
            await window.goto(url=url)
        case SwitchTabAction(tab_index=tab_index):
            await window.switch_tab(tab_index, verbose=verbose)
        case CloseTabAction():
            await window.page.close()
        case WaitAction(time_ms=time_ms):
            await window.page.wait_for_timeout(time_ms)
        # the load is waited for by `execute`, which settles the page
        case GoBackAction():
            await _traverse_history(window, "back")
        case GoForwardAction():
            await _traverse_history(window, "forward")
        case ReloadAction():
            _ = await window.page.reload()
        case PressKeyAction(key=key):
            await window.page.keyboard.press(key)
        case MouseClickAction() | MouseMoveAction() | MouseDragAction():
            await _pointer_gesture(window, action)
        case ScrollUpAction(amount=amount) | ScrollDownAction(amount=amount):
            # blur the active element to prevent scroll from being blocked by the element
            await window.page.evaluate(_BLUR_ACTIVE_ELEMENT)
            # a touch page is scrolled with swipes, as a phone is: never with a wheel
            touch = await is_touch_page(window.page)
            if action.selector is not None:
                await _scroll_target(window, action, touch=touch)
                return True
            trackers: list[tuple[Frame, JSHandle]] = []
            try:
                # Wheel events stay in their frame, so observe each document.
                for frame in window.page.frames:
                    try:
                        trackers.append((frame, await frame.evaluate_handle(_SCROLL_TRACKER, touch)))
                    except Error as error:
                        if not _scroll_context_disappeared(frame, error):
                            raise
                if amount is None:
                    viewport_height = await window.page.evaluate("window.innerHeight")
                    amount = int(viewport_height * 0.7)
                delta = -amount if isinstance(action, ScrollUpAction) else amount
                # a swipe starts in the middle of the viewport
                swiped = await swipe(window.page, delta) if touch else True
                if not touch:
                    await window.page.mouse.wheel(delta_x=0, delta_y=delta)

                async def read() -> tuple[bool, list[list[float | None]]]:
                    scrolled = False
                    positions: list[list[float | None]] = []
                    for frame, tracker in trackers:
                        try:
                            moved, position = await tracker.evaluate(
                                "tracker => [tracker.hasScrolled(), tracker.position()]"
                            )
                        except Error as error:
                            if not _scroll_context_disappeared(frame, error):
                                raise
                            continue
                        scrolled = scrolled or bool(moved)
                        positions.append(position)
                    return scrolled, positions

                scrolled = swiped and await _scroll_ended(read)
                if not scrolled:
                    # The wheel goes where the mouse is: outside the page's scroll container (when the document does
                    # not scroll itself), it moves nothing. It is then sent over the largest one in view. A swipe
                    # from the middle of the viewport can miss it the same way.
                    point = await _scroll_container_point(window, delta)
                    if point is not None and touch:
                        if await swipe(window.page, delta, point):
                            scrolled = await _scroll_ended(read)
                    elif point is not None:
                        await window.page.mouse.move(*point)
                        notify_pointer_moved(window.page, point)
                        await window.page.mouse.wheel(delta_x=0, delta_y=delta)
                        scrolled = await _scroll_ended(read)
                if not scrolled:
                    logger.info("🪦 Scroll action did not move the page or a scroll container. Failing action...")
                    raise ScrollActionFailedError()
            finally:
                for _, tracker in trackers:
                    # Navigation or frame removal can destroy the JS context.
                    with suppress(Error):
                        await tracker.evaluate("tracker => tracker.dispose()")
                    with suppress(Error):
                        await tracker.dispose()
        case _:
            raise ValueError(f"Unsupported action type: {type(action)}")
    return True


@profiler.profiled("BrowserController.execute_interaction_action", service_name="execution")
async def execute_interaction_action(
    window: BrowserWindow,
    action: InteractionAction,
    prev_snapshot: BrowserSnapshot | None = None,
    *,
    storage: BaseStorage | None = None,
    verbose: bool = False,
    before_click: Callable[[Locator], Awaitable[Callable[[ElementHandle], Awaitable[None]] | None]] | None = None,
    after_click: Callable[[bool], Awaitable[None]] | None = None,
    idle: IdleCheck | None = None,
    secrets: Collection[str] = (),
    verify_locator: Callable[[Locator], Awaitable[ElementHandle | None]] | None = None,
) -> bool:
    """Interact with an element within `action.timeout`.

    The timeout covers locating the element and the interaction itself, fallbacks included.
    The page's reaction (a navigation it started) is waited for by `execute`, best-effort.
    With `idle`, a click on an element that stays covered or hidden falls back to a script click at once (`_pointer_click`).
    """
    if action.selectors is None:
        raise ValueError(f"Selector is required for {action.name()}")
    deadline = asyncio.get_running_loop().time() + action.timeout / 1000
    scope = asyncio.timeout_at(deadline)
    clicked_page = window.page if after_click is not None else None
    closed_error: Error | None = None
    # the element once located, so that a failure can say what is in its way
    located: list[Locator] = []
    # the page's URL when the action starts, so that a timeout can tell a selector that matches nothing on this page
    start_url = window.page.url
    try:
        async with scope:
            try:
                await _interact(
                    window,
                    action,
                    _ActionBudget(deadline),
                    prev_snapshot,
                    storage=storage,
                    verbose=verbose,
                    before_click=before_click,
                    idle=idle,
                    located=located,
                    verify_locator=verify_locator,
                )
            except Error as error:
                if (
                    after_click is not None
                    and clicked_page is not None
                    and clicked_page.is_closed()
                    and "Target page, context or browser has been closed" in str(error)
                    and any(not candidate.is_closed() for candidate in clicked_page.context.pages)
                ):
                    closed_error = error
                    await after_click(False)
                raise
            if after_click is not None:
                await after_click(True)
    except TimeoutError as e:
        if not scope.expired():
            raise
        if closed_error is not None:
            raise closed_error from e
        raise NotteTimeoutError(
            message=f"Action timed out after {action.timeout}ms{await _timeout_reason(located, action, secrets, start_url)}"
        ) from e
    except PlaywrightTimeoutError as e:
        # A step given the rest of the budget has a Playwright timeout that ends at the action's deadline too. The
        # driver's timer counts whole milliseconds and can fire just before that deadline: its timeout then arrives
        # before the scope's, and is the action's timeout all the same.
        if asyncio.get_running_loop().time() < deadline - _DRIVER_TIMER_EARLY_S:
            raise
        raise NotteTimeoutError(
            message=f"Action timed out after {action.timeout}ms{await _timeout_reason(located, action, secrets, start_url)}"
        ) from e
    except _InTheWay as e:
        raise e.error(await _in_the_way(located, action, secrets)) from None
    return True


async def _locate(
    window: BrowserWindow, action: InteractionAction, snapshot: BrowserSnapshot | None, budget: _ActionBudget
) -> Locator:
    """Locates the element of an action. The CSS and XPath selectors of an observed element are paths from the
    root of the page: when part of the page re-renders after it was observed (a list of results updating), they
    can match nothing. The element is then found again in the current page by what it is (see `_find_again`).

    An action without an element id has selectors its caller wrote, for a page that may still be rendering: the
    element is waited for within the action's timeout, less two fifths held back for the interaction (a click
    keeps a fifth for its fallback: an element found last still gets a fifth for the click itself)."""
    assert action.selectors is not None
    if not action.id:
        return await locate_element(
            window.page, action.selectors, wait_ms=budget.remaining_ms(keep_ms=2 * action.timeout / 5)
        )
    try:
        return await locate_element(window.page, action.selectors)
    except InvalidLocatorRuntimeError:
        observed = _observed_node(action, snapshot)
        # on another page, an element with the same identity is not the observed one
        if observed is None or snapshot is None or snapshot.metadata.url != window.page.url:
            raise
        selectors = await _find_again(window, observed, snapshot)
        if selectors is None:
            raise
        logger.info(f"Element {action.id} moved since it was observed: found again by its role, name and text")
        return await locate_element(window.page, selectors)


async def _stays_disabled(locator: Locator, action: InteractionAction, budget: _ActionBudget) -> bool:
    """Whether the element of a click is disabled, so that the click would do nothing.

    A control its caller located with a selector of their own can be disabled while the page gets ready (a form
    that hydrates, a Save button until its field is validated): it is looked at again until it is enabled, within
    the share of the timeout the lookup had (see `_locate`). An observed element is refused at once.

    A look waits for a control the page took away (a re-render replaces it), until the end of this wait at most:
    one that is not back by then is still counted as disabled, and the time kept for the click is not spent."""
    disabled: bool = await locator.evaluate(_IS_DISABLED, timeout=budget.remaining_ms())
    if not disabled or action.id:
        return disabled
    loop = asyncio.get_running_loop()
    deadline = loop.time() + budget.remaining_ms(keep_ms=2 * action.timeout / 5) / 1000
    while disabled:
        left_s = deadline - loop.time()
        if left_s <= 0:
            break
        await asyncio.sleep(min(_ENABLED_POLL_S, left_s))
        try:
            # never 0, which is no timeout for the browser
            disabled = await locator.evaluate(_IS_DISABLED, timeout=max(1.0, (deadline - loop.time()) * 1000))
        except PlaywrightTimeoutError:
            break
    return disabled


def _observed_node(action: InteractionAction, snapshot: BrowserSnapshot | None) -> DomNode | None:
    """The observed node an action targets, when it was located with that node's selectors (an empty XPath is
    the default of selectors given as a dict)."""
    if snapshot is None or action.selectors is None:
        return None
    node = snapshot.dom_node.interaction_nodes_by_id.get(action.id)
    if node is None or node.computed_attributes.selectors is None:
        return None
    observed = node.computed_attributes.selectors
    xpaths = {"", observed.xpath_selector}
    if observed.in_shadow_root:
        # resolution rewrites the XPath of a node in a shadow root
        xpaths.add(selectors_through_shadow_dom(node).xpath_selector)
    given = action.selectors
    if (observed.css_selector, observed.iframe_parent_css_selectors) != (
        given.css_selector,
        given.iframe_parent_css_selectors,
    ) or given.xpath_selector not in xpaths:
        # the action was given selectors of its own
        return None
    return node


def _identity(node: DomNode) -> tuple[str, str, str, str, str, tuple[str, ...]]:
    tag_name = node.attributes.tag_name if node.attributes is not None else ""
    href = (node.attributes.href if node.attributes is not None else None) or ""
    name = " ".join((node.accessible_name or "").split())
    # the element is looked for in its own frame only
    selectors = node.computed_attributes.selectors
    frame = tuple(selectors.iframe_parent_css_selectors) if selectors is not None else ()
    return tag_name, node.get_role_str(), name, " ".join(node.inner_text().split()), href, frame


async def _find_again(window: BrowserWindow, observed: DomNode, snapshot: BrowserSnapshot) -> NodeSelectors | None:
    """The selectors of the one interaction node of the current page with the observed node's tag, role,
    accessible name, text, link and frame. None when there is no such node or more than one, or when the observed
    page already had several (two "Delete" buttons): the element is not guessed."""
    identity = _identity(observed)
    if len(identity[2]) == 0 and len(identity[3]) == 0:
        return None
    if sum(_identity(node) == identity for node in snapshot.dom_node.interaction_nodes()) != 1:
        return None
    try:
        dom = await parse_dom(window.page)
    except (Error, SnapshotProcessingError) as e:
        logger.debug(f"Could not read the page to find element {observed.id} again: {type(e).__name__}")
        return None
    matches = [node for node in dom.interaction_nodes() if _identity(node) == identity]
    if len(matches) != 1:
        return None
    return await resolve_selectors(matches[0])


async def _pointer_click(
    locator: Locator, action: InteractionAction, budget: _ActionBudget, idle: IdleCheck | None, *, touch: bool = False
) -> bool:
    """Clicks the element with the pointer (taps it on a `touch` page), within the budget less the fifth kept for the
    script fallback. Raises Playwright's timeout when the budget runs out, as one click with the whole budget did.

    False, without waiting for that, when the pointer click can never land: the element has stayed hidden, covered by
    another element or out of the viewport the same way for `_CLICK_BLOCKED_MS` (js/click_blocker.js) while nothing
    happened on the page for `_CLICK_BLOCKED_IDLE_MS` (`idle`: no DOM change, no request, none in flight). The caller
    falls back at once instead of at the end of the budget, with the same result. A cover of a moment (an animation,
    a spinner while a request runs, an element moving into view) is waited out as before. Without `idle`, or in a
    frame whose activity the page does not watch (one of another origin), the whole budget goes into one click as
    before.

    A slice can time out after its input was dispatched while the page handles the click. The exact driver
    call-log entry marks that click as delivered; neither another slice nor the script fallback may repeat it."""
    keep_ms = action.timeout / 5
    slice_ms = _CLICK_FIRST_SLICE_MS if idle is not None else float("inf")
    probe: JSHandle | None = None
    try:
        while True:
            left_ms = budget.remaining_ms(keep_ms=keep_ms)
            try:
                timeout_ms = min(left_ms, slice_ms)
                await (
                    tap_element(locator.page, locator, timeout_ms)
                    if touch
                    else locator.click(timeout=timeout_ms, no_wait_after=True)
                )
                return True
            except PlaywrightTimeoutError as error:
                if click_was_delivered(error):
                    return True
                if left_ms <= slice_ms or idle is None:
                    raise
            slice_ms = _CLICK_SLICE_MS
            try:
                if probe is not None and not await locator.evaluate(
                    "(el, probe) => probe.element === el", probe, timeout=budget.remaining_ms(keep_ms=keep_ms)
                ):
                    await _dispose_handle(probe)
                    probe = None
                if probe is None:
                    probe = await locator.evaluate_handle(_CLICK_BLOCKER, timeout=budget.remaining_ms(keep_ms=keep_ms))
                    if not await probe.evaluate("probe => probe.watched"):
                        # a frame of another origin: the page does not see what it does (`idle` would say idle while
                        # its data loads), so its cover is waited out with the rest of the budget, as before
                        slice_ms = float("inf")
                        continue
                state: _BlockedState = await probe.evaluate("probe => probe.check()")
            except Error:
                # the element is not on the page for now (a re-render): the next slice waits for it as before
                await _dispose_handle(probe)
                probe = None
                continue
            if state["reason"] == "detached":
                # the probe's element is gone: the next slice looks at the one the selector finds then
                await _dispose_handle(probe)
                probe = None
                continue
            if state["reason"] != "ok" and state["same_ms"] >= _CLICK_BLOCKED_MS:
                idle_ms = await idle()
                if idle_ms is not None and idle_ms >= _CLICK_BLOCKED_IDLE_MS:
                    reason = f"{state['reason']} for {state['same_ms']:.0f}ms on an idle page"
                    logger.warning(f"Failed to click on element: {reason}, fallback to js click")
                    return False
    finally:
        await _dispose_handle(probe)


async def _tap_check(window: BrowserWindow, locator: Locator, value: bool, budget: _ActionBudget) -> None:
    """Check or uncheck a checkbox or radio button of a touch page with a tap, as the driver's `check` does with a
    click: nothing when it is in that state already, and a failure when the tap did not put it there."""
    if await locator.is_checked(timeout=budget.remaining_ms()) == value:
        return
    if not value and await locator.evaluate(
        "el => el.type === 'radio' || el.getAttribute('role') === 'radio'", timeout=budget.remaining_ms()
    ):
        raise ActionExecutionError("uncheck", window.page.url, reason="A radio button is unchecked by checking another")
    await tap_element(locator.page, locator, budget.remaining_ms())
    if await locator.is_checked(timeout=budget.remaining_ms()) != value:
        raise ActionExecutionError(
            "check" if value else "uncheck", window.page.url, reason="Tapping the element did not change its state"
        )


async def _dispose_handle(handle: JSHandle | None) -> None:
    if handle is not None:
        with suppress(Error):
            await handle.dispose()


async def _interact(
    window: BrowserWindow,
    action: InteractionAction,
    budget: _ActionBudget,
    prev_snapshot: BrowserSnapshot | None,
    *,
    storage: BaseStorage | None = None,
    verbose: bool = False,
    before_click: Callable[[Locator], Awaitable[Callable[[ElementHandle], Awaitable[None]] | None]] | None = None,
    idle: IdleCheck | None = None,
    located: list[Locator] | None = None,
    verify_locator: Callable[[Locator], Awaitable[ElementHandle | None]] | None = None,
) -> None:
    assert action.selectors is not None
    # locate element (possibly in iframe)
    locator: Locator = await _locate(window, action, prev_snapshot, budget)
    if located is not None:
        located.append(locator)
    verified_field: ElementHandle | None = await verify_locator(locator) if verify_locator is not None else None
    try:
        await _interact_located(
            window,
            action,
            locator,
            verified_field,
            budget,
            prev_snapshot,
            storage=storage,
            verbose=verbose,
            before_click=before_click,
            idle=idle,
        )
    finally:
        if verified_field is not None:
            with suppress(Error):
                await verified_field.dispose()


async def _interact_located(
    window: BrowserWindow,
    action: InteractionAction,
    locator: Locator,
    verified_field: ElementHandle | None,
    budget: _ActionBudget,
    prev_snapshot: BrowserSnapshot | None,
    *,
    storage: BaseStorage | None = None,
    verbose: bool = False,
    before_click: Callable[[Locator], Awaitable[Callable[[ElementHandle], Awaitable[None]] | None]] | None = None,
    idle: IdleCheck | None = None,
) -> None:
    match action:
        # Interaction actions
        case ClickAction():
            if await _stays_disabled(locator, action, budget):
                url = window.page.url
                raise _InTheWay(
                    lambda in_the_way: ActionExecutionError(action.id, url, reason="Element is disabled" + in_the_way)
                )
            # the JS click that reports its input, when the click's input is tracked
            js_click_with_input = None if before_click is None else await before_click(locator)
            # An image-map area has no box: its JS click follows the link without actionability waits.
            js_click = await locator.evaluate("(el) => el.localName === 'area'", timeout=budget.remaining_ms())
            # on a touch page, the click is a tap: no pointer moves to the element first
            touch = await is_touch_page(locator.page)
            if not js_click:
                hooks = active_action_hooks()
                if hooks is not None and not touch:
                    time_left_s = budget.remaining_ms(keep_ms=action.timeout / 5 + _CLICK_AFTER_HOOK_MS) / 1000
                    await run_before_click(hooks, locator.page, locator, time_left_s)
                try:
                    # a fifth of the budget is held back for the JS fallback
                    js_click = not await _pointer_click(locator, action, budget, idle, touch=touch)
                except PlaywrightTimeoutError as e:
                    logger.warning(f"Failed to click on element: {e}, fallback to js click")
                    js_click = True
                # With `dismiss_blocking_dialogs`, a click the pointer could not land because a dialog blocks its
                # element is refused rather than sent by script through the dialog: `execute` dismisses the dialog and
                # retries the click once. Its input was never dispatched (`_pointer_click`).
                if (
                    js_click
                    and window.options.dismiss_blocking_dialogs
                    and retries_after_dismissal(action)
                    and await blocked_by_dialog(window, locator) is not None
                ):
                    url = window.page.url
                    raise _InTheWay(
                        lambda in_the_way: ActionExecutionError(
                            action.id, url, reason="Element is covered" + in_the_way
                        )
                    )
            if js_click:
                if js_click_with_input is None:
                    await locator.evaluate(_SYNTHETIC_CLICK, touch, timeout=budget.remaining_ms())
                else:
                    element = await locator.element_handle(timeout=budget.remaining_ms())
                    assert element is not None
                    try:
                        await js_click_with_input(element)
                    finally:
                        with suppress(Error):
                            await element.dispose()

        case FillAction(value=value) if verified_field is not None:
            blocked = (
                await blocked_by_dialog(window, locator)
                if window.options.dismiss_blocking_dialogs and retries_after_dismissal(action)
                else None
            )
            if blocked == "inert":
                url = window.page.url
                raise _InTheWay(
                    lambda in_the_way: ActionExecutionError(
                        "fill", url, reason="The field cannot take input" + in_the_way
                    )
                )
            try:
                slider = await verified_field.evaluate(_SLIDER_VALUE)
            except Error as exc:
                raise ActionExecutionError(
                    "fill", window.page.url, reason="Target element detached or its document navigated before typing"
                ) from exc
            if slider is not None:
                raise ActionExecutionError(
                    "fill", window.page.url, reason="Vault credentials cannot be filled into a slider"
                )
            exact_password = (
                isinstance(value, ValueWithPlaceholder) and value.placeholder_value == _PASSWORD_PLACEHOLDER
            )
            try:
                await _write_verified_field(
                    window,
                    verified_field,
                    get_str_value(value),
                    clear=action.clear_before_fill,
                    exact=exact_password,
                )
            except _InTheWay as refused:
                refused.retryable = refused.retryable or blocked is not None
                raise
        case FillAction(value=value):
            # With `dismiss_blocking_dialogs`, a field a dialog made inert is refused before typing: it cannot take
            # focus, so the keys would go to the dialog's own field, or an append would change nothing and succeed.
            # `execute` dismisses the dialog and retries the fill once. A dialog seen over the field before typing
            # makes a field that then did not keep the text retryable too; one that appears after the typing does
            # not (it can be the input's result, and the retry would send the input again).
            blocked = (
                await blocked_by_dialog(window, locator)
                if window.options.dismiss_blocking_dialogs and retries_after_dismissal(action)
                else None
            )
            if blocked == "inert":
                url = window.page.url
                raise _InTheWay(
                    lambda in_the_way: ActionExecutionError(
                        "fill", url, reason="The field cannot take input" + in_the_way
                    )
                )
            try:
                in_editing_host: bool = await locator.evaluate(_FOCUS_EDITING_HOST, timeout=budget.remaining_ms())
                slider = await locator.evaluate(_SLIDER_VALUE, timeout=budget.remaining_ms())
                if slider is not None:
                    await _move_slider(window, locator, get_str_value(value), slider, budget)
                elif text_contains_tabs(text=get_str_value(value)):
                    if verbose:
                        logger.info(
                            "🪦 Indentation detected in fill action: simulating clipboard copy/paste for better string formatting"
                        )
                    await locator.focus(timeout=budget.remaining_ms())

                    if action.clear_before_fill and in_editing_host:
                        # select-all would select the whole host: the other blocks of the editor too
                        await locator.evaluate(_SELECT_CONTENTS, timeout=budget.remaining_ms())
                    elif action.clear_before_fill:
                        await _clear_focused_field(window, locator, budget)
                    else:
                        await locator.evaluate(_MOVE_CARET_TO_END, timeout=budget.remaining_ms())

                    # the element, taken before the paste: a handler of the paste can change the page so that the
                    # selector no longer finds the field (as in `_fill`)
                    field = await locator.element_handle(timeout=budget.remaining_ms())
                    handles = [field]
                    try:
                        # Use isolated clipboard variable instead of system clipboard
                        handled: bool = await field.evaluate(_PASTE_TEXT, get_str_value(value))

                        await window.short_wait()
                        if action.clear_before_fill and not in_editing_host and not handled:
                            # a text field can refuse a paste as it refuses a fill (`_fill`). A page that handled the
                            # paste itself put the text where it wanted it, not necessarily in the field.
                            field, _ = await _check_kept(window, locator, field, get_str_value(value), budget, handles)
                        else:
                            # the page may have replaced the field as it got the text: that one is left
                            _, field = await _read_back(field, locator, handles)
                        # a paste is no typed key: the field is only left
                        await _finish_typing(window, locator, field, get_str_value(value), handles, last_key=False)
                    finally:
                        for handle in handles:
                            with suppress(Error):
                                await handle.dispose()
                elif action.clear_before_fill:
                    await _fill(window, locator, get_str_value(value), budget)
                else:
                    await _append_text(window, locator, get_str_value(value), budget.remaining_ms())
            except _InTheWay as refused:
                refused.retryable = refused.retryable or blocked is not None
                raise
        case MultiFactorFillAction(value=value) if verified_field is not None:
            await click_or_tap(locator.page, verified_field, budget.remaining_ms())
            await _type_verified_field_chars(
                window,
                verified_field,
                get_str_value(value),
                clear=action.clear_before_fill,
                delay_ms=100,
                allow_same_document_input=True,
                mfa=True,
                allow_removal_on_last=True,
            )
        case MultiFactorFillAction(value=value):
            # click the locator, then fill in one number at a time
            await click_or_tap(locator.page, locator, budget.remaining_ms())
            if action.clear_before_fill:
                await _clear_focused_field(window, locator, budget)

            for num in get_str_value(value):
                await window.page.keyboard.press(key=num)
                await window.page.wait_for_timeout(100)
        case FallbackFillAction(value=value) if verified_field is not None:
            await click_or_tap(locator.page, verified_field, budget.remaining_ms())
            exact_password = (
                isinstance(value, ValueWithPlaceholder) and value.placeholder_value == _PASSWORD_PLACEHOLDER
            )
            # A card number split over several boxes moves the focus to the next box of the checked document as
            # each fills (as a one-time code does): the characters follow it to the other boxes of that control
            # only, never to another field or frame.
            card_value = (
                isinstance(value, ValueWithPlaceholder)
                and CredentialField.from_placeholder(value.placeholder_value) in CARD_FIELDS
            )
            await _type_verified_field_chars(
                window,
                verified_field,
                get_str_value(value),
                clear=action.clear_before_fill,
                delay_ms=100,
                allow_same_document_input=card_value,
                exact=exact_password,
                settle=True,
                split_boxes_only=True,
            )
        case FallbackFillAction(value=value):
            await click_or_tap(locator.page, locator, budget.remaining_ms())
            if action.clear_before_fill:
                await _clear_focused_field(window, locator, budget)
            else:
                await locator.evaluate(_MOVE_CARET_TO_END, timeout=budget.remaining_ms())
            await locator.press_sequentially(get_str_value(value), delay=100, timeout=budget.remaining_ms())
            await window.short_wait()
        case CheckAction(value=value) if await is_touch_page(locator.page):
            await _tap_check(window, locator, value, budget)
        case CheckAction(value=value):
            # an element already in the requested state is not clicked, so the pointer does not move;
            # read only for installed hooks, so the action costs nothing more without them
            changes = (
                active_action_hooks() is not None and await locator.is_checked(timeout=budget.remaining_ms()) != value
            )
            if value:
                await locator.check(timeout=budget.remaining_ms())
            else:
                await locator.uncheck(timeout=budget.remaining_ms())
            if changes:
                notify_pointer_moved(locator.page, None)
        case SelectDropdownOptionAction(value=value):
            target: Locator | ElementHandle = verified_field if verified_field is not None else locator
            quote_value = not isinstance(value, ValueWithPlaceholder)
            # Check if it's a standard HTML select
            tag_name: str = (
                await verified_field.evaluate("el => el.tagName.toLowerCase()")
                if verified_field is not None
                else await locator.evaluate("el => el.tagName.toLowerCase()", timeout=budget.remaining_ms())
            )
            if tag_name == "select":
                # Handle standard HTML select
                if await target.is_visible():
                    _ = await target.select_option(get_str_value(value), timeout=budget.remaining_ms())
                else:
                    await _select_hidden_native_option(window, target, get_str_value(value), budget, quote=quote_value)
            else:
                await _select_custom_dropdown_option(
                    window, locator.page, target, get_str_value(value), budget, quote=quote_value
                )
        case UploadFileAction():
            if await upload_file(
                window,
                locator,
                action,
                budget.remaining_ms,
                prev_snapshot,
                storage=storage,
                verbose=verbose,
            ):
                return
        case DownloadFileAction():
            await download_file(window, locator, action, budget.remaining_ms, storage=storage)
        case _:
            raise ValueError(f"Unsupported action type: {type(action)}")
    if action.press_enter:
        if verbose:
            logger.info(f"🪦 Pressing enter for action {action.id}")
        await window.short_wait()
        await window.page.keyboard.press("Enter")


def _dismissals_note(dismissals: list[Dismissal], action: InteractionAction, secrets: Collection[str]) -> str:
    """What was done to the dialogs that blocked `action`'s element, for its result message. Page text (the dialogs'
    labels, their controls' names) is left out when `_may_quote` refuses it."""
    quote = _may_quote(action, " ".join(text for record in dismissals for text in record.texts()), secrets)
    described = "; ".join(record.describe(quote=quote) for record in dismissals)
    if dismissals[-1].how is None:
        return f"A dialog blocks the element and could not be dismissed: {described}"
    count = len(dismissals)
    return f"Dismissed {count} dialog{'s' if count > 1 else ''} blocking the element, then retried once: {described}"


def _with_note(error: NotteBaseError, note: str) -> NotteBaseError:
    """`error` as it was, with `note` added to its developer and agent messages (the user message stays generic)."""
    old_dev, old_agent = error.dev_message, error.agent_message
    error.dev_message = f"{old_dev}. {note}"
    error.agent_message = f"{old_agent} {note}"
    if error.args and error.args[0] in (old_dev, old_agent):
        error.args = (error.dev_message if error.args[0] == old_dev else error.agent_message, *error.args[1:])
    return error


@profiler.profiled("BrowserController.execute", service_name="execution")
async def execute(
    window: BrowserWindow,
    action: BaseAction,
    *,
    prev_snapshot: BrowserSnapshot | None = None,
    storage: BaseStorage | None = None,
    verbose: bool = False,
    secrets: Collection[str] = (),
    dismissed: list[str] | None = None,
    verify_locator: Callable[[Locator], Awaitable[ElementHandle | None]] | None = None,
) -> bool:
    """Execute `action` (`_execute_once`).

    With the session's `dismiss_blocking_dialogs` on, a click or fill on a selector the caller wrote that failed
    because a dialog the site opened blocks its element gets the dialog dismissed through its own controls and one
    more try (`notte_browser.dialogs`). What was dismissed goes into `dismissed` (one sentence for the result
    message) when the retry succeeds, and into the error's message when it does not. The failure is kept as it was
    when nothing blocks the element the way a dialog does.

    Only a failure the page refused before it took the input is looked at (`_InTheWay`: a disabled element, a field
    that did not keep the text, a click the pointer could not land because a dialog covers its element). A timeout is
    not: the click or the Enter key may have reached the page before it, and a dialog shown now can be its result.
    A retried click whose element a dialog still covers fails rather than being sent by script through the dialog."""
    try:
        return await _execute_once(
            window,
            action,
            prev_snapshot=prev_snapshot,
            storage=storage,
            verbose=verbose,
            secrets=secrets,
            verify_locator=verify_locator,
        )
    except ActionExecutionError as error:
        # `raise ... from None` keeps the `_InTheWay` the failure was built from as its context
        refused = isinstance(error.__context__, _InTheWay) and error.__context__.retryable
        if not window.options.dismiss_blocking_dialogs or not refused or not retries_after_dismissal(action):
            raise
        assert isinstance(action, InteractionAction)
        try:
            dismissals = await dismiss_blocking_dialogs(window, action)
        except Exception as e:  # nothing was used on the page (`dismiss_blocking_dialogs`): the failure stands
            logger.debug(f"Could not dismiss a dialog blocking the {action.type}: {type(e).__name__}")
            raise error from None
        if not dismissals:
            raise
        note = _dismissals_note(dismissals, action, secrets)
        logger.info(note)
        if dismissals[-1].how is None:
            raise _with_note(error, note) from None
    try:
        retval = await _execute_once(
            window,
            action,
            prev_snapshot=prev_snapshot,
            storage=storage,
            verbose=verbose,
            secrets=secrets,
            verify_locator=verify_locator,
        )
    except NotteBaseError as error:
        raise _with_note(error, note) from None
    if dismissed is not None:
        dismissed.append(note)
    return retval


@capture_playwright_errors()
async def _execute_once(
    window: BrowserWindow,
    action: BaseAction,
    *,
    prev_snapshot: BrowserSnapshot | None,
    storage: BaseStorage | None,
    verbose: bool,
    secrets: Collection[str],
    verify_locator: Callable[[Locator], Awaitable[ElementHandle | None]] | None = None,
) -> bool:
    if not isinstance(action, ClickAction):
        return await _execute(
            window,
            action,
            prev_snapshot=prev_snapshot,
            storage=storage,
            verbose=verbose,
            secrets=secrets,
            verify_locator=verify_locator,
        )
    # A click that opens a file chooser chooses no file: it fails. The page records the clicks that reach a file input
    # (Playwright reports the chooser after the click has returned); the chooser is intercepted, so that no native
    # dialog stays open.
    page = window.page
    choosers: list[FileChooser] = []

    def on_chooser(chooser: FileChooser) -> None:
        choosers.append(chooser)

    clicks: JSHandle | None = None
    page.on("filechooser", on_chooser)
    try:
        try:
            clicks = await page.evaluate_handle(_FILE_INPUT_CLICKS)
        except Error:
            # navigating already: only the chooser is seen
            pass
        retval = await _execute(
            window, action, prev_snapshot=prev_snapshot, storage=storage, verbose=verbose, secrets=secrets
        )
        opened = len(choosers) > 0
        if retval and not opened and clicks is not None:
            with suppress(Error):  # the click navigated away
                opened = bool(await clicks.evaluate("clicks => clicks.opened()"))
    finally:
        page.remove_listener("filechooser", on_chooser)
        if clicks is not None:
            with suppress(Error):
                await clicks.evaluate("clicks => clicks.dispose()")
            with suppress(Error):
                await clicks.dispose()
    if retval and opened:
        raise FileChooserOpenedError()
    return retval


# actions that navigate the page they act on, or open one
_NAVIGATIONS = (GotoAction, GotoNewTabAction, GoBackAction, GoForwardAction, ReloadAction)


async def _execute(
    window: BrowserWindow,
    action: BaseAction,
    *,
    prev_snapshot: BrowserSnapshot | None,
    storage: BaseStorage | None,
    verbose: bool,
    secrets: Collection[str] = (),
    verify_locator: Callable[[Locator], Awaitable[ElementHandle | None]] | None = None,
) -> bool:
    """Execute `action`, then wait until the page has reacted to it (`notte_browser.settle`): a navigation it started
    has rendered or loaded, a new tab it opened (after a click, a goto or a key press) is switched to and waited for.
    """
    page = window.page
    context = page.context
    tabs = list(context.pages)
    opener = await page.opener() if isinstance(action, ClickAction) else None
    url = page.url
    hooks = active_action_hooks()
    # navigations of the page's main frame during the action, counted only for the hooks; a document restored
    # from the back-forward cache fires no load event, but its main frame does navigate
    loads = 0

    def count_load(frame: Frame) -> None:
        nonlocal loads
        if frame.parent_frame is None:
            loads += 1

    # a tab opened once the settle is over is switched to by the next observation
    await window.watch_new_tabs(_can_create_tab(action))
    # tracked from right before the action
    settle = (
        await PageSettle.start(
            page,
            tabs=_can_create_tab(action),
            timeout_ms=LONG_GRACE_MS if isinstance(action, GotoAction) else None,
        )
        if _settles(action)
        else None
    )
    existing_settles: dict[Page, PageSettle] = {}
    click_input_times: list[float] = []
    click_input_received = asyncio.Event()
    click_inputs: list[ClickInputReporter] = []
    # the frame whose document reports the click's input, and whether that document was replaced since
    click_frames: list[Frame] = []
    click_document_replaced = False

    def click_frame_navigated(frame: Frame) -> None:
        nonlocal click_document_replaced
        if frame in click_frames:
            click_document_replaced = True

    def record_click_input() -> None:
        if not click_input_times:
            click_input_times.append(time.perf_counter())
        click_input_received.set()

    async def await_click_input(returned: bool) -> None:
        """Until the click's input is reported. When the driver `returned` from the click, its input came by then."""
        if not click_inputs:
            return
        # a lost document does not prove a failed click happened
        if returned and click_document_replaced and not click_input_received.is_set():
            try:
                # a URL change within the document keeps its listener
                await click_inputs[-1].check()
            except Error:
                # The listener went with its document, the click landed in the next one: it came at the latest now
                record_click_input()
        with suppress(TimeoutError):
            async with asyncio.timeout(_CLICK_INPUT_REPORT_S):
                _ = await click_input_received.wait()
        if returned and not click_input_received.is_set():
            # the page kept the input from its listener
            record_click_input()

    async def track_existing_tabs(locator: Locator) -> Callable[[ElementHandle], Awaitable[None]] | None:
        # Keep requests started while click() waits, but select a replacement only from navigation after input.
        existing_settles.update({tab: PageSettle(tab, None, tabs=False) for tab in tabs if tab is not page})
        if not existing_settles:
            return None
        element = await locator.element_handle()
        assert element is not None
        try:
            frame = await element.owner_frame()
        finally:
            await element.dispose()
        if frame is None:
            raise Error("Click target is no longer attached to a frame")
        click_frames.append(frame)
        page.on("framenavigated", click_frame_navigated)

        async def report_input(frame: Frame) -> ClickInputReporter:
            # the listener stays in the document of `frame`
            click_input = await ClickInputReporter.install(page, frame, record_click_input)
            click_inputs.append(click_input)
            return click_input

        click_input = await report_input(frame)

        async def js_click_with_input(element: ElementHandle) -> None:
            reporter = click_input
            if click_document_replaced:
                # the listener went with its document: report from the element's current one
                current = await element.owner_frame()
                if current is None:
                    raise Error("Click target is no longer attached to a frame")
                reporter = await report_input(current)
            # The JS path emits no trusted pointer event: mark its input, and click once the report has arrived.
            touch = await is_touch_page(page)
            await reporter.mark()
            _ = await click_input_received.wait()
            await element.evaluate(_SYNTHETIC_CLICK, touch)

        return js_click_with_input

    async def idle_ms() -> float | None:
        """For how long nothing has happened on the page (`PageSettle.quiet_ms`), None while a request is in flight,
        whether it started since the action began or before it (a page still loading its data). A request in flight
        for `_CLICK_BLOCKED_REQUEST_S` is one the page keeps open (a beacon that never answers, a long poll)."""
        assert settle is not None
        if window.requests_in_flight(younger_than_s=_CLICK_BLOCKED_REQUEST_S) > 0:
            return None
        return await settle.quiet_ms()

    retval = True
    closed_during_click: Error | None = None
    try:
        # registered inside the block whose `finally` removes it
        if hooks is not None:
            page.on("framenavigated", count_load)
        match action:
            case InteractionAction():
                try:
                    retval = await execute_interaction_action(
                        window,
                        action,
                        prev_snapshot,
                        storage=storage,
                        verbose=verbose,
                        before_click=track_existing_tabs if isinstance(action, ClickAction) else None,
                        after_click=await_click_input if isinstance(action, ClickAction) else None,
                        idle=idle_ms if settle is not None and isinstance(action, ClickAction) else None,
                        secrets=secrets,
                        verify_locator=verify_locator,
                    )
                except Error as error:
                    # A click handler can close its own tab before the driver acknowledges the click. Continue
                    # only if another usable tab survives; otherwise preserve the original error.
                    if (
                        not isinstance(action, ClickAction)
                        or not page.is_closed()
                        or "Target page, context or browser has been closed" not in str(error)
                        or (click_inputs and not click_input_received.is_set())
                    ):
                        raise
                    closed_during_click = error
            case CompletionAction(success=success, answer=answer):
                if verbose:
                    logger.info(
                        f"Completion action: status={'success' if success else 'failure'} with success = {success}, answer = {answer}"
                    )
            case EvaluateJsAction():
                if verbose:
                    logger.error("EvaluateJs action should not be executed inside the controller")
            case HelpAction():
                if verbose:
                    logger.error("Help action should not be executed inside the controller")
                retval = False
            case BrowserAction():
                retval = await execute_browser_action(window, action, verbose=verbose, prev_snapshot=prev_snapshot)
            case _:
                raise ValueError(f"Unsupported action type: {type(action)}")
        if settle is not None:
            if not isinstance(action, GotoAction):
                settle.acted()
                for existing in existing_settles.values():
                    existing.acted()
            # a goto's budget counts from its start: its commit and the wait for its page share `timeout_goto_ms`
            if retval:
                # A navigation response confirms a new document; equivalent hash-route URLs return None.
                # An exact-URL no-op keeps the previous response, so exclude it before consulting the response.
                new_document = isinstance(action, GotoAction) and action.url != url and window.goto_response is not None
                await _settle(settle, action, url, verbose=verbose, new_document=new_document)
                if isinstance(action, GotoAction) and settle.document_timed_out:
                    await _log_stalled_goto(window, action)
        if closed_during_click is not None and not any(
            tab is not page and not tab.is_closed() for tab in context.pages
        ):
            raise closed_during_click
        if isinstance(action, (GotoAction, GotoNewTabAction)) and settle is None:
            # a goto that is not settled keeps the fixed wait before the new-tab check, which callers that observe
            # right after it rely on (a page its scripts render after its load)
            await window.short_wait()
        # Only check for new tabs if the action can potentially create one
        # a tab can open while another closes: the count does not change
        opened = any(tab not in tabs for tab in context.pages)
        if _can_create_tab(action) and (len(context.pages) != len(tabs) or opened) and len(context.pages) > 0:
            last = context.pages[-1]
            if isinstance(action, ClickAction) and page.is_closed() and not opened:
                navigated = [
                    candidate
                    for candidate, tracking in existing_settles.items()
                    if tracking.navigation_requested_after(click_input_times[0] if click_input_times else None)
                    and not candidate.is_closed()
                ]
                if len(navigated) == 1:
                    last = navigated[0]
                elif opener is not None and not opener.is_closed():
                    last = opener
            # Selection can happen automatically when the opener closes. Readiness is independent of selection.
            # A goto_new_tab already loaded its own new page.
            if (last not in tabs or (isinstance(action, ClickAction) and page.is_closed())) and not isinstance(
                action, GotoNewTabAction
            ):
                tab = existing_settles.pop(last, None)
                if tab is None:
                    tab = settle.tab(last) if settle is not None else PageSettle(last, None, tabs=False)
                try:
                    await tab.wait(document="requests")
                finally:
                    await tab.close()
            if last is not window.page:
                if verbose:
                    id_str = f" id={action.id}" if isinstance(action, InteractionAction) else ""
                    logger.info(f"🪦 Action {action.type}{id_str} resulted in a new tab, switched to it...")
                # A target=_blank download can briefly create a page that closes once the download starts.
                if not last.is_closed():
                    try:
                        await last.bring_to_front()
                    except Error:
                        if not last.is_closed():
                            raise
                    else:
                        window.page = last
        if closed_during_click is not None:
            assert isinstance(action, ClickAction)
            # is_closed() alone can lag a disconnect. Require a working driver round trip on the selected
            # replacement, including an existing opener, before accepting the click that closed its tab.
            replacement = window.page
            try:
                if replacement is page or replacement.is_closed():
                    raise closed_during_click
                async with asyncio.timeout(action.timeout / 1000):
                    _ = await replacement.evaluate("() => document.readyState")
            except (Error, TimeoutError):
                raise closed_during_click
        if (
            hooks is not None
            and retval
            and (isinstance(action, _NAVIGATIONS) or loads > 0 or window.page is not page)
            and not window.page.is_closed()
        ):
            await run_after_navigation(hooks, window.page)
    finally:
        if hooks is not None:
            page.remove_listener("framenavigated", count_load)
        for click_input in click_inputs:
            await click_input.dispose()
        if click_frames:
            _ = page.remove_listener("framenavigated", click_frame_navigated)
        for existing in existing_settles.values():
            await existing.close()
        if settle is not None:
            await settle.close()
        if window.page is not page:
            # the action's tab is acted on already
            await window.watch_new_tabs(False)
    return retval
