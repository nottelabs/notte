"""`observe()` reads the live state of form controls (value, checked, select options) into `DomNode.state`,
without changing the action ids. The page description renders it inline (`checked`, `value="..."`)."""

from collections.abc import AsyncIterator
from typing import Literal
from urllib.parse import quote

import pytest
import pytest_asyncio
from notte_browser.session import NotteSession
from notte_core.element_state import ElementState, SelectOption, page_fingerprint

PAGE = """
<form>
  <label>Name <input id="name" name="name" value="initial"></label>
  <label>Secret <input id="secret" type="password" name="secret"></label>
  <label>Terms <input id="terms" type="checkbox" name="terms"></label>
  <label>Country
    <select id="country" name="country">
      <option value="fr">France</option>
      <option value="us" selected>United States</option>
      <optgroup label="Closed" disabled><option value="xx">Nowhere</option></optgroup>
    </select>
  </label>
  <textarea id="bio" name="bio"></textarea>
  <div id="rich" contenteditable="true" role="textbox">Rich text</div>
  <button id="menu" type="button" aria-expanded="false">Menu</button>
  <div id="toggle" role="switch" aria-checked="true" tabindex="0">Dark mode</div>
  <button type="submit">Send</button>
</form>
"""


def _data_url(html: str) -> str:
    # observe() returns an empty observation on about:blank, so the page gets a (data:) URL
    return f"data:text/html,{quote(html)}"


@pytest_asyncio.fixture(loop_scope="function")
async def session() -> AsyncIterator[NotteSession]:
    async with NotteSession(headless=True) as session:
        _ = await session.window.page.goto(_data_url(PAGE))
        yield session


def _state_by_selector(session: NotteSession) -> dict[str, ElementState | None]:
    states: dict[str, ElementState | None] = {}
    for node in session.snapshot.interaction_nodes():
        attrs = node.attributes
        if attrs is not None and attrs.id_name is not None:
            states[attrs.id_name] = node.state
    return states


async def _render(session: NotteSession) -> tuple[str, list[tuple[str, str, str | None]]]:
    obs = await session.aobserve()
    return obs.space.description, [(a.id, a.type, a.text_label) for a in obs.space.interaction_actions]


@pytest.mark.asyncio
async def test_observe_reads_the_initial_state(session: NotteSession) -> None:
    _ = await session.aobserve()
    states = _state_by_selector(session)

    assert states["name"] == ElementState(value="initial")
    assert states["secret"] == ElementState(filled=False)
    assert states["terms"] == ElementState(checked=False)
    country = states["country"]
    assert country is not None
    assert country.value == "us"
    assert country.options == (
        SelectOption(value="fr", label="France"),
        SelectOption(value="us", label="United States", selected=True),
        SelectOption(value="xx", label="Nowhere", disabled=True),
    )
    assert [option.label for option in country.selected_options] == ["United States"]
    assert states["bio"] == ElementState(value="")
    assert states["rich"] == ElementState(value="Rich text")
    assert states["menu"] == ElementState(expanded=False)
    assert states["toggle"] == ElementState(checked=True)


@pytest.mark.asyncio
async def test_observe_reads_values_changed_after_load(session: NotteSession) -> None:
    before_description, before_actions = await _render(session)
    before_fingerprint = session.snapshot.fingerprint()

    page = session.window.page
    await page.fill("#name", "typed by the user")
    await page.fill("#secret", "hunter2" * 50)
    await page.check("#terms")
    _ = await page.select_option("#country", "fr")
    await page.fill("#bio", "x" * 500)

    after_description, after_actions = await _render(session)
    states = _state_by_selector(session)

    assert states["name"] == ElementState(value="typed by the user")
    # password values are never read
    assert states["secret"] == ElementState(filled=True)
    assert all("hunter2" not in state.digest() for state in session.snapshot.element_states().values())
    assert states["terms"] == ElementState(checked=True)
    country = states["country"]
    assert country is not None and country.value == "fr"
    assert [option.value for option in country.selected_options] == ["fr"]
    bio = states["bio"]
    assert bio is not None and bio.value == "x" * 200 and bio.value_truncated

    # same ids, types and labels; the description says what each control now holds
    assert after_actions == before_actions
    changed = set(after_description.splitlines()) - set(before_description.splitlines())
    assert {line.split("[:]", 1)[1] for line in changed} == {
        '<input name="name" value="typed by the user"></input>',
        '<input type="checkbox" name="terms" checked></input>',
        '<select name="country" value="France">France',
        f'<textarea name="bio" value="{"x" * 60}..."></textarea>',
    }
    # a password's value is never read, so never rendered
    assert "hunter2" not in after_description
    # ...and the fingerprint sees the change
    assert session.snapshot.fingerprint() != before_fingerprint


@pytest.mark.asyncio
async def test_fingerprint_is_stable_when_nothing_changes(session: NotteSession) -> None:
    _ = await session.aobserve()
    first = session.snapshot.fingerprint()
    _ = await session.aobserve()
    assert session.snapshot.fingerprint() == first


@pytest.mark.asyncio
async def test_select_options_are_capped_but_keep_the_selected_one(session: NotteSession) -> None:
    options = "".join(f'<option value="v{i}"{" selected" if i == 70 else ""}>Option {i}</option>' for i in range(80))
    _ = await session.window.page.goto(_data_url(f'<select id="many">{options}</select>'))
    _ = await session.aobserve()
    state = _state_by_selector(session)["many"]

    assert state is not None and state.options is not None
    assert state.options_truncated
    assert len(state.options) == 51
    assert state.options[-1] == SelectOption(value="v70", label="Option 70", selected=True)


def test_page_fingerprint_depends_on_url_ids_labels_and_state() -> None:
    base = page_fingerprint("https://a.test", [("I1", "Name", ElementState(value="a"))])
    assert base == page_fingerprint("https://a.test", [("I1", "Name", ElementState(value="a"))])
    assert base != page_fingerprint("https://b.test", [("I1", "Name", ElementState(value="a"))])
    assert base != page_fingerprint("https://a.test", [("I2", "Name", ElementState(value="a"))])
    assert base != page_fingerprint("https://a.test", [("I1", "Email", ElementState(value="a"))])
    assert base != page_fingerprint("https://a.test", [("I1", "Name", ElementState(value="b"))])
    assert base != page_fingerprint("https://a.test", [("I1", "Name", None)])


@pytest.mark.asyncio
@pytest.mark.parametrize("selector", ["#name", "#bio", "#rich"])
async def test_fingerprint_detects_changes_after_value_cap(session: NotteSession, selector: str) -> None:
    page = session.window.page
    prefix = "x" * 200
    await page.fill(selector, prefix + "first suffix")
    _ = await session.aobserve()
    before = _state_by_selector(session)[selector[1:]]
    fingerprint = session.snapshot.fingerprint()

    await page.fill(selector, prefix + "second suffix")
    _ = await session.aobserve()
    after = _state_by_selector(session)[selector[1:]]
    assert before is not None and after is not None
    assert before.value == after.value == prefix
    assert before.value_truncated and after.value_truncated
    assert before.digest() != after.digest()
    assert session.snapshot.fingerprint() != fingerprint
    # Identical long values still compare equal, without exposing the suffix.
    assert "suffix" not in after.digest()
    stable = session.snapshot.fingerprint()
    _ = await session.aobserve()
    assert session.snapshot.fingerprint() == stable


@pytest.mark.asyncio
async def test_contenteditable_preserves_surrounding_whitespace(session: NotteSession) -> None:
    page = session.window.page
    await page.eval_on_selector("#rich", "el => { el.style.whiteSpace = 'pre-wrap'; }")
    await page.fill("#rich", "hello")
    _ = await session.aobserve()
    fingerprint = session.snapshot.fingerprint()

    await page.eval_on_selector("#rich", "el => { el.textContent = ' hello '; }")
    assert await page.inner_text("#rich") == " hello "
    _ = await session.aobserve()
    assert _state_by_selector(session)["rich"] == ElementState(value=" hello ")
    assert session.snapshot.fingerprint() != fingerprint


@pytest.mark.asyncio
async def test_observe_preserves_mixed_pressed_state(session: NotteSession) -> None:
    page = session.window.page
    await page.eval_on_selector("#menu", "el => el.setAttribute('aria-pressed', 'mixed')")
    _ = await session.aobserve()
    state = _state_by_selector(session)["menu"]
    assert state is not None and state.pressed == "mixed"
    fingerprint = session.snapshot.fingerprint()

    await page.eval_on_selector("#menu", "el => el.removeAttribute('aria-pressed')")
    _ = await session.aobserve()
    state = _state_by_selector(session)["menu"]
    assert state is not None and state.pressed is None
    assert session.snapshot.fingerprint() != fingerprint


@pytest.mark.asyncio
async def test_observe_reads_the_value_of_an_aria_slider_or_spin_button(session: NotteSession) -> None:
    page = """<label id="size">Font size</label>
<div id="size-spin" role="spinbutton" tabindex="0" aria-labelledby="size" aria-valuenow="14"
  aria-valuetext="14 Point">14 Point</div>
<div id="volume" role="slider" tabindex="0" aria-label="Volume" aria-valuenow="20"
  style="width: 200px; height: 20px"></div>
<input id="count" type="number" value="3" aria-valuenow="9">"""
    _ = await session.window.page.goto(_data_url(page))
    _ = await session.aobserve()
    states = _state_by_selector(session)
    # what it shows, else its number; a native input keeps its own value
    assert states["size-spin"] == ElementState(value="14 Point")
    assert states["volume"] == ElementState(value="20")
    assert states["count"] == ElementState(value="3")

    # the live value, after the widget moved
    await session.window.page.eval_on_selector("#volume", "el => el.setAttribute('aria-valuenow', '40')")
    _ = await session.aobserve()
    assert _state_by_selector(session)["volume"] == ElementState(value="40")


@pytest.mark.asyncio
async def test_observation_carries_the_live_state_and_fingerprint(session: NotteSession) -> None:
    await session.window.page.fill("#name", "typed")
    obs = await session.aobserve()
    # what a cloud observe response serializes, so that remote act() sees the same state as local
    assert obs.element_states == session.snapshot.element_states()
    assert obs.fingerprint == session.snapshot.fingerprint()
    assert any(state.value == "typed" for state in (obs.element_states or {}).values())


VAULT_URL = "https://vault.test/"
VAULT_PAGE = """<html><body><form>
<input id="email" type="email" name="email">
<input id="user" name="username">
<input id="card" name="cardnumber" autocomplete="cc-number">
<input id="pw" type="password" name="password">
</form></body></html>"""
SECRETS = {
    "email": "real-user@example.com",
    "username": "real-user-42",
    "password": "s3cr3t-pw",  # pragma: allowlist secret
}
CARD = {
    "card_holder_name": "Ada Lovelace",
    "card_number": "5555 4444 3333 1111",
    "card_cvv": "737",
    "card_full_expiration": "03/30",
}


async def _vault_session(session: NotteSession, secrets: dict[str, str], card_number: str) -> None:
    """The vault types an email, a username, a card number and a password into the page."""
    from notte_core.actions import FillAction
    from notte_core.credentials import CARD_NUMBER, EMAIL, PASSWORD, USERNAME

    from tests.mock.mock_vault import MockVault

    page = session.window.page
    _ = await page.route(VAULT_URL, lambda route: route.fulfill(body=VAULT_PAGE, content_type="text/html"))
    _ = await page.goto(VAULT_URL)
    vault = MockVault({VAULT_URL: secrets})  # pyright: ignore[reportArgumentType]
    await vault.set_credit_card_async(**{**CARD, "card_number": card_number})  # pyright: ignore[reportArgumentType]
    session.vault = vault
    _ = await session.aobserve()
    for selector, placeholder in (("#email", EMAIL), ("#user", USERNAME), ("#card", CARD_NUMBER), ("#pw", PASSWORD)):
        result = await session.aexecute(FillAction(selector=selector, value=placeholder), raise_on_failure=True)
        assert result.success


@pytest.mark.asyncio
async def test_observation_carries_only_placeholders_for_values_the_vault_typed(session: NotteSession) -> None:
    from notte_core.credentials import CARD_NUMBER, EMAIL, USERNAME

    await _vault_session(session, SECRETS, CARD["card_number"])
    page = session.window.page
    # the page holds the real values...
    assert await page.input_value("#email") == SECRETS["email"]
    assert await page.input_value("#card") == CARD["card_number"]

    obs = await session.aobserve()
    payload = obs.model_dump_json()
    # ...the observation (and what it serializes) only their placeholders
    for value in (*SECRETS.values(), CARD["card_number"]):
        assert value not in payload
    values = {state.value for state in (obs.element_states or {}).values()}
    assert {EMAIL, USERNAME, CARD_NUMBER} <= values
    # a password field never carries its value: only whether it is filled
    password = [s for s in (obs.element_states or {}).values() if s.filled is not None]
    assert len(password) == 1 and password[0].filled is True and password[0].value is None
    assert obs.fingerprint == session.snapshot.fingerprint(obs.element_states)
    assert obs.fingerprint != session.snapshot.fingerprint()


@pytest.mark.asyncio
async def test_fingerprint_does_not_depend_on_the_secret(session: NotteSession) -> None:
    await _vault_session(session, SECRETS, CARD["card_number"])
    first = (await session.aobserve()).fingerprint
    # other secrets typed into the same fields: same placeholders, same fingerprint
    other = {
        "email": "someone-else@example.com",
        "username": "someone-else",
        "password": "another-pw",  # pragma: allowlist secret
    }
    await _vault_session(session, other, "4000 0566 5566 5556")
    assert (await session.aobserve()).fingerprint == first


def test_observation_requires_the_secrets_to_mask() -> None:
    import inspect

    from notte_core.observation import Observation

    parameter = inspect.signature(Observation.from_snapshot).parameters["secrets"]
    # no default: a caller cannot build an observation from a snapshot without saying what to mask
    assert parameter.default is inspect.Parameter.empty and parameter.kind is inspect.Parameter.KEYWORD_ONLY


def test_element_state_masking() -> None:
    state = ElementState(
        value="code 123456",
        options=(SelectOption(value="123456", label="Use 123456", selected=True), SelectOption(value="x", label="x")),
    )
    masked = state.masked({"123456": "999779", "": "ignored"})
    assert masked.value == "code 999779"
    # the page can put a secret in an option: masked there too, the other options keep their exact values
    assert masked.options == (
        SelectOption(value="999779", label="Use 999779", selected=True),
        SelectOption(value="x", label="x"),
    )
    assert state.masked({}) is state


def test_masking_a_cut_value() -> None:
    secrets = {"737": "[CardCVVPlaceholder]", "a" * 250: "user@example.org"}
    # a secret past the cut: not visible, but the digest of the whole value is dropped
    past = ElementState(value="x" * 200, value_truncated=True, value_digest="0123456789abcdef")
    assert past.masked(secrets) == ElementState(value="x" * 200, value_truncated=True)
    # a secret across the cut: its visible start is masked (from 3 characters: shorter starts match ordinary text)
    across = ElementState(value="x" * 197 + "737", value_truncated=True, value_digest="d")
    assert across.masked({"7375": "[CardCVVPlaceholder]"}).value == "x" * 197 + "[CardCVVPlaceholder]"
    # a secret longer than the cut
    long = ElementState(value="a" * 200, value_truncated=True, value_digest="d")
    assert long.masked(secrets).value == "user@example.org" and long.masked(secrets).value_digest is None
    # no secrets: unchanged, digest kept
    assert past.masked({}) is past


SORTED_TABLE = """
<table>
  <thead><tr>
    <th id="age" aria-sort="descending" tabindex="0">Age <button id="age-sort">Sort by age</button></th>
    <th id="name" tabindex="0">Name <button id="name-sort">Sort by name</button></th>
  </tr></thead>
  <tbody><tr><td>36</td><td>Ada</td></tr></tbody>
</table>
<div role="grid"><div role="row">
  <div role="columnheader" aria-sort="ascending"><button id="city-sort">City</button></div>
</div></div>
"""


@pytest.mark.asyncio
async def test_the_sort_order_of_a_column_is_read_on_its_header_and_sort_button() -> None:
    async with NotteSession(headless=True) as session:
        _ = await session.window.page.goto(_data_url(SORTED_TABLE))
        _ = await session.aobserve()
        states = _state_by_selector(session)

    assert states["age-sort"] == ElementState(sort="descending")
    assert states["city-sort"] == ElementState(sort="ascending")
    # an unsorted column has no sort order
    assert states["name-sort"] is None


@pytest.mark.asyncio
@pytest.mark.parametrize("header", ["th", 'div role="columnheader"'])
@pytest.mark.parametrize("sort", ["ascending", "descending", "other", "none"])
async def test_the_sort_order_is_read_on_a_directly_clickable_header(
    header: str, sort: Literal["ascending", "descending", "other", "none"]
) -> None:
    tag = header.split()[0]
    html = f'<{header} id="sort" aria-sort="{sort}" onclick="void(0)">Age</{tag}>'
    if tag == "th":
        html = f"<table><thead><tr>{html}</tr></thead></table>"
    else:
        html = f'<div role="grid"><div role="row">{html}</div></div>'

    async with NotteSession(headless=True) as session:
        _ = await session.window.page.goto(_data_url(html))
        _ = await session.aobserve()
        states = _state_by_selector(session)

    assert states["sort"] == (None if sort == "none" else ElementState(sort=sort))


@pytest.mark.asyncio
@pytest.mark.parametrize("role", ["columnheader gridcell", "gridcell columnheader"])
@pytest.mark.parametrize("target", ["header", "button"])
async def test_sort_state_uses_the_headers_effective_role(role: str, target: str) -> None:
    content = "Age" if target == "header" else '<span role="group"><button id="sort">Sort by age</button></span>'
    attrs = 'id="sort" onclick="void(0)"' if target == "header" else ""
    html = f"""<div role="grid"><div role="row">
      <div role="{role}" aria-sort="descending" {attrs}>{content}</div>
    </div></div>"""

    async with NotteSession(headless=True) as session:
        _ = await session.window.page.goto(_data_url(html))
        _ = await session.aobserve()
        node = next(
            node
            for node in session.snapshot.dom_node.flatten()
            if node.attributes is not None and node.attributes.id_name == "sort"
        )

    assert node.state == (ElementState(sort="descending") if role.startswith("columnheader") else None)


FIELD_ERRORS = """<meta charset="utf-8"><form onsubmit="event.preventDefault()">
<div><label for="street">Street *</label><input id="street" required></div>
<div class="field"><label for="number">House number *</label><input id="number" required>
  <span class="form-error">Required field</span></div>
<div><label for="zip">Postcode</label><input id="zip" aria-invalid="true" aria-errormessage="zip-error">
  <p id="zip-error">Invalid postcode</p></div>
<div><label for="phone">Phone</label><input id="phone" aria-invalid="true" aria-describedby="phone-help">
  <small id="phone-help">Enter a valid phone number</small></div>
<div><label for="mail">Email</label><input id="mail" aria-describedby="mail-help">
  <small id="mail-help">We send the receipt here</small></div>
<div><label for="town">Town</label><input id="town"><p class="text-red-error" style="display: none">Invalid</p></div>
<div class="field"><label for="code">Promo code</label><input id="code"><input type="button" value="Apply">
  <span class="form-error">Unknown code</span></div>
<div class="field"><label for="country">Country</label>
  <input id="country" role="combobox" aria-controls="country-list" aria-expanded="false">
  <button type="button" aria-haspopup="listbox" aria-controls="country-list" aria-label="Open">v</button>
  <ul role="listbox" id="country-list" hidden><li role="option">France</li></ul>
  <span class="form-error">Choose a country</span></div>
<div class="field"><label for="region">Region</label>
  <input id="region" role="combobox" aria-controls="region-list" aria-expanded="true">
  <div role="listbox" id="region-list"><input aria-label="Search regions">
    <span class="search-error">No matching regions</span><div role="option">North</div></div>
  <span class="form-error">Choose a region</span></div>
<div class="field"><label for="unit">Unit</label><input id="unit">
  <button type="button" aria-haspopup="listbox" id="unit-type" aria-invalid="true">Unit type</button>
  <span class="form-error">Choose a unit type</span></div>
<div><span id="size-label">Size</span><input type="button" id="size" value="Choose" aria-haspopup="listbox"
  aria-labelledby="size-label size" aria-invalid="true" aria-errormessage="size-error"><p id="size-error">Choose a size</p></div>
<div class="field"><input type="checkbox" id="gift" aria-label="Gift" aria-controls="gift-note">
  <input id="gift-note" aria-label="Gift note"><span class="form-error">Write a note</span></div>
<div class="pair"><input id="from" role="combobox" aria-label="From" aria-controls="cities">
  <input id="to" role="combobox" aria-label="To" aria-controls="cities"><div role="listbox" id="cities" hidden></div>
  <span role="alert">Pick two different cities</span></div>
<div><label for="city">City</label><input id="city"><span class="field-error" style="opacity: 0">Enter a city</span></div>
<div class="choices"><div role="checkbox" id="opt-a" tabindex="0" aria-checked="false">Gift wrap</div>
  <div role="checkbox" id="opt-b" tabindex="0" aria-checked="false">Gift note</div>
  <span role="alert">Pick at least one option</span></div>
<div><label for="typed">Typed email</label><input id="typed" type="email"></div>
<div class="row error"><input id="first" aria-label="First"><input id="last" aria-label="Last">
  <span class="error-text">Fix the form</span></div>
<label><input type="checkbox" id="terms" aria-invalid="true"> I accept the terms</label>
<button>Continue</button></form>"""


@pytest.mark.asyncio
async def test_observe_reads_the_errors_a_page_shows_for_its_fields() -> None:
    async with NotteSession(headless=True) as session:
        page = session.window.page
        _ = await page.goto(_data_url(FIELD_ERRORS))
        await page.fill("#typed", "not-an-email")
        await page.locator("#typed").blur()
        _ = await session.aobserve()
        states = _state_by_selector(session)

    def error(field: str) -> tuple[bool | None, str | None]:
        state = states[field]
        assert state is not None
        return state.invalid, state.error

    # an untouched required field is not invalid: only the page or a change by the user makes it so
    assert error("street") == (None, None)
    # an error element next to the field, without any ARIA
    assert error("number") == (None, "Required field")
    # a button beside the field is not another field: the error is still the field's
    assert error("code") == (None, "Unknown code")
    # a button that opens a listbox is another field: the error may be its own, and it is invalid itself
    assert error("unit") == (None, None)
    assert error("unit-type") == (True, None)
    # a field a checkbox controls is another field, and so is a combobox sharing its popup
    assert error("gift") == (None, None) and error("gift-note") == (None, None)
    assert error("from") == (None, None) and error("to") == (None, None)
    # a listbox value button that is an `<input type="button">` is a field
    assert error("size") == (True, "Choose a size")
    # a combobox's own popup, hidden or open (with a search field in it), and its toggle button are not other fields,
    # and a message in the popup is the popup's, not the field's
    assert error("country") == (None, "Choose a country")
    assert error("region") == (None, "Choose a region")
    # `aria-errormessage`, and `aria-describedby` of an invalid field
    assert error("zip") == (True, "Invalid postcode")
    assert error("phone") == (True, "Enter a valid phone number")
    # `aria-describedby` of a valid field is a hint, and a hidden error element is no error
    assert error("mail") == (None, None)
    assert error("town") == (None, None)
    # nor is an error element kept transparent until the form shows it
    assert error("city") == (None, None)
    # the browser's own validation, once the field was changed (`:user-invalid`)
    invalid, message = error("typed")
    assert invalid is True and message is not None and "@" in message
    # an error in a container that holds other fields is the form's, not one field's
    assert error("first") == (None, None) and error("last") == (None, None)
    # custom controls count as fields: a group's error is the group's, not each option's
    assert error("opt-a") == (None, None) and error("opt-b") == (None, None)
    assert error("terms")[0] is True


CUT_ERROR_PAGE = f"""<html><body><form><div>
<input id="email" type="email" name="email" aria-invalid="true" aria-errormessage="email-error"
  oninput="document.getElementById('email-error').textContent = '{"x" * 140} ' + this.value">
<p id="email-error">Enter your email</p></div></form></body></html>"""


@pytest.mark.asyncio
async def test_observation_masks_a_secret_cut_off_in_an_error_message(session: NotteSession) -> None:
    from notte_core.actions import FillAction
    from notte_core.credentials import EMAIL

    from tests.mock.mock_vault import MockVault

    page = session.window.page
    _ = await page.route(VAULT_URL, lambda route: route.fulfill(body=CUT_ERROR_PAGE, content_type="text/html"))
    _ = await page.goto(VAULT_URL)
    session.vault = MockVault({VAULT_URL: {"email": SECRETS["email"]}})  # pyright: ignore[reportArgumentType]
    _ = await session.aobserve()
    result = await session.aexecute(FillAction(selector="#email", value=EMAIL), raise_on_failure=True)
    assert result.success

    obs = await session.aobserve()
    errors = [state for state in (obs.element_states or {}).values() if state.error_truncated]
    # the browser cut the message inside the email it repeats: the start of the email that is left is masked too
    assert len(errors) == 1 and errors[0].error is not None and errors[0].error.startswith("x" * 140)
    # (the page text shows what the page prints, the email included: masking covers the element states)
    assert SECRETS["email"][:5] not in obs.model_dump_json(include={"element_states"})


CUT_CARD_PAGE = f"""<html><body><form>
<input id="card" name="cardnumber" autocomplete="cc-number" oninput="
  clearTimeout(this.reformat);
  this.reformat = setTimeout(() => {{
    this.value = '{"A" * 182}' + this.value.replace(/\\D/g, '').replace(/(\\d{{4}})(?=\\d)/g, '$1 ');
  }}, 150);">
</form></body></html>"""


@pytest.mark.asyncio
async def test_observation_masks_a_reformatted_card_number_cut_off_in_a_value(session: NotteSession) -> None:
    from notte_core.actions import FillAction
    from notte_core.credentials import CARD_NUMBER

    from tests.mock.mock_vault import MockVault

    page = session.window.page
    _ = await page.route(VAULT_URL, lambda route: route.fulfill(body=CUT_CARD_PAGE, content_type="text/html"))
    _ = await page.goto(VAULT_URL)
    vault = MockVault({VAULT_URL: {}})  # pyright: ignore[reportArgumentType]
    await vault.set_credit_card_async(**{**CARD, "card_number": "4111111111111111"})  # pyright: ignore[reportArgumentType]
    session.vault = vault
    _ = await session.aobserve()
    result = await session.aexecute(FillAction(selector="#card", value=CARD_NUMBER), raise_on_failure=True)
    assert result.success
    # the page groups the digits and pads the field to 201 characters: the browser cuts it inside the last group
    _ = await page.wait_for_function("document.querySelector('#card').value.length === 201")

    obs = await session.aobserve()
    cut = [state for state in (obs.element_states or {}).values() if state.value_truncated]
    # no digit of the card is left: the formatted start of the number at the cut is masked, whole
    assert len(cut) == 1 and cut[0].value == "A" * 182 + vault.get_replacement_map()["4111111111111111"]
    assert cut[0].value_digest is None
    assert "41" not in obs.model_dump_json(include={"element_states"})
    assert obs.fingerprint == session.snapshot.fingerprint(obs.element_states)


def test_element_state_masks_a_secret_cut_off_in_its_error_message() -> None:
    state = ElementState(error="x" * 140 + " jane@exam", error_truncated=True)
    assert state.masked({"jane@example.org": "{{email}}"}).error == "x" * 140 + " {{email}}"
    # a message that was not cut is masked only where a whole secret appears
    assert ElementState(error="call jane").masked({"jane@example.org": "{{email}}"}).error == "call jane"


def test_a_cut_error_masks_a_secret_whose_whitespace_the_page_collapsed() -> None:
    state = ElementState(error="x" * 140 + " alpha bet", error_truncated=True)
    assert state.masked({"alpha  betaSecret": "{{p}}"}).error == "x" * 140 + " {{p}}"


def test_element_state_masks_its_error_message() -> None:
    state = ElementState(value="jane@x", error="'jane@x' is not a valid email", invalid=True)
    masked = state.masked({"jane@x": "{{email}}"})
    assert masked.error == "'{{email}}' is not a valid email" and masked.invalid is True
