"""With `dismiss_blocking_dialogs`, a dialog the site opened over the page that blocks a click or fill on a selector
is dismissed through its own controls and the action is retried once (`notte_browser.dialogs`).

Off (the default): the failure is reported as before and nothing on the page is touched. On: a close or decline
control, then Escape, then an accept control when nothing else closes the dialog. The action's result message says
what was dismissed. Each page here records which control was used in `document.body.dataset`.
"""

import asyncio
import time
from urllib.parse import quote

import pytest
from notte_browser import dialogs, execution
from notte_browser.dialogs import Dismissal, retries_after_dismissal
from notte_browser.driver import ElementHandle, JSHandle, Locator, Page
from notte_browser.driver import TimeoutError as DriverTimeoutError
from notte_browser.session import NotteSession
from notte_browser.window import BrowserWindow
from notte_core.actions import ClickAction, FillAction, InteractionAction

from tests.browser.test_touch_input import emulate_phone

# the dialog's controls record themselves and remove the dialog; the page behind it is `inert` while it is shown
DISMISS = (
    "<script>function dismiss(how) { document.body.dataset.dismissed = how;"
    " document.querySelector('[role=dialog]').remove(); document.querySelector('main').inert = false; }</script>"
)
PAGE = '<main inert><input id="q"><button id="go" onclick="document.body.dataset.clicked = 1">Go</button></main>'
BACKDROP = 'style="position:fixed;inset:0;background:rgba(0,0,0,.5)"'
AGREE = "<button onclick=\"dismiss('agree')\">Agree</button>"
CLOSE = '<button aria-label="Close welcome modal" onclick="dismiss(\'close\')">X</button>'
NO_THANKS = "<button onclick=\"dismiss('no thanks')\">No thanks</button>"
LINKS = '<a href="/terms">Terms of Use</a> <a href="/signin">Sign in</a>'
# controls a dismissal never uses: they record a click without closing anything
SIGN_IN_REGISTER = (
    "<button onclick=\"document.body.dataset.pressed = 'sign in'\">Sign in</button>"
    "<button onclick=\"document.body.dataset.pressed = 'register'\">Register</button>"
)


def _url(html: str) -> str:
    return f"data:text/html,{quote(html)}"


def _dialog(controls: str, *, escape: bool = False, links: str = LINKS, heading: str = "Welcome") -> str:
    on_escape = (
        "<script>document.addEventListener('keydown', e => { if (e.key === 'Escape') dismiss('escape'); });</script>"
        if escape
        else ""
    )
    return _url(
        f'{PAGE}{DISMISS}{on_escape}<div role="dialog" aria-modal="true" {BACKDROP}>'
        f"<h2>{heading}</h2>{links} {controls}</div>"
    )


async def _state(session: NotteSession) -> dict[str, str]:
    return await session.window.page.evaluate(
        "() => ({...document.body.dataset, value: document.querySelector('#q').value})"
    )


@pytest.mark.asyncio
async def test_off_by_default_the_fill_fails_as_before_and_the_dialog_stays() -> None:
    async with NotteSession(headless=True) as session:
        assert session.window.options.dismiss_blocking_dialogs is False
        _ = await session.window.page.goto(_dialog(CLOSE + AGREE))
        result = await session.aexecute(
            FillAction(selector="css=#q", value="hello", timeout=3000), raise_on_failure=False
        )
        state = await _state(session)

    assert not result.success
    assert 'The field stayed empty after typing: a dialog covers the element: "Welcome"' in result.message
    assert "then retried once" not in result.message
    assert "blocks the element" not in result.message
    assert state == {"value": ""}


@pytest.mark.asyncio
async def test_a_blocked_fill_is_retried_after_the_dialog_is_closed() -> None:
    async with NotteSession(headless=True, dismiss_blocking_dialogs=True) as session:
        _ = await session.window.page.goto(_dialog(CLOSE + AGREE))
        result = await session.aexecute(
            FillAction(selector="css=#q", value="hello", timeout=3000), raise_on_failure=False
        )
        state = await _state(session)

    assert result.success, result.message
    assert state == {"dismissed": "close", "value": "hello"}
    assert result.message.endswith(
        "Dismissed 1 dialog blocking the element, then retried once: "
        "dialog \"Welcome\" (inert target): closed by its close control 'Close welcome modal'"
    ), result.message


@pytest.mark.asyncio
async def test_a_blocked_click_is_retried_after_the_dialog_is_closed() -> None:
    async with NotteSession(headless=True, dismiss_blocking_dialogs=True) as session:
        _ = await session.window.page.goto(_dialog(CLOSE + AGREE))
        result = await session.aexecute(ClickAction(selector="css=#go", timeout=2000), raise_on_failure=False)
        state = await _state(session)

    assert result.success, result.message
    assert state == {"dismissed": "close", "clicked": "1", "value": ""}
    assert "closed by its close control 'Close welcome modal'" in result.message


@pytest.mark.parametrize(
    ("controls", "escape", "dismissed", "said"),
    [
        (AGREE + NO_THANKS, True, "no thanks", "declined by its decline control 'No thanks'"),
        (AGREE, True, "escape", "closed by Escape"),
        (AGREE, False, "agree", "Escape had no effect, accepted by its accept control 'Agree'"),
    ],
    ids=["decline before accept", "Escape before accept", "accept when nothing else closes it"],
)
@pytest.mark.asyncio
async def test_closing_and_declining_come_before_accepting(
    controls: str, escape: bool, dismissed: str, said: str
) -> None:
    async with NotteSession(headless=True, dismiss_blocking_dialogs=True) as session:
        _ = await session.window.page.goto(_dialog(controls, escape=escape))
        result = await session.aexecute(
            FillAction(selector="css=#q", value="hello", timeout=3000), raise_on_failure=False
        )
        state = await _state(session)

    assert result.success, result.message
    assert state == {"dismissed": dismissed, "value": "hello"}
    assert f'dialog "Welcome" (inert target): {said}' in result.message, result.message


@pytest.mark.parametrize("on", [False, True])
@pytest.mark.asyncio
async def test_a_dialog_without_a_known_control_leaves_the_failure_as_it_was(on: bool) -> None:
    page = _dialog("<button onclick=\"dismiss('continue')\">Continue</button>")
    async with NotteSession(headless=True, dismiss_blocking_dialogs=on) as session:
        _ = await session.window.page.goto(page)
        result = await session.aexecute(
            FillAction(selector="css=#q", value="hello", timeout=3000), raise_on_failure=False
        )
        state = await _state(session)

    assert not result.success
    # on: the field the dialog made inert is refused before typing
    assert ("The field cannot take input" if on else "The field stayed empty after typing") in result.message
    if on:
        # Escape was pressed (the page ignores it); the links and the unknown control were not clicked
        assert (
            'A dialog blocks the element and could not be dismissed: dialog "Welcome" (inert target): '
            "Escape had no effect, still shown"
        ) in result.message, result.message
    assert state == {"value": ""}


@pytest.mark.parametrize("on", [False, True])
@pytest.mark.parametrize("kind", ["fill", "click"])
@pytest.mark.asyncio
async def test_sign_in_and_register_are_never_pressed(on: bool, kind: str) -> None:
    page = _dialog(SIGN_IN_REGISTER, links="")
    action = (
        FillAction(selector="css=#q", value="hello", timeout=3000)
        if kind == "fill"
        else ClickAction(selector="css=#go", timeout=2000)
    )
    async with NotteSession(headless=True, dismiss_blocking_dialogs=on) as session:
        _ = await session.window.page.goto(page)
        result = await session.aexecute(action, raise_on_failure=False)
        state = await _state(session)

    assert not result.success
    assert state == {"value": ""}


@pytest.mark.timing
@pytest.mark.asyncio
async def test_a_failure_with_no_dialog_is_not_retried() -> None:
    # a field that keeps nothing it is given, with nothing over the page
    page = _url(
        '<input id="q" oninput="this.value = \'\'">'
        '<div role="dialog" style="position:fixed;bottom:0;left:0;width:200px;height:40px">'
        "<button onclick=\"document.body.dataset.dismissed = 'close'\">Close</button></div>"
    )
    async with NotteSession(headless=True, dismiss_blocking_dialogs=True) as session:
        _ = await session.window.page.goto(page)
        started = time.monotonic()
        result = await session.aexecute(
            FillAction(selector="css=#q", value="hello", timeout=3000), raise_on_failure=False
        )
        elapsed = time.monotonic() - started
        state = await session.window.page.evaluate("() => ({...document.body.dataset})")

    assert not result.success
    assert "The field stayed empty after typing" in result.message
    assert "then retried once" not in result.message
    assert "blocks the element" not in result.message
    # the dialog does not block the field: it is left alone
    assert state == {}
    assert elapsed < 3.0


@pytest.mark.asyncio
async def test_stacked_dialogs_are_dismissed_in_turn() -> None:
    page = _url(
        '<main inert><input id="q"></main>'
        "<script>function gone(id, how) { document.body.dataset[id] = how; document.getElementById(id).remove();"
        " if (!document.querySelector('[role=dialog]')) document.querySelector('main').inert = false; }</script>"
        f'<div id="first" role="dialog" aria-modal="true" aria-label="Sign in, save money" {BACKDROP}>'
        "<button aria-label=\"Dismiss sign-in info.\" onclick=\"gone('first', 'close')\">X</button></div>"
        f'<div id="second" role="dialog" aria-modal="true" aria-label="Deals are live" {BACKDROP}>'
        "<button aria-label=\"Close sheet\" onclick=\"gone('second', 'close')\">X</button></div>"
    )
    async with NotteSession(headless=True, dismiss_blocking_dialogs=True) as session:
        _ = await session.window.page.goto(page)
        result = await session.aexecute(
            FillAction(selector="css=#q", value="hello", timeout=3000), raise_on_failure=False
        )
        state = await _state(session)

    assert result.success, result.message
    assert state == {"first": "close", "second": "close", "value": "hello"}
    assert "Dismissed 2 dialogs blocking the element, then retried once: " in result.message
    assert "closed by its close control 'Close sheet'" in result.message
    assert "closed by its close control 'Dismiss sign-in info.'" in result.message


@pytest.mark.asyncio
async def test_a_target_in_a_popover_of_the_page_is_dismissed_without_escape_or_pointer() -> None:
    # the caller opened a picker (role=dialog) whose search box is the target; it closes on Escape and on a pointer
    # press outside it, as the cookie dialog's Accept is. A cookie dialog covers the picker.
    page = _url(
        '<div id="picker" role="dialog" style="position:fixed;top:0;left:0;width:300px;height:200px">'
        '<input id="search"></div>'
        "<script>document.addEventListener('keydown', e => { if (e.key === 'Escape') picker.remove(); });"
        " document.addEventListener('pointerdown', e => { if (!picker.contains(e.target)) picker.remove(); });"
        " document.addEventListener('input', e => { if (document.getElementById('cookies')) e.target.value = ''; });"
        "</script>"
        '<dialog id="cookies" open style="position:fixed;top:0;left:0;width:400px;height:300px;margin:0">'
        "Allow optional cookies? <button>Customize</button>"
        "<button onclick=\"document.body.dataset.dismissed = 'accept'; cookies.remove()\">Accept</button></dialog>"
    )
    async with NotteSession(headless=True, dismiss_blocking_dialogs=True) as session:
        _ = await session.window.page.goto(page)
        result = await session.aexecute(
            FillAction(selector="css=#search", value="EUR", timeout=3000), raise_on_failure=False
        )
        state = await session.window.page.evaluate(
            "() => ({...document.body.dataset, picker: !!document.getElementById('picker'),"
            " value: document.getElementById('search')?.value})"
        )

    assert result.success, result.message
    assert state == {"dismissed": "accept", "picker": True, "value": "EUR"}
    assert "(covered target): accepted by its accept control 'Accept'" in result.message, result.message


@pytest.mark.asyncio
async def test_the_message_does_not_quote_a_dialog_that_shows_the_typed_text() -> None:
    # a page can write what was typed into its own text: the dialog and its controls are not named then
    async with NotteSession(headless=True, dismiss_blocking_dialogs=True) as session:
        _ = await session.window.page.goto(_dialog(CLOSE, heading="Results for hello"))
        result = await session.aexecute(
            FillAction(selector="css=#q", value="hello", timeout=3000), raise_on_failure=False
        )
        state = await _state(session)

    assert result.success, result.message
    assert state == {"dismissed": "close", "value": "hello"}
    assert result.message.endswith(
        "Dismissed 1 dialog blocking the element, then retried once: dialog (inert target): closed by its close control"
    ), result.message


@pytest.mark.parametrize(
    ("controls", "pressed"),
    [
        # a link that leads to another page is not a control, whatever its name
        ('<a href="https://example.com/next">Close</a>', None),
        # named for signing in: not a close control
        ("<button onclick=\"document.body.dataset.pressed = 'sign in'\">Sign in to close</button>", None),
        ("<button onclick=\"document.body.dataset.pressed = 'sign in'\">Close and sign in</button>", None),
        # a close control whose name holds a joining word and a word of the deny list, without going on to it
        ("<button onclick=\"dismiss('close terms')\">Close Terms and Conditions</button>", "close terms"),
        # a link inside the page is still a link
        ('<a href="#details" onclick="document.body.dataset.pressed = \'link\'">Close</a>', None),
        # accepting comes last, also when its name ends with closing: Escape closes this dialog first
        ("<button onclick=\"dismiss('accept and close')\">Accept and close</button>", "escape"),
        ("<button onclick=\"dismiss('agree and close')\">Agree and close</button>", "escape"),
        ("<button onclick=\"dismiss('accept all and close')\">Accept all and close</button>", "escape"),
        # a consent that is not a plain accept is never pressed, also when its name says it closes
        ("<button onclick=\"dismiss('accept selected')\">Accept selected and close</button>", "escape"),
        ("<button onclick=\"dismiss('close and accept')\">Close and accept all</button>", "escape"),
        ("<button onclick=\"dismiss('save and close')\">Save and close</button>", "escape"),
        ("<button onclick=\"dismiss('consent')\">Close (consent to all cookies)</button>", "escape"),
        ("<button onclick=\"dismiss('skip and accept')\">Skip and accept all</button>", "escape"),
        # an operation on something of the user's is never a close, whatever verb starts it
        ("<button onclick=\"dismiss('close account')\">Close account</button>", "escape"),
        ("<button onclick=\"dismiss('cancel subscription')\">Cancel subscription</button>", "escape"),
    ],
    ids=[
        "a link named Close",
        "sign in to close",
        "close and sign in",
        "close terms and conditions",
        "a link inside the page",
        "accept and close",
        "agree and close",
        "accept all and close",
        "accept selected and close",
        "close and accept all",
        "save and close",
        "close consenting to all",
        "skip and accept all",
        "close account",
        "cancel subscription",
    ],
)
@pytest.mark.asyncio
async def test_a_control_is_read_by_what_it_does_before_the_word_close(controls: str, pressed: str | None) -> None:
    async with NotteSession(headless=True, dismiss_blocking_dialogs=True) as session:
        _ = await session.window.page.goto(_dialog(controls, escape=pressed == "escape", links=""))
        result = await session.aexecute(
            FillAction(selector="css=#q", value="hello", timeout=3000), raise_on_failure=False
        )
        url = session.window.page.url
        state = await _state(session)

    assert url.startswith("data:")
    assert result.success == (pressed is not None), result.message
    if pressed is None:
        assert "then retried once" not in result.message, result.message
    assert state == ({"dismissed": pressed, "value": "hello"} if pressed else {"value": ""})


@pytest.mark.asyncio
async def test_every_close_and_decline_control_is_tried_before_accepting() -> None:
    # the first close control does nothing; the page ignores Escape; "Reject all" works
    dead = '<button aria-label="Close" onclick="document.body.dataset.dead = 1">X</button>'
    reject = "<button onclick=\"dismiss('reject all')\">Reject all</button>"
    async with NotteSession(headless=True, dismiss_blocking_dialogs=True) as session:
        _ = await session.window.page.goto(_dialog(dead + AGREE + reject))
        result = await session.aexecute(
            FillAction(selector="css=#q", value="hello", timeout=3000), raise_on_failure=False
        )
        state = await _state(session)

    assert result.success, result.message
    assert state == {"dead": "1", "dismissed": "reject all", "value": "hello"}
    assert "its close control 'Close' had no effect, declined by its decline control 'Reject all'" in result.message


@pytest.mark.asyncio
async def test_a_control_the_page_rebuilt_does_not_end_the_dismissal() -> None:
    # the first close control does nothing but rebuild the footer: the next control found earlier is gone
    rebuild = (
        '<span id="footer"><button aria-label="Close" onclick="footer.innerHTML = footer.innerHTML">X</button>'
        "<button>Reject all</button></span>"
    )
    async with NotteSession(headless=True, dismiss_blocking_dialogs=True) as session:
        _ = await session.window.page.goto(_dialog(rebuild, escape=True))
        result = await session.aexecute(
            FillAction(selector="css=#q", value="hello", timeout=3000), raise_on_failure=False
        )
        state = await _state(session)

    assert result.success, result.message
    assert state == {"dismissed": "escape", "value": "hello"}
    assert (
        "its close control 'Close' had no effect, its decline control 'Reject all' had no effect, closed by Escape"
    ) in result.message, result.message


@pytest.mark.asyncio
async def test_a_dialog_that_shows_the_typed_text_past_its_first_words_is_not_quoted() -> None:
    # no heading: the label is the dialog's first words, cut inside the typed text
    words = "Before you go on, here is what you searched for last time: hello world"
    page = _url(
        f'{PAGE}{DISMISS}<div role="dialog" aria-modal="true" {BACKDROP}><p>{words}</p>'
        '<button aria-label="Close welcome modal" onclick="dismiss(\'close\')">X</button></div>'
    )
    async with NotteSession(headless=True, dismiss_blocking_dialogs=True) as session:
        _ = await session.window.page.goto(page)
        result = await session.aexecute(
            FillAction(selector="css=#q", value="hello world", timeout=3000), raise_on_failure=False
        )

    assert result.success, result.message
    assert result.message.endswith(
        "Dismissed 1 dialog blocking the element, then retried once: dialog (inert target): closed by its close control"
    ), result.message


@pytest.mark.asyncio
async def test_a_banner_over_the_element_and_another_dialog_on_the_page_are_left_alone() -> None:
    # a sticky banner covers the field (it is no dialog), and a chat panel with a dialog role is shown elsewhere
    page = _url(
        '<input id="q" oninput="this.value = \'\'">'
        '<div style="position:fixed;top:0;left:0;width:100%;height:80px">'
        "<button onclick=\"document.body.dataset.pressed = 'banner'\">Close</button></div>"
        '<div role="dialog" aria-label="Chat" style="position:fixed;bottom:0;right:0;width:200px;height:40px">'
        "<button onclick=\"document.body.dataset.pressed = 'chat'\">Close</button></div>"
    )
    async with NotteSession(headless=True, dismiss_blocking_dialogs=True) as session:
        _ = await session.window.page.goto(page)
        result = await session.aexecute(
            FillAction(selector="css=#q", value="hello", timeout=3000), raise_on_failure=False
        )
        state = await session.window.page.evaluate("() => ({...document.body.dataset})")

    assert not result.success
    assert "then retried once" not in result.message
    assert state == {}


@pytest.mark.asyncio
async def test_a_retry_that_fails_still_says_what_was_dismissed() -> None:
    # closing the dialog replaces the field with an element that takes no text: the retried fill fails in the driver
    page = _url(
        '<main inert><input id="q"></main>'
        "<script>function swap() { document.querySelector('[role=dialog]').remove();"
        " document.querySelector('main').outerHTML = '<main><div id=\"q\">closed</div></main>'; }</script>"
        f'<div role="dialog" aria-modal="true" {BACKDROP}><h2>Welcome</h2>'
        '<button aria-label="Close welcome modal" onclick="swap()">X</button></div>'
    )
    async with NotteSession(headless=True, dismiss_blocking_dialogs=True) as session:
        _ = await session.window.page.goto(page)
        result = await session.aexecute(
            FillAction(selector="css=#q", value="hello", timeout=3000), raise_on_failure=False
        )

    assert not result.success
    assert "Dismissed 1 dialog blocking the element, then retried once" in result.message, result.message


@pytest.mark.asyncio
async def test_the_dialog_is_dismissed_when_the_failure_could_not_name_it(monkeypatch: pytest.MonkeyPatch) -> None:
    # the look that names what is in the way for the failure's message found nothing in time
    monkeypatch.setattr(execution, "_IN_THE_WAY_S", 0.0)
    async with NotteSession(headless=True, dismiss_blocking_dialogs=True) as session:
        _ = await session.window.page.goto(_dialog(CLOSE))
        result = await session.aexecute(
            FillAction(selector="css=#q", value="hello", timeout=3000), raise_on_failure=False
        )
        state = await _state(session)

    assert result.success, result.message
    assert state == {"dismissed": "close", "value": "hello"}


@pytest.mark.asyncio
async def test_only_a_failure_the_page_refused_is_looked_at(monkeypatch: pytest.MonkeyPatch) -> None:
    # a timeout or a selector that finds nothing is not a refusal: the page is not looked at for a dialog then
    looked: list[InteractionAction] = []

    async def look(_window: BrowserWindow, action: InteractionAction) -> list[Dismissal]:
        looked.append(action)
        return []

    monkeypatch.setattr(execution, "dismiss_blocking_dialogs", look)
    async with NotteSession(headless=True, dismiss_blocking_dialogs=True) as session:
        _ = await session.window.page.goto(_dialog(CLOSE))
        missing = await session.aexecute(ClickAction(selector="css=#missing", timeout=500), raise_on_failure=False)
        refused = await session.aexecute(ClickAction(selector="css=#go", timeout=2000), raise_on_failure=False)

    assert not missing.success
    assert not refused.success
    # only the refused click was looked at
    assert len(looked) == 1


# an enabled button under a modal's backdrop: the page is not inert, and the pointer cannot reach the button
COVERED = _url(
    "<button id=\"go\" onclick=\"document.body.dataset.clicked = event.isTrusted ? 'pointer' : 'script'\">Go</button>"
    f'<div id="modal" role="dialog" aria-modal="true" {BACKDROP}><h2>Welcome</h2>'
    '<button aria-label="Close" onclick="document.body.dataset.dismissed = \'close\'; modal.remove()">X</button></div>'
)


@pytest.mark.parametrize("on", [False, True])
@pytest.mark.asyncio
async def test_a_click_a_dialog_covers_is_dismissed_for_rather_than_sent_by_script(on: bool) -> None:
    async with NotteSession(headless=True, dismiss_blocking_dialogs=on) as session:
        _ = await session.window.page.goto(COVERED)
        result = await session.aexecute(ClickAction(selector="css=#go", timeout=5000), raise_on_failure=False)
        state = await session.window.page.evaluate("() => ({...document.body.dataset})")

    assert result.success, result.message
    if on:
        assert state == {"dismissed": "close", "clicked": "pointer"}
        assert "dialog \"Welcome\" (covered target): closed by its close control 'Close'" in result.message
    else:
        # as before: the script click goes through the dialog, which stays
        assert state == {"clicked": "script"}


@pytest.mark.asyncio
async def test_a_dialog_away_from_a_part_the_page_made_inert_is_left_alone() -> None:
    # the page made its own form inert (it is loading); a settings dialog elsewhere did not do that
    page = _url(
        '<main><form inert><input id="q"></form></main>'
        '<div role="dialog" aria-modal="true" aria-label="Settings"'
        ' style="position:fixed;bottom:0;right:0;width:200px;height:60px">'
        "<button onclick=\"document.body.dataset.pressed = 'settings'\">Close</button></div>"
    )
    async with NotteSession(headless=True, dismiss_blocking_dialogs=True) as session:
        _ = await session.window.page.goto(page)
        result = await session.aexecute(
            FillAction(selector="css=#q", value="hello", timeout=3000), raise_on_failure=False
        )
        state = await session.window.page.evaluate("() => ({...document.body.dataset})")

    assert not result.success
    assert "then retried once" not in result.message
    assert "blocks the element" not in result.message
    assert state == {}


@pytest.mark.asyncio
async def test_a_target_in_a_native_popover_is_dismissed_without_escape_or_pointer() -> None:
    # the caller opened a picker (`popover="auto"`, no role), which Escape and a press outside it close; a cookie
    # dialog shown after it covers it
    page = _url(
        '<div id="picker" popover="auto" style="position:fixed;top:0;left:0;width:300px;height:200px;margin:0">'
        '<input id="search"></div>'
        '<div id="cookies" role="dialog" popover="manual"'
        ' style="position:fixed;top:0;left:0;width:400px;height:300px;margin:0">Allow optional cookies?'
        " <button onclick=\"document.body.dataset.dismissed = 'accept'; cookies.hidePopover()\">Accept</button></div>"
        "<script>picker.showPopover(); cookies.showPopover();"
        " document.addEventListener('input', e => { if (cookies.matches(':popover-open')) e.target.value = ''; });"
        "</script>"
    )
    async with NotteSession(headless=True, dismiss_blocking_dialogs=True) as session:
        _ = await session.window.page.goto(page)
        result = await session.aexecute(
            FillAction(selector="css=#search", value="EUR", timeout=3000), raise_on_failure=False
        )
        state = await session.window.page.evaluate(
            "() => ({...document.body.dataset, picker: picker.matches(':popover-open'), value: search.value})"
        )

    assert result.success, result.message
    assert state == {"dismissed": "accept", "picker": True, "value": "EUR"}
    assert "(covered target): accepted by its accept control 'Accept'" in result.message, result.message


@pytest.mark.asyncio
async def test_a_page_that_stops_answering_does_not_hold_the_dismissal(monkeypatch: pytest.MonkeyPatch) -> None:
    # whether the dialog is still shown is never answered: each control counts as having had no effect
    async def never(_dialog: ElementHandle) -> bool:
        _ = await asyncio.Event().wait()
        return True

    monkeypatch.setattr(dialogs, "_shown", never)
    async with NotteSession(headless=True, dismiss_blocking_dialogs=True) as session:
        _ = await session.window.page.goto(_dialog(CLOSE))
        result = await session.aexecute(
            FillAction(selector="css=#q", value="hello", timeout=3000), raise_on_failure=False
        )

    assert not result.success
    assert "A dialog blocks the element and could not be dismissed" in result.message, result.message
    assert "its close control 'Close welcome modal' had no effect" in result.message, result.message


@pytest.mark.parametrize("delivered", [True, False])
@pytest.mark.asyncio
async def test_a_dismiss_click_that_reached_the_page_is_not_sent_again(
    monkeypatch: pytest.MonkeyPatch, delivered: bool
) -> None:
    # the control's click times out: after its input was dispatched (a slow handler), or before (nothing reached it)
    async def click_or_tap(page: Page, target: Locator | ElementHandle, timeout_ms: float) -> None:
        log = "  - performing click action\n" if delivered else "  - waiting for element to be stable\n"
        if delivered:
            _ = await target.evaluate("(el) => el.click()")
        raise DriverTimeoutError(f"Timeout {timeout_ms:.0f}ms exceeded.\nCall log:\n{log}")

    monkeypatch.setattr(dialogs, "click_or_tap", click_or_tap)
    close = (
        '<button aria-label="Close welcome modal" onclick="document.body.dataset.clicks ='
        " Number(document.body.dataset.clicks || 0) + 1; dismiss('close')\">X</button>"
    )
    async with NotteSession(headless=True, dismiss_blocking_dialogs=True) as session:
        _ = await session.window.page.goto(_dialog(close))
        result = await session.aexecute(
            FillAction(selector="css=#q", value="hello", timeout=3000), raise_on_failure=False
        )
        state = await _state(session)

    assert result.success, result.message
    # sent once: by the timed-out click when it was delivered, by script otherwise
    assert state == {"clicks": "1", "dismissed": "close", "value": "hello"}


@pytest.mark.asyncio
async def test_a_dialog_on_a_touch_page_is_tapped_and_never_gets_escape() -> None:
    # Escape would close this dialog, but a phone has no Escape key: its accept control is tapped instead
    async with NotteSession(headless=True, dismiss_blocking_dialogs=True) as session:
        await emulate_phone(session.window.page)
        _ = await session.window.page.goto(_dialog(AGREE, escape=True))
        _ = await session.window.page.evaluate(
            "() => document.addEventListener('touchstart', () => { document.body.dataset.touched = '1'; })"
        )
        result = await session.aexecute(
            FillAction(selector="css=#q", value="hello", timeout=3000), raise_on_failure=False
        )
        state = await _state(session)

    assert result.success, result.message
    assert state == {"dismissed": "agree", "touched": "1", "value": "hello"}
    assert "Escape" not in result.message, result.message
    assert "accepted by its accept control 'Agree'" in result.message, result.message


@pytest.mark.asyncio
async def test_a_backdrop_beside_its_modal_panel_is_dismissed_for() -> None:
    # one overlay holds the backdrop and the panel side by side: the hit test returns the backdrop
    page = _url(
        "<button id=\"go\" onclick=\"document.body.dataset.clicked = event.isTrusted ? 'pointer' : 'script'\">Go</button>"
        f'<div id="overlay"><div {BACKDROP}></div>'
        '<div role="dialog" aria-modal="true" style="position:fixed;top:30%;left:30%;width:200px;height:100px">'
        '<h2>Welcome</h2><button aria-label="Close"'
        " onclick=\"document.body.dataset.dismissed = 'close'; overlay.remove()\">X</button></div></div>"
    )
    async with NotteSession(headless=True, dismiss_blocking_dialogs=True) as session:
        _ = await session.window.page.goto(page)
        result = await session.aexecute(ClickAction(selector="css=#go", timeout=5000), raise_on_failure=False)
        state = await session.window.page.evaluate("() => ({...document.body.dataset})")

    assert result.success, result.message
    assert state == {"dismissed": "close", "clicked": "pointer"}


# a native modal `<dialog>` (`showModal`): the rest of the page is inert without the `inert` attribute
NATIVE_MODAL = _url(
    '<main><input id="q"></main>'
    '<dialog id="modal"><h2>Welcome</h2><input id="email" autofocus oninput="document.body.dataset.email = this.value">'
    '<button aria-label="Close welcome modal" onclick="document.body.dataset.dismissed = \'close\'; modal.close()">'
    "X</button></dialog><script>modal.showModal()</script>"
)


@pytest.mark.parametrize("native", [False, True], ids=["inert attribute", "native modal"])
@pytest.mark.parametrize("clear", [True, False], ids=["replace", "append"])
@pytest.mark.asyncio
async def test_a_field_a_dialog_made_inert_gets_no_keys_before_the_dialog_is_dismissed(
    clear: bool, native: bool
) -> None:
    # the dialog's own field has the focus: keys sent to the inert field would go there, and an append changes nothing
    field = '<input id="email" autofocus oninput="document.body.dataset.email = this.value">'
    async with NotteSession(headless=True, dismiss_blocking_dialogs=True) as session:
        _ = await session.window.page.goto(NATIVE_MODAL if native else _dialog(field + CLOSE))
        result = await session.aexecute(
            FillAction(selector="css=#q", value="hello", clear_before_fill=clear, timeout=3000),
            raise_on_failure=False,
        )
        state = await _state(session)

    assert result.success, result.message
    assert state == {"dismissed": "close", "value": "hello"}
    assert "closed by its close control 'Close welcome modal'" in result.message, result.message


@pytest.mark.asyncio
async def test_a_close_named_for_accepting_is_not_pressed_before_declining() -> None:
    accepting = "<button onclick=\"dismiss('accept all')\">Close (accept all cookies)</button>"
    reject = "<button onclick=\"dismiss('reject all')\">Reject all</button>"
    async with NotteSession(headless=True, dismiss_blocking_dialogs=True) as session:
        _ = await session.window.page.goto(_dialog(accepting + reject, links=""))
        result = await session.aexecute(
            FillAction(selector="css=#q", value="hello", timeout=3000), raise_on_failure=False
        )
        state = await _state(session)

    assert result.success, result.message
    assert state == {"dismissed": "reject all", "value": "hello"}


@pytest.mark.asyncio
async def test_a_decline_that_names_consent_is_pressed_before_accepting() -> None:
    decline = "<button onclick=\"dismiss('decline consent')\">Decline consent</button>"
    accept = "<button onclick=\"dismiss('accept all')\">Accept all</button>"
    async with NotteSession(headless=True, dismiss_blocking_dialogs=True) as session:
        _ = await session.window.page.goto(_dialog(accept + decline, links=""))
        result = await session.aexecute(
            FillAction(selector="css=#q", value="hello", timeout=3000), raise_on_failure=False
        )
        state = await _state(session)

    assert result.success, result.message
    assert state == {"dismissed": "decline consent", "value": "hello"}


@pytest.mark.asyncio
async def test_a_field_in_the_top_modal_leaves_the_modal_under_it_alone() -> None:
    # two native modals: the field is in the one opened last, which takes input; the one under it is not in its way
    page = _url(
        '<dialog id="older"><h2>Older</h2><button aria-label="Close"'
        " onclick=\"document.body.dataset.dismissed = 'older'; older.close()\">X</button></dialog>"
        '<dialog id="newer"><input id="q" oninput="this.value = \'\'"></dialog>'
        "<script>older.showModal(); newer.showModal();</script>"
    )
    async with NotteSession(headless=True, dismiss_blocking_dialogs=True) as session:
        _ = await session.window.page.goto(page)
        result = await session.aexecute(
            FillAction(selector="css=#q", value="hello", timeout=3000), raise_on_failure=False
        )
        state = await session.window.page.evaluate("() => ({...document.body.dataset, older: older.open})")

    # the field keeps nothing: the fill fails, and nothing is dismissed for it
    assert not result.success
    assert "blocks the element" not in result.message, result.message
    assert state == {"older": True}


@pytest.mark.asyncio
async def test_a_control_name_of_any_length_is_cut_in_the_message() -> None:
    # page text of any length: a control that does nothing and the one that closes the dialog are named by first words
    long = "x" * 100_000
    dead = f'<button aria-label="Close {long}">X</button>'
    close = f'<button aria-label="No thanks {long}" onclick="dismiss(\'no thanks\')">X</button>'
    async with NotteSession(headless=True, dismiss_blocking_dialogs=True) as session:
        _ = await session.window.page.goto(_dialog(dead + close, links=""))
        result = await session.aexecute(
            FillAction(selector="css=#q", value="hello", timeout=3000), raise_on_failure=False
        )
        state = await _state(session)

    assert result.success, result.message
    assert state == {"dismissed": "no thanks", "value": "hello"}
    assert "its close control 'Close xxx" in result.message, result.message[-500:]
    assert "declined by its decline control 'No thanks xxx" in result.message, result.message[-500:]
    assert len(result.message) < 1_000, len(result.message)


@pytest.mark.asyncio
async def test_a_control_inside_a_link_that_leads_away_is_not_offered() -> None:
    # pressing the button inside the link would follow the link
    controls = '<a href="https://example.com/next"><span role="button">Close</span></a>' + NO_THANKS
    async with NotteSession(headless=True) as session:
        _ = await session.window.page.goto(_dialog(controls, links=""))
        names: list[str] = await session.window.page.evaluate(
            f"() => ({dialogs._BLOCKING_DIALOG})(document.querySelector('#q')).closeNames"  # pyright: ignore[reportPrivateUsage]
        )

    assert names == ["No thanks"]


@pytest.mark.asyncio
async def test_nothing_is_accepted_while_a_close_control_is_left_untried() -> None:
    # four close controls: the first three do nothing, the fourth is past the limit. Accepting would come before it
    dead = "".join(f'<button aria-label="Close {n}">X</button>' for n in range(3))
    fourth = "<button onclick=\"dismiss('close 4')\">Dismiss</button>"
    async with NotteSession(headless=True, dismiss_blocking_dialogs=True) as session:
        _ = await session.window.page.goto(_dialog(dead + fourth + AGREE, links=""))
        result = await session.aexecute(
            FillAction(selector="css=#q", value="hello", timeout=3000), raise_on_failure=False
        )
        state = await _state(session)

    assert not result.success
    assert "could not be dismissed" in result.message, result.message
    assert state == {"value": ""}


@pytest.mark.asyncio
async def test_cancel_comes_before_ok_on_a_touch_page() -> None:
    # no Escape on a phone: Cancel is tried before OK, which would apply what the dialog asks about
    controls = "<button onclick=\"dismiss('ok')\">OK</button><button onclick=\"dismiss('cancel')\">Cancel</button>"
    async with NotteSession(headless=True, dismiss_blocking_dialogs=True) as session:
        await emulate_phone(session.window.page)
        _ = await session.window.page.goto(_dialog(controls, links="", heading="Apply these settings?"))
        result = await session.aexecute(
            FillAction(selector="css=#q", value="hello", timeout=3000), raise_on_failure=False
        )
        state = await _state(session)

    assert result.success, result.message
    assert state == {"dismissed": "cancel", "value": "hello"}


@pytest.mark.asyncio
async def test_a_dialog_the_fill_opened_is_not_dismissed_and_the_fill_not_sent_again() -> None:
    # the field takes the code, clears itself and opens a confirmation over a now inert form: the input reached the
    # page, so the confirmation is its result, not what kept the text out
    page = _url(
        '<main><input id="q" oninput="document.body.dataset.inputs = Number(document.body.dataset.inputs || 0) + 1;'
        " this.value = ''; document.querySelector('main').inert = true; scanned.hidden = false\"></main>"
        f'<div id="scanned" hidden role="dialog" aria-modal="true" {BACKDROP}><h2>Code scanned</h2>'
        '<button aria-label="Close" onclick="document.body.dataset.dismissed = \'close\'; scanned.hidden = true">'
        "X</button></div>"
    )
    async with NotteSession(headless=True, dismiss_blocking_dialogs=True) as session:
        _ = await session.window.page.goto(page)
        result = await session.aexecute(
            FillAction(selector="css=#q", value="hello", timeout=3000), raise_on_failure=False
        )
        state = await session.window.page.evaluate("() => ({...document.body.dataset})")

    assert not result.success
    assert "then retried once" not in result.message, result.message
    assert "dismissed" not in state
    # one fill reached the field (its first input event made the form inert: no other key got in)
    assert state["inputs"] == "1", state


@pytest.mark.parametrize("clear", [True, False], ids=["replace", "append"])
@pytest.mark.asyncio
async def test_a_field_in_a_modal_under_a_newer_one_gets_no_keys_before_it_is_dismissed(clear: bool) -> None:
    page = _url(
        '<dialog id="editor"><input id="q"></dialog>'
        '<dialog id="signin"><h2>Sign in</h2><input id="email" autofocus'
        ' oninput="document.body.dataset.email = this.value">'
        '<button aria-label="Close" onclick="document.body.dataset.dismissed = \'close\'; signin.close()">X</button>'
        "</dialog><script>editor.showModal(); signin.showModal();</script>"
    )
    async with NotteSession(headless=True, dismiss_blocking_dialogs=True) as session:
        _ = await session.window.page.goto(page)
        result = await session.aexecute(
            FillAction(selector="css=#q", value="hello", clear_before_fill=clear, timeout=3000),
            raise_on_failure=False,
        )
        state = await _state(session)

    assert result.success, result.message
    assert state == {"dismissed": "close", "value": "hello"}


# a web component whose field is in its shadow root
FIELD_COMPONENT = (
    "<script>customElements.define('my-field', class extends HTMLElement { constructor() { super();"
    " this.attachShadow({mode: 'open'}).innerHTML = '<input id=\"inner\">'; } });</script>"
)


async def _inner_value(session: NotteSession) -> str:
    return await session.window.page.evaluate(
        "() => document.querySelector('my-field').shadowRoot.querySelector('input').value"
    )


@pytest.mark.asyncio
async def test_a_field_in_a_shadow_root_of_an_inert_part_gets_no_keys_before_the_dialog_is_dismissed() -> None:
    page = _url(
        f"{FIELD_COMPONENT}<main inert><my-field></my-field></main>{DISMISS}"
        f'<div role="dialog" aria-modal="true" {BACKDROP}><h2>Welcome</h2>'
        '<input id="email" autofocus oninput="document.body.dataset.email = this.value">'
        f"{CLOSE}</div>"
    )
    async with NotteSession(headless=True, dismiss_blocking_dialogs=True) as session:
        _ = await session.window.page.goto(page)
        result = await session.aexecute(
            FillAction(selector="css=my-field input", value="hello", clear_before_fill=False, timeout=3000),
            raise_on_failure=False,
        )
        state = await session.window.page.evaluate("() => ({...document.body.dataset})")
        value = await _inner_value(session)

    assert result.success, result.message
    assert state == {"dismissed": "close"}
    assert value == "hello"


@pytest.mark.asyncio
async def test_a_field_in_a_shadow_root_of_the_modal_on_top_is_filled_and_the_modal_left_open() -> None:
    page = _url(
        f'{FIELD_COMPONENT}<dialog id="modal"><h2>Profile</h2><my-field></my-field>'
        '<button aria-label="Close" onclick="document.body.dataset.dismissed = \'close\'; modal.close()">X</button>'
        "</dialog><script>modal.showModal()</script>"
    )
    async with NotteSession(headless=True, dismiss_blocking_dialogs=True) as session:
        _ = await session.window.page.goto(page)
        result = await session.aexecute(
            FillAction(selector="css=my-field input", value="hello", timeout=3000), raise_on_failure=False
        )
        state = await session.window.page.evaluate("() => ({...document.body.dataset, open: modal.open})")
        value = await _inner_value(session)

    assert result.success, result.message
    assert "Dismissed" not in result.message, result.message
    assert state == {"open": True}
    assert value == "hello"


@pytest.mark.asyncio
async def test_a_control_input_the_page_holds_does_not_hold_the_dismissal(monkeypatch: pytest.MonkeyPatch) -> None:
    # the input is sent but never acknowledged (a handler holds the page): it is not sent again by script either
    async def held(page: Page, target: Locator | ElementHandle, timeout_ms: float) -> None:
        _ = await asyncio.Event().wait()

    monkeypatch.setattr(dialogs, "click_or_tap", held)
    monkeypatch.setattr(dialogs, "INPUT_S", 0.5)
    async with NotteSession(headless=True, dismiss_blocking_dialogs=True) as session:
        _ = await session.window.page.goto(_dialog(CLOSE + AGREE))
        result = await session.aexecute(
            FillAction(selector="css=#q", value="hello", timeout=3000), raise_on_failure=False
        )
        state = await _state(session)

    assert not result.success
    assert "could not be dismissed" in result.message, result.message
    assert "its close control 'Close welcome modal' had no effect" in result.message, result.message
    assert state == {"value": ""}


@pytest.mark.asyncio
async def test_no_control_is_used_after_one_whose_input_is_still_pending(monkeypatch: pytest.MonkeyPatch) -> None:
    # the close control's input is held by the page; Agree would work, but both inputs could then reach the page
    real_click_or_tap = dialogs.click_or_tap

    async def held_close(page: Page, target: Locator | ElementHandle, timeout_ms: float) -> None:
        if await target.get_attribute("aria-label") == "Close welcome modal":
            _ = await asyncio.Event().wait()
        await real_click_or_tap(page, target, timeout_ms)

    monkeypatch.setattr(dialogs, "click_or_tap", held_close)
    monkeypatch.setattr(dialogs, "INPUT_S", 0.5)
    async with NotteSession(headless=True, dismiss_blocking_dialogs=True) as session:
        _ = await session.window.page.goto(_dialog(CLOSE + AGREE, escape=True))
        result = await session.aexecute(
            FillAction(selector="css=#q", value="hello", timeout=3000), raise_on_failure=False
        )
        state = await _state(session)

    assert not result.success
    assert (
        'could not be dismissed: dialog "Welcome" (inert target): '
        "its close control 'Close welcome modal' had no effect, still shown"
    ) in result.message, result.message[-300:]
    # neither Escape nor Agree was used after the pending close
    assert state == {"value": ""}


@pytest.mark.asyncio
async def test_a_dialog_that_goes_away_while_input_is_pending_is_not_counted_as_dismissed(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # the dialog goes away on its own while the close control's input is held: the input may still reach the page,
    # so the action is not sent again
    async def held_after_closing(page: Page, target: Locator | ElementHandle, timeout_ms: float) -> None:
        # the driver's isolated world shares the DOM, not the page's functions
        _ = await page.evaluate(
            "() => { document.body.dataset.dismissed = 'timer'; document.querySelector('[role=dialog]').remove();"
            " document.querySelector('main').inert = false; }"
        )
        _ = await asyncio.Event().wait()

    monkeypatch.setattr(dialogs, "click_or_tap", held_after_closing)
    monkeypatch.setattr(dialogs, "INPUT_S", 0.5)
    async with NotteSession(headless=True, dismiss_blocking_dialogs=True) as session:
        _ = await session.window.page.goto(_dialog(CLOSE + AGREE))
        result = await session.aexecute(
            FillAction(selector="css=#q", value="hello", timeout=3000), raise_on_failure=False
        )
        state = await _state(session)

    assert not result.success
    assert "then retried once" not in result.message, result.message[-300:]
    assert "its close control 'Close welcome modal' had no effect, still shown" in result.message, result.message[-300:]
    assert state == {"dismissed": "timer", "value": ""}


@pytest.mark.asyncio
async def test_a_cancelled_dismissal_cancels_the_control_input(monkeypatch: pytest.MonkeyPatch) -> None:
    started = asyncio.Event()
    cancelled = asyncio.Event()

    async def held(page: Page, target: Locator | ElementHandle, timeout_ms: float) -> None:
        started.set()
        try:
            _ = await asyncio.Event().wait()
        except asyncio.CancelledError:
            cancelled.set()
            raise

    monkeypatch.setattr(dialogs, "click_or_tap", held)
    async with NotteSession(headless=True) as session:
        _ = await session.window.page.goto(_dialog(CLOSE))
        control = await session.window.page.query_selector("[aria-label='Close welcome modal']")
        assert control is not None
        clicking = asyncio.ensure_future(dialogs._click(session.window, control, pointer=True))  # pyright: ignore[reportPrivateUsage]
        _ = await asyncio.wait_for(started.wait(), 5)
        _ = clicking.cancel()
        with pytest.raises(asyncio.CancelledError):
            await clicking
        _ = await asyncio.wait_for(cancelled.wait(), 5)


async def _stalled() -> None:
    """A page call that never answers (a handler holds the page)."""
    _ = await asyncio.Event().wait()


@pytest.mark.parametrize("look", ["blocking check", "dialog look"])
@pytest.mark.asyncio
async def test_a_handle_cleanup_after_the_deadline_does_not_hold_the_caller(
    monkeypatch: pytest.MonkeyPatch, look: str
) -> None:
    # the page stops answering: the look runs out of time, then its cleanup (disposing the target's handle) starts
    # after that deadline and must end on its own
    async with NotteSession(headless=True, dismiss_blocking_dialogs=True) as session:
        page = session.window.page
        _ = await page.goto(_dialog(CLOSE))
        action = FillAction(selector="css=#q", value="hello")
        with monkeypatch.context() as patched:
            patched.setattr(JSHandle, "dispose", lambda _self: _stalled())
            patched.setattr(ElementHandle, "dispose", lambda _self: _stalled())
            patched.setattr(page, "evaluate", lambda *_args, **_kwargs: _stalled())
            patched.setattr(page, "evaluate_handle", lambda *_args, **_kwargs: _stalled())
            patched.setattr(dialogs, "LOOK_S", 0.5)
            if look == "blocking check":
                result = await asyncio.wait_for(dialogs.blocked_by_dialog(session.window, page.locator("#q")), 10)
                assert result is None
            else:
                assert await asyncio.wait_for(dialogs.dismiss_blocking_dialogs(session.window, action), 10) == []


def test_only_actions_on_a_selector_are_looked_at() -> None:
    assert retries_after_dismissal(ClickAction(selector="css=#go"))
    assert retries_after_dismissal(FillAction(selector="css=#q", value="hello"))
    # an observed element is left as it is
    assert not retries_after_dismissal(ClickAction(id="I1"))
