# The operation / target split of the questions, the strict answer validation and the element
# indexing are adapted from jev-ultrafast (`jev_ultrafast/model.py`: `action_space`, `choose`,
# `validate_choice`), Copyright (c) 2026 Browser Use, MIT License (see `LICENSE-jev-ultrafast`).
"""Turn an observed page into the questions of `act()`, and the answers back into a notte action.

Every interaction action of the observation becomes an element, indexed by its notte id (`B1`, `I3`).
One `operation` question picks what to do (CLICK, TYPE_TEXT, SELECT, a control, DONE or BLOCKED),
and one target question per operation picks the element: only the target question of the chosen
operation is used, the others are ignored. Native `<select>` options (from the live element state)
are SELECT targets `<id>:<n>`.

Two ways to show the page to the models (`NOTTE_ACT_LABELS`, see `label_mode`): `accessible` (default)
labels each element with its accessible name ("Search") and sends the visible text with `[I1] Search`
markers, closer to jev-ultrafast's page reading; a text or clickable `<label>` that names the field
next to it is not repeated as its own line or element. `html` labels each element with its rendered
HTML (`<input placeholder="Search">`) and sends the rendered page (`I1[:]<input ...>` lines).
"""

import math
import os
import re
from collections import Counter
from collections.abc import Callable, Collection, Mapping, Sequence
from dataclasses import dataclass, field
from functools import lru_cache
from types import MappingProxyType
from typing import Any, Literal, TypeVar

import notte_core.act.prompts as prompts
from notte_core.act.context import shorten
from notte_core.act.errors import InvalidDecisionError
from notte_core.act.types import Answer, Answers, PageState, Question
from notte_core.actions import (
    BaseAction,
    CheckAction,
    ClickAction,
    FillAction,
    GoBackAction,
    InteractionAction,
    PressKeyAction,
    ScrollDownAction,
    ScrollUpAction,
    SelectDropdownOptionAction,
    WaitAction,
)
from notte_core.dom_tree import NodeSelectors
from notte_core.element_state import ElementState, SelectOption, page_fingerprint
from notte_core.observation import Observation
from notte_core.snapshot import ViewportData

MAX_ELEMENTS = 250
MAX_LABEL_LENGTH = 300
MAX_CONTEXT_LENGTH = 120
# a field's error message shown to the models (`ElementState.error`)
MAX_ERROR_LENGTH = 150
MAX_PAGE_TEXT_LENGTH = 12_000
# the longest a WAIT lasts: it ends as soon as the page changes (see `notte_core.act.wait`)
WAIT_MS = 3_000

Operation = Literal["CLICK", "TYPE_TEXT", "SELECT", "CLOSE_DIALOG"]
TargetKind = Literal["click", "check", "fill", "select_option", "select_text"]
LabelMode = Literal["html", "accessible"]

_DESCRIPTION_LINE = re.compile(r"^([A-Z]\d+)\[:\](.*)$")
# what starts a block of the description: an element (`B1[:]`), a text (`_[:]`), a component header. No line of the
# page's text starts like one: the renderer puts such a line on the line before it
BLOCK_START = re.compile(r"^(?:(?:[A-Z]\d+|_)\[:\]|### Content of )")
# the line breaks of the description, as `str.splitlines` reads them
LINE_BREAKS = "\n\r\v\f\x1c\x1d\x1e\x85\u2028\u2029"
# a static attribute value: its quotes and angle brackets escaped as in HTML, its line breaks spaces, as the page's
# text reads in a name, and its `&` kept (a link's query string) unless it starts an escape `_attributes` decodes
_STATIC_ATTRIBUTE_ESCAPES = str.maketrans({'"': "&quot;", "<": "&lt;", ">": "&gt;"} | dict.fromkeys(LINE_BREAKS, " "))
_RENDERED_ESCAPE_START = re.compile(r"&(?=(?:quot|lt|gt|amp|#\d+);)")
# a tag name keeps only these characters as they are (letters and digits of any script included, `<xé>`)
_PLAIN_TAG = re.compile(r"^[\w.:-]*$")


def render_attribute_value(value: str) -> str:
    """A static attribute value of the page as the description writes it between double quotes: the page's value
    cannot end it or start a line (`title="x&quot; type=&quot;file"`). `ActPrivacy` masks a caller's value in this
    spelling too."""
    return _RENDERED_ESCAPE_START.sub("&amp;", value).translate(_STATIC_ATTRIBUTE_ESCAPES)


def render_tag_name(tag_name: str) -> str:
    """A tag name as the description writes it: a name the HTML parser took with other characters (`<x,y>`,
    `<input\u00a0checked>`) is escaped, so that it reads as no other tag and no attribute (`<x&#44;y>`)."""
    if _PLAIN_TAG.match(tag_name):
        return tag_name
    return "".join(char if _PLAIN_TAG.match(char) else f"&#{ord(char)};" for char in tag_name)


# one rendered element (`I1[:]<input ...>`) or text (`_[:]Sign in`); its next lines continue it
_DESCRIPTION_BLOCK = re.compile(r"^([A-Z]\d+|_)\[:\](.*)$")
_RENDERED_ELEMENT = re.compile(r"^<(\w+)([^>]*)>(.*)</\1>$", re.DOTALL)
_RENDERED_ATTRIBUTE = re.compile(r'(\w+)="([^"]*)"')
# the opening tag of a rendered element, after its `<id>[:]` prefix when the line has one
_OPENING_TAG = re.compile(r'^(\s*(?:[A-Z]\d+\[:\])?<(\w+))((?:\s+\w+(?:="[^"]*")?)*)(\s*>.*)$', re.DOTALL)
_TAG_ATTRIBUTE = re.compile(r'\s+(\w+)(?:="([^"]*)")?')


# the escapes the observation writes in an attribute value: quotes, angle brackets, line breaks (as `&#10;`), and the
# `&` of a live value
_RENDERED_ESCAPE = re.compile(r"&(?:(quot|lt|gt|amp)|#(\d+));")
_RENDERED_ENTITIES = {"quot": '"', "lt": "<", "gt": ">", "amp": "&"}
# the numeric escapes it writes, as it spells them: the line breaks (`str.splitlines`)
_RENDERED_LINE_BREAKS = {str(ord(char)): char for char in "\n\r\v\f\x1c\x1d\x1e\x85\u2028\u2029"}


def _unescape(found: re.Match[str]) -> str:
    # a numeric escape is the character itself (`html.unescape` drops `&#11;`, remaps `&#133;`); any other reference,
    # as an older observation can hold (`&#010;`, `&#99999999;`), is left as it is
    name, code = found.groups()
    if name is not None:
        return _RENDERED_ENTITIES[name]
    return _RENDERED_LINE_BREAKS.get(code, found.group(0))


def decode_attribute_value(value: str) -> str:
    """The page's value of an attribute the description wrote (`render_attribute_value`, or a live value)."""
    return _RENDERED_ESCAPE.sub(_unescape, value)


def _attributes(opening: str) -> dict[str, str]:
    """The attributes of a rendered opening tag (`type="text" title="a &quot;b&quot;"`), their values unescaped: the
    observation escapes them, so that a quote in a page's value cannot end it and add attributes. Only those escapes
    are read: a link's query string (`?a=1&copy=2`) is left as it is."""
    return {name: decode_attribute_value(value) for name, value in _RENDERED_ATTRIBUTE.findall(opening)}


# the live state the observation renders on a control with an id as bare flags (`checked`)
_LIVE_STATE_FLAGS = frozenset(["checked", "mixed", "pressed", "selected", "expanded"])
# a text next to a field is taken as its label (the rendered page has no `<label for>` links) when short
MAX_NEARBY_LABEL_LENGTH = 80
# the only value format the browser accepts for these input types (`fill` rejects any other)
INPUT_FORMATS = {
    "date": "YYYY-MM-DD",
    "time": "HH:MM",
    "datetime-local": "YYYY-MM-DDTHH:MM",
    "month": "YYYY-MM",
    "week": "YYYY-Www",
    "color": "#rrggbb",
}
# input types shown to the models (`type`): the formatted ones, numbers, and files (which take no typed text)
_SHOWN_INPUT_TYPES = (*INPUT_FORMATS, "number", "range", "file")


def label_mode() -> LabelMode:
    """`NOTTE_ACT_LABELS`: `accessible` (default) or `html`, how elements and page text are shown to the models."""
    mode = os.getenv("NOTTE_ACT_LABELS", "accessible").strip().lower() or "accessible"
    if mode not in ("html", "accessible"):
        raise ValueError(f"NOTTE_ACT_LABELS must be 'html' or 'accessible', not {mode!r}")
    return "accessible" if mode == "accessible" else "html"


@dataclass(frozen=True)
class ObservedPage:
    """What `act()` needs from one observation of the page."""

    url: str
    title: str
    description: str
    actions: Sequence[InteractionAction]
    viewport: ViewportData | None
    # live element state by action id (empty when the observation does not carry it)
    states: Mapping[str, ElementState]
    fingerprint: str
    # ids of the actions in the current viewport (from the screenshot's boxes; empty when unknown)
    in_view: frozenset[str] = frozenset()
    # ids of the read-only fields (from the element signatures read after observing for an executable decision;
    # empty when unknown, as for a dry run)
    readonly: frozenset[str] = frozenset()
    # the titles of the sections and items around each element (`notte_core.act.context`; empty when unknown)
    contexts: Mapping[str, str] = field(default_factory=dict[str, str])
    # selectors of visible inner scroll boxes by available direction, read by the local driver
    inner_scroll: Mapping[Literal["up", "down"], str] = field(default_factory=dict[Literal["up", "down"], str])
    # the tab has a page of its own to go back to, read by the local driver (True when unknown)
    can_go_back: bool = True
    # the tab's position in its history, read by the local driver (None when unknown): a GO_BACK that moved it did
    # something, though the page can look the same (an app that pushed entries for one URL)
    history_index: int | None = None
    # what is read from the page once per step and needed several times (names, contexts, ...), by `_once`. A
    # changed page is a new `ObservedPage` (`dataclasses.replace` included), with an empty cache
    _derived: dict[str, Any] = field(default_factory=dict[str, Any], init=False, repr=False, compare=False)

    @staticmethod
    def from_observation(
        observation: Observation,
        states: Mapping[str, ElementState] | None = None,
        fingerprint: str | None = None,
    ) -> "ObservedPage":
        """Wrap an observation. The live state and fingerprint default to the observation's own (absent from
        an older server's observe response); without a fingerprint, it hashes the URL and the actions' ids
        and labels."""
        actions = list(observation.space.interaction_actions)
        url = observation.metadata.url
        if states is None:
            states = observation.element_states
        fingerprint = fingerprint or observation.fingerprint
        in_view = frozenset(
            box.notte_id
            for box in observation.screenshot.bboxes
            if box.notte_id is not None
            and box.absolute_y + box.height > 0
            and box.absolute_y < box.viewport_height
            and box.absolute_x + box.width > 0
            and box.absolute_x < box.viewport_width
        )
        return ObservedPage(
            url=url,
            title=observation.metadata.title,
            description=observation.space.description,
            actions=actions,
            viewport=observation.metadata.viewport,
            states=states or {},
            fingerprint=fingerprint or page_fingerprint(url, ((a.id, a.text_label or "", None) for a in actions)),
            in_view=in_view,
        )

    def signature(self, element_id: str) -> str | None:
        """What a decision about `element_id` depends on: its type, label and accessible name, selectors
        (including the iframe and shadow-root path used to execute it) and live state."""
        for action in self.actions:
            if action.id == element_id:
                selectors = action.selectors
                state = self.states.get(element_id)
                return "|".join(
                    [
                        action.type,
                        action.text_label or "",
                        action.accessible_name or "",
                        action.label_identity or "",
                        "" if selectors is None else selectors.model_dump_json(),
                        "" if state is None else state.digest(),
                        # the titles of its section and item (shown to tell same-named elements apart)
                        self.contexts.get(element_id, ""),
                    ]
                )
        return None


@dataclass(frozen=True)
class Target:
    key: str
    element_id: str
    kind: TargetKind
    label: str
    criteria: dict[str, Any]
    option: SelectOption | None = None
    checked: bool | None = None
    role: str = ""
    value: str | None = None
    # the field holds a value it does not show (a password)
    filled: bool = False
    # the `type` of an `<input>` with a specific value (`_SHOWN_INPUT_TYPES`) and its format (`INPUT_FORMATS`)
    input_type: str | None = None
    value_format: str | None = None
    # the titles of the sections and items around the element, when its name is not unique on the page
    context: str | None = None


@dataclass(frozen=True)
class Control:
    key: str
    label: str
    action: BaseAction


@dataclass
class ActSpace:
    elements: list[dict[str, Any]] = field(default_factory=list)
    targets: dict[str, dict[str, Target]] = field(default_factory=dict)
    controls: dict[str, Control] = field(default_factory=dict)
    # the page has a file input (no operation uploads a file)
    file_input: bool = False
    # explicit HTML drag targets; clicking them is still allowed, dragging is not an act operation
    draggable: bool = False
    # the labels of the fields holding text act() typed that is not submitted yet (`submitted: false`)
    unsubmitted: list[str] = field(default_factory=list)

    @property
    def operations(self) -> dict[str, str]:
        operations = {key: prompts.OPERATION_LABELS[key] for key in self.targets}
        if any(target.kind == "select_text" for target in self.targets.get("TYPE_TEXT", {}).values()):
            # the option of a dropdown whose list is cut (`more_options`) is picked by typing its label
            operations["TYPE_TEXT"] = prompts.TYPE_TEXT_OPTION
        if any(target.role in ("slider", "spinbutton") for target in self.targets.get("TYPE_TEXT", {}).values()):
            operations["TYPE_TEXT"] += " " + prompts.TYPE_TEXT_RANGE
        operations.update({key: control.label for key, control in self.controls.items()})
        done = prompts.DONE
        if self.unsubmitted:
            fields = ", ".join(repr(label) for label in self.unsubmitted)
            done += " " + prompts.DONE_UNSUBMITTED.format(fields=fields)
        blocked = prompts.BLOCKED_FILE_UPLOAD if self.file_input else prompts.BLOCKED
        if self.draggable:
            blocked += " " + prompts.DRAG_UNSUPPORTED
        operations.update(DONE=done, BLOCKED=blocked)
        return operations


_T = TypeVar("_T")


def _once(page: ObservedPage, key: str, compute: Callable[[], _T]) -> _T:
    """`compute()`, once per page: what it reads from `page` is the same on every call."""
    if key not in page._derived:  # pyright: ignore[reportPrivateUsage]
        page._derived[key] = compute()  # pyright: ignore[reportPrivateUsage]
    return page._derived[key]  # pyright: ignore[reportPrivateUsage]


def description_lines(description: str) -> dict[str, str]:
    """The rendered element of every action id in an action space description (`I1[:]<input ...>`), on one
    line: an element rendered over several lines (a `<select>` and its options) is joined with spaces."""
    return dict(_rendered_lines(description))


# the page of the decision, its copy for the models and the page re-observed after an action: a few descriptions
_DESCRIPTIONS_CACHED = 8


@lru_cache(maxsize=_DESCRIPTIONS_CACHED)
def _rendered_lines(description: str) -> Mapping[str, str]:
    lines: dict[str, str] = {}
    for key, content in _description_blocks(description):
        if key is not None and key != "_":
            _ = lines.setdefault(key, " ".join(content.splitlines()))
    return MappingProxyType(lines)


@lru_cache(maxsize=_DESCRIPTIONS_CACHED)
def _description_blocks(description: str) -> tuple[tuple[str | None, str], ...]:
    """The rendered page as (`<id>` / `_` for text / None for a component header, content) blocks."""
    blocks: list[tuple[str | None, str]] = []
    for line in description.splitlines():
        line = line.strip()
        if not line:
            continue
        match = _DESCRIPTION_BLOCK.match(line)
        if match is not None:
            blocks.append((match.group(1), match.group(2).strip()))
        elif line.startswith("### Content of "):
            blocks.append((None, line))
        elif len(blocks) > 0 and blocks[-1][0] is not None:
            # an element or text rendered over several lines
            blocks[-1] = (blocks[-1][0], blocks[-1][1] + "\n" + line)
        else:
            blocks.append(("_", line))
    return tuple(blocks)


def without_live_state(line: str, state: ElementState | None) -> str:
    """A rendered control with an id (`I1[:]<input type="text" value="a@b.co">`, or without its prefix) without the
    live state the observation renders on it: its `checked`, `mixed`, `pressed`, `selected` and `expanded` flags and
    its live `value`. The models are told that state once, from `page.states` (`_element`). Unchanged without a live
    state (an observation that renders none), or when the tag cannot be read."""
    if state is None:
        return line
    match = _OPENING_TAG.match(line)
    if match is None:
        return line
    attributes = [(found.group(0), found.group(1), found.group(2)) for found in _TAG_ATTRIBUTE.finditer(match.group(3))]
    input_type = next((value for _, name, value in attributes if name == "type"), None)
    # a password field (`filled`) is never shown with a value, not even the one it was served with
    live_value = state.filled is not None or state.rendered_value(match.group(2), input_type) is not None
    kept = "".join(
        text
        for text, name, value in attributes
        if not (value is None and name in _LIVE_STATE_FLAGS) and not (live_value and name == "value")
    )
    return match.group(1) + kept + match.group(4)


def _approximate_name(action: InteractionAction, rendered: str, before: str | None, after: str | None) -> str:
    """A name from the rendered element, for observations without `accessible_name` (an older server):
    `aria-label`, the label-like text or `<label>` next to a form field (before a text field, after a checkbox or
    radio), the button value or visible text, then `alt` / `placeholder` / `title`, notte's `text_label`, a link's
    `href`. Also the fallback of an element the observation leaves unnamed (without `before` / `after`)."""
    match = _RENDERED_ELEMENT.match(rendered)
    tag, attributes, content = "", dict[str, str](), ""
    if match is not None:
        tag = match.group(1).lower()
        attributes = _attributes(match.group(2))
        content = " ".join(match.group(3).split())

    def nearby(text: str | None) -> str | None:
        return text if text is not None and len(text) <= MAX_NEARBY_LABEL_LENGTH else None

    role = _role(action, rendered)
    candidates = [attributes.get("aria_label")]
    if tag == "input" and attributes.get("type") in ("submit", "button", "reset"):
        candidates.append(attributes.get("value"))
    if role in ("checkbox", "radio"):
        candidates += [nearby(after), nearby(before)]
    elif role in _FIELDS:
        candidates.append(nearby(before))
    if role in _FIELDS or role == "listbox":
        # the content of a field is its value, or its options: not a name ("January February March ...")
        if tag == "select" and match is not None:
            candidates.append(_option_range([line.strip() for line in match.group(3).splitlines()]))
        candidates += [attributes.get("placeholder"), attributes.get("title")]
        # notte's `text_label` of a field is its `aria-label`, `name`, value or options text; a textarea's is the text
        # it was served with, its first value (rendered as its value attribute once the observation has live state)
        text_label = " ".join((action.text_label or "").split())
        if tag != "textarea" and text_label not in (content, attributes.get("value")):
            candidates.append(text_label)
    else:
        candidates += [content, attributes.get("alt"), attributes.get("placeholder"), attributes.get("title")]
        # an unnamed link (an icon) is at least its destination
        candidates += [action.text_label, attributes.get("href")]
    return next((c.strip() for c in candidates if c is not None and c.strip()), role)


def _option_range(options: Sequence[str]) -> str | None:
    """A nameless `<select>` named by its options: the first and last ("1900 … 2100"), or both when two."""
    options = [option for option in options if option]
    if len(options) <= 2:
        return ", ".join(options) or None
    return f"{options[0]} … {options[-1]}"


@dataclass(frozen=True)
class _Names:
    # accessible name by action id
    names: dict[str, str]
    # description blocks that are the label of the element next to them (a text or a clickable `<label>`)
    used: frozenset[int]
    # clickable `<label>` elements that label the field next to them: the field is offered instead
    labels: frozenset[str]
    # unnamed lists of options named by the text before them ("Size"), which is then not a line of its own
    listbox_labels: frozenset[str] = frozenset()
    # the name of each disabled control (a `_[:]<... disabled>` block, without an id), by block index
    disabled: dict[int, str] = field(default_factory=dict)
    # what each control outside the viewport is (`_offscreen`, a `_[:]<...>` block without an id), by block index
    offscreen: dict[int, str] = field(default_factory=dict)


def _disabled(content: str) -> str | None:
    """The name of a control the observation describes as disabled (rendered without an id, with a `disabled`
    attribute): its text, `aria-label`, `placeholder`, `title` or `value`, else its role. None for anything else.
    The text before an unnamed field is left as it is: it may be a heading, not the field's label."""
    match = _RENDERED_ELEMENT.match(content)
    if match is None or "disabled" not in _RENDERED_ATTRIBUTE.sub("", match.group(2)).split():
        return None
    attributes = _attributes(match.group(2))
    candidates = [" ".join(match.group(3).split()), attributes.get("aria_label"), attributes.get("placeholder")]
    candidates += [attributes.get("title"), attributes.get("value"), attributes.get("role")]
    tag = match.group(1).lower()
    if tag == "textarea" or (tag == "input" and attributes.get("type", "text") in _TEXT_INPUT_TYPES):
        candidates.append("textbox")
    candidates.append(attributes.get("type") if tag == "input" else tag)
    return next(c.strip() for c in candidates if c is not None and c.strip())


# input types shown as `textbox` when a disabled field has no name
_TEXT_INPUT_TYPES = ("text", "email", "password", "search", "tel", "url", "number")


# the states the observation renders on a control without an id (disabled or off-screen), as it does `disabled`
_RENDERED_STATES = ("checked", "pressed", "selected", "expanded")


def _states(content: str) -> list[str]:
    """What the observation says a control rendered without an id (disabled or off-screen) is: checked, pressed,
    selected or expanded."""
    match = _RENDERED_ELEMENT.match(content)
    if match is None:
        return []
    flags = _RENDERED_ATTRIBUTE.sub("", match.group(2)).split()
    attributes = _attributes(match.group(2))
    return [state for state in _RENDERED_STATES if state in flags or attributes.get(f"aria_{state}") == "true"]


def _offscreen_role(content: str) -> str | None:
    """The role of a control the observation describes outside the viewport (rendered without an id, like
    `_[:]<a>Bletchley Park</a>`), or None for anything else."""
    match = _RENDERED_ELEMENT.match(content)
    if match is None:
        return None
    attributes = _attributes(match.group(2))
    tag = match.group(1).lower()
    kind = attributes.get("type", "text") if tag == "input" else None
    role = attributes.get("role") or {"a": "link", "select": "select", "textarea": "textbox"}.get(tag)
    if role is None and kind is not None:
        role = kind if kind in ("checkbox", "radio") else "textbox" if kind in _TEXT_INPUT_TYPES else kind
    return role or tag


def _offscreen(content: str, before: str | None = None, after: str | None = None) -> str | None:
    """`<name> (<role>[, checked][, pressed][, selected][, expanded][, value: <value>]` for a control the observation
    describes outside the viewport: it offers no operation until scrolled into view. None for anything else.

    The observation gives no name to a field, checkbox or radio outside the viewport (its label is the text next to
    it): like an unnamed one in view, a checkbox or radio is named by the label-like text `after` it (else `before`),
    a text field by the text `before` it, and a text field's `value` is its value, not its name."""
    role = _offscreen_role(content)
    match = _RENDERED_ELEMENT.match(content)
    if role is None or match is None:
        return None
    attributes = _attributes(match.group(2))

    def nearby(text: str | None) -> str | None:
        return text if text is not None and len(text) <= MAX_NEARBY_LABEL_LENGTH else None

    text = " ".join(match.group(3).split())
    candidates = [text, attributes.get("aria_label")]
    if role in ("checkbox", "radio"):
        candidates += [nearby(after), nearby(before), attributes.get("title"), attributes.get("value")]
    elif role == "textbox":
        candidates = [
            attributes.get("aria_label"),
            nearby(before),
            attributes.get("placeholder"),
            attributes.get("title"),
        ]
    else:
        candidates += [attributes.get("placeholder"), attributes.get("title"), attributes.get("value")]
    name = next((c.strip() for c in candidates if c is not None and c.strip()), role)
    state = "".join(f", {state}" for state in _states(content))
    # a text area's or an editable element's text is its value
    value = (attributes.get("value") or text).strip() if role == "textbox" else ""
    if value:
        state += f", value: {value}"
    return f"{name} ({role}{state}"


# where an off-screen control is, in the page text (`_page_text` replaces it with above / below the viewport)
_WHERE = "\ue000"
NOT_IN_VIEW = "not in view: scroll to reach it"


def _same_text(a: str, b: str) -> bool:
    return " ".join(a.split()).casefold() == " ".join(b.split()).casefold()


# a text before a listbox is its label ("Size") when this short; a longer one is a sentence about it
MAX_LISTBOX_LABEL_LENGTH = 40
# how many blocks before a listbox its label is looked for: a "Size guide" button can sit in between
_LISTBOX_LABEL_BLOCKS = 4


def _listbox_label(
    blocks: Sequence[tuple[str | None, str]], index: int, used: Collection[int]
) -> tuple[int, str] | None:
    """The short text before the listbox at block `index` that labels it ("Size", "Colour"), with its block index:
    the nearest text of at most `MAX_LISTBOX_LABEL_LENGTH` characters within `_LISTBOX_LABEL_BLOCKS` blocks, past
    buttons and links only (a "Size guide" between them), and not one that is already the label of another element
    (`used`). It stops at anything else: a field or another list (disabled or off-screen ones too, rendered without
    an id), or text too long to be a label (a sentence between "Shipping" and the list)."""
    for i in range(index - 1, max(-1, index - 1 - _LISTBOX_LABEL_BLOCKS), -1):
        key, content = blocks[i]
        if key is None or i in used:
            return None
        if key != "_":
            if key[:1] not in ("B", "L") or not _button_or_link(content):
                # a field, another list, a checkbox or a tab (B ids too): the text before it is its own
                return None
            continue
        rendered = _RENDERED_ELEMENT.match(content)
        if rendered is not None:
            if rendered.group(1).lower() in ("button", "a") and _button_or_link(content):
                continue
            # a control without an id (disabled, off-screen): the text before it is its own
            return None
        text = " ".join(content.split())
        if len(text) > MAX_LISTBOX_LABEL_LENGTH:
            return None
        if text:
            return i, text
    return None


def _button_or_link(content: str) -> bool:
    """Whether a rendered element is a plain button or link, not a checkbox, radio, switch or tab (which get B ids
    as well)."""
    if content.startswith("<input") and ('type="checkbox"' in content or 'type="radio"' in content):
        return False
    return _aria_role(content) in (None, "button", "link")


def _names(page: ObservedPage) -> _Names:
    return _once(page, "names", lambda: _read_names(page))


def _read_names(page: ObservedPage) -> _Names:
    """Each element's name: the observation's `accessible_name` (computed in the browser, like Chromium's), or
    for an observation without any (an older server) an approximation from the rendered page (`_approximate_name`).

    A text or clickable `<label>` next to a form field whose text is the field's name is the field's label: it is
    not repeated as a line of its own and, with real names, a clickable `<label>` is not offered as an element
    either (clicking it only focuses or toggles the field). Without real names the label stays an element, since
    its text may have been taken for the name of the wrong field."""
    blocks = _description_blocks(page.description)
    actions = {action.id: action for action in page.actions}
    real = any(action.accessible_name for action in page.actions)
    names: dict[str, str] = {}
    used: set[int] = set()
    labels: set[str] = set()
    # unnamed lists of options named by the text before them
    listbox_labels: set[str] = set()
    empty = _empty_listboxes(page)

    def toggle(index: int) -> bool:
        if index < 0:
            return False
        key, content = blocks[index]
        if key == "_":
            return _offscreen_role(content) in ("checkbox", "radio")
        action = actions.get(key or "")
        return action is not None and _role(action, content) in ("checkbox", "radio")

    def label(index: int) -> str | None:
        """A text, or a `<label>` element (clickable labels get an id), that can name a field next to it."""
        if not 0 <= index < len(blocks) or blocks[index][0] is None:
            return None
        key, content = blocks[index]
        if key == "_" and _RENDERED_ELEMENT.match(content) is not None:
            # a disabled or off-screen control is not a label
            return None
        if key != "_":
            match = _RENDERED_ELEMENT.match(content)
            if match is None or match.group(1).lower() != "label":
                return None
            content = match.group(3)
        return " ".join(content.split()) or None

    disabled: dict[int, str] = {}
    offscreen: dict[int, str] = {}
    for i, (key, content) in enumerate(blocks):
        name = _disabled(content) if key == "_" else None
        if name is not None:
            disabled[i] = name
            continue
        if key == "_" and (role := _offscreen_role(content)) is not None:
            # named by the text next to it, which is then not repeated: the label right after a checkbox or radio is
            # its own, not the next field's
            before = None if i >= 2 and toggle(i - 2) else label(i - 1)
            after = label(i + 1) if role in ("checkbox", "radio") else None
            offscreen[i] = control = _offscreen(content, before, after) or role
            for index, text in [(i + 1, after), (i - 1, before)]:
                if text is not None and control.startswith(f"{text} ("):
                    used.add(index)
                    break
            continue
        action = actions.get(key or "")
        if key is None or action is None or key in names:
            continue
        role = _role(action, content)
        # the label right after a checkbox or radio is its own, not the next field's
        before = None if i >= 2 and toggle(i - 2) else label(i - 1)
        after = label(i + 1)
        if real:
            # an unnamed checkbox or radio (no `<label>` tied to it) is named by the label-like text next to it,
            # so two of them can be told apart; an unnamed text field or combobox by the text before it (a
            # heading at worst, still closer than its role or its value); other unnamed elements are not
            toggle_role = role in ("checkbox", "radio")
            names[key] = (action.accessible_name or "").strip() or _approximate_name(
                action,
                content,
                before if toggle_role or role in ("textbox", "combobox") else None,
                after if toggle_role else None,
            )
        else:
            names[key] = _approximate_name(action, content, before, after)
        if role == "listbox" and names[key] == role and key not in empty:
            # an unnamed list of options (a size picker) is named by the short text before it ("Size"), with or
            # without the observation's names; the text is then not repeated (an empty list is not shown, and
            # keeps its text)
            found = _listbox_label(blocks, i, used)
            if found is not None:
                used.add(found[0])
                names[key] = found[1]
                listbox_labels.add(key)
        if role in ("checkbox", "radio"):
            neighbours = [(i + 1, after), (i - 1, before)]
        elif role in _FIELDS:
            neighbours = [(i - 1, before)]
        else:
            neighbours = []
        for index, text in neighbours:
            if text is None or not _same_text(text, names[key]):
                continue
            label_key = blocks[index][0]
            if label_key == "_":
                used.add(index)
            elif real and label_key is not None:
                used.add(index)
                labels.add(label_key)
            break
    return _Names(
        names={k: v for k, v in names.items() if k not in labels},
        used=frozenset(used),
        labels=frozenset(labels),
        listbox_labels=frozenset(listbox_labels),
        disabled=disabled,
        offscreen=offscreen,
    )


# roles whose label is the text (or `<label>`) right before them
_FIELDS = ("textbox", "combobox", "select")
# ARIA roles of elements that take typed text
_TEXT_ROLES = ("textbox", "searchbox", "combobox", "spinbutton")


def accessible_names(page: ObservedPage) -> dict[str, str]:
    """The accessible name of every action rendered in the page description, by action id (clickable `<label>`
    elements that name the field next to them are left out: see `label_elements`)."""
    return dict(_names(page).names)


def label_elements(page: ObservedPage) -> frozenset[str]:
    """Ids of the clickable `<label>` elements that label the field next to them (only with real names)."""
    return _names(page).labels


def _contexts(page: ObservedPage) -> Mapping[str, str]:
    return _once(page, "contexts", lambda: _read_contexts(page, _names(page)))


def _read_contexts(page: ObservedPage, names: _Names) -> dict[str, str]:
    """The context of each element whose name is not unique on the page (another element, or a text of the page,
    has it: the same "Add to cart" for two products), when it tells the element apart: it says more than the name,
    and no other element of that name has the same context (four unnamed "button"s of one form)."""
    if not page.contexts:
        return {}
    counts = Counter(_key(name) for name in names.names.values())
    blocks = _description_blocks(page.description)
    # the texts of the page, except those that already are the name of the element next to them
    counts.update(_key(content) for i, (key, content) in enumerate(blocks) if key == "_" and i not in names.used)
    shared = Counter((_key(names.names[key]), context) for key, context in page.contexts.items() if key in names.names)
    return {
        key: context
        for key, context in page.contexts.items()
        if key in names.names
        and counts[_key(names.names[key])] > 1
        and shared[(_key(names.names[key]), context)] == 1
        and not _same_text(context, names.names[key])
    }


def shown_contexts(page: ObservedPage) -> frozenset[str]:
    """Ids of the elements whose context is shown to the decider: a decision about one also depends on it."""
    return frozenset(_contexts(page))


def _key(text: str) -> str:
    return " ".join(text.split()).casefold()


def _in_context(label: str, context: str | None) -> str:
    """An element's marker in the page text, with its context (`[B3] Add to cart (in: Complete with › Bulb)`)."""
    return label if context is None else f"{label} (in: {context})"


@lru_cache(maxsize=_DESCRIPTIONS_CACHED)
def covered_by_dialog(description: str) -> bool:
    """An open dialog hides the page: the observation shows only the dialog (its component header, without
    the page's own `WebArea` one)."""
    headers = [content for key, content in _description_blocks(description) if key is None]
    return len(headers) > 0 and not any("'WebArea'" in header for header in headers)


def accessible_text(page: ObservedPage, display_text: Callable[[str], str] = str) -> str:
    """The page as visible text, each element replaced by `[<id>] <accessible name>` in reading order, and each
    disabled control by `<name> (disabled)`.

    The markers keep what the HTML rendering is needed for (where an element sits relative to the
    text: the price next to a button, the result a link opens) without its markup. The page's own
    component header is dropped; dialog headers are kept (they say a modal is open).
    """
    return "\n".join(line for _, line in _accessible_lines(page, display_text)).replace(_WHERE, NOT_IN_VIEW)


def _accessible_lines(page: ObservedPage, display_text: Callable[[str], str]) -> list[tuple[str | None, str]]:
    """`accessible_text` as (element id or None, line) pairs."""
    names = _names(page)
    empty = _empty_listboxes(page)
    contexts = _contexts(page)
    lines: list[tuple[str | None, str]] = []
    for i, (key, content) in enumerate(_description_blocks(page.description)):
        if i in names.used or key in empty:
            # already the name of the element next to it, or a list with nothing to choose
            continue
        if key is None:
            if "'WebArea'" not in content:
                lines.append((None, content.removeprefix("### ")))
        elif i in names.disabled:
            # shown, so the decider knows the control exists and can wait for it; it offers no operation
            state = ", ".join(["disabled", *_states(content)])
            lines.append((None, f"{_cut(display_text(names.disabled[i]), MAX_LABEL_LENGTH)} ({state})"))
        elif i in names.offscreen:
            # a link, button or field outside the viewport: what it is and where, with no operation until in view
            lines.append((None, f"{_cut(display_text(names.offscreen[i]), MAX_LABEL_LENGTH)}, {_WHERE})"))
        elif key == "_":
            lines.append((None, content))
        else:
            context = contexts.get(key)
            marker = f"[{key}] " + _in_context(
                _cut(display_text(names.names.get(key, key)), MAX_LABEL_LENGTH),
                None if context is None else _cut(shorten(context, display_text), MAX_CONTEXT_LENGTH),
            )
            options = _rendered_options(page, key, content)
            if options:
                marker += f" (options: {_cut(display_text(', '.join(options)), MAX_LABEL_LENGTH)})"
            lines.append((key, marker))
    return lines


def _empty_listboxes(page: ObservedPage) -> frozenset[str]:
    return _once(page, "empty_listboxes", lambda: _read_empty_listboxes(page))


def _read_empty_listboxes(page: ObservedPage) -> frozenset[str]:
    """Ids of the ARIA listboxes rendered with nothing in them and no option after them: a combobox's popup that
    lists no suggestion (a search box with none for the typed text). A listbox offers no operation (its options
    do), and shown, an empty one reads as suggestions still to choose: it is left out of the elements and the
    page text."""
    actions = {action.id: action for action in page.actions}
    empty: set[str] = set()
    listbox: str | None = None
    for key, content in _description_blocks(page.description):
        if key is None or key == "_":
            continue
        if listbox is not None and not key.startswith("O"):
            empty.add(listbox)
        listbox = None
        rendered = " ".join(content.splitlines())
        match = _RENDERED_ELEMENT.match(rendered)
        action = actions.get(key)
        if action is not None and match is not None and not match.group(3).strip():
            listbox = key if _role(action, rendered) == "listbox" else None
    if listbox is not None:
        empty.add(listbox)
    return frozenset(empty)


def find_field(page: ObservedPage, name: str, value: str, *, selectors: NodeSelectors | None = None) -> str | None:
    """The unique field named `name` holding `value`, with the original selectors when known. An ambiguous name
    and value never move an unsubmitted warning to a different field."""
    names = _names(page).names
    matches: list[str] = []
    for action in page.actions:
        if selectors is not None and action.selectors != selectors:
            continue
        state = page.states.get(action.id)
        if names.get(action.id) != name or state is None or state.value is None:
            continue
        if state.value == value or (state.value_truncated and value.startswith(state.value)):
            matches.append(action.id)
    return matches[0] if len(matches) == 1 else None


def changed_beyond(before: ObservedPage, after: ObservedPage, field: str, values: Collection[str]) -> bool:
    """Typing in the field `field` of `before` changed the page beyond the field: text or elements of `before` are
    gone from `after` (a live filter, results replaced, a popup over the page). The field, suggestion lists and
    their options, and text that repeats one of the field's `values` (before and after typing) are left out."""
    compact = {"".join(value.split()).casefold() for value in values}
    gone = _content(before, field) - _content(after, None)
    return any("".join(line.split()).casefold() not in compact for line in gone)


def _content(page: ObservedPage, field: str | None) -> Counter[str]:
    """The lines of the page text without element ids, the element `field`, suggestion lists and options."""
    return _once(page, f"content:{field}", lambda: _read_content(page, field))


def _read_content(page: ObservedPage, field: str | None) -> Counter[str]:
    rendered = _rendered_lines(page.description)
    actions = {action.id: action for action in page.actions}
    names = _names(page)
    content: Counter[str] = Counter()
    for key, line in _accessible_lines(page, str):
        if key is not None:
            action = actions.get(key)
            if key == field or (action is not None and _role(action, rendered.get(key, "")) in ("option", "listbox")):
                if key in names.listbox_labels:
                    # the text before the list that names it is still text of the page
                    content[" ".join(names.names[key].split())] += 1
                continue
            line = line.removeprefix(f"[{key}] ")
        content[" ".join(line.split())] += 1
    return content


def _rendered_options(page: ObservedPage, key: str, rendered: str) -> list[str]:
    """The option labels of a `<select>` rendered over several lines, when the live state does not list them
    (an observation without it): the decider and the writer still see what can be chosen."""
    state = page.states.get(key)
    if state is not None and state.options is not None:
        return []
    match = _RENDERED_ELEMENT.match(rendered)
    if match is None or match.group(1).lower() != "select":
        return []
    return [line.strip() for line in match.group(3).splitlines() if line.strip()]


def page_text(
    page: ObservedPage,
    labels: LabelMode = "html",
    display_text: Callable[[str], str] = str,
    length: int | None = None,
    focus: str | None = None,
    viewport_only: bool = False,
) -> str:
    """The page text sent to the models: the rendered description, or `accessible_text`, after a first line saying
    that a dialog hides the page when the page shows only its dialogs (`covered_by_dialog`).

    Only the elements in the viewport are offered, while the page text covers the whole page. On a page
    taller than the viewport (see `_viewport_lines`):
    - `viewport_only` (the text an action is decided on): the text of the viewport, and a line saying
      whether there is more above or below, as the elements offered are those the decider can see;
    - otherwise the whole text, with headers saying which part is above, in and below the viewport. Past
      `length`, it is cut around the viewport (around the `focus` element, when given), not at the top."""
    if covered_by_dialog(page.description):
        # the description is the dialog alone, which is on screen whatever the page's scroll position
        text = _page_text(page, labels, display_text, length, None, viewport_only, windowed=False)
        return prompts.DIALOG_COVERS_PAGE + "\n" + text
    return _page_text(page, labels, display_text, length, focus, viewport_only)


def _page_text(
    page: ObservedPage,
    labels: LabelMode,
    display_text: Callable[[str], str],
    length: int | None,
    focus: str | None,
    viewport_only: bool,
    *,
    windowed: bool = True,
) -> str:
    if labels == "html":
        empty = _empty_listboxes(page)
        lines = [
            (key, line if key is None else without_live_state(line, page.states.get(key)))
            for key, line in _description_lines(page.description)
            if key not in empty
        ]
    else:
        lines = _accessible_lines(page, display_text)
    viewport = _viewport_lines(page, lines) if windowed else None
    if viewport is None or viewport == (0, len(lines)):
        text = "\n".join(line for _, line in lines).replace(_WHERE, NOT_IN_VIEW)
        return text if length is None else _cut(text, length)
    first, last = viewport
    where = {range(0, first): "above the viewport", range(last, len(lines)): "below the viewport"}
    shown = [
        line.replace(_WHERE, next((w for r, w in where.items() if i in r), NOT_IN_VIEW))
        for i, (_, line) in enumerate(lines)
    ]
    if viewport_only:
        text = "\n".join(shown[first:last])
        below = len("\n".join(shown[last:]))
        out = [NOT_SHOWN_ABOVE] if first > 0 else []
        out.append(text if length is None else _cut(text, length))
        if below > 0:
            out.append(NOT_SHOWN_BELOW.format(below))
        return "\n".join(out)
    start, end = 0, len(shown)
    if length is not None and len("\n".join(shown)) > length:
        shown = [_cut(line, length // 2) for line in shown]
        anchor = next((i for i, (key, _) in enumerate(lines) if key is not None and key == focus), first)
        start, end = _window(shown, anchor, length - _HEADERS_LENGTH)
    out = ["..."] if start > 0 else []
    region = None
    for i in range(start, end):
        current = ABOVE_VIEWPORT if i < first else IN_VIEWPORT if i < last else BELOW_VIEWPORT
        if current != region:
            out.append(current)
            region = current
        out.append(shown[i])
    if end < len(shown):
        out.append("...")
    return "\n".join(out)


ABOVE_VIEWPORT = "--- above the viewport ---"
IN_VIEWPORT = "--- in the viewport ---"
BELOW_VIEWPORT = "--- below the viewport: scroll down to reach ---"
NOT_SHOWN_ABOVE = "(page text above the viewport not shown: scroll up to read it)"
NOT_SHOWN_BELOW = "(about {} characters of page text below the viewport not shown: scroll down to read them)"
# the headers and "..." lines added to a cut page text
_HEADERS_LENGTH = len(ABOVE_VIEWPORT) + len(IN_VIEWPORT) + len(BELOW_VIEWPORT) + 16
# page text kept above the viewport when the text is cut around it
TEXT_ABOVE_VIEWPORT = 2_000
# two in-view elements further apart than this in the text are not in the same part of the page
# (a sticky header and the content scrolled to): a viewport holds a few thousand characters at most
_VIEWPORT_TEXT_GAP = 4_000


def _description_lines(description: str) -> list[tuple[str | None, str]]:
    """The rendered page's lines as (element id or None, line) pairs."""
    lines: list[tuple[str | None, str]] = []
    for line in description.splitlines():
        match = _DESCRIPTION_LINE.match(line.strip())
        lines.append((None if match is None else match.group(1), line))
    return lines


def _viewport_lines(page: ObservedPage, lines: Sequence[tuple[str | None, str]]) -> tuple[int, int] | None:
    """The lines `[first, last)` of the page text in the viewport, or None when the page fits in the viewport
    (or its size is unknown).

    The observation only says which elements are in view, not which text: the viewport is the run of in-view
    elements next to where the scroll position falls in the text (the scroll position as a fraction of the
    page height, applied to the text length), widened to that estimate when both agree. Without elements in
    view (a long article), it is the estimate alone."""
    viewport = page.viewport
    if viewport is None or viewport.total_height <= viewport.viewport_height + 2 or len(lines) == 0:
        return None
    starts: list[int] = []
    offset = 0
    for _, line in lines:
        starts.append(offset)
        offset += len(line) + 1
    length = offset
    low = viewport.scroll_y / viewport.total_height * length
    high = min(viewport.scroll_y + viewport.viewport_height, viewport.total_height) / viewport.total_height * length
    gap = max(_VIEWPORT_TEXT_GAP, high - low)
    ids = {key for key, _ in lines if key is not None}
    in_view = ids & page.in_view or ids
    clusters: list[list[int]] = []
    for i, (key, _) in enumerate(lines):
        if key not in in_view:
            continue
        if len(clusters) > 0 and starts[i] - starts[clusters[-1][-1]] <= gap:
            clusters[-1].append(i)
        else:
            clusters.append([i])

    def distance(cluster: list[int]) -> float:
        return max(0.0, starts[cluster[0]] - high, low - starts[cluster[-1]])

    # the lines the scroll position estimate covers
    estimate_first = next((i for i in range(len(lines)) if starts[i] + len(lines[i][1]) >= low), len(lines) - 1)
    estimate_last = max(estimate_first + 1, next((i for i in range(len(lines)) if starts[i] >= high), len(lines)))
    if len(clusters) == 0:
        return estimate_first, estimate_last
    cluster = min(clusters, key=lambda c: (distance(c), -len(c)))
    if distance(cluster) > gap:
        return cluster[0], cluster[-1] + 1
    return min(cluster[0], estimate_first), max(cluster[-1] + 1, estimate_last)


def _window(lines: Sequence[str], anchor: int, length: int) -> tuple[int, int]:
    """The lines `[start, end)` to send of a page text longer than `length`: from `TEXT_ABOVE_VIEWPORT` above the
    `anchor` line, as far down as `length` allows, then further up if the end of the page is reached."""
    start = anchor
    above = 0
    while start > 0 and above + len(lines[start - 1]) + 1 <= TEXT_ABOVE_VIEWPORT:
        start -= 1
        above += len(lines[start]) + 1
    end, used = start, 0
    while end < len(lines) and used + len(lines[end]) + 1 <= length:
        used += len(lines[end]) + 1
        end += 1
    while start > 0 and used + len(lines[start - 1]) + 1 <= length:
        start -= 1
        used += len(lines[start]) + 1
    return start, max(end, start + 1)


def _cut(text: str, length: int) -> str:
    return text if len(text) <= length else text[:length] + "..."


def _role(action: InteractionAction, line: str) -> str:
    # checkboxes and radios get a B (button) or I (input) id depending on their markup
    if line.startswith("<input") and ('type="checkbox"' in line or 'type="radio"' in line):
        return "radio" if 'type="radio"' in line else "checkbox"
    match action.id[:1], action.type:
        case "L", _:
            return "link"
        case "B", _:
            return "button"
        case "F", _:
            return "image"
        case "O", _:
            return "option"
        case "I", "fill":
            # an ARIA widget that is not a text field (a listbox, a slider) also gets an I id and a fill action
            match = _RENDERED_ELEMENT.match(line)
            if match is None or match.group(1).lower() in ("input", "textarea"):
                return "textbox"
            role = _attributes(match.group(2)).get("role", "").split(" ")[0].lower()
            return role if role and role not in _TEXT_ROLES else "textbox"
        case "M", "click" if _aria_role(line) == "spinbutton":
            # an ARIA spin button (a div with the role, not a number input) gets an M id and a click action
            return "spinbutton"
        case "I", "check":
            return "radio" if 'type="radio"' in line else "checkbox"
        case "I", "select_dropdown_option":
            return "select" if line.startswith("<select") else "combobox"
        case _:
            return "clickable"


def _aria_role(line: str) -> str | None:
    """The `role` of a rendered element other than an `<input>`, or None."""
    match = _RENDERED_ELEMENT.match(line)
    if match is None or match.group(1).lower() == "input":
        return None
    return _attributes(match.group(2)).get("role", "").split(" ")[0].lower() or None


def _input_type(line: str) -> str | None:
    """The `type` of a rendered `<input>` when it is one of `_SHOWN_INPUT_TYPES` (a date, a number, a file)."""
    match = _RENDERED_ELEMENT.match(line)
    if match is None or match.group(1).lower() != "input":
        return None
    input_type = _attributes(match.group(2)).get("type", "").lower()
    return input_type if input_type in _SHOWN_INPUT_TYPES else None


def _element(
    action: InteractionAction,
    label: str,
    role: str,
    state: ElementState | None,
    has_live_state: bool,
    display_text: Callable[[str], str],
    labels: LabelMode,
    display_cut: Callable[[str], str],
    display_option: Callable[[str], str],
) -> dict[str, Any]:
    element: dict[str, Any] = {"index": action.id, "label": label, "role": role, "operations": []}
    # an accessible name already is the element's text
    if labels == "html" and action.text_label and action.text_label not in label:
        element["text"] = _cut(display_text(action.text_label), 120)
    if state is not None:
        if state.value is not None:
            element["value"] = (display_cut if state.value_truncated else display_text)(state.value)
        if state.filled is not None:
            element["filled"] = state.filled
        if state.checked is not None:
            element["checked"] = state.checked
        for key in ("expanded", "selected", "pressed", "draggable", "sort"):
            value = getattr(state, key)
            if value is not None:
                element[key] = value
        if state.options is not None:
            element["value"] = display_option(", ".join(option.label for option in state.selected_options))
        # the page marks the field invalid, and the error it shows for it: why a form does not go on
        if state.invalid:
            element["invalid"] = True
        if state.error:
            # a message the browser cut can end with the start of a protected value: masked like a cut value
            element["error"] = _cut(
                (display_cut if state.error_truncated else display_text)(state.error), MAX_ERROR_LENGTH
            )
    elif has_live_state and role == "textbox":
        element["value"] = ""
    return element


def _offered(page: ObservedPage, rendered: Mapping[str, str]) -> list[InteractionAction]:
    """The actions offered to the decider, in page order: all of them, or past `MAX_ELEMENTS` the ones in the
    current viewport first, so that scrolling brings the others in reach. While a dialog covers the page, only the
    dialog's (the `rendered` ones), as the page text leaves out the page behind it."""
    dialog = covered_by_dialog(page.description)
    actions = [action for action in page.actions if action.id and (not dialog or action.id in rendered)]
    if len(actions) <= MAX_ELEMENTS:
        return actions
    kept = {action.id for action in actions if action.id in page.in_view}
    for action in actions:
        if len(kept) >= MAX_ELEMENTS:
            break
        kept.add(action.id)
    return [action for action in actions if action.id in kept][:MAX_ELEMENTS]


def build_act_space(
    page: ObservedPage,
    *,
    display_text: Callable[[str], str] = str,
    labels: LabelMode = "html",
    display_cut: Callable[[str], str] | None = None,
    no_text: Collection[str] = (),
    unsubmitted: Collection[str] = (),
    typed: Mapping[str, "TypedValue"] | None = None,
    no_effect: Collection[tuple[str, str | None]] = (),
    failed: Collection[tuple[str, str | None]] = (),
    refused: Mapping[str, str] | None = None,
    shown_states: Mapping[str, ElementState] | None = None,
    display_context: Callable[[str], str] | None = None,
    display_option: Callable[[str], str] | None = None,
) -> ActSpace:
    """`display_context` (default `display_text`) masks the titles an element is shown under, which are the page's
    own text, read from its DOM (`ObservedPage.contexts`). `shown_states`: the live states whose values are shown, by id (default `page.states`), such as
    `ActPrivacy.states`, which masks a vault secret in a field's value and error. `display_text` masks the presentation strings; `display_cut` (default `display_text`) the live values the
    browser cut, where a protected value can start at the cut. `display_option` (default `display_text`) masks the
    labels and values of a `<select>`'s options as the model reads them, which are the page's own text (the options
    themselves stay exact: they select the option). `no_text`: the ids of the fields
    the writer had no value for, not offered to TYPE_TEXT again. `unsubmitted`: the ids of the fields holding text
    act() typed that nothing submitted yet (see `ActHistory`), shown with `submitted: false`. `typed`: what act()
    last typed in a field, by id: a field that holds something else (`readback`) shows the text typed (`typed`), and
    whether it is the same value in the page's own format (`reformatted`: "11000" for "110 00", "CA" for
    "California"). `no_effect`: the (operation, target key, None for a control) that already ran on this very page
    state and changed nothing, not offered again: repeating them cannot change the page either. `failed`: those that
    failed the same way twice on this page state, not offered again either, checkboxes included (a click that fails
    did not toggle anything). `refused`: what the decider is told about the fields whose page refused the goal's
    value (see `ActHistory.refused`), by id."""
    refused = refused or {}
    # Determine IDs, roles and supported operations from the original page. Only
    # presentation strings pass through display_text, before their display caps.
    lines = _rendered_lines(page.description)
    names = _names(page) if labels == "accessible" else None
    contexts = _contexts(page)
    space = ActSpace()
    has_live_state = len(page.states) > 0
    # the controls and dialog closes not offered again: they changed nothing, or failed the same way twice
    unavailable = {*no_effect, *failed}

    def add(operation: Operation, target: Target, element: dict[str, Any]) -> None:
        if operation == "TYPE_TEXT" and target.element_id in no_text:
            return
        if (operation, target.key) in failed:
            return
        # without live state the fingerprint does not show a checkbox toggled
        if (operation, target.key) in no_effect and (target.kind != "check" or has_live_state):
            return
        _ = space.targets.setdefault(operation, {}).__setitem__(target.key, target)
        if operation not in element["operations"]:
            element["operations"].append(operation)

    empty = _empty_listboxes(page)
    for action in _offered(page, lines):
        if not action.id or (names is not None and action.id in names.labels) or action.id in empty:
            continue
        line = lines.get(action.id, "")
        state = page.states.get(action.id)
        # what the model is told the element holds
        shown_state = state if shown_states is None else shown_states.get(action.id, state)
        shown = without_live_state(line, state) if names is None else names.names.get(action.id)
        label = _cut(display_text(shown or action.accessible_name or action.text_label or action.id), MAX_LABEL_LENGTH)
        role = _role(action, line)
        element = _element(
            action,
            label,
            role,
            shown_state,
            has_live_state,
            display_text,
            labels,
            display_cut or display_text,
            display_option or display_text,
        )
        if element.get("draggable") is True:
            space.draggable = True
        if action.id in refused:
            element["refused"] = refused[action.id]
        input_type = _input_type(line) if role == "textbox" else None
        value_format = None if input_type is None else INPUT_FORMATS.get(input_type)
        if input_type is not None:
            element["type"] = input_type
        if value_format is not None:
            element["format"] = value_format
        if action.id in unsubmitted:
            element["submitted"] = False
            space.unsubmitted.append(label)
        context = contexts.get(action.id)
        if context is not None:
            element["context"] = _cut(shorten(context, display_context or display_text), MAX_CONTEXT_LENGTH)
        typed_value = None if typed is None else typed.get(action.id)
        verdict = None if typed_value is None else readback(typed_value, state, display_text)
        if typed_value is not None and verdict in ("reformatted", "changed"):
            # the page changed what act typed: reformatted it (the same value), or cut, replaced or cleared it
            element["typed"] = _cut(display_text(typed_value.text), MAX_LABEL_LENGTH)
            if verdict == "reformatted":
                element["reformatted"] = True
            elif (
                typed_value.protected and shown_state is not None and shown_state.value and shown_state.options is None
            ):
                # a protected value the page cut keeps its start ("424242424242424" of a card number)
                element["value"] = (display_cut or display_text)(shown_state.value)
        # after the masking above: the targets' questions (`current_value`) show the element's value too
        current = element.get("value")
        base: dict[str, Any] = {
            k: element[k]
            for k in (
                "role",
                "type",
                "format",
                "checked",
                "selected",
                "expanded",
                "draggable",
                "invalid",
                "error",
                "typed",
                "reformatted",
            )
            if k in element
        }

        def target(kind: TargetKind, key: str | None = None, option: SelectOption | None = None) -> Target:
            key = key or action.id
            shown = label if option is None else f"{label} → {(display_option or display_text)(option.label)}"
            # the context goes in the element's text, as in the page text: a criterion key of its own swayed Jev's
            # operation answer on pages where it did not matter
            criteria = {
                "element": f"[{key}] {_in_context(shown, element.get('context'))}",
                "current_value": current or "",
                **base,
            }
            if option is not None:
                criteria["option_value"] = (display_option or display_text)(option.value)
            return Target(
                key=key,
                element_id=action.id,
                kind=kind,
                label=shown,
                criteria=criteria,
                option=option,
                checked=None if state is None else state.checked,
                role=role,
                value=current,
                filled=state is not None and state.filled is True,
                input_type=input_type,
                value_format=value_format,
                context=element.get("context"),
            )

        match role:
            case "textbox" if input_type == "file":
                # a file input takes a file, which act() cannot upload, and clicking it opens a file chooser that
                # nothing answers: no operation (the decider is told, see `ActSpace.operations`)
                space.file_input = True
            case "textbox":
                add("TYPE_TEXT", target("fill"), element)
                add("CLICK", target("click"), element)
            case "listbox":
                # the list of a combobox's suggestions or a custom select: its options are the targets; typing
                # in it fails, and a click lands on whichever option is under its center
                pass
            case "combobox":
                # a read-only combobox input opens a list: its option is chosen by label, not typed in
                editable = (
                    (line.startswith(("<input", "<textarea")) and action.id not in page.readonly)
                    or 'contenteditable="true"' in line
                    or 'contenteditable="plaintext-only"' in line
                )
                add("TYPE_TEXT", target("fill" if editable else "select_text"), element)
                add("CLICK", target("click"), element)
            case "slider" | "spinbutton":
                # set by typing its value: fill moves the widget with its keyboard; clicking it changes nothing
                add("TYPE_TEXT", target("fill"), element)
            case "checkbox" | "radio":
                add("CLICK", target("check"), element)
            case "select":
                options = None if state is None else state.options
                if options is None:
                    # no live state (an observe response without it): the writer types the option label
                    add("TYPE_TEXT", target("select_text"), element)
                else:
                    # a long list is cut (`ElementState.options`): any of its options, listed or not, is set by typing
                    # its label. Offered as listed targets too, the cut list's options were picked when the wanted one
                    # was not among them (the first of a year list, 1900, for 1990)
                    cut = state is not None and state.options_truncated
                    listed: list[dict[str, str]] = []
                    element["options"] = listed
                    if state is not None and state.multiple:
                        # selecting an option replaces the current selection of a <select multiple>
                        element["multiple"] = True
                    for option in options:
                        if option.selected or option.disabled:
                            continue
                        key = f"{action.id}:{len(listed) + 1}"
                        shown_option = display_option or display_text
                        listed.append(
                            {"index": key, "label": shown_option(option.label), "value": shown_option(option.value)}
                        )
                        if not cut:
                            add("SELECT", target("select_option", key, option), element)
                    if cut:
                        element["more_options"] = True
                        add("TYPE_TEXT", target("select_text"), element)
            case _:
                add("CLICK", target("click"), element)
        space.elements.append(element)

    if covered_by_dialog(page.description):
        # The page shows only its open dialog: closing it (accept, reject, dismiss) is an operation of its own, with
        # the dialog's buttons and links as targets. As a CLICK among others, a goal on the page behind the dialog
        # read as one no operation can reach.
        close = {
            key: target
            for key, target in space.targets.get("CLICK", {}).items()
            # a button or link closes a dialog; clicking a field inside it (a search box) does not
            if target.kind == "click"
            and target.element_id in lines
            and target.role in ("button", "link")
            and ("CLOSE_DIALOG", key) not in unavailable
        }
        if close:
            space.targets["CLOSE_DIALOG"] = close
            for element in space.elements:
                if element["index"] in close:
                    element["operations"].append("CLOSE_DIALOG")

    viewport = page.viewport
    if (
        "down" in page.inner_scroll
        or viewport is None
        or viewport.scroll_y + viewport.viewport_height < viewport.total_height - 2
    ):
        space.controls["SCROLL_DOWN"] = Control(
            "SCROLL_DOWN", "Scroll down one page", ScrollDownAction(selector=page.inner_scroll.get("down"))
        )
    if "up" in page.inner_scroll or viewport is None or viewport.scroll_y > 0:
        space.controls["SCROLL_UP"] = Control(
            "SCROLL_UP", "Scroll up one page", ScrollUpAction(selector=page.inner_scroll.get("up"))
        )
    if (
        ("CLOSE_SUGGESTIONS", None) not in unavailable
        and any(e.get("expanded") is True and e["role"] in ("textbox", "combobox") for e in space.elements)
        and any(e["role"] == "option" for e in space.elements)
    ):
        # a field's suggestion list is open: it can cover the next fields, and clicking the field keeps it open
        space.controls["CLOSE_SUGGESTIONS"] = Control(
            "CLOSE_SUGGESTIONS", prompts.CLOSE_SUGGESTIONS, PressKeyAction(key="Escape")
        )
    if ("PRESS_ENTER", None) not in unavailable:
        space.controls["PRESS_ENTER"] = Control(
            "PRESS_ENTER",
            "Press Enter in the focused field (e.g. submit a typed search that has no visible button)",
            PressKeyAction(key="Enter"),
        )
    if page.can_go_back and ("GO_BACK", None) not in unavailable:
        space.controls["GO_BACK"] = Control("GO_BACK", "Go back to the previous page", GoBackAction())
    space.controls["WAIT"] = Control(
        "WAIT",
        "Wait for the page to change (at most 3 s): a disabled control to be enabled, results to load",
        WaitAction(time_ms=WAIT_MS),
    )
    return space


# the shortest typed value that, with a prefix or suffix added by the page, is still the same value (`same_value`)
MIN_KEPT_LENGTH = 4
# the most digits of a country code a page puts before a typed phone number (`same_value`)
MAX_COUNTRY_CODE_DIGITS = 3
# a number as typed: a sign and a decimal part change its value, unlike the layout of a postcode or a phone number
_NUMBER = re.compile(r"[+-]?\d+(?:[.,]\d+)?")
# a number with one separator before three digits, which can be a thousands separator ("1,000", "12.500")
_GROUPED = re.compile(r"[+-]?\d{1,3}[.,]\d{3}")
# an email address as typed: compared whole (`same_value`), its punctuation is not formatting
_EMAIL = re.compile(r"[^\s@]+@[^\s@]+\.[^\s@]+")
_DIGITS = re.compile(r"\+?\d+")


@dataclass(frozen=True)
class TypedValue:
    """What act() typed in a field: `text` as the writer wrote it (`{{variables}}` and vault placeholders, what the
    models see) and `value` as the browser got it (variables substituted: compared with what the field holds, never
    shown)."""

    text: str
    value: str
    # it holds a protected value (a variable or a vault placeholder): what the page changed it to can keep part of
    # that value, masked at its end as a cut value is
    protected: bool = False


Readback = Literal["same", "reformatted", "changed"]


def readback(
    typed: TypedValue, state: ElementState | None, display_text: Callable[[str], str] = str
) -> Readback | None:
    """What the field holds (`state`) after act typed `typed` in it: `same`, the same value in the page's own format
    (`reformatted`, see `same_value`), or `changed` (cut, replaced or cleared). None when unknown: no live value, or
    one the browser cut. A value the vault typed is compared masked (`display_text`): the field holds the secret, the
    action its placeholder."""
    held = None if state is None or state.value_truncated else shown_value(state)
    if held is None:
        return None
    if held == typed.value or display_text(held) == display_text(typed.text):
        return "same"
    return "reformatted" if same_value(typed.value, held, state) else "changed"


def compact(text: str) -> str:
    """The letters and digits of `text`, case-folded: two forms of one value ("110 00" and "11000", "+1 415-555"
    and "+1 (415) 555") have the same."""
    return "".join(c for c in text.casefold() if c.isalnum())


# a phone number as typed: digits, spaces and the punctuation of its layouts ("+44 (0)7700-900123")
_PHONE = re.compile(r"[\d\s().+/-]*\d[\d\s().+/-]*")
# "-" and whitespace: the layout of a value typed as text ("john - doe", "SW1A 1AA")
_TEXT_LAYOUT = re.compile(r"[\s-]+")


def same_typed_value(a: str, b: str) -> bool:
    """`a` and `b`, both typed in a field, are one value in two layouts: for a phone number, the same digits after its
    leading 0s, a country code (at most `MAX_COUNTRY_CODE_DIGITS` digits) or `00` before them ("07700900123",
    "7700900123", "+44 7700 900123", "0044 7700900123"); otherwise the same text without its case, spaces and dashes."""
    if _PHONE.fullmatch(a.strip()) and _PHONE.fullmatch(b.strip()):
        digits = ["".join(c for c in text if c.isdigit()).lstrip("0") for text in (a, b)]
        short, long = sorted(digits, key=len)
        if short == long:
            return bool(short)
        return (
            len(short) >= MIN_KEPT_LENGTH and long.endswith(short) and len(long) - len(short) <= MAX_COUNTRY_CODE_DIGITS
        )
    plain = [_TEXT_LAYOUT.sub("", text).casefold() for text in (a, b)]
    return bool(plain[0]) and plain[0] == plain[1]


# a field's label or placeholder saying it can be left empty
_OPTIONAL = re.compile(
    r"\b(optional|optionnel|optionnelle|facultatif|facultative|facultativo|facultativa|opcional|facoltativo|"
    + r"optioneel|freiwillig|valfritt|valgfri|valgfritt|nepovinné|nepovinný|opcjonalnie|opcjonalne)\b",
    re.IGNORECASE,
)


def optional_field(page: ObservedPage, element_id: str) -> bool:
    """The field `element_id` of `page` says it can be left empty: its name, label or placeholder reads "optional"
    ("Telephone number (optional)"). The page's `required` attribute is not observed: a field that does not say so is
    taken as required."""
    texts = [accessible_names(page).get(element_id, "")]
    match = _RENDERED_ELEMENT.match(_rendered_lines(page.description).get(element_id, ""))
    if match is not None:
        attributes = _attributes(match.group(2))
        texts += [attributes.get("placeholder", ""), attributes.get("aria_label", "")]
        # the content of an input or a textarea is the value typed in it, never what the field says about itself
        if match.group(1).lower() not in ("input", "textarea"):
            texts.append(match.group(3))
    return any(_OPTIONAL.search(text) for text in texts if text)


def _numbers(text: str) -> frozenset[float]:
    """The numbers `text` can mean (empty when it is not a number): one separator followed by three digits is a
    decimal point or a thousands separator ("1,000" is 1 or 1000), as pages format amounts either way."""
    text = text.strip()
    if not _NUMBER.fullmatch(text):
        return frozenset()
    numbers = {float(text.replace(",", "."))}
    if _GROUPED.fullmatch(text):
        numbers.add(float(text.replace(",", "").replace(".", "")))
    return frozenset(numbers)


def same_value(typed: str, value: str, state: ElementState | None = None) -> bool:
    """The field holding `value` (as shown) after `typed` was typed in it holds the same value in the page's own
    format:
    - for a `<select>`, the option whose value or label was typed ("CA" for "California");
    - for a number with a sign or a decimal part, the same number ("100.00" for "100", not "100" for "-100" or "15"
      for "1.5");
    - otherwise the same letters and digits ("11000" for "110 00"), or the typed digits after a country code the page
      added ("+48 512 345 678" for "512345678"; not "0 12345678" for "12345678", a different number)."""
    key = compact(typed)
    if not key:
        return False
    options = () if state is None or state.options is None else state.selected_options
    if any(key in (compact(option.value), compact(option.label)) for option in options):
        return True
    if _EMAIL.fullmatch(typed.strip()):
        # the dots and dashes of an email are part of it ("john.smith@" is not "johnsmith@"): only its case can change
        return typed.strip().casefold() == value.strip().casefold()
    typed_numbers, held_numbers = _numbers(typed), _numbers(value)
    plain = _DIGITS.fullmatch(typed.strip()) is not None
    if typed_numbers and not plain:
        return bool(typed_numbers & held_numbers)
    if plain and held_numbers and _DIGITS.fullmatch(value.strip()) is None:
        # digits typed, a number with a sign, a decimal part or a thousands separator held
        return bool(typed_numbers & held_numbers)
    held = compact(value)
    if key == held:
        return True
    # a country code: a "+" and at most `MAX_COUNTRY_CODE_DIGITS` digits before the typed digits
    shown = value.strip()
    return (
        shown.startswith("+")
        # a number typed with its own country code is changed by another one ("+1 48 512..." for "+48 512...")
        and not typed.strip().startswith("+")
        and key.isdigit()
        and len(key) >= MIN_KEPT_LENGTH
        and held.isdigit()
        and held.endswith(key)
        and 0 < len(held) - len(key) <= MAX_COUNTRY_CODE_DIGITS
    )


def shown_value(state: ElementState | None) -> str | None:
    """What a field shows as its value (as `_element`): its selected options' labels for a `<select>`."""
    if state is None:
        return None
    if state.options is not None:
        return ", ".join(option.label for option in state.selected_options)
    return state.value


def field_context(
    page: ObservedPage,
    element_id: str,
    labels: LabelMode,
    display_text: Callable[[str], str] = str,
    *,
    exclude: str = "",
) -> dict[str, str]:
    """What the writer is told about a field besides its label (`exclude`, left out when they repeat it): its
    `placeholder`, the page text right before it (`nearby`: "Select State" next to an unnamed combobox) and right
    after it (`after`: "Please enter a valid phone number")."""
    context: dict[str, str] = {}
    match = _RENDERED_ELEMENT.match(_rendered_lines(page.description).get(element_id, ""))
    placeholder = None if match is None else _attributes(match.group(2)).get("placeholder")
    if placeholder and not _same_text(placeholder, exclude):
        context["placeholder"] = _cut(display_text(placeholder), MAX_NEARBY_LABEL_LENGTH)
    lines = _description_lines(page.description) if labels == "html" else _accessible_lines(page, display_text)
    position = next((i for i, (key, _) in enumerate(lines) if key == element_id), None)
    before: list[str] = []
    # up to two lines of text, up to the previous element (in the rendered page, an element's next lines continue it)
    for key, line in reversed(lines[: position or 0]):
        text = line.strip()
        if key is not None or len(before) == 2 or (labels == "html" and not text.startswith("_[:]")):
            break
        text = text.removeprefix("_[:]").strip()
        if text and not _same_text(text, exclude):
            before.insert(0, _cut(text, MAX_NEARBY_LABEL_LENGTH))
    if before:
        context["nearby"] = " / ".join(before)
    after: list[str] = []
    # up to two lines of text right after it, up to the next element: where a form shows the field's error message
    for key, line in lines[(len(lines) if position is None else position + 1) :]:
        text = line.strip()
        if key is not None or len(after) == 2 or (labels == "html" and not text.startswith("_[:]")):
            break
        text = text.removeprefix("_[:]").strip()
        if text and not _same_text(text, exclude):
            after.append(_cut(text, MAX_NEARBY_LABEL_LENGTH))
    if after:
        context["after"] = " / ".join(after)
    return context


# the invalid fields listed after an action (`field_errors`)
MAX_FIELD_ERRORS = 4


def field_errors(
    page: ObservedPage,
    display_text: Callable[[str], str] = str,
    display_cut: Callable[[str], str] | None = None,
    *,
    shown_states: Mapping[str, ElementState] | None = None,
) -> list[str]:
    """The fields of `page` the page marks invalid or shows an error for (`ElementState.invalid` / `error`), in page
    order, as `<name>: <error>` (`<name>: invalid` without a message), the first `MAX_FIELD_ERRORS`: what a form
    that did not go on still needs. `display_cut` (default `display_text`) masks a message the browser cut.
    `shown_states`: the states whose messages are shown, by id (default `page.states`), as in `build_act_space`."""
    names = accessible_names(page)
    states = page.states if shown_states is None else shown_states
    errors: list[str] = []
    for action in page.actions:
        state = states.get(action.id)
        name = names.get(action.id)
        if state is None or name is None or not (state.invalid or state.error):
            continue
        display = (display_cut or display_text) if state.error_truncated else display_text
        error = _cut(display(state.error), MAX_ERROR_LENGTH) if state.error else "invalid"
        errors.append(f"{_cut(display_text(name), MAX_NEARBY_LABEL_LENGTH)}: {error}")
        if len(errors) == MAX_FIELD_ERRORS:
            break
    return errors


def page_state(
    page: ObservedPage,
    labels: LabelMode = "html",
    display_text: Callable[[str], str] = str,
    *,
    viewport_only: bool = False,
) -> PageState:
    text = page_text(page, labels, display_text, MAX_PAGE_TEXT_LENGTH, viewport_only=viewport_only)
    return PageState(url=page.url, title=page.title, text=text)


def act_questions(space: ActSpace, goal: str) -> dict[str, Question]:
    """The `operation` question and one target question per operation (jev-ultrafast's question set)."""
    questions = {
        "operation": Question(
            criteria=dict(space.operations), instructions={"goal": goal, "rules": prompts.NEXT_ACTION}
        )
    }
    for operation, candidates in space.targets.items():
        questions[_target_question(operation)] = Question(
            criteria={key: target.criteria for key, target in candidates.items()},
            instructions={"goal": goal, "operation": operation, "rules": [prompts.NEXT_ACTION, prompts.TARGET]},
        )
    return questions


def _target_question(operation: str) -> str:
    return operation.lower() + "_target"


def validate_answer(answers: Answers, question: str, keys: Mapping[str, Any]) -> Answer:
    """The answer to `question`, checked strictly: the choice is an offered option, there is a finite
    probability in [0, 1] for exactly the offered options, they sum to 1 and the choice is the most
    probable one. Raises `InvalidDecisionError` otherwise: nothing is executed on a malformed answer."""
    answer = answers.answers.get(question)
    if answer is None:
        raise InvalidDecisionError(f"no answer to question {question!r}")
    probabilities = answer.probabilities
    numbers = [*probabilities.values(), answer.confidence]
    valid = (
        answer.choice in keys
        and set(probabilities) == set(keys)
        and all(math.isfinite(n) and 0 <= n <= 1 for n in numbers)
        and abs(sum(probabilities.values()) - 1) < 0.02
        and probabilities[answer.choice] >= max(probabilities.values()) - 1e-6
    )
    if not valid:
        raise InvalidDecisionError(f"answer to {question!r} is not a valid choice among {len(keys)} options")
    return answer


@dataclass(frozen=True)
class Decision:
    operation: str
    operation_answer: Answer
    target: Target | None = None
    target_answer: Answer | None = None
    control: Control | None = None

    @property
    def confidence(self) -> float:
        if self.target_answer is None:
            return self.operation_answer.confidence
        return min(self.operation_answer.confidence, self.target_answer.confidence)

    @property
    def probabilities(self) -> dict[str, float]:
        if self.target_answer is not None:
            return dict(self.target_answer.probabilities)
        return dict(self.operation_answer.probabilities)


def interpret(answers: Answers, space: ActSpace) -> Decision:
    """Validate the operation answer, then only the target answer of the chosen operation."""
    operation_answer = validate_answer(answers, "operation", space.operations)
    operation = operation_answer.choice
    if operation in space.targets:
        candidates = space.targets[operation]
        target_answer = validate_answer(answers, _target_question(operation), candidates)
        return Decision(operation, operation_answer, candidates[target_answer.choice], target_answer)
    return Decision(operation, operation_answer, control=space.controls.get(operation))


def target_action(target: Target, text: str | None) -> InteractionAction:
    """The notte action for a chosen target. `text` is the (variable-substituted) value to type."""
    match target.kind:
        case "click":
            return ClickAction(id=target.element_id)
        case "check":
            if target.checked is None:
                return ClickAction(id=target.element_id)
            return CheckAction(id=target.element_id, value=not target.checked)
        case "fill":
            assert text is not None
            return FillAction(id=target.element_id, value=text)
        case "select_option":
            assert target.option is not None
            return SelectDropdownOptionAction(id=target.element_id, value=target.option.value)
        case "select_text":
            assert text is not None
            return SelectDropdownOptionAction(id=target.element_id, value=text)


def needs_text(target: Target) -> bool:
    return target.kind in ("fill", "select_text")


_VARIABLE = re.compile(r"\{\{\s*([A-Za-z_][A-Za-z0-9_]*)\s*\}\}")


def substitute_variables(text: str, variables: Mapping[str, str]) -> str:
    """Replace every `{{name}}` of a known variable by its value (unknown names are left as they are)."""
    return _VARIABLE.sub(lambda match: variables.get(match.group(1), match.group(0)), text)


def undeclared_variables(text: str, variables: Collection[str]) -> list[str]:
    """The names of the `{{name}}` placeholders in `text` that are not in `variables`, in order, each once."""
    return list(dict.fromkeys(name for name in _VARIABLE.findall(text) if name not in variables))
