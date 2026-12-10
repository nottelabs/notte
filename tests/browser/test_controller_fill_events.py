"""A fill leaves a text field as a person who typed into it does: the page sees the release of the last key, then the
field's `change` and `blur` as it is left, and the focus goes back to the field.

Playwright's `fill` inserts the text in one `input` event and keeps the focus in the field. A sign-in form that
enables its submit button from a `keyup`, `change` or `blur` handler kept it disabled, and the click that followed
failed with "Element is disabled" without sending anything.
"""

from collections.abc import AsyncIterator

import pytest
import pytest_asyncio
from notte_browser.session import NotteSession
from notte_core.actions import ClickAction, FillAction, PressKeyAction

# Records the events a field gets, in order, as "type:key:trusted" (the key of key events only), in the DOM:
# page.evaluate runs in an isolated world.
RECORDER = """<script>
const seen = [];
for (const type of ["keydown", "keyup", "input", "change", "blur", "focusout", "focus", "focusin"]) {
    document.addEventListener(type, (event) => {
        if (!(event.target instanceof Element) || !event.target.matches("[data-watch]")) return;
        seen.push([type, event.key || "", event.isTrusted ? "trusted" : "untrusted"].join(":"));
        document.documentElement.dataset.seen = JSON.stringify(seen);
    }, true);
}
</script>"""

# A sign-in form whose button the page enables from `EVENT` alone, as hyatt.com's does from `blur change keyup`.
SIGN_IN = """<form id="form" onsubmit="event.preventDefault(); document.body.dataset.sent = this.email.value">
<input id="email" name="email" type="email" data-watch>
<button id="submit" disabled>Sign In</button>
</form>
<script>
document.getElementById("email").addEventListener("EVENT", (event) => {
    document.getElementById("submit").disabled = !event.target.value.includes("@");
});
</script>"""


@pytest_asyncio.fixture(loop_scope="function")
async def session() -> AsyncIterator[NotteSession]:
    async with NotteSession(headless=True) as session:
        yield session


async def _open(session: NotteSession, page: str) -> None:
    await session.window.page.set_content(f"<html><body>{page}{RECORDER}</body></html>")


async def _seen(session: NotteSession) -> list[str]:
    return await session.window.page.evaluate("JSON.parse(document.documentElement.dataset.seen || '[]')")


async def _focused(session: NotteSession) -> str:
    return await session.window.page.evaluate("document.activeElement.id")


@pytest.mark.asyncio
@pytest.mark.parametrize("event", ["keyup", "change", "blur"])
async def test_a_button_the_page_enables_after_typing_is_clicked(session: NotteSession, event: str) -> None:
    await _open(session, SIGN_IN.replace("EVENT", event))
    _ = await session.aexecute(FillAction(selector="#email", value="probe@example.com"), raise_on_failure=True)
    result = await session.aexecute(ClickAction(selector="#submit", timeout=3000), raise_on_failure=False)
    assert result.success, result.message
    assert await session.window.page.locator("body").get_attribute("data-sent") == "probe@example.com"


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "field",
    ['<input id="f" data-watch>', '<textarea id="f" data-watch></textarea>', '<input id="f" type="number" data-watch>'],
)
async def test_a_text_field_gets_the_last_key_then_is_left_and_focused_again(session: NotteSession, field: str) -> None:
    await _open(session, field)
    _ = await session.aexecute(FillAction(selector="#f", value="42"), raise_on_failure=True)
    seen = await _seen(session)
    # the insert, the release of its last key, leaving the field, and coming back to it
    assert seen[seen.index("input::trusted") :] == [
        "input::trusted",
        "keyup:2:trusted",
        "change::trusted",
        "blur::trusted",
        "focusout::trusted",
        "focus::trusted",
        "focusin::trusted",
    ]
    assert "keydown" not in " ".join(seen)
    assert await _focused(session) == "f"


@pytest.mark.asyncio
async def test_the_next_key_reaches_the_field_after_its_text(session: NotteSession) -> None:
    await _open(session, '<input id="f" data-watch>')
    _ = await session.aexecute(FillAction(selector="#f", value="abc"), raise_on_failure=True)
    _ = await session.aexecute(PressKeyAction(key="d"), raise_on_failure=True)
    assert await session.window.page.locator("#f").input_value() == "abcd"


@pytest.mark.asyncio
async def test_enter_after_a_fill_submits_the_form(session: NotteSession) -> None:
    await _open(session, SIGN_IN.replace("EVENT", "change").replace(" disabled>", ">"))
    _ = await session.aexecute(FillAction(selector="#email", value="probe@example.com"), raise_on_failure=True)
    _ = await session.aexecute(PressKeyAction(key="Enter"), raise_on_failure=True)
    assert await session.window.page.locator("body").get_attribute("data-sent") == "probe@example.com"


@pytest.mark.asyncio
async def test_a_text_ending_with_a_key_outside_the_us_layout_is_only_left(session: NotteSession) -> None:
    await _open(session, '<input id="f" data-watch>')
    _ = await session.aexecute(FillAction(selector="#f", value="café"), raise_on_failure=True)
    seen = await _seen(session)
    assert not [event for event in seen if event.startswith("key")]
    assert "change::trusted" in seen and "blur::trusted" in seen
    assert await _focused(session) == "f"


@pytest.mark.asyncio
async def test_appended_text_gets_the_same_events(session: NotteSession) -> None:
    await _open(session, '<input id="f" value="ab" data-watch>')
    _ = await session.aexecute(FillAction(selector="#f", value="c", clear_before_fill=False), raise_on_failure=True)
    assert await session.window.page.locator("#f").input_value() == "abc"
    seen = await _seen(session)
    assert seen[seen.index("keyup:c:trusted") :][:3] == ["keyup:c:trusted", "change::trusted", "blur::trusted"]


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "field",
    [
        '<input id="f" role="combobox" aria-expanded="false" data-watch>',
        '<input id="f" aria-autocomplete="list" data-watch>',
        '<input id="f" aria-haspopup="listbox" data-watch>',
        '<input id="f" list="cities" data-watch><datalist id="cities"><option value="Paris"></datalist>',
        '<div role="combobox"><input id="f" data-watch></div>',
    ],
    ids=["combobox", "autocomplete", "popup", "datalist", "inside a combobox"],
)
async def test_a_field_with_suggestions_gets_the_key_and_keeps_the_focus(session: NotteSession, field: str) -> None:
    # leaving it would close the suggestions the next action picks from
    await _open(session, field)
    _ = await session.aexecute(FillAction(selector="#f", value="Paris"), raise_on_failure=True)
    seen = await _seen(session)
    assert "keyup:s:trusted" in seen
    assert "blur::trusted" not in seen and "change::trusted" not in seen
    assert await _focused(session) == "f"


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("field", "value"),
    [
        ('<input id="f" type="date" data-watch>', "2026-12-08"),
        ('<div id="f" contenteditable="true" data-watch></div>', "text"),
    ],
    ids=["date", "contenteditable"],
)
async def test_a_field_whose_value_is_set_is_not_left(session: NotteSession, field: str, value: str) -> None:
    # Playwright gives a date its `input` and `change`, and a contenteditable host has no `change`
    await _open(session, field)
    _ = await session.aexecute(FillAction(selector="#f", value=value), raise_on_failure=True)
    seen = await _seen(session)
    assert "blur::trusted" not in seen
    assert not [event for event in seen if event.startswith("key")]


@pytest.mark.asyncio
async def test_a_field_the_page_left_keeps_the_focus_where_the_page_put_it(session: NotteSession) -> None:
    # a one-time code box that goes on to the next one at its last digit
    await _open(
        session,
        '<input id="f" maxlength="3" oninput="if (this.value.length === 3) next.focus()" data-watch><input id="next">',
    )
    _ = await session.aexecute(FillAction(selector="#f", value="123"), raise_on_failure=True)
    assert await _focused(session) == "next"
    assert not [event for event in await _seen(session) if event.startswith("keyup")]


@pytest.mark.asyncio
async def test_a_blur_handler_that_moves_the_focus_keeps_it_there(session: NotteSession) -> None:
    await _open(session, '<input id="f" onblur="next.focus()" data-watch><input id="next">')
    _ = await session.aexecute(FillAction(selector="#f", value="abc"), raise_on_failure=True)
    assert await _focused(session) == "next"


@pytest.mark.asyncio
async def test_a_field_typed_key_by_key_gets_no_extra_key(session: NotteSession) -> None:
    # a mask that refuses letters and reverts other values: typed key by key after the fill (`_retype`)
    await _open(
        session,
        """<input id="f" data-watch>
<script>
const f = document.getElementById("f");
let kept = "";
f.addEventListener("keydown", (e) => { if (e.key.length === 1 && !/[0-9]/.test(e.key)) e.preventDefault(); });
f.addEventListener("input", () => { if (/^[0-9]*$/.test(f.value)) kept = f.value; else f.value = kept; });
</script>""",
    )
    _ = await session.aexecute(FillAction(selector="#f", value="415 555"), raise_on_failure=True)
    assert await session.window.page.locator("#f").input_value() == "415555"
    seen = await _seen(session)
    keyups = [event for event in seen if event.startswith("keyup")]
    keydowns = [event for event in seen if event.startswith("keydown")]
    assert len(keyups) == len(keydowns)
    assert seen[-5:] == ["change::trusted", "blur::trusted", "focusout::trusted", "focus::trusted", "focusin::trusted"]


@pytest.mark.asyncio
async def test_a_field_in_a_frame_is_left_and_focused_again(session: NotteSession) -> None:
    await _open(session, f"<iframe id=\"frame\" srcdoc='{SIGN_IN.replace('EVENT', 'blur')}{RECORDER}'></iframe>")
    frame = session.window.page.frame_locator("#frame")
    await frame.locator("#email").wait_for()
    selector = {"css_selector": "#email", "in_iframe": True, "iframe_parent_css_selectors": ["#frame"]}
    _ = await session.aexecute(FillAction(selector=selector, value="probe@example.com"), raise_on_failure=True)
    assert await frame.locator("#submit").is_enabled()
    assert await frame.locator("#email").evaluate("el => el.ownerDocument.activeElement === el")


@pytest.mark.asyncio
async def test_a_field_the_page_replaces_while_typing_is_the_one_left(session: NotteSession) -> None:
    # a component that renders a new input on its first change, with the value and the focus
    page = """<input id="f" name="email" data-watch>
<script>
document.getElementById("f").addEventListener("input", (event) => {
    const next = event.target.cloneNode();
    next.value = event.target.value;
    event.target.replaceWith(next);
    next.focus();
}, { once: true });
</script>"""
    await _open(session, page)
    _ = await session.aexecute(FillAction(selector="#f", value="abc"), raise_on_failure=True)
    seen = await _seen(session)
    # the old field's change and blur come as the page removes it; the replacement, focused, is the one left
    assert seen[-5:] == [
        "keyup:c:trusted",
        "blur::trusted",
        "focusout::trusted",
        "focus::trusted",
        "focusin::trusted",
    ]


@pytest.mark.asyncio
async def test_a_field_whose_last_key_opens_suggestions_keeps_the_focus(session: NotteSession) -> None:
    # an autocomplete that becomes a combobox, with its list open, from its `keyup` handler
    page = """<input id="f" data-watch><ul id="list" hidden><li>Paris</li></ul>
<script>
document.getElementById("f").addEventListener("keyup", (event) => {
    event.target.setAttribute("aria-expanded", "true");
    document.getElementById("list").hidden = false;
});
document.getElementById("f").addEventListener("blur", () => { document.getElementById("list").hidden = true; });
</script>"""
    await _open(session, page)
    _ = await session.aexecute(FillAction(selector="#f", value="Paris"), raise_on_failure=True)
    seen = await _seen(session)
    assert "keyup:s:trusted" in seen
    assert "blur::trusted" not in seen
    assert await session.window.page.locator("#list").is_visible()
    assert await _focused(session) == "f"


@pytest.mark.asyncio
async def test_appended_text_leaves_the_field_the_page_replaces(session: NotteSession) -> None:
    page = """<input id="f" name="email" value="ab" data-watch>
<script>
document.getElementById("f").addEventListener("input", (event) => {
    const next = event.target.cloneNode();
    next.value = event.target.value;
    event.target.replaceWith(next);
    next.focus();
}, { once: true });
</script>"""
    await _open(session, page)
    _ = await session.aexecute(FillAction(selector="#f", value="c", clear_before_fill=False), raise_on_failure=True)
    assert await session.window.page.locator("#f").input_value() == "abc"
    seen = await _seen(session)
    assert seen[-5:] == [
        "keyup:c:trusted",
        "blur::trusted",
        "focusout::trusted",
        "focus::trusted",
        "focusin::trusted",
    ]


@pytest.mark.asyncio
async def test_a_blur_handler_in_a_frame_that_moves_the_focus_out_of_it_keeps_it_there(session: NotteSession) -> None:
    # the frame's source is an attribute of the page: its own attribute's quotes are escaped twice
    field = '<input id="email" onblur="parent.document.getElementById(&amp;quot;next&amp;quot;).focus()" data-watch>'
    await _open(session, f'<iframe id="frame" srcdoc=\'{field}{RECORDER}\'></iframe><input id="next">')
    frame = session.window.page.frame_locator("#frame")
    await frame.locator("#email").wait_for()
    selector = {"css_selector": "#email", "in_iframe": True, "iframe_parent_css_selectors": ["#frame"]}
    _ = await session.aexecute(FillAction(selector=selector, value="abc"), raise_on_failure=True)
    assert await _focused(session) == "next"
    assert not await frame.locator("#email").evaluate("el => el.ownerDocument.activeElement === el")


@pytest.mark.asyncio
async def test_a_field_its_last_key_replaces_is_the_one_left(session: NotteSession) -> None:
    # a component that renders a new input on its first key release, with the value and the focus
    page = """<input id="f" name="email" data-watch><button id="submit" disabled>Sign In</button>
<script>
document.getElementById("f").addEventListener("keyup", (event) => {
    const next = event.target.cloneNode();
    next.value = event.target.value;
    next.addEventListener("blur", () => { document.getElementById("submit").disabled = false; });
    event.target.replaceWith(next);
    next.focus();
}, { once: true });
</script>"""
    await _open(session, page)
    _ = await session.aexecute(FillAction(selector="#f", value="abc"), raise_on_failure=True)
    assert await session.window.page.locator("#submit").is_enabled()
    assert await _focused(session) == "f"


@pytest.mark.asyncio
async def test_a_field_in_a_frame_whose_input_moves_the_focus_out_of_it_gets_nothing_more(
    session: NotteSession,
) -> None:
    # the frame's source is an attribute of the page: its own attribute's quotes are escaped twice
    field = '<input id="email" oninput="parent.document.getElementById(&amp;quot;next&amp;quot;).focus()" data-watch>'
    page = f'<iframe id="frame" srcdoc=\'{field}{RECORDER}\'></iframe><input id="next" data-watch>'
    await _open(session, page)
    frame = session.window.page.frame_locator("#frame")
    await frame.locator("#email").wait_for()
    selector = {"css_selector": "#email", "in_iframe": True, "iframe_parent_css_selectors": ["#frame"]}
    _ = await session.aexecute(FillAction(selector=selector, value="abc"), raise_on_failure=True)
    assert await _focused(session) == "next"
    # the key the fill releases would have reached the page's field
    assert not [event for event in await _seen(session) if event.startswith("key")]


@pytest.mark.asyncio
async def test_pasted_appended_text_leaves_the_field_the_page_replaces(session: NotteSession) -> None:
    # an indented text is pasted (`text_contains_tabs`); the page renders a new input as it gets it
    page = """<input id="f" name="email" value="ab" data-watch><button id="submit" disabled>Next</button>
<script>
document.getElementById("f").addEventListener("input", (event) => {
    const next = event.target.cloneNode();
    next.value = event.target.value;
    next.addEventListener("blur", () => { document.getElementById("submit").disabled = false; });
    event.target.replaceWith(next);
    next.focus();
}, { once: true });
</script>"""
    await _open(session, page)
    _ = await session.aexecute(FillAction(selector="#f", value=" c", clear_before_fill=False), raise_on_failure=True)
    assert await session.window.page.locator("#f").input_value() == "ab c"
    assert await session.window.page.locator("#submit").is_enabled()
    assert await _focused(session) == "f"
