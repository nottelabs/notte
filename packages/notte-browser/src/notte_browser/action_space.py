from collections.abc import Mapping

from notte_core.actions import ActionParameter, ClickAction, FillAction, InteractionAction, SelectDropdownOptionAction
from notte_core.config import config
from notte_core.credentials.matching import SecretMatcher
from notte_core.dom_tree import DomAttributes, DomNode
from notte_core.errors import InvalidInternalCheckError
from notte_core.logging import logger
from notte_core.node_type import NodeRole, NodeType
from notte_core.space import ActionSpace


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
    they are rendered without their live state. A secret is also replaced wherever else the page shows it, as typed
    or reformatted (`SecretMatcher`): the text of a contenteditable element, a label or attribute that repeats what
    was typed, and the label and description of each action.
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


def mask_secrets(text: str, secrets: Mapping[str, str] | None) -> str:
    """`text` with every secret of `secrets` (a value -> placeholder map) replaced by its placeholder, as typed or as
    the page reformatted it, like the element states (`ElementState.masked`) and screenshots."""
    if not secrets or not text:
        return text
    # built per text, as `ElementState.masked` does: no secret outlives the call (`re` caches the pattern)
    return SecretMatcher(secrets).replace(text, secrets)


def _interaction_action(node: DomNode, secrets: Mapping[str, str] | None = None) -> InteractionAction:
    assert node.id is not None, "Interaction nodes must have an id"
    if node.computed_attributes.selectors is None:
        raise InvalidInternalCheckError(
            check="Node should have an xpath selector",
            url=node.get_url(),
            dev_advice="This should never happen.",
        )
    label = node.inner_text()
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
    action.accessible_name = None if node.accessible_name is None else mask_secrets(node.accessible_name, secrets)
    # without live state, but with the text and attributes masked: never the markup (a secret can be a tag name)
    action.description = render_node(node, include_children=False, secrets=secrets, live_state=False)
    if action.text_label:
        action.text_label = mask_secrets(action.text_label, secrets)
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


# the states rendered as bare flags, like `disabled`: a control without an id (disabled or off-screen) carries only
# these four in its state; `mixed` is `aria-checked="mixed"` or `aria-pressed="mixed"`
OFFSCREEN_STATE_FLAGS = ("checked", "pressed", "selected", "expanded")
LIVE_STATE_FLAGS = ("checked", "mixed", "pressed", "selected", "expanded")

# a rendered live value is one attribute of its line: quotes, angle brackets and line breaks are escaped
_ATTRIBUTE_ESCAPES = str.maketrans(
    {"&": "&amp;", '"': "&quot;", "<": "&lt;", ">": "&gt;", "\n": "&#10;", "\r": "&#13;"}
)


def render_node(
    node: DomNode,
    max_len_per_attribute: int | None = None,
    *,
    include_children: bool = True,
    secrets: Mapping[str, str] | None = None,
    live_state: bool = True,
) -> str:
    """The element as one line of HTML: its relevant attributes, `disabled`, and its live state.

    A control without an id (disabled or off-screen) says whether it is checked, pressed, selected or expanded. A
    control with an id says what it holds when `secrets` is given (the page description, not the per-action
    descriptions): those flags and `mixed`, and its current value (`value="..."`, a `<select>`'s selected options),
    with every secret replaced by its placeholder. A password field never shows a value. With `secrets`, a secret in
    the element's text or attributes is replaced too (a contenteditable element shows what was typed as its text);
    `live_state=False` keeps that masking without the live state (the per-action descriptions)."""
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
    if state is not None and secrets:
        state = state.masked(secrets)
    live_value = None if state is None else state.rendered_value(tag, attrs.type)
    if live_value is not None and tag == "select":
        # a `<select>`'s value is its selected option labels, which `ElementState.masked` keeps exact
        live_value = mask_secrets(live_value, secrets)
    if include_children:
        children_str = "\n".join(children_texts(node)).strip()
    else:
        # Action descriptions used childless copies with text=inner_text(), without attribute truncation.
        children_str = node.inner_text().strip() if node.get_role_str() == "text" else ""
    # a contenteditable element holds what was typed as its text, not as a `value`
    children_str = mask_secrets(children_str, secrets)
    if tag == "textarea" and live_value is not None:
        # the text of a textarea is the value it was served with: what it holds now is its live value
        children_str = ""
    include_attributes = INCLUDE_ATTRIBUTES
    if node.offscreen:
        include_attributes = frozenset(["role", "type"] if attrs.tag_name.lower() == "input" else ["role"])
        if len(children_str) == 0:
            include_attributes = include_attributes | OFFSCREEN_NAME_ATTRIBUTES
            if not _named_by_attributes(node):
                # only images or icons inside: their name (`<a><img alt="Home"></a>` is rendered `<a>Home</a>`)
                children_str = mask_secrets((node.accessible_name or "").strip(), secrets)
    if live_value is not None or _is_password(attrs):
        # the `value` attribute is the value the page was served with: replaced by the live one, and never shown
        # for a password field
        include_attributes = include_attributes - {"value"}
    attrs_str = ""
    if secrets:
        # masked before the cut: a secret can sit across it
        attrs_relevant = {
            key: _cut_attribute(mask_secrets(value, secrets), max_len_per_attribute)
            if isinstance(value, str)
            else value
            for key, value in attrs.relevant_attrs(include_attributes=include_attributes).items()
        }
    else:
        attrs_relevant = attrs.relevant_attrs(
            include_attributes=include_attributes,
            max_len_per_attribute=max_len_per_attribute,
        )
    if len(attrs_relevant) > 0:
        attrs_str = " " + " ".join([f'{key}="{value}"' for key, value in attrs_relevant.items()])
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
    return f"<{attrs.tag_name}{attrs_str}>{children_str}</{attrs.tag_name}>"


def _cut_attribute(value: str, max_len: int | None) -> str:
    """An attribute value cut like `DomAttributes.relevant_attrs` cuts it."""
    return value[:max_len] + "..." if max_len is not None and len(value) > max_len else value


def _is_password(attrs: DomAttributes) -> bool:
    return attrs.tag_name.lower() == "input" and (attrs.type or "").lower() == "password"


def _attribute_value(value: str, max_len: int | None, cut: bool) -> str:
    """A live value as an attribute: cut to `max_len` like the other attributes (and marked cut when the browser
    already cut it), then escaped."""
    if max_len is not None and len(value) > max_len:
        value, cut = value[:max_len], True
    return (value + "..." if cut else value).translate(_ATTRIBUTE_ESCAPES)


def format_node(
    node: DomNode,
    node_texts: list[str],
    max_len_per_attribute: int | None,
    is_parent_interaction: bool = False,
    *,
    secrets: Mapping[str, str] | None = None,
) -> list[str]:
    if node.type.value == NodeType.TEXT.value:
        if len(node.children) > 0:
            raise InvalidInternalCheckError(
                check="Text node should not have children",
                url=node.get_url(),
                dev_advice="This should never happen.",
            )
        # Add text only if it doesn't have a highlighted parent
        if not is_parent_interaction and len(node.text.strip()) > 0:
            node_texts.append(f"_[:]{mask_secrets(node.text.strip(), secrets)}")
    else:
        # Add element with highlight_index
        if node.id is not None:
            is_parent_interaction = True
            html_description = render_node(node, max_len_per_attribute, secrets=secrets)
            node_texts.append(f"{node.id}[:]{html_description}")
        elif node.disabled or (node.offscreen and not _unnamed_offscreen(node)):
            # described (with its text) like an interactive element, but without an id to act on
            is_parent_interaction = True
            # no live state without an id: `secrets` only masks what it shows
            node_texts.append(f"_[:]{render_node(node, max_len_per_attribute, secrets=secrets)}")

        # Process children regardless
        for child in node.children:
            _ = format_node(
                node=child,
                node_texts=node_texts,
                max_len_per_attribute=max_len_per_attribute,
                is_parent_interaction=is_parent_interaction,
                secrets=secrets,
            )
    return node_texts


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
    components = node.prune_non_dialogs_if_present()
    for component_node in components:
        formatted_text: list[str] = format_node(
            node=component_node,
            node_texts=[],
            max_len_per_attribute=max_len_per_attribute,
            secrets=secrets,
        )

        rendered_component = "\n".join(formatted_text).strip()
        if len(components) > 0:
            # more than 1 component => modals here add some special text to separate them
            rendered_component = f"""
### Content of '{component_node.get_role_str()}' component with text '{mask_secrets(component_node.text, secrets)}'
{rendered_component}
"""
        component_node_strs.append(rendered_component)

    rendered_node = "\n".join(component_node_strs).strip()
    if verbose:
        logger.trace(f"📄 Rendered node: \n{rendered_node}")
    return rendered_node
