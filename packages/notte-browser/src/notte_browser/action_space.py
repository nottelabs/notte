import re
from collections.abc import Mapping
from functools import lru_cache
from typing import TypeVar

from notte_core.act.space import BLOCK_START, LINE_BREAKS, render_attribute_value, render_tag_name
from notte_core.actions import (
    ActionParameter,
    BaseAction,
    ClickAction,
    FillAction,
    InteractionAction,
    SelectDropdownOptionAction,
)
from notte_core.config import config
from notte_core.credentials.matching import SecretMatcher, encoded_spellings, replace_spans, shown_formatted
from notte_core.dom_tree import DomAttributes, DomNode, NodeSelectors
from notte_core.element_state import ElementState, mask_split_secrets
from notte_core.errors import InvalidInternalCheckError
from notte_core.logging import logger
from notte_core.node_type import NodeRole, NodeType
from notte_core.space import ActionSpace

from notte_browser.dom.csspaths import mask_css_path, mask_xpath
from notte_browser.dom.vocabulary import is_tag_name, is_vocabulary


def build_action_space(dom_node: DomNode, *, secrets: Mapping[str, str] | None = None) -> ActionSpace:
    """List the interaction actions available on a page from its DOM, without any LLM call.

    The description renders the page's interactive elements (attributes cut to 60 characters, and
    only the open dialogs when the page has some), and every interaction node becomes one action.
    Disabled controls are rendered without an id (`_[:]<button disabled>Send</button>`) and offer no action, as
    are the links, buttons, fields and options above or below the viewport, with fewer attributes
    (`_[:]<a>About</a>`).

    With `secrets` (a value -> placeholder map, the vault's `get_replacement_map()`; `{}` without a vault), the
    controls with an id are rendered with what they hold (`B2[:]<input type="checkbox" checked></input>`,
    `I1[:]<input type="text" value="a@b.co"></input>`), each secret replaced by its placeholder. Without it,
    they are rendered without their live state. A secret the page shows outside a field (its text, attributes, tag
    names, a disabled or off-screen control, the actions' labels) is replaced by its placeholder too, as a whole word
    (`SecretMatcher.replace_shown`). The actions keep the selectors they are executed with: an observation leaving the
    browser masks them (`mask_observed_selectors`).
    """
    description = render_interactions(
        dom_node,
        max_len_per_attribute=60,
        verbose=config.verbose,
        secrets=secrets,
    )
    return ActionSpace(
        description=description,
        interaction_actions=[_interaction_action(node, secrets) for node in dom_node.interaction_nodes()],
    )


def _interaction_action(node: DomNode, secrets: Mapping[str, str] | None = None) -> InteractionAction:
    assert node.id is not None, "Interaction nodes must have an id"
    if node.computed_attributes.selectors is None:
        raise InvalidInternalCheckError(
            check="Node should have an xpath selector",
            url=node.get_url(),
            dev_advice="This should never happen.",
        )
    label = _mask_shown(node.inner_text(), secrets)
    if node.id.startswith("I"):
        param = ActionParameter(name="value", type="string")
        if node.get_role_str() == "combobox" and not node.computed_attributes.is_editable:
            action = SelectDropdownOptionAction(
                id=node.id,
                value="<sample_value>",
                text_label=label,
                press_enter=False,
            )
        else:
            # Historically fill labels were read from a childless copy: only inputs retained a label.
            action = FillAction(
                id=node.id,
                value="<sample_value>",
                text_label=label if node.attributes is not None and node.attributes.tag_name.lower() == "input" else "",
                press_enter=False,
            )
    elif node.id.startswith("O"):
        param = None
        action = SelectDropdownOptionAction(id=node.id, value=node.id, text_label=label)
    else:
        param = None
        action = ClickAction(id=node.id, text_label=label)
    action.selector = node.computed_attributes.selectors
    action.accessible_name = None if node.accessible_name is None else _mask_shown(node.accessible_name, secrets)
    if (label, action.accessible_name) != (node.inner_text(), node.accessible_name):
        # masked, two secrets can read the same (two emails, one placeholder): freshness still tells them apart
        action.set_label_identity(node.inner_text(), node.accessible_name)
    # the element's markup, the same whatever it holds (no live state), with what the page shows masked
    action.description = render_node(node, include_children=False, secrets=secrets, live_state=False)
    action.category = "Interaction action"
    action.param = param
    return action


INCLUDE_ATTRIBUTES: frozenset[str] = frozenset(
    [
        "title",
        "type",
        "name",
        "role",
        "tabindex",
        "aria_label",
        "placeholder",
        "value",
        "alt",
        "src",
        "href",
        "aria_expanded",
    ]
)

# an element above or below the viewport is rendered with what says what it is (its tag and `role`, an input's
# `type`, its text, or its name when it has no text, and `checked`, `pressed`, `selected` or `expanded`), not where it
# goes: a long page has hundreds of them (`href` and `title` would double the description of a Wikipedia article),
# and they offer no action until scrolled to
OFFSCREEN_NAME_ATTRIBUTES: frozenset[str] = frozenset(["aria_label", "title", "alt", "placeholder", "value"])


# the attributes that say what an element is: a value of their own vocabulary (`is_vocabulary`) is never masked
_STRUCTURAL_ATTRIBUTES = frozenset(["type", "role", "tabindex", "aria_expanded"])

# the states rendered as bare flags, like `disabled`: a control without an id (disabled or off-screen) carries only
# these four in its state; `mixed` is `aria-checked="mixed"` or `aria-pressed="mixed"`
OFFSCREEN_STATE_FLAGS = ("checked", "pressed", "selected", "expanded")
LIVE_STATE_FLAGS = ("checked", "mixed", "pressed", "selected", "expanded")

# ARIA widgets whose `ElementState.value` is their `aria-valuetext` / `aria-valuenow`, not their text
RANGE_ROLES = frozenset(["slider", "spinbutton"])

# The description is read line by line, one element per id (`act.space`): what the page controls in it (its text,
# attribute values, tag names) cannot start a line or end an attribute (`render_attribute_value`, `render_tag_name`).
# A live value is escaped as in HTML, its line breaks included
_LIVE_VALUE_ESCAPES = str.maketrans(
    {"&": "&amp;", '"': "&quot;", "<": "&lt;", ">": "&gt;"} | {char: f"&#{ord(char)};" for char in LINE_BREAKS}
)
# the page's text keeps its lines, each broken by `\n`
_TEXT_LINE_BREAKS = str.maketrans(dict.fromkeys(LINE_BREAKS, "\n"))


def _one_line(text: str) -> str:
    """The page's text as one line of the description (a component header, an action's own description)."""
    return " ".join(text.translate(_TEXT_LINE_BREAKS).split("\n"))


def _page_text(text: str) -> str:
    """The page's text as lines of the description: each broken by `\n`, and none after the first (which follows its
    block's own `_[:]` or opening tag) starting like a block, which the description parser would read as an element of
    the page's making (`B1[:]<input type="file">`). Such a line goes on the line before it, after a space: the page's
    characters are kept, so the matchers that mask secrets and the caller's values read them as before."""
    # each line in pieces, joined once at the end: a page of many such lines costs no quadratic copying
    lines: list[list[str]] = []
    for line in text.translate(_TEXT_LINE_BREAKS).split("\n"):
        if lines and BLOCK_START.match(line.lstrip()):
            # onto the last line with text: a blank line between them would leave it at the start of a line (a line
            # that took one is never blank: what it took has text)
            while len(lines) > 1 and len(lines[-1]) == 1 and not lines[-1][0].strip():
                _ = lines.pop()
            last = lines[-1]
            if len(last) == 1 and not last[0].strip():
                lines[-1] = [line.lstrip()]
            else:
                # its last piece holds its last text, so stripping it strips the line
                last[-1] = last[-1].rstrip()
                last.append(" " + line.lstrip())
        else:
            lines.append([line])
    return "\n".join("".join(pieces) for pieces in lines)


def render_node(
    node: DomNode,
    max_len_per_attribute: int | None = None,
    *,
    include_children: bool = True,
    secrets: Mapping[str, str] | None = None,
    split_states: Mapping[str, ElementState] | None = None,
    live_state: bool = True,
) -> str:
    """The element as one line of HTML: its relevant attributes, `disabled`, and its live state.

    A control without an id (disabled or off-screen) says whether it is checked, pressed, selected or expanded. A
    control with an id says what it holds when `secrets` is given (the page description, not the per-action
    descriptions): those flags and `mixed`, and its current value (`value="..."`, a `<select>`'s selected options),
    with every secret replaced by its placeholder, also in the text of an element that holds its value as text (a
    contenteditable one). A password field never shows a value. With `secrets`, a secret the page shows in the
    element's text or attributes is masked too, as a whole word (`SecretMatcher.replace_shown`), before an attribute
    is cut (also without `live_state`, which leaves the live state out). `split_states` holds the states of the page with each
    part of a secret spread over several fields masked (`mask_split_secrets`), by id: a code typed one digit per box."""
    if node.id is None and not node.disabled and not node.offscreen:
        raise InvalidInternalCheckError(
            check="Node should have an id, or be disabled or off-screen",
            url=node.get_url(),
            dev_advice="This should never happen.",
        )
    attrs = node.attributes
    if attrs is None:
        raise ValueError(f"Attributes are None for node: {node}")
    tag = attrs.tag_name.lower()
    state = node.state if node.id is not None and secrets is not None and live_state else None
    if state is not None and split_states is not None and node.id is not None:
        # a part of a secret spread over several fields, which `masked` does not match alone
        state = split_states.get(node.id, state)
    split = state is not None and state is not node.state
    # a `<select>`'s value is its chosen option labels, joined as the page shows them: masked once, whole, from the
    # labels as they are (`ElementState.masked` masks each label alone, which misses a secret spread over two)
    select_value = state.rendered_value(tag, attrs.type) if state is not None and tag == "select" else None
    if state is not None and secrets:
        state = state.masked(secrets)
    live_value = None if state is None else state.rendered_value(tag, attrs.type)
    if select_value is not None and secrets:
        live_value = _mask_secrets(select_value, secrets)
    if include_children:
        children_str = "\n".join(children_texts(node)).strip()
    else:
        # Action descriptions used childless copies with text=inner_text(), without attribute truncation.
        children_str = node.inner_text().strip() if node.get_role_str() == "text" else ""
    if state is not None and state.value is not None and live_value is None and node.get_role_str() not in RANGE_ROLES:
        # what the element holds is its text, not a `value`: a contenteditable editor (whatever its role) or a listbox
        # button showing its chosen option; an ARIA slider's value is an attribute, its text only a label
        children_str = (state.value or "") if split else _mask_secrets(children_str, secrets)
    elif tag == "textarea" and live_value is not None:
        # the text of a textarea is the value it was served with: what it holds now is its live value
        children_str = ""
    else:
        # the page's own text, masked once: the placeholders masking writes are realistic values (`John Doe`), which
        # a second pass could read as another secret
        children_str = _mask_shown(children_str, secrets)
    include_attributes = INCLUDE_ATTRIBUTES
    if node.offscreen:
        include_attributes = frozenset(["role", "type"] if attrs.tag_name.lower() == "input" else ["role"])
        if len(children_str) == 0:
            include_attributes = include_attributes | OFFSCREEN_NAME_ATTRIBUTES
            if not _named_by_attributes(node):
                # only images or icons inside: their name (`<a><img alt="Home"></a>` is rendered `<a>Home</a>`)
                children_str = _mask_shown((node.accessible_name or "").strip(), secrets)
    # once masked (an escape would hide a secret from the matchers): a line of the page's text cannot start a block
    children_str = _page_text(children_str) if include_children else _one_line(children_str)
    if live_value is not None or _is_password(attrs):
        # the `value` attribute is the value the page was served with: replaced by the live one, and never shown
        # for a password field
        include_attributes = include_attributes - {"value"}
    attrs_str = ""
    attrs_relevant = attrs.relevant_attrs(include_attributes=include_attributes)
    if secrets:
        # masked before the cut, which could otherwise leave the start of a secret visible; what says what the
        # element is (its type, role) is left as it is when it is a word of its vocabulary, as it decides which
        # actions it offers
        attrs_relevant = {
            key: _mask_structure(key, value, secrets) if isinstance(value, str) else value
            for key, value in attrs_relevant.items()
        }
    if max_len_per_attribute is not None:
        attrs_relevant = {
            key: value[:max_len_per_attribute] + "..."
            if isinstance(value, str) and len(value) > max_len_per_attribute
            else value
            for key, value in attrs_relevant.items()
        }
    if len(attrs_relevant) > 0:
        # escaped once cut, as a live value is: a quote in a value cannot end it and add attributes
        attrs_str = " " + " ".join(
            [
                f'{key}="{render_attribute_value(value) if isinstance(value, str) else value}"'
                for key, value in attrs_relevant.items()
            ]
        )
    if node.disabled:
        attrs_str += " disabled"
    # whether the control is checked, pressed, selected or expanded is said like `disabled`; the element states also
    # carry it, by action id, for a control with an id
    flags, flag_state = (OFFSCREEN_STATE_FLAGS, node.state) if node.id is None else (LIVE_STATE_FLAGS, state)
    if flag_state is not None:
        for flag in flags:
            # a toggle button with mixed formatting (`aria-pressed="mixed"`) is `mixed`, like a checkbox
            mixed = flag == "mixed" and flags is LIVE_STATE_FLAGS and flag_state.pressed == "mixed"
            if (getattr(flag_state, flag) is True or mixed) and not (
                flag == "expanded" and "aria_expanded" in attrs_relevant
            ):
                attrs_str += f" {flag}"
    if state is not None and live_value:
        attrs_str += f' value="{_attribute_value(live_value, max_len_per_attribute, state.value_truncated)}"'
    tag_name = render_tag_name(_mask_tag_name(attrs.tag_name, secrets))
    return f"<{tag_name}{attrs_str}>{children_str}</{tag_name}>"


def _mask_structure(attribute: str, value: str, secrets: Mapping[str, str] | None) -> str:
    """An attribute `value` with the secrets it shows masked (`_mask_shown`): also in the attributes that say what the
    element is, unless it is a word of their vocabulary (`type="button"`, `role="tab"`), which a secret could read the
    same as (a password `button`)."""
    if attribute in _STRUCTURAL_ATTRIBUTES and is_vocabulary(attribute, value):
        return value
    return _mask_shown(value, secrets)


def _mask_tag_name(tag_name: str, secrets: Mapping[str, str] | None) -> str:
    """A tag name, which the page chose (`<x-alice-smith>`), with the secrets it shows masked; an element of HTML,
    SVG or MathML keeps its name."""
    return tag_name if is_tag_name(tag_name) else _mask_shown(tag_name, secrets)


# what locates an element: every selector field but its `notte_selector` (`_selector_identity`)
SelectorIdentity = tuple[str | bool | list[str] | None, ...]

_Action = TypeVar("_Action", bound=BaseAction)


def mask_observed_selectors(space: ActionSpace, secrets: Mapping[str, str] | None) -> ActionSpace:
    """`space` as an observation returns it: its actions' selectors without the secrets the page shows in them
    (`_masked_selectors`). Each masked action keeps the selectors it stands for (`observed_selectors`, never
    serialized), which it is executed with (`unmask_observed_selectors`): bound to the action, not the session, so
    another observation of the session cannot give it another element's. The actions are copied: their selectors are
    shared with the snapshot's DOM nodes."""
    if not secrets:
        return space
    actions = list(space.interaction_actions)
    changed = False
    for index, action in enumerate(actions):
        selector = action.selector
        if not isinstance(selector, NodeSelectors):
            continue
        masked = _masked_selectors(selector, secrets)
        if masked is selector:
            continue
        # (`model_copy` keeps the action's private label identity)
        copy = action.model_copy(update={"selector": masked})
        # (a copy of what was returned: a caller editing the returned selectors in place gives the action its own)
        copy.set_observed_selectors((masked.model_copy(deep=True), selector))
        actions[index] = copy
        changed = True
    if not changed:
        return space
    return space.model_copy(update={"interaction_actions": actions})


def _selector_identity(selectors: NodeSelectors) -> SelectorIdentity:
    """What locates an element (its `notte_selector` only names its page, masked on its own when an observation
    leaves the browser)."""
    return tuple(value for name, value in selectors if name != "notte_selector")


def unmask_observed_selectors(action: _Action) -> _Action:
    """`action` with the selectors its masked ones stand for, when it is an action `mask_observed_selectors` masked
    and its selectors are still the ones returned: it is executed as before masking, on the element it was observed
    on. Any other action (one given selectors of its own, or read back from a serialized observation, which carries
    only the masked ones) is left as it is."""
    if not isinstance(action, InteractionAction) or not isinstance(action.selector, NodeSelectors):
        return action
    found = action.observed_selectors
    if found is None or _selector_identity(found[0]) != _selector_identity(action.selector):
        return action
    unmasked = action.model_copy(update={"selector": found[1]})
    unmasked.set_observed_selectors(None)
    return unmasked


def _masked_selectors(selectors: NodeSelectors, secrets: Mapping[str, str]) -> NodeSelectors:
    """A copy of an element's `selectors` (its node keeps them as observed, to act on) without the secrets the page
    shows in them: the class names and attribute values a secret is shown in are left out of its CSS path and those
    of its iframes, which still lead to the element (`mask_css_path`). A secret in a tag name of one of them, or of
    its XPath, masks that selector whole: it then leads nowhere, and executing the action falls back to its other
    selectors."""

    def secret_spans(text: str) -> list[tuple[int, int]]:
        # where `_mask_shown` masks `text`
        if not text:
            return []
        found = [
            *_shown_matcher(tuple(secrets)).shown_spans(text),
            *_alias_spans(text, _encoded_aliases(tuple(secrets.items()))),
        ]
        return [(start, end) for start, end, _secret in found]

    def holds_secret(text: str) -> bool:
        return bool(secret_spans(text))

    def mask(text: str) -> str:
        return _mask_shown(text, secrets)

    css = mask_css_path(selectors.css_selector, secret_spans, mask, is_tag_name)
    parents = [mask_css_path(path, secret_spans, mask, is_tag_name) for path in selectors.iframe_parent_css_selectors]
    xpath = mask_xpath(selectors.xpath_selector, holds_secret, mask, is_tag_name)
    others = {
        name: None if value is None else mask(value)
        for name, value in (
            ("playwright_selector", selectors.playwright_selector),
            ("python_selector", selectors.python_selector),
        )
    }
    update = {"css_selector": css, "iframe_parent_css_selectors": parents, "xpath_selector": xpath, **others}
    if all(getattr(selectors, name) == value for name, value in update.items()):
        return selectors
    return selectors.model_copy(update=update)


def _mask_secrets(text: str, secrets: Mapping[str, str] | None) -> str:
    """`text` with every secret of `secrets` (a value -> placeholder map) replaced by its placeholder, as typed or as
    the page reformatted it, as `ElementState.masked` replaces them in an element's value."""
    if not secrets or not text:
        return text
    return SecretMatcher(secrets).replace(text, secrets)


def _mask_shown(text: str, secrets: Mapping[str, str] | None) -> str:
    """`text`, which the page shows on its own (its text, an attribute), with every secret of `secrets` replaced by
    its placeholder as a whole word, as typed or as the page reformatted it (`SecretMatcher.replace_shown`), and as
    the page encoded it (a link holding the email URL-quoted, `_alias_spans`)."""
    if not secrets or not text:
        return text
    aliases = _encoded_aliases(tuple(secrets.items()))
    spans = [*_shown_matcher(tuple(secrets)).shown_spans(text), *_alias_spans(text, aliases)]
    return replace_spans(text, spans, {**aliases, **secrets})


@lru_cache(maxsize=16)
def _encoded_aliases(secrets: tuple[tuple[str, str], ...]) -> Mapping[str, str]:
    """The encoded spellings of each secret (`encoded_spellings`), by spelling, with its placeholder. They are matched
    only exactly (`_alias_spans`): read as formatted text, an encoding's letters would count as the secret's own (an
    expiry `12/28` as `12%2F28`, long enough to match `#122F28` on its own)."""
    values = {value for value, _placeholder in secrets}
    aliases: dict[str, str] = {}
    for value, placeholder in secrets:
        for spelling in encoded_spellings(value):
            if spelling not in values:
                _ = aliases.setdefault(spelling, placeholder)
    return aliases


# a percent escape (`%2f`, `%2F`): an encoded spelling is matched in either letter case
_PERCENT_ESCAPE = re.compile(r"%[0-9A-Fa-f]{2}")


def _alias_spans(text: str, aliases: Mapping[str, str]) -> list[tuple[int, int, str]]:
    """Each exact occurrence of an encoded spelling in `text`, `(start, end, spelling)`, its percent escapes in either
    letter case (the text with them in upper case has the same length)."""
    if not aliases or "%" not in text and "&" not in text and "+" not in text:
        return []
    spans: list[tuple[int, int, str]] = []
    for view in dict.fromkeys((text, _PERCENT_ESCAPE.sub(lambda match: match[0].upper(), text))):
        for alias in aliases:
            start = view.find(alias)
            while start >= 0:
                spans.append((start, start + len(alias), alias))
                start = view.find(alias, start + 1)
    return spans


@lru_cache(maxsize=16)
def _shown_matcher(secrets: tuple[str, ...]) -> SecretMatcher:
    """One matcher per set of secrets: a page description masks every text and attribute with it."""
    return SecretMatcher(secrets)


def _is_password(attrs: DomAttributes) -> bool:
    return attrs.tag_name.lower() == "input" and (attrs.type or "").lower() == "password"


def _attribute_value(value: str, max_len: int | None, cut: bool) -> str:
    """A live value as an attribute: cut to `max_len` like the other attributes (and marked cut when the browser
    already cut it), then escaped."""
    if max_len is not None and len(value) > max_len:
        value, cut = value[:max_len], True
    return (value + "..." if cut else value).translate(_LIVE_VALUE_ESCAPES)


def format_node(
    node: DomNode,
    node_texts: list[str],
    max_len_per_attribute: int | None,
    is_parent_interaction: bool = False,
    *,
    secrets: Mapping[str, str] | None = None,
    split_states: Mapping[str, ElementState] | None = None,
    text_lines: list[int] | None = None,
) -> list[str]:
    """`node_texts` with the lines of `node` appended. With `text_lines`, the lines that are text of the page outside
    any element rendered with its markup (`_[:]Card: 4111`) are appended as the page shows them, for
    `_mask_text_lines`, and their indices collected, with -1 at the edges of a block element (a paragraph)."""
    if node.type.value == NodeType.TEXT.value:
        if len(node.children) > 0:
            raise InvalidInternalCheckError(
                check="Text node should not have children",
                url=node.get_url(),
                dev_advice="This should never happen.",
            )
        # Add text only if it doesn't have a highlighted parent
        if not is_parent_interaction and len(node.text.strip()) > 0:
            # a line of the text cannot start a block the page wrote (`B1[:]<input type="file">`), escaped once masked
            if text_lines is None:
                node_texts.append(f"_[:]{_page_text(_mask_shown(node.text.strip(), secrets))}")
            else:
                # masked over the lines in a row and escaped then (`render_interactions`)
                text_lines.append(len(node_texts))
                node_texts.append(f"_[:]{node.text.strip()}")
    else:
        # Add element with highlight_index
        if node.id is not None:
            is_parent_interaction = True
            html_description = render_node(node, max_len_per_attribute, secrets=secrets, split_states=split_states)
            node_texts.append(f"{node.id}[:]{html_description}")
        elif node.disabled or (node.offscreen and not _unnamed_offscreen(node)):
            # described (with its text) like an interactive element, but without an id to act on
            is_parent_interaction = True
            # no live state without an id: `secrets` masks only what the page shows
            node_texts.append(f"_[:]{render_node(node, max_len_per_attribute, secrets=secrets)}")

        block = text_lines is not None and node.attributes is not None and node.attributes.tag_name.lower() in _BLOCKS
        if block and text_lines is not None:
            text_lines.append(-1)
        # Process children regardless
        for child in node.children:
            _ = format_node(
                node=child,
                node_texts=node_texts,
                max_len_per_attribute=max_len_per_attribute,
                is_parent_interaction=is_parent_interaction,
                secrets=secrets,
                split_states=split_states,
                text_lines=text_lines,
            )
        if block and text_lines is not None:
            text_lines.append(-1)
    return node_texts


# elements laid out on lines of their own by default, whose edges separate one text from another: a secret is not
# matched across them (prices in two paragraphs). The DOM carries no layout, and a page can lay generic containers
# out in one line (a card number with each group of digits in a `<div>` of a flex row), as table cells are by
# default, so those, like inline elements, do not separate (a table's row does): a secret split over them is
# masked, at the risk of masking text that only looks like one
_BLOCKS = frozenset("address blockquote br caption dd dt figcaption h1 h2 h3 h4 h5 h6 hr li p pre tr".split())


def _mask_text_lines(lines: list[str], text_lines: list[int], secrets: Mapping[str, str] | None) -> None:
    """Mask, in place, the secrets in the text lines `format_node` collected (`text_lines`): each line as shown text
    (`_mask_shown`), and first a secret split over several lines in a row of one block, as the page shows them: a card
    number with each group of digits in its own element (`<span>4111</span> <span>1111</span> ...`), which no line
    matches alone. Only secrets also matched formatted as shown text are matched over lines, whole, from the edge of a
    line or a word to the edge of a line or a word, over lines side by side only (`SecretMatcher.split_spans`)."""
    if not secrets:
        return
    # the text lines in a row (an element rendered with its markup, or a block's edge, ends one)
    runs: list[list[int]] = [[]]
    for index in text_lines:
        if index < 0 or (runs[-1] and runs[-1][-1] != index - 1):
            runs.append([])
        if index >= 0:
            runs[-1].append(index)
    # whole lines are matched with the encoded spellings too, exactly (`_mask_shown`)
    aliases = _encoded_aliases(tuple(secrets.items()))
    replacements = {**aliases, **secrets}
    split, whole = _shown_split_matcher(tuple(secrets)), _shown_matcher(tuple(secrets))
    prefix = len("_[:]")
    for run in runs:
        values = [lines[index][prefix:] for index in run]
        no_spans: list[list[tuple[int, int, str]]] = [[] for _ in run]
        spans = split.split_spans(values, skip=False) if split and len(run) > 1 else no_spans
        for index, value, found in zip(run, values, spans):
            # both matched on the text as shown, then merged: one replaced first could leave part of the other visible
            spans_found = [*found, *whole.shown_spans(value), *_alias_spans(value, aliases)]
            lines[index] = "_[:]" + replace_spans(value, spans_found, replacements)


@lru_cache(maxsize=16)
def _shown_split_matcher(secrets: tuple[str, ...]) -> SecretMatcher:
    """The secrets matched formatted in shown text (`MIN_SHOWN_FORMATTED_LENGTH` letters and digits)."""
    return SecretMatcher(secret for secret in secrets if shown_formatted(secret))


def _named_by_attributes(node: DomNode) -> bool:
    """It has a non-empty name attribute (`title=""` names nothing)."""
    if node.attributes is None:
        return False
    return any(str(value).strip() for value in node.attributes.relevant_attrs(OFFSCREEN_NAME_ATTRIBUTES).values())


def _unnamed_offscreen(node: DomNode) -> bool:
    """An off-screen link, button or option without text or name (a heading anchor, an unlabelled icon
    button): its rendering would not say what it is. Off-screen fields, checkboxes and radios are described
    even without a name, as in view: their label is the text next to them."""
    if node.attributes is not None and node.attributes.tag_name.lower() in ("input", "select", "textarea"):
        return False
    if isinstance(node.role, NodeRole) and node.role.short_id() == "I":
        return False
    named = _named_by_attributes(node) or len((node.accessible_name or "").strip()) > 0
    return not named and len(children_texts(node)) == 0


def children_texts(root_node: DomNode) -> list[str]:
    texts: list[str] = []

    def collect_text(node: DomNode) -> None:
        # Skip this branch if we hit a highlighted, disabled or off-screen element (except for the current node)
        if (node.id is not None or node.disabled or node.offscreen) and node is not root_node:
            return

        if node.get_role_str() == "text" and len(node.text.strip()) > 0:
            texts.append(node.text.strip())
        else:
            for child in node.children:
                collect_text(child)

    collect_text(root_node)
    return texts


def render_interactions(
    node: DomNode,
    max_len_per_attribute: int | None = None,
    verbose: bool = False,
    *,
    secrets: Mapping[str, str] | None = None,
) -> str:
    """Convert the processed DOM content to HTML."""
    component_node_strs: list[str] = []
    # a secret spread over several fields is matched over the page's fields in document order
    split_states = None
    if secrets:
        states = {node_id: n.state for node_id, n in node.interaction_nodes_by_id.items() if n.state is not None}
        split_states = mask_split_secrets(states, secrets)
    components = node.prune_non_dialogs_if_present()
    for component_node in components:
        text_lines: list[int] = []
        formatted_text: list[str] = format_node(
            node=component_node,
            node_texts=[],
            max_len_per_attribute=max_len_per_attribute,
            secrets=secrets,
            split_states=split_states,
            text_lines=text_lines,
        )
        _mask_text_lines(formatted_text, text_lines, secrets)
        for index in text_lines:
            if index >= 0:
                formatted_text[index] = "_[:]" + _page_text(formatted_text[index][len("_[:]") :])

        rendered_component = "\n".join(formatted_text).strip()
        if len(components) > 0:
            # more than 1 component => modals here add some special text to separate them
            rendered_component = f"""
### Content of '{_one_line(_mask_structure("role", component_node.get_role_str(), secrets))}' component with text '{_one_line(_mask_shown(component_node.text, secrets))}'
{rendered_component}
"""
        component_node_strs.append(rendered_component)

    rendered_node = "\n".join(component_node_strs).strip()
    if verbose:
        logger.trace(f"📄 Rendered node: \n{rendered_node}")
    return rendered_node
