"""Dismiss a dialog a site opened over the page when it blocks an action (`dismiss_blocking_dialogs`).

A cookie or terms dialog, a sign-in prompt, a promo sheet or a welcome modal makes the rest of the page inert or
covers it: a fill then "stays empty", a click is refused as disabled. With the session option on, such a failure of
a click or fill on a selector the caller wrote is looked at again: when the target is blocked by such a dialog
(`js/blocking_dialog.js`), the dialog is dismissed through its own controls and the action is retried once.
A timeout is left as it is: the action may have reached the page before it.

The controls are tried in this order, and the next one only when the dialog is still shown:

1. a close, dismiss or decline control ("Close", "×", "Dismiss sign-in info.", "No thanks", "Reject all");
2. the Escape key, unless the target is inside a popover of the page (a picker the caller opened), which Escape
   would close too, or the page is a touch page (a phone has no Escape key);
3. an accept or acknowledge control ("Accept", "Agree", "Got it", "OK").

A control is clicked with the pointer, or tapped on a touch page (`notte_browser.touch`). A click that cannot land
in time is sent by script, unless its input was already dispatched (`click_was_delivered`): the page may be handling
it. Each step is bounded, so a page that stops answering cannot hold the dismissal.

Closing and declining come before accepting: cookies or terms are accepted on the caller's behalf only when the
dialog offers no other way out. Several dialogs can stack (a promo sheet over a sign-in prompt): up to `MAX_DIALOGS`
are dismissed before the one retry.

What was done to each dialog is said in the action's result message (`describe`).
"""

import asyncio
from contextlib import suppress
from dataclasses import dataclass, field
from typing import Literal

from notte_core.actions import BaseAction, ClickAction, FillAction, InteractionAction
from notte_core.logging import logger

from notte_browser.click_input import click_was_delivered
from notte_browser.dom.locate import locate_element
from notte_browser.driver import ElementHandle, Error, JSHandle, Locator
from notte_browser.driver import TimeoutError as PlaywrightTimeoutError
from notte_browser.js import script
from notte_browser.settle import LONG_GRACE_MS, PageSettle
from notte_browser.touch import click_or_tap, is_touch_page
from notte_browser.window import BrowserWindow

_BLOCKING_DIALOG = script("blocking_dialog.js")
_IS_SHOWN = (
    "(el) => el.isConnected && el.getClientRects().length > 0 && (typeof el.checkVisibility !== 'function'"
    " || el.checkVisibility({checkOpacity: true, checkVisibilityCSS: true}))"
)

# how long the target is waited for when looked at again (it was located once already)
LOCATE_MS = 1_000
# how long a dismiss control's click waits for the control to be clickable before a script click, and how long the
# script click or the Escape key may take
CLICK_MS = 2_000
# how long a dismiss control's click or tap may take in all, its input included (`_click`)
INPUT_S = 2 * CLICK_MS / 1000
# how long a dialog gets to go away (a fade-out transition) after a control was used
GONE_MS = 1_500
# how long looking at the page for a dialog may take, before the action's own failure stands
LOOK_S = 5.0
# how long a click whose pointer cannot reach its element looks for a dialog in the way (`blocked_by_dialog`)
CHECK_S = 1.0
_GONE_POLL_S = 0.1
# the most dialogs dismissed before the action is retried
MAX_DIALOGS = 3
# a dialog's label in a message: its first words
_LABEL_WORDS = 8
_LABEL_CHARS = 80

How = Literal["close", "decline", "Escape", "accept"]
# how a dialog blocks the target: it made the target's part of the page inert, or it is over the target
Reason = Literal["inert", "covered"]


def _cut(text: str) -> str:
    words = text.split()
    short = " ".join(words[:_LABEL_WORDS]) + ("..." if len(words) > _LABEL_WORDS else "")
    return short if len(short) <= _LABEL_CHARS else short[:_LABEL_CHARS].rstrip() + "..."


@dataclass
class Dismissal:
    """What was done to one dialog."""

    reason: str
    label: str
    # all the dialog's text, uncut: what a quoted label or control name is checked against (`texts`)
    text: str
    # the controls used, in order, that did not make the dialog go away: their kind and name (None for Escape)
    tried: list[tuple[How, str | None]] = field(default_factory=list)
    # how the dialog went away, and by which control (None for Escape)
    how: How | None = None
    control: str | None = None

    def texts(self) -> list[str]:
        """The page text this record's quotes come from: its label, the dialog's whole text and control names."""
        names = [name for _, name in self.tried]
        return [text for text in (self.label, self.text, self.control, *names) if text]

    def describe(self, *, quote: bool) -> str:
        """`dialog "Legal Terms" (inert target): Escape had no effect, then accepted by its accept control 'Agree'`.
        Without `quote`, no page text: the dialog and controls are not named. Names are page text of any length: each
        is cut to its first words, as the label is."""
        label = f'dialog "{_cut(self.label)}"' if quote and self.label else "dialog"
        tried = [
            "Escape had no effect"
            if name is None
            else f"its {kind} control{f' {_cut(name)!r}' if quote else ''} had no effect"
            for kind, name in self.tried
        ]
        done: str
        if self.how is None:
            done = "still shown"
        elif self.how == "Escape":
            done = "closed by Escape"
        else:
            verb = {"close": "closed", "decline": "declined", "accept": "accepted"}[self.how]
            control = f" {_cut(self.control)!r}" if quote and self.control else ""
            done = f"{verb} by its {self.how} control{control}"
        steps = ", ".join([*tried, done])
        return f"{label} ({self.reason} target): {steps}"


def retries_after_dismissal(action: BaseAction) -> bool:
    """Whether `action` is one whose failure is looked at for a blocking dialog: a click or fill on a selector its
    caller wrote. An observed element (an action with an id) is left as it is."""
    return isinstance(action, (ClickAction, FillAction)) and not action.id and action.selectors is not None


async def blocked_by_dialog(window: BrowserWindow, locator: Locator) -> Reason | None:
    """How a dialog the site opened blocks the element of `locator` (`js/blocking_dialog.js`), looked at within
    `CHECK_S`: `inert` or `covered`. None when no dialog blocks it, the page cannot tell in time, or the element is in a
    frame. The action is then refused before any input and the dialog dismissed for (`execute`), rather than a click
    sent by script through the dialog or text typed while the field cannot take focus."""
    try:
        async with asyncio.timeout(CHECK_S):
            target = await locator.element_handle()
            try:
                if await target.owner_frame() != window.page.main_frame:
                    return None
                reason: Reason | None = await window.page.evaluate(
                    f"(target) => ({_BLOCKING_DIALOG})(target)?.reason ?? null", target
                )
                return reason
            finally:
                # bounded on its own: the deadline above may be over by now
                await _dispose(target, within_s=CHECK_S)
    except (Error, TimeoutError):
        return None


async def _shown(dialog: ElementHandle) -> bool:
    try:
        return bool(await dialog.evaluate(_IS_SHOWN))
    except Error:
        # the document is gone: the dismissal navigated
        return False


async def _gone(dialog: ElementHandle) -> bool:
    """Whether the dialog goes away within `GONE_MS`. A page that does not answer within it still shows the dialog."""
    try:
        async with asyncio.timeout(GONE_MS / 1000):
            while await _shown(dialog):
                await asyncio.sleep(_GONE_POLL_S)
    except TimeoutError:
        return False
    return True


def _retrieve(task: "asyncio.Future[None]") -> None:
    """Retrieve the outcome of a control's input left to finish on its own (`_click`), so that it is not reported as
    never retrieved."""
    if not task.cancelled():
        _ = task.exception()


async def _script_click(control: ElementHandle) -> None:
    async with asyncio.timeout(CLICK_MS / 1000):
        await control.evaluate("(el) => el.click()")


async def _click(window: BrowserWindow, control: ElementHandle, *, pointer: bool) -> bool:
    """Click a dismiss control as a user would (a tap on a touch page), by script when the pointer cannot reach it,
    and wait for the page's reaction as after any click (a terms dialog's Agree can reload the page). A click whose
    input was dispatched before it timed out is not sent again: the page may be handling it (a consent choice that
    starts a slow navigation). Without `pointer`, the click is by script from the start: a popover of the page that
    holds the target (a picker the caller opened) closes on a pointer press outside it, and the retried action would
    then find no target.

    False when the input was still pending after `INPUT_S`: it may still reach the page, so no other control may be
    used on this dialog after it (`_dismiss`)."""
    settle = await PageSettle.start(window.page, tabs=False, timeout_ms=LONG_GRACE_MS)
    try:
        if pointer:
            # The driver bounds waiting for the control by `CLICK_MS`, not the input it then sends: a tap's touch
            # events (and the touch cancel after a cut one) wait for the page, which a handler can hold. Input still
            # pending after `INPUT_S` is cancelled and counts as sent: it is not sent again by script.
            pressed = asyncio.ensure_future(click_or_tap(window.page, control, CLICK_MS))
            pressed.add_done_callback(_retrieve)
            try:
                done, _ = await asyncio.wait({pressed}, timeout=INPUT_S)
            except asyncio.CancelledError:
                # the caller gave up: the input stops with it (a tap ends with a touch cancel), unawaited
                _ = pressed.cancel()
                raise
            if not done:
                logger.debug("A dialog control's input did not finish in time: the page is busy")
                _ = pressed.cancel()
                return False
            else:
                try:
                    pressed.result()
                except PlaywrightTimeoutError as error:
                    # a tap that timed out never started (`tap_element`); a click may have dispatched its input
                    if not click_was_delivered(error):
                        await _script_click(control)
        else:
            await _script_click(control)
        settle.acted()
        await settle.wait(grace_ms=LONG_GRACE_MS, document="requests")
        return True
    finally:
        # its tracker's cleanup runs in the page, which a handler of the click can hold
        with suppress(TimeoutError):
            async with asyncio.timeout(CLICK_MS / 1000):
                await settle.close()


async def _dispose(*handles: JSHandle | None, within_s: float = LOOK_S) -> None:
    """Dispose of `handles` within `within_s` in all: the page, which a control's handler can hold, answers each."""
    with suppress(TimeoutError):
        async with asyncio.timeout(within_s):
            for handle in handles:
                if handle is not None:
                    with suppress(Error):
                        await handle.dispose()


async def _press_escape(window: BrowserWindow) -> None:
    async with asyncio.timeout(CLICK_MS / 1000):
        await window.page.keyboard.press("Escape")


async def _dismiss(window: BrowserWindow, found: dict[str, JSHandle]) -> Dismissal:
    dialog = found["dialog"].as_element()
    assert dialog is not None
    # read within `LOOK_S`, before any control is used: a page that does not answer leaves the failure as it was
    async with asyncio.timeout(LOOK_S):
        record = Dismissal(
            reason=str(await found["reason"].json_value()),
            label=str(await found["label"].json_value()),
            text=str(await found["text"].json_value()),
        )
        names: list[str] = await found["closeNames"].json_value()
        kinds: list[str] = await found["closeKinds"].json_value()
        accept_name = str(await found["acceptName"].json_value())
        # a target in a popover the caller opened: no Escape, and clicks by script (see `_click`)
        in_popover = bool(await found["targetInPopover"].json_value())
        # a phone has no Escape key
        escape = not in_popover and not await is_touch_page(window.page)
    closes = [found[f"close{index}"].as_element() for index in range(len(names))]
    accept = found["accept"].as_element()

    # a control whose input was still pending: it may still reach the page, so no other control is used after it
    pending = False

    async def use(kind: How, name: str | None, control: ElementHandle | None) -> bool:
        """Use one control (Escape without one) and say whether the dialog went away. It is recorded before it is
        used, and nothing from here on raises: a control that was used is always reported, also when using it failed
        half-way (the page rebuilt the control, or is navigating)."""
        nonlocal pending
        record.tried.append((kind, name))
        try:
            if control is None:
                await _press_escape(window)
            else:
                pending = not await _click(window, control, pointer=not in_popover)
        except (Error, TimeoutError) as e:
            logger.debug(f"Using a dialog's {kind} control failed: {type(e).__name__}")
        # input still pending may reach the page later: the dialog does not count as dismissed, whatever it shows now
        if pending or not await _gone(dialog):
            return False
        _ = record.tried.pop()
        record.how, record.control = kind, name
        return True

    try:
        # every close and decline control before Escape and accepting: the first one can be a dead decoration
        for close, name, kind in zip(closes, names, kinds):
            if await use("decline" if kind == "decline" else "close", name, close) or pending:
                return record
        if escape and await use("Escape", None, None):
            return record
        if accept is not None:
            _ = await use("accept", accept_name, accept)
        return record
    finally:
        await _dispose(dialog, *closes, accept)


async def _look(window: BrowserWindow, action: InteractionAction) -> dict[str, JSHandle] | None:
    """The dialog that blocks `action`'s target and its controls (`js/blocking_dialog.js`), None without one."""
    assert action.selectors is not None
    locator = await locate_element(window.page, action.selectors, wait_ms=LOCATE_MS)
    target = await locator.element_handle(timeout=LOCATE_MS)
    try:
        frame = await target.owner_frame()
        if frame is None or frame != window.page.main_frame:
            # dialogs that block the page are in the main document
            return None
        found = await window.page.evaluate_handle(_BLOCKING_DIALOG, target)
    finally:
        # bounded on its own: the caller's deadline may be over by now
        await _dispose(target)
    try:
        if await found.evaluate("(found) => found === null"):
            return None
        return await found.get_properties()
    finally:
        await _dispose(found)


async def dismiss_blocking_dialogs(window: BrowserWindow, action: InteractionAction) -> list[Dismissal]:
    """Dismiss the dialogs that block `action`'s target, up to `MAX_DIALOGS`. Returns what was done to each; an empty
    list when nothing blocks the target the way a dialog does (the failure has another cause), a list whose last
    dismissal has no `how` when a dialog could not be dismissed.

    Looking at the page is bounded by `LOOK_S` and nothing is used when it fails. Once a control of a dialog is
    used, that dialog's dismissal runs to its end, so that what was used is always returned."""
    done: list[Dismissal] = []
    for _ in range(MAX_DIALOGS):
        try:
            async with asyncio.timeout(LOOK_S):
                found = await _look(window, action)
        except Exception as e:  # the target is gone, or the page went away or does not answer: nothing to look at
            logger.debug(f"The target of the failed action could not be looked at again: {type(e).__name__}")
            return done
        if found is None:
            return done
        try:
            record = await _dismiss(window, found)
        except (Error, TimeoutError) as e:  # the dialog could not be read in time: nothing of it was used
            logger.debug(f"The dialog blocking the failed action could not be read: {type(e).__name__}")
            return done
        finally:
            await _dispose(*found.values())
        done.append(record)
        if record.how is None:
            return done
    return done
