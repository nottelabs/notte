"""Live state of the interactive elements of a page, and a cheap fingerprint of a snapshot.

HTML attributes only give the initial state of a form control: `<input value="...">` is the value
the page was served with, not what was typed since; same for `checked` and the selected option of a
`<select>`. `buildDomNode.js` reads the live properties of every interactive element into a separate
`state` field of its payload, which `DomNode.state` carries. The page description renders what a control
holds inline (`checked`, `value="..."`, see `notte_browser.action_space.render_node`), masked like the
observation's element states; the per-action descriptions and the action ids do not depend on it.
"""

import hashlib
import json
from collections.abc import Iterable, Mapping
from typing import Any, ClassVar, Literal

from pydantic import BaseModel, ConfigDict, Field

from notte_core.credentials.matching import SecretMatcher, formatted_start_length


class SelectOption(BaseModel):
    """One `<option>` of a `<select>`: the value submitted and the label shown."""

    model_config: ClassVar[ConfigDict] = ConfigDict(frozen=True)

    value: str
    label: str
    selected: bool = False
    disabled: bool = False


class ElementState(BaseModel):
    """What an interactive element currently holds. Fields that do not apply to the element are `None`.

    - `value`: the current value of an input, textarea, contenteditable element (cut to 200 characters,
      `value_truncated` is then set), the value of the selected option of a `<select>`, or the
      `aria-valuetext` (else `aria-valuenow`) of an ARIA slider or spin button. Password
      fields never expose their value or a digest: `filled` tells whether they hold one.
    - `value_digest`: a change marker of the non-password value when `value` is truncated. Listbox
      button text reads stop after 1,024 nodes or 4,096 raw UTF-16 code units; beyond that cutoff,
      the digest covers only the text read and change detection is partial.
    - `checked`: checkbox / radio state (`.checked`, or `aria-checked` for ARIA widgets);
      `mixed` for `aria-checked="mixed"`.
    - `options`: the options of a `<select>` (the first 50, plus the selected ones; `options_truncated`
      is set when some are left out). They are data on the select's node, not actions of their own.
    - `expanded` / `selected` / `pressed`: `aria-expanded` / `aria-selected` / `aria-pressed`;
      `pressed` can also be `"mixed"` for toggle buttons with mixed formatting.
    - `sort`: the `aria-sort` of a column header, on the header and on the controls inside it (its sort
      button), when the column is sorted.
    - `draggable`: the element explicitly enables HTML drag and drop. This does not imply that
      clicking it drags it, or that its click action is unavailable.
    - `invalid` / `error`: the page marks the form field invalid (`aria-invalid`, or the browser's
      `:user-invalid` once it was changed or its form submitted), and the error message it shows for it
      (`aria-errormessage`, `aria-describedby` of an invalid field, an alert or error element next to it, or
      the browser's validation message), cut to 150 characters. Either can come without the other.
    """

    model_config: ClassVar[ConfigDict] = ConfigDict(frozen=True, populate_by_name=True)

    value: str | None = None
    value_truncated: bool = Field(default=False, alias="valueTruncated")
    value_digest: str | None = Field(default=None, alias="valueDigest")
    filled: bool | None = None
    checked: bool | None = None
    mixed: bool | None = None
    options: tuple[SelectOption, ...] | None = None
    options_truncated: bool = Field(default=False, alias="optionsTruncated")
    multiple: bool | None = None
    expanded: bool | None = None
    selected: bool | None = None
    pressed: bool | Literal["mixed"] | None = None
    sort: Literal["ascending", "descending", "other"] | None = None
    draggable: bool | None = None
    invalid: bool | None = None
    error: str | None = None
    # the browser cut a longer error message to `error`
    error_truncated: bool = Field(default=False, alias="errorTruncated")

    @staticmethod
    def from_payload(payload: dict[str, Any] | None) -> "ElementState | None":
        """Reads the `state` field of a `buildDomNode.js` node (`None` when the node has none)."""
        if not payload:
            return None
        return ElementState.model_validate(payload)

    @property
    def selected_options(self) -> list[SelectOption]:
        return [option for option in self.options or () if option.selected]

    def rendered_value(self, tag_name: str, input_type: str | None) -> str | None:
        """What the page description shows as the `value` of a control of this state (`""` for an empty field), or
        None when it shows no live value: the labels of a `<select>`'s selected options, the current value of a
        `<textarea>` or of an `<input>` that takes a typed value. Never a password's (its value is never read)."""
        tag = tag_name.lower()
        if tag == "select":
            return None if self.options is None else ", ".join(option.label for option in self.selected_options)
        if self.value is None or self.filled is not None:
            return None
        if tag == "textarea" or (tag == "input" and (input_type or "text").lower() not in NO_RENDERED_VALUE_INPUTS):
            return self.value
        return None

    def masked(self, secrets: Mapping[str, str]) -> "ElementState":
        """A copy with every occurrence of a secret (`secrets` maps a value to its placeholder, e.g. a vault's
        replacement map) replaced in the field value: what the vault typed into the element. A secret the page
        reformatted (spaces, dashes or dots added or removed, see `SecretMatcher`) is replaced too.

        Select options are left as they are: they are the page's own content (already in the rendered
        description), and their values identify the option to select, so they must stay exact."""
        literals = sorted((s for s in secrets if s), key=len, reverse=True)
        if not literals:
            return self
        matcher = SecretMatcher(literals)

        def mask(text: str | None) -> str | None:
            return None if text is None else matcher.replace(text, secrets)

        value = mask(self.value)
        # an error message can repeat what was typed ("'x@y' is not a valid email")
        error = mask(self.error)
        if self.error_truncated:
            # as for a cut value: a secret the message repeats can sit across the cut
            error = _mask_cut_secret(error, literals, secrets)
        digest = self.value_digest
        if self.value_truncated:
            # The browser cut the value (and hashed the whole of it) before this runs: a secret can sit past the
            # cut, or across it. Mask a secret's start at the end of the cut value (this also covers a secret
            # longer than the cut), and drop the digest, which could confirm a guess of the hidden part.
            value = _mask_cut_secret(value, literals, secrets)
            digest = None
        elif value != self.value:
            digest = None
        return self.model_copy(update={"value": value, "value_digest": digest, "error": error})

    def digest(self) -> str:
        """A stable string of the state, for fingerprints."""
        return self.model_dump_json(exclude_defaults=True)


# `<input>` types whose live value the page description does not show: toggles (their state is `checked`), buttons
# (their value is their label), files (a fake path), hidden fields, and passwords
NO_RENDERED_VALUE_INPUTS = frozenset(
    ["checkbox", "radio", "submit", "button", "reset", "image", "hidden", "file", "password"]
)


# the shortest start of a secret masked at the end of a cut value (shorter ones match ordinary text too often)
MIN_CUT_SECRET_PREFIX = 3


def _mask_cut_secret(value: str | None, literals: list[str], secrets: Mapping[str, str]) -> str | None:
    if value is None:
        return None
    for literal in literals:
        # as typed, with its whitespace collapsed as rendered text shows it (a field's error message), and as the
        # page formatted it (a card number typed as digits and shown in groups), as `SecretMatcher` matches it
        length = max(
            *(_cut_prefix_length(value, shown) for shown in (literal, " ".join(literal.split()))),
            formatted_start_length(value, literal, MIN_CUT_SECRET_PREFIX),
        )
        if length > 0:
            return value[: len(value) - length] + secrets[literal]
    return value


def _cut_prefix_length(value: str, literal: str) -> int:
    """The length of the longest start of `literal` (from `MIN_CUT_SECRET_PREFIX` characters) `value` ends with."""
    for length in range(min(len(literal), len(value)), min(MIN_CUT_SECRET_PREFIX, len(literal)) - 1, -1):
        if length > 0 and value.endswith(literal[:length]):
            return length
    return 0


def page_fingerprint(url: str, elements: Iterable[tuple[str, str, ElementState | None]]) -> str:
    """A short hash of what a decision about a page depends on: its URL, and the id, label and live
    state of each interactive element (in order).

    Two snapshots with the same fingerprint offer the same actions on the same element values, so a
    decision taken on one still applies to the other. Geometry (scroll, bounding boxes) is left out
    on purpose: actions are resolved by selector when they run.
    """
    digest = hashlib.blake2b(digest_size=12)
    digest.update(url.encode())
    for element_id, label, state in elements:
        digest.update(b"\x00")
        digest.update(json.dumps([element_id, label, None if state is None else state.digest()]).encode())
    return digest.hexdigest()
