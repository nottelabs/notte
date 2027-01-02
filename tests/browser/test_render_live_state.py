"""The page description says what each control with an id holds: `checked`, `mixed`, `pressed`, `selected` and
`expanded` flags like `disabled`, and its current value (`value="..."`, a `<select>`'s selected option). Agents that
read only this text can tell that a goal already holds. Password values and vault secrets never appear in it."""

from collections.abc import Sequence
from typing import Literal
from urllib.parse import quote

import pytest
from notte_browser.action_space import build_action_space, format_node, render_node
from notte_browser.dom.builder import RawNode, build_dom_tree
from notte_browser.session import NotteSession
from notte_core.act.space import without_live_state
from notte_core.dom_tree import DomNode
from notte_core.element_state import ElementState, SelectOption

from .test_dom_builder import _element, _frame, _text


def _control(tag: str, state: ElementState | None, children: Sequence[RawNode] = (), **attributes: str) -> DomNode:
    """A page with one interactive `tag` holding `state` (sent as the DOM script's `state` payload)."""
    node = _element(tag, f"/body/{tag}", [str(i + 1) for i in range(len(children))], highlight=0, **attributes)
    if state is not None:
        node["state"] = state.model_dump(by_alias=True, exclude_defaults=True)
    nodes: dict[str, RawNode] = {"0": node, **{str(i + 1): child for i, child in enumerate(children)}}
    root = build_dom_tree(_frame(nodes, "0"), url="https://example.com")
    assert root is not None
    return root


def _line(root: DomNode, secrets: dict[str, str] | None = None) -> str:
    lines = format_node(root, [], max_len_per_attribute=60, secrets={} if secrets is None else secrets)
    assert len(lines) == 1, lines
    return lines[0]


@pytest.mark.parametrize(
    ("tag", "attributes", "state", "children", "expected"),
    [
        ("input", {"type": "checkbox"}, ElementState(checked=True), [], 'B1[:]<input type="checkbox" checked></input>'),
        (
            "input",
            {"type": "radio", "name": "c"},
            ElementState(checked=True),
            [],
            'B1[:]<input type="radio" name="c" checked></input>',
        ),
        ("div", {"role": "checkbox"}, ElementState(mixed=True), [_text("All")], '<div role="checkbox" mixed>All</div>'),
        ("button", {}, ElementState(pressed=True), [_text("Bold")], "B1[:]<button pressed>Bold</button>"),
        # a toggle with mixed formatting, as `aria-pressed="mixed"`
        ("button", {}, ElementState(pressed="mixed"), [_text("Bold")], "B1[:]<button mixed>Bold</button>"),
        (
            "button",
            {"role": "tab"},
            ElementState(selected=True),
            [_text("Details")],
            '<button role="tab" selected>Details</button>',
        ),
        ("button", {}, ElementState(expanded=True), [_text("Menu")], "B1[:]<button expanded>Menu</button>"),
        # `aria-expanded` already says it
        (
            "button",
            {"aria_expanded": "true"},
            ElementState(expanded=True),
            [_text("Menu")],
            '<button aria_expanded="true">Menu</button>',
        ),
        (
            "input",
            {"type": "text", "name": "email"},
            ElementState(value="a@b.co"),
            [],
            'I1[:]<input type="text" name="email" value="a@b.co"></input>',
        ),
        # the live value replaces the one the page was served with
        (
            "input",
            {"name": "q", "value": "served"},
            ElementState(value="typed"),
            [],
            'I1[:]<input name="q" value="typed"></input>',
        ),
        (
            "textarea",
            {"name": "bio"},
            ElementState(value="Hello"),
            [],
            'I1[:]<textarea name="bio" value="Hello"></textarea>',
        ),
        # a textarea's text is its served value: cleared by the user, it holds nothing
        (
            "textarea",
            {"name": "bio"},
            ElementState(value=""),
            [_text("served")],
            'I1[:]<textarea name="bio"></textarea>',
        ),
        (
            "select",
            {"name": "country"},
            ElementState(
                value="it",
                options=(
                    SelectOption(value="fr", label="France"),
                    SelectOption(value="it", label="Italy", selected=True),
                ),
            ),
            [_text("France Italy")],
            'I1[:]<select name="country" value="Italy">France Italy</select>',
        ),
        (
            "input",
            {"type": "password", "name": "pw"},
            ElementState(filled=True),
            [],
            'I1[:]<input type="password" name="pw"></input>',
        ),
        # nor the value a password field was served with
        (
            "input",
            {"type": "password", "value": "served-pw"},
            ElementState(filled=True),
            [],
            'I1[:]<input type="password"></input>',
        ),
        ("input", {"type": "checkbox"}, ElementState(checked=False), [], 'B1[:]<input type="checkbox"></input>'),
        ("input", {"type": "text"}, ElementState(value=""), [], 'I1[:]<input type="text"></input>'),
        ("input", {"placeholder": "Email"}, None, [], 'I1[:]<input placeholder="Email"></input>'),
        # a submit button's value is its label, not a live value
        (
            "input",
            {"type": "submit", "value": "Send"},
            ElementState(value="Send"),
            [],
            'B1[:]<input type="submit" value="Send"></input>',
        ),
    ],
)
def test_a_control_with_an_id_says_what_it_holds(
    tag: str, attributes: dict[str, str], state: ElementState | None, children: list[RawNode], expected: str
) -> None:
    line = _line(_control(tag, state, children, **attributes))
    if expected.startswith("<"):
        # the id depends on the role (an ARIA checkbox or a tab is an `M` or `B` element)
        line = line.split("[:]", 1)[1]
    assert line == expected


def test_a_value_is_cut_like_the_other_attributes_and_escaped() -> None:
    long = _control("input", ElementState(value="y" * 80), type="text")
    assert _line(long) == f'I1[:]<input type="text" value="{"y" * 60}..."></input>'
    # cut by the browser (at 200 characters), it says so without a length cap too
    cut = _control("textarea", ElementState(value="z" * 200, value_truncated=True))
    assert render_node(cut, secrets={}) == f'<textarea value="{"z" * 200}..."></textarea>'
    quoted = _control("textarea", ElementState(value='say "hi" <b> &\nbye'))
    assert _line(quoted) == 'I1[:]<textarea value="say &quot;hi&quot; &lt;b&gt; &amp;&#10;bye"></textarea>'


def test_the_action_descriptions_and_a_render_without_secrets_carry_no_live_state() -> None:
    root = _control("input", ElementState(value="a@b.co"), type="email")
    space = build_action_space(root)
    assert space.description.endswith('I1[:]<input type="email"></input>')
    with_state = build_action_space(root, secrets={})
    assert with_state.description.endswith('I1[:]<input type="email" value="a@b.co"></input>')
    # the per-action description is the element's markup, the same whatever it holds
    assert [action.description for action in with_state.interaction_actions] == ['<input type="email"></input>']


def test_a_secret_the_vault_typed_is_rendered_as_its_placeholder() -> None:
    secrets = {"real-user@example.com": "{{email}}", "s3cr3t-pw": "{{password}}"}  # pragma: allowlist secret
    field = _control("input", ElementState(value="real-user@example.com"), type="email")
    assert _line(field, secrets) == 'I1[:]<input type="email" value="{{email}}"></input>'
    # also when the browser cut the value partway through the secret
    cut = _control("input", ElementState(value="note: s3cr", value_truncated=True, value_digest="abc"), type="text")
    line = _line(cut, secrets)
    assert "s3cr" not in line and line == 'I1[:]<input type="text" value="note: {{password}}..."></input>'


CARD = {"4111111111114111": "{{card_number}}", "Canary-Password-91ab!": "{{password}}"}  # pragma: allowlist secret


def test_a_secret_typed_into_a_contenteditable_element_is_masked_in_its_text() -> None:
    """A contenteditable element holds what was typed as its text, not as a `value` the description renders."""
    password = _control(
        "div",
        ElementState(value="Canary-Password-91ab!"),
        [_text("Canary-Password-91ab!")],
        type="password",
        contenteditable="true",
    )
    assert _line(password, CARD) == 'I1[:]<div type="password">{{password}}</div>'
    # reformatted by the page, as the element state is
    card = _control(
        "div", ElementState(value="4111 1111 1111 4111"), [_text("4111 1111 1111 4111")], contenteditable="true"
    )
    assert _line(card, CARD) == "I1[:]<div>{{card_number}}</div>"
    # an editor with an explicit text-entry role holds its value as text too
    search = _control(
        "div", ElementState(value="Canary-Password-91ab!"), [_text("Canary-Password-91ab!")], role="searchbox"
    )
    assert _line(search, CARD).split("[:]", 1)[1] == '<div role="searchbox">{{password}}</div>'
    space = build_action_space(card, secrets=CARD)
    # `notte_selector` ends with the process-seeded `hash()` of the element's paths, which can hold any digits
    selectors = card.computed_attributes.selectors
    assert selectors is not None
    hashes = f":{hash(selectors.xpath_selector)}:{hash(selectors.css_selector)}"
    selector = f'"notte_selector":"https://example.com{hashes}"'
    dumped = space.model_dump_json()
    assert selector in dumped
    assert "4111" not in dumped.replace(selector, '"notte_selector":"https://example.com"')


def test_a_secret_the_vault_chose_in_a_select_is_masked() -> None:
    """The vault can choose an option too: the select's value is its selected option label."""
    expiry = _control(
        "select",
        ElementState(value="2031", options=(SelectOption(value="2031", label="2031", selected=True),)),
        name="exp-year",
    )
    assert (
        _line(expiry, {"2031": "{{card_expiry_year}}"})
        == 'I1[:]<select name="exp-year" value="{{card_expiry_year}}"></select>'
    )


def test_a_short_secret_is_left_in_the_text_outside_the_element_holding_it() -> None:
    """A secret too short to be matched reformatted (`SecretMatcher`) is masked only in what an element holds: labels
    and attributes keep the page's own text, which it would otherwise alter (roles, types and unrelated words)."""
    secrets = {"li": "{{username}}"}
    slider = _control("div", ElementState(value="5"), [_text("Volume list")], role="slider", aria_label="li")
    assert _line(slider, secrets).split("[:]", 1)[1] == '<div role="slider" aria_label="li">Volume list</div>'
    space = build_action_space(slider, secrets=secrets)
    assert [a.description for a in space.interaction_actions] == ['<div role="slider" aria_label="li"></div>']


def test_act_shows_the_live_state_once() -> None:
    """Act's html labels and page text leave the rendered state out: its elements carry it from `page.states`."""
    assert (
        without_live_state('I1[:]<input type="text" name="email" value="a@b.co"></input>', ElementState(value="a@b.co"))
        == 'I1[:]<input type="text" name="email"></input>'
    )
    assert (
        without_live_state('<input type="checkbox" title="checked" checked></input>', ElementState(checked=True))
        == '<input type="checkbox" title="checked"></input>'
    )
    assert (
        without_live_state('  I2[:]<select name="c" value="Italy">France', ElementState(value="it", options=()))
        == '  I2[:]<select name="c">France'
    )
    # a submit button's value is its label, kept
    submit = '<input type="submit" value="Send"></input>'
    assert without_live_state(submit, ElementState(value="Send")) == submit
    # without live state (an observation that carries none), the line is the page's own
    served = '<input type="text" value="served"></input>'
    assert without_live_state(served, None) == served


PRIVATE_PAGE = """
<label>Password <input id="pw" type="password" name="password"></label>
<label>Email <input id="email" type="email" name="email"></label>
<label>Remember me <input id="remember" type="checkbox"></label>
"""


@pytest.mark.asyncio
async def test_a_typed_password_or_vault_credential_never_appears_in_the_description() -> None:
    from notte_core.actions import FillAction
    from notte_core.credentials import EMAIL, PASSWORD

    from tests.mock.mock_vault import MockVault

    url = "https://private.test/"
    credentials = {"email": "real-user@example.com", "password": "s3cr3t-pw"}  # pragma: allowlist secret
    async with NotteSession(headless=True) as session:
        page = session.window.page
        _ = await page.route(url, lambda route: route.fulfill(body=PRIVATE_PAGE, content_type="text/html"))
        _ = await page.goto(url)
        session.vault = MockVault({url: credentials})  # pyright: ignore[reportArgumentType]
        _ = await session.aobserve()
        for selector, placeholder in (("#email", EMAIL), ("#pw", PASSWORD)):
            result = await session.aexecute(FillAction(selector=selector, value=placeholder), raise_on_failure=True)
            assert result.success
        await page.check("#remember")
        assert await page.input_value("#pw") == credentials["password"]

        obs = await session.aobserve()
        description = obs.space.description
        assert credentials["password"] not in description and credentials["email"] not in description
        assert f'<input type="email" name="email" value="{EMAIL}"></input>' in description
        assert '<input type="password" name="password"></input>' in description
        assert '<input type="checkbox" checked></input>' in description

        # a password the user typed (not the vault) is never read, so never rendered either
        session.vault = None
        await page.fill("#pw", "typed-by-hand")
        obs = await session.aobserve()
        assert "typed-by-hand" not in obs.model_dump_json()
        assert '<input type="password" name="password"></input>' in obs.space.description


EDITABLE_PAGE = """
<div id="pw" type="password" contenteditable="true">x</div>
"""


@pytest.mark.asyncio
async def test_a_vault_credential_typed_into_a_contenteditable_element_never_appears_in_the_observation() -> None:
    from notte_core.actions import FillAction
    from notte_core.credentials import PASSWORD

    from tests.mock.mock_vault import MockVault

    url = "https://private.test/"
    credentials = {"email": "real-user@example.com", "password": "Canary-Password-91ab!"}  # pragma: allowlist secret
    async with NotteSession(headless=True) as session:
        page = session.window.page
        _ = await page.route(url, lambda route: route.fulfill(body=EDITABLE_PAGE, content_type="text/html"))
        _ = await page.goto(url)
        session.vault = MockVault({url: credentials})  # pyright: ignore[reportArgumentType]
        result = await session.aexecute(FillAction(selector="#pw", value=PASSWORD), raise_on_failure=True)
        assert result.success
        assert await page.inner_text("#pw") == credentials["password"]

        obs = await session.aobserve()
        assert credentials["password"] not in obs.model_dump_json()
        assert f'<div type="password">{PASSWORD}</div>' in obs.space.description


@pytest.mark.asyncio
async def test_observe_shows_a_checked_box_a_filled_field_and_a_chosen_option() -> None:
    html = """
    <label>Checkbox 1 <input type="checkbox"></label>
    <label>Checkbox 2 <input type="checkbox" checked></label>
    <label>Email <input id="email" type="text" name="email"></label>
    <select name="country"><option>France</option><option>Italy</option></select>
    """
    async with NotteSession(headless=True) as session:
        _ = await session.window.page.goto(f"data:text/html,{quote(html)}")
        await session.window.page.fill("#email", "a@b.co")
        _ = await session.window.page.select_option("select", "Italy")
        lines = (await session.aobserve()).space.description.splitlines()[1:]
        assert lines == [
            "_[:]Checkbox 1",
            'B1[:]<input type="checkbox"></input>',
            "_[:]Checkbox 2",
            'B2[:]<input type="checkbox" checked></input>',
            "_[:]Email",
            'I1[:]<input type="text" name="email" value="a@b.co"></input>',
            'I2[:]<select name="country" value="Italy">France',
            "Italy</select>",
        ]


def _flagged(node: RawNode, flag: Literal["disabled", "offscreen"]) -> RawNode:
    node[flag] = True
    return node


def _page(nodes: dict[str, RawNode], root_id: str) -> DomNode:
    root = build_dom_tree(_frame(nodes, root_id), url="https://example.com")
    assert root is not None
    return root


def test_a_secret_the_page_shows_outside_a_field_is_masked_as_the_page_formatted_it() -> None:
    """A page can show a secret the vault typed outside any field (a checkout review repeating the card number in
    groups, a link or a title holding it, a disabled or off-screen control), in its exact or a reformatted spelling.
    The description masks it there as it masks a field's value."""
    secrets = CARD | {"8472": "{{pin}}", "12/28": "{{card_expiry}}"}
    root = _page(
        {
            "1": _text("Card: 4111 1111 1111 4111"),
            "2": _text("Paid with ４１１１－１１１１－１１１１－４１１１"),
            "3": _text("Code 84721 and Canary-Password-91ab!, expires 12/28, 2 for $12, $28"),
            "4": _text("Edit"),
            "5": _element(
                "a",
                "/body/a",
                ["4"],
                highlight=0,
                title="Card 4111-1111-1111-4111",
                href="https://shop.test/edit?card=4111111111114111",
            ),
            "6": _text("4111 1111\u200b 1111 4111"),
            "7": _flagged(_element("button", "/body/button", ["6"], aria_label="Pay 4111 1111 1111 4111"), "disabled"),
            "8": _flagged(
                _element("input", "/body/input", [], value="4111 1111 1111 4111", placeholder="pin 8472"), "disabled"
            ),
            "10": _text("Saved card 4111 1111 1111 4111", visible=False),
            "11": _flagged(_element("a", "/body/a[2]", ["10"], href="/cards/4111111111114111"), "offscreen"),
            "9": _element("body", "/body", ["1", "2", "3", "5", "7", "8", "11"]),
        },
        "9",
    )
    space = build_action_space(root, secrets=secrets)
    description = space.description
    assert "4111" not in description and "Canary" not in description, description
    assert "_[:]Card: {{card_number}}" in description
    assert "_[:]Paid with {{card_number}}" in description
    # a secret is masked as a whole word (`84721` is another number), a short one only as typed (`$12, $28` are prices)
    assert "_[:]Code 84721 and {{password}}, expires {{card_expiry}}, 2 for $12, $28" in description
    assert (
        'title="Card {{card_number}}"' in description
        and 'href="https://shop.test/edit?card={{card_number}}"' in description
    )
    assert '_[:]<button aria_label="Pay {{card_number}}" disabled>{{card_number}}</button>' in description
    assert '_[:]<input value="{{card_number}}" placeholder="pin {{pin}}" disabled></input>' in description
    assert "_[:]<a>Saved card {{card_number}}</a>" in description
    # so do the actions' labels and markup (their selectors stay exact: they locate the element, not describe it)
    shown = [(a.description, a.text_label, a.accessible_name) for a in space.interaction_actions]
    assert "4111" not in str(shown) and 'title="Card {{card_number}}"' in str(shown)
    # without a vault, the page's text is its own
    assert "4111 1111 1111 4111" in build_action_space(root, secrets={}).description


def test_a_secret_the_page_shows_with_lookalike_letters_is_masked() -> None:
    """A page can echo a secret with letters swapped for their lookalikes from another script (Cyrillic а and о,
    Greek Ο): it reads as the secret on screen, so the description masks it, in the page's text, an attribute and a
    field's value."""
    shown = "Canary-P\u0430ssw\u043erd-91ab!"
    root = _page(
        {
            "1": _text(f"Your password is {shown}"),
            "2": _element("input", "/body/input", [], value="CANARY-PASSW\u039fRD-91AB!", highlight=0),
            "3": _element("a", "/body/a", [], title=f"Hint {shown}", highlight=1),
            "9": _element("body", "/body", ["1", "2", "3"]),
        },
        "9",
    )
    description = build_action_space(root, secrets=CARD).description
    assert "Canary" not in description and "CANARY" not in description, description
    assert "_[:]Your password is {{password}}" in description
    assert 'title="Hint {{password}}"' in description


def test_a_secret_the_page_shows_one_group_per_element_is_masked() -> None:
    """A checkout review can show each group of a card number in its own element: no text line holds it whole."""
    groups = ["Card", "4111", "1111", "1111", "4111", "2 for $123", "$456", "4111", "items", "1111 1111 4111"]
    nodes: dict[str, RawNode] = {str(i): _text(group) for i, group in enumerate(groups)}
    # each group in its own element (a `<span>`, a `<div>` a flex row lays out in one line, a table cell), the prices
    # in two paragraphs
    tags = {1: "span", 2: "div", 3: "td", 4: "td"}
    nodes |= {f"s{i}": _element(tags[i], f"/body/g[{i}]", [str(i)]) for i in range(1, 5)}
    nodes |= {"p1": _element("p", "/body/p[1]", ["5"]), "p2": _element("p", "/body/p[2]", ["6"])}
    nodes |= {"p3": _element("p", "/body/p[3]", ["7", "8", "9"])}
    # a code split over two lines whose second part is also all of another secret (`12/28` in `1234` + `12/28`)
    nodes |= {"10": _text("Code 1234"), "11": _text("12/28"), "p4": _element("p", "/body/p[4]", ["10", "11"])}
    nodes["b"] = _element("body", "/body", ["0", "s1", "s2", "s3", "s4", "p1", "p2", "p3", "p4"])
    # a secret that is also one of the groups is masked with the card number it is part of; a code that the prices
    # in two paragraphs spell is not matched across them, nor a card number over text that lies between its groups
    secrets = CARD | {"12/28": "{{card_expiry}}", "4111": "{{pin}}", "123456": "{{code}}", "123412": "{{otp}}"}
    description = build_action_space(_page(nodes, "b"), secrets=secrets).description
    lines = description.splitlines()[1:]
    rest = ["_[:]2 for $123", "_[:]$456", "_[:]{{pin}}", "_[:]items", "_[:]1111 1111 {{pin}}"]
    # its second part is masked with the other secret, the widest there: no digit of either stays
    rest += ["_[:]Code {{otp}}", "_[:]{{card_expiry}}"]
    assert lines == ["_[:]Card"] + ["_[:]{{card_number}}"] * 4 + rest, description


def test_an_action_description_keeps_its_markup_when_a_secret_is_a_tag_name() -> None:
    """The per-action description masks what the page shows, never its tags or attribute names."""
    secrets = {"button": "{{password}}"}  # pragma: allowlist secret
    root = _control("button", None, [_text("Send")], title="button", type="button", role="button")
    space = build_action_space(root, secrets=secrets)
    expected = '<button type="button" title="{{password}}" role="button">'
    assert space.interaction_actions[0].description == expected + "</button>"
    assert space.description.endswith(expected + "Send</button>")


def test_a_secret_cut_off_in_a_long_attribute_is_masked_before_the_cut() -> None:
    """Attributes are cut to 60 characters: a secret straddling the cut leaves none of its characters visible."""
    root = _control("a", None, [_text("Receipt")], title="x" * 50 + " 4111 1111 1111 4111")
    line = _line(root, CARD)
    assert "4111" not in line and 'title="' + "x" * 50 + " {{card_nu..." in line, line


def test_a_caller_value_holding_a_vault_secret_stays_whole_from_observation_to_act() -> None:
    """The browser masks a vault secret in the page's text before act masks the caller's values: a caller value
    holding that secret (an email whose local part is the vault username) is still masked whole by act."""
    from notte_core.act.privacy import ActPrivacy

    from tests.act.test_act_space import _page as act_page

    vault = {"alice": "cooljohnny1567"}
    nodes: dict[str, RawNode] = {
        "0": _text("Signed in as alice@private.example"),
        "b": _element("body", "/body", ["0"]),
    }
    description = build_action_space(_page(nodes, "b"), secrets=vault).description
    assert "cooljohnny1567@private.example" in description
    privacy = ActPrivacy()
    privacy.remember({"email": "alice@private.example"})
    privacy.remember_secrets(vault)
    shown = privacy.page(act_page({}, description=description)).description
    assert "private.example" not in shown and "Signed in as {{email}}" in shown, shown


def test_text_masked_from_an_element_state_is_not_masked_again() -> None:
    """A contenteditable's text is masked from its state; the placeholder written there (`John Doe`) is not read again
    as another secret (`JohnDoe`)."""
    secrets = {"Alice Smith": "John Doe", "JohnDoe": "cooljohnny1567"}
    editor = _control("div", ElementState(value="Alice Smith"), [_text("Alice Smith")], contenteditable="true")
    assert _line(editor, secrets) == "I1[:]<div>John Doe</div>"


def test_masked_labels_keep_telling_elements_apart_for_freshness() -> None:
    """Two vault emails mask to one placeholder: an action's label identity, never serialized, still differs."""
    secrets = {"a@one.example": "user@example.org", "b@two.example": "user@example.org"}
    first, second = (_control("button", None, [_text(email)]) for email in ("a@one.example", "b@two.example"))
    actions = [build_action_space(root, secrets=secrets).interaction_actions[0] for root in (first, second)]
    assert actions[0].text_label == actions[1].text_label == "user@example.org"
    assert actions[0].label_identity != actions[1].label_identity
    assert "label_identity" not in actions[0].model_dump_json()
