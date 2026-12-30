"""What observe returns of the page's markup (attribute values, tag names, selectors, select options) shows no vault
secret the page echoed there: each is masked like the rest of the page, and an action of the observation is still
executed on the element it was observed on."""

from collections.abc import Iterator

import pytest
from notte_browser.action_space import (
    build_action_space,
    mask_observed_selectors,
    unmask_observed_selectors,
)
from notte_browser.dom.builder import RawNode, build_dom_tree
from notte_browser.dom.csspaths import css_ident, css_unescape, mask_css_path, xpath_literal
from notte_core.actions import ClickAction
from notte_core.dom_tree import DomNode, NodeSelectors
from notte_core.element_state import ElementState, SelectOption
from notte_core.space import ActionSpace

from .test_dom_builder import _element, _frame, _text

PASSWORD = "canary7pass91"  # pragma: allowlist secret
EMAIL = "real.user@example.com"
CARD_NUMBER = "4111 1111 1111 1111"
SECRETS = {PASSWORD: "{{password}}", EMAIL: "{{email}}", CARD_NUMBER: "{{card_number}}"}
RAW = (PASSWORD, PASSWORD.upper(), EMAIL, "real.user%40example.com", "4111", "canary7")


def _page(*elements: RawNode, root: str = "body") -> DomNode:
    """A page whose body holds `elements` (each an interactive element, its xpath `/body/<tag>[i]`)."""
    nodes: dict[str, RawNode] = {str(i): element for i, element in enumerate(elements)}
    nodes["b"] = _element(root, f"/{root}", [str(i) for i in range(len(elements))])
    dom = build_dom_tree(_frame(nodes, "b"), url="https://example.com")
    assert dom is not None
    return dom


def _button(index: int, tag: str = "button", **attributes: str) -> RawNode:
    return _element(tag, f"/body/{tag}[{index}]", [], highlight=index, **attributes)


def _shown(dom: DomNode) -> str:
    """Every description observe returns for `dom`."""
    space = build_action_space(dom, secrets=SECRETS)
    return "\n".join([space.description, *(action.description for action in space.interaction_actions)])


def _assert_masked(text: str, placeholder: str) -> None:
    assert placeholder in text, text
    for raw in RAW:
        assert raw not in text, (raw, text)


@pytest.mark.parametrize(
    ("attribute", "value", "placeholder"),
    [
        ("type", PASSWORD, "{{password}}"),
        ("type", PASSWORD.upper(), "{{password}}"),
        ("tabindex", "4111111111111111", "{{card_number}}"),
        ("tabindex", "４１１１１１１１１１１１１１１１", "{{card_number}}"),
        ("aria-expanded", PASSWORD, "{{password}}"),
        ("aria-expanded", "real.user%40example.com", "{{email}}"),
    ],
)
def test_a_secret_in_an_attribute_saying_what_the_element_is_is_masked(
    attribute: str, value: str, placeholder: str
) -> None:
    shown = _shown(_page(_button(1, **{attribute: value})))
    _assert_masked(shown, placeholder)
    assert "４" not in shown


def test_the_words_of_those_attributes_are_left_as_they_are() -> None:
    dom = _page(
        _button(1, "input", type="password"),
        _button(2, type="submit", role="switch", tabindex="0", **{"aria-expanded": "true"}),
    )
    secrets = SECRETS | {"switch": "{{username}}", "submit": "{{otp}}"}
    space = build_action_space(dom, secrets=secrets)
    assert [action.description for action in space.interaction_actions] == [
        '<input type="password"></input>',
        '<button type="submit" tabindex="0" role="switch" aria_expanded="true"></button>',
    ]


@pytest.mark.parametrize("tag", [f"x-{PASSWORD}", PASSWORD, f"{PASSWORD}-box"])
def test_a_secret_in_a_tag_name_is_masked(tag: str) -> None:
    shown = _shown(_page(_button(1, tag, role="button")))
    # (as the description writes a tag name: `{` is escaped)
    _assert_masked(shown, "&#123;&#123;password&#125;&#125;")


def _selectors_of(dom: DomNode) -> ActionSpace:
    return mask_observed_selectors(build_action_space(dom, secrets=SECRETS), SECRETS)


def test_a_secret_in_a_selector_s_attributes_and_classes_is_left_out_of_it() -> None:
    dom = _page(
        _button(1),
        _button(
            2,
            id=PASSWORD,
            name=EMAIL,
            title="real.user%40example.com",
            placeholder="Card 4111111111111111",
            **{"aria-label": PASSWORD.upper(), "data-testid": "pay", "class": f"btn {PASSWORD} primary"},
        ),
    )
    space = _selectors_of(dom)
    action = space.interaction_actions[1]
    assert action.selector is not None
    assert action.selector.css_selector == 'body > button:nth-of-type(2).btn.primary[data-testid="pay"]'
    assert action.selector.xpath_selector == "/body/button[2]"
    # the element's node, which act() and execution read, keeps what was observed
    raw = dom.interaction_nodes()[1].computed_attributes.selectors
    assert raw is not None and PASSWORD in raw.css_selector
    assert action.observed_selectors is not None and action.observed_selectors[1] is raw
    # an element showing nothing keeps its selectors, the same object
    first = space.interaction_actions[0]
    assert first.selector is dom.interaction_nodes()[0].computed_attributes.selectors
    assert first.observed_selectors is None


@pytest.mark.parametrize("shorter", [False, True])
def test_a_secret_spread_over_a_selector_s_attributes_leaves_them_all_out(shorter: bool) -> None:
    """A secret over two values is found in them side by side, also when a shorter secret is one of them (which
    would otherwise be left out first, and the rest left in); the values it does not reach stay."""
    secrets = SECRETS | ({"canary7": "{{username}}"} if shorter else {})
    dom = _page(_button(1, placeholder="canary7", title="pass91", name="pay", **{"data-testid": "buy"}))
    selector = (
        mask_observed_selectors(build_action_space(dom, secrets=secrets), secrets).interaction_actions[0].selector
    )
    assert isinstance(selector, NodeSelectors)
    assert selector.css_selector == 'body > button:nth-of-type(1)[name="pay"][data-testid="buy"]'


@pytest.mark.parametrize(
    ("secret", "attributes", "kept"),
    [
        # a secret starting with a symbol after a value ending with it, and one ending with a symbol before a value
        # starting with it: each value is matched on its own too
        ("+14155550123", {"name": "Google+", "title": "14155550123"}, '[name="Google+"]'),
        ("+14155550123", {"name": "Google+", "title": "+14155550123"}, '[name="Google+"]'),
        ("hunter2024!", {"name": "hunter2024!", "title": "!important"}, '[title="!important"]'),
        ("hunter2024!", {"name": "hunter2024", "title": "!important"}, '[title="!important"]'),
        # the values left side by side once one is left out show another secret
        ("bridge99", {"placeholder": "canary7", "title": "bridge99", "name": "pass91"}, ""),
        # nothing shown: every value stays
        ("hunter2024!", {"name": "Google+", "title": "!important"}, '[name="Google+"][title="!important"]'),
    ],
)
def test_every_value_a_secret_reaches_is_left_out(secret: str, attributes: dict[str, str], kept: str) -> None:
    secrets = SECRETS | {secret: "{{phone}}"}
    dom = _page(_button(1, "input", **attributes))
    selector = (
        mask_observed_selectors(build_action_space(dom, secrets=secrets), secrets).interaction_actions[0].selector
    )
    assert isinstance(selector, NodeSelectors)
    assert selector.css_selector == "body > input:nth-of-type(1)" + kept


def test_a_class_list_repeating_parts_of_a_secret_costs_a_bounded_number_of_passes() -> None:
    """Each pass over the values side by side leaves out only the pair in the middle of `P P ... P Q Q ... Q`: the
    passes are bounded, and the selector keeps no predicate once they run out."""
    calls: list[str] = []

    def secret_spans(text: str) -> list[tuple[int, int]]:
        calls.append(text)
        found = text.find("canary7 pass91")
        return [] if found < 0 else [(found, found + len("canary7 pass91"))]

    path = "body > div:nth-of-type(1)" + ".canary7" * 200 + ".pass91" * 200 + '[name="pay"]'
    assert mask_css_path(path, secret_spans, lambda text: text, lambda _name: True) == "body > div:nth-of-type(1)"
    # each value once, then a bounded number of passes over them all
    assert len(calls) <= 401 + 1 + 4, len(calls)


class _CountedSpans(list[tuple[int, int]]):
    """Matches that count how many times they are walked."""

    walks: int = 0

    def __iter__(self) -> Iterator[tuple[int, int]]:
        type(self).walks += 1
        return super().__iter__()


def test_values_alternating_with_secrets_are_kept_or_left_out_one_by_one() -> None:
    """Matches over many values are told apart value by value, the values between them kept, and each pass walks
    its matches a bounded number of times, not once per value: a long class list costs no product of the two."""

    def secret_spans(text: str) -> list[tuple[int, int]]:
        spans = _CountedSpans()
        start = text.find("hunter2pw")
        while start >= 0:
            spans.append((start, start + len("hunter2pw")))
            start = text.find("hunter2pw", start + 1)
        return spans

    _CountedSpans.walks = 0
    path = "body > div:nth-of-type(1)" + "".join(f".hunter2pw.keep{i}" for i in range(300))
    expected = "body > div:nth-of-type(1)" + "".join(f".keep{i}" for i in range(300))
    assert mask_css_path(path, secret_spans, lambda text: text, lambda _name: True) == expected
    # the matches of each pass over the values side by side are walked once (at most 5 passes), not once per value
    # (600 walks before)
    assert _CountedSpans.walks <= 5, _CountedSpans.walks


@pytest.mark.parametrize("secret", ["ab$$cd!!9z", "a\"b'c$9xyz", "ab.cd[1]9z"])
def test_a_secret_in_a_tag_name_is_masked_in_its_escaped_selectors(secret: str) -> None:
    """A tag name is written escaped in a CSS path (`\\$`) and quoted in an XPath (`concat(...)`): the secret is masked
    in the name itself, not in its escaped spelling, which would hide it from the matcher."""
    secrets = {secret: "{{password}}"}
    nodes: dict[str, RawNode] = {
        "0": _element(f"x-{secret}", f"/body/*[name()={xpath_literal(f'x-{secret}')}]", [], highlight=0, role="button"),
        "b": _element("body", "/body", ["0"]),
    }
    dom = build_dom_tree(_frame(nodes, "b"), url="https://example.com")
    assert dom is not None
    raw = dom.interaction_nodes()[0].computed_attributes.selectors
    assert raw is not None and raw.css_selector != f'body > x-{secret}[role="button"]'
    space = mask_observed_selectors(build_action_space(dom, secrets=secrets), secrets)
    selector = space.interaction_actions[0].selector
    assert isinstance(selector, NodeSelectors)
    for text in (selector.css_selector, selector.xpath_selector):
        assert css_unescape(text).count("{{password}}") == 1 or "{{password}}" in text, text
        for part in (secret, css_ident(secret), xpath_literal(secret), secret.replace('"', '\\"')):
            assert part not in text, (part, text)


def test_a_secret_in_a_tag_name_masks_the_selectors_naming_it() -> None:
    dom = _page(_button(1, f"x-{PASSWORD}", role="button"))
    space = _selectors_of(dom)
    selector = space.interaction_actions[0].selector
    assert selector is not None
    assert PASSWORD not in selector.css_selector + selector.xpath_selector
    assert "{{password}}" in css_unescape(selector.css_selector) and "{{password}}" in selector.xpath_selector


def test_a_secret_in_an_iframe_s_selector_is_left_out_of_its_children_s() -> None:
    nodes: dict[str, RawNode] = {
        "button": _element("button", "/html/body/button", [], highlight=0, title="Pay"),
        "frame_body": _element("body", "/html/body", ["button"]),
        "frame": _element("html", "/html", ["frame_body"]),
        "iframe": _element("iframe", "/body/iframe", ["frame"], title=EMAIL, name="checkout"),
        "b": _element("body", "/body", ["iframe"]),
    }
    dom = build_dom_tree(_frame(nodes, "b"), url="https://example.com")
    assert dom is not None
    space = _selectors_of(dom)
    selector = space.interaction_actions[0].selector
    assert selector is not None and selector.in_iframe
    assert selector.iframe_parent_css_selectors == ['body > iframe[name="checkout"]']


def test_an_action_of_the_observation_is_executed_with_the_selectors_it_was_observed_with() -> None:
    dom = _page(_button(1, id=PASSWORD), _button(2, id="other"))
    masked, plain = _selectors_of(dom).interaction_actions
    raw = dom.interaction_nodes()[0].computed_attributes.selectors
    assert raw is not None and isinstance(masked.selector, NodeSelectors)
    assert plain.observed_selectors is None
    # (its page URL masked on its own, as `Observation.from_snapshot` copies the action to mask it)
    returned = masked.model_copy(
        update={"selector": masked.selector.model_copy(update={"notte_selector": "https://{{email}}/"})}
    )
    executed = unmask_observed_selectors(returned)
    assert isinstance(executed, ClickAction) and executed.selector == raw
    assert executed.observed_selectors is None and "observed_selectors" not in masked.model_dump_json()
    # an action given selectors of its own is executed as given, and so is one read back from its serialized form,
    # which carries only the masked selectors
    given = masked.model_copy(update={"selector": masked.selector.model_copy(update={"css_selector": "button#mine"})})
    assert unmask_observed_selectors(given) is given
    serialized = ClickAction.model_validate_json(masked.model_dump_json())
    assert unmask_observed_selectors(serialized) is serialized
    # so is the returned action itself once the caller edits its selectors in place
    masked.selector.css_selector = "button#mine"
    assert unmask_observed_selectors(masked) is masked


def test_each_observation_s_actions_keep_their_own_selectors() -> None:
    """Two observations of the session give the same id to elements of two pages: each action is executed on the
    element of the observation it came from, whatever the session observed since."""
    first_page = _page(_button(1, id=PASSWORD))
    second_page = _page(_button(1, id=EMAIL))
    first, second = (_selectors_of(dom).interaction_actions[0] for dom in (first_page, second_page))
    assert isinstance(first.selector, NodeSelectors) and isinstance(second.selector, NodeSelectors)
    # (the same masked path: only `notte_selector`, a digest of the path observed, tells them apart)
    assert first.id == second.id and first.selector.css_selector == second.selector.css_selector
    for action, dom in ((first, first_page), (second, second_page)):
        executed = unmask_observed_selectors(action)
        assert executed.selector == dom.interaction_nodes()[0].computed_attributes.selectors


def test_no_secret_means_nothing_is_masked() -> None:
    dom = _page(_button(1, id=PASSWORD, type=PASSWORD))
    space = build_action_space(dom, secrets={})
    assert mask_observed_selectors(space, {}) is space
    assert PASSWORD in space.interaction_actions[0].description


def test_a_secret_the_page_put_in_a_select_s_options_is_masked() -> None:
    state = ElementState(
        value="fr",
        options=(
            SelectOption(value="fr", label="France", selected=True),
            SelectOption(value=EMAIL, label=f"Send to {EMAIL}"),
            SelectOption(value="pw", label=PASSWORD.upper()),
        ),
    )
    masked = state.masked(SECRETS)
    assert masked.options == (
        SelectOption(value="fr", label="France", selected=True),
        SelectOption(value="{{email}}", label="Send to {{email}}"),
        SelectOption(value="pw", label="{{password}}"),
    )


def test_a_secret_spread_over_two_chosen_options_is_masked() -> None:
    """A `<select multiple>` shows its chosen labels joined: a secret over two of them is masked as shown."""
    secrets = {"Alice Smith": "John Doe"}
    state = ElementState(
        value="a",
        multiple=True,
        options=(
            SelectOption(value="a", label="Alice", selected=True),
            SelectOption(value="s", label="Smith", selected=True),
        ),
    )
    select = _element("select", "/body/select[1]", [], highlight=0, name="who", multiple="")
    select["state"] = state.model_dump(by_alias=True, exclude_defaults=True)
    nodes: dict[str, RawNode] = {"0": select, "b": _element("body", "/body", ["0"])}
    dom = build_dom_tree(_frame(nodes, "b"), url="https://example.com")
    assert dom is not None
    description = build_action_space(dom, secrets=secrets).description
    assert "Smith" not in description and 'value="John Doe"' in description, description


def test_a_select_s_chosen_option_showing_a_secret_is_masked_once() -> None:
    """The description shows the labels of the chosen options, which the state masks: the placeholder written there
    is not read again as another secret."""
    secrets = {"Alice Smith": "John Doe", "JohnDoe": "cooljohnny1567"}
    state = ElementState(value="a", options=(SelectOption(value="a", label="Alice Smith", selected=True),))
    select = _element("select", "/body/select[1]", [_text_id := "t"], highlight=0, name="who")
    select["state"] = state.model_dump(by_alias=True, exclude_defaults=True)
    nodes: dict[str, RawNode] = {"0": select, _text_id: _text("Alice Smith"), "b": _element("body", "/body", ["0"])}
    dom = build_dom_tree(_frame(nodes, "b"), url="https://example.com")
    assert dom is not None
    description = build_action_space(dom, secrets=secrets).description
    assert 'value="John Doe"' in description and "Alice" not in description, description
