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

from notte_core.credentials.matching import (
    SecretMatcher,
    formatted_keeps_symbols,
    formatted_prefix,
    formatted_start,
    formatted_suffix,
    holds_content,
)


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
        reformatted (separators or invisible characters added or removed, full-width digits, see `SecretMatcher`)
        is replaced too.

        So are the labels and values of a `<select>`'s options, which the page can copy a secret into (an option
        holding the email that was typed), as its selected value is: an option that shows a secret cannot be selected
        by the value the observation gives it (its placeholder), the other options keep their exact values."""
        literals = sorted((s for s in secrets if s), key=len, reverse=True)
        if not literals:
            return self
        matcher = SecretMatcher(literals)

        def mask(text: str | None, cut: bool) -> str | None:
            if text is None:
                return None
            # A cut text (the browser cut it before this runs) can end inside a secret: mask the secret's start there
            # too (this also covers a secret longer than the cut)
            return _mask_cut_secret(text, matcher, literals, secrets) if cut else matcher.replace(text, secrets)

        value = mask(self.value, self.value_truncated)
        # an error message can repeat what was typed ("'x@y' is not a valid email")
        error = mask(self.error, self.error_truncated)
        options = self.options
        if options is not None:
            options = tuple(
                option.model_copy(
                    update={
                        "value": matcher.replace(option.value, secrets),
                        "label": matcher.replace(option.label, secrets),
                    }
                )
                for option in options
            )
        digest = self.value_digest
        if self.value_truncated or value != self.value:
            # the browser hashed the whole value: the digest could confirm a guess of a hidden or masked part
            digest = None
        return self.model_copy(update={"value": value, "value_digest": digest, "error": error, "options": options})

    def digest(self) -> str:
        """A stable string of the state, for fingerprints."""
        return self.model_dump_json(exclude_defaults=True)


def mask_split_secrets(states: Mapping[str, ElementState], secrets: Mapping[str, str]) -> dict[str, ElementState]:
    """`states` (by element id, in document order) with each part of a secret spread over several fields replaced by
    the secret's placeholder (`secrets` maps a value to its placeholder): a code the vault typed one digit per box, or
    a card number in four boxes of four digits, holds a part of the secret in each field that `ElementState.masked`
    does not match alone. The fields are the elements holding a value other than a `<select>`'s, side by side in
    document order (see `SecretMatcher.split_spans`). Other states, and the rest of each value, are left as they
    are: `ElementState.masked` replaces whole secrets after this."""
    masked = dict(states)
    # longest first, as `ElementState.masked` orders them
    literals = sorted((s for s in secrets if s), key=len, reverse=True)
    if not literals:
        return masked
    matcher = SecretMatcher(literals)
    fields = [
        (element_id, state.value)
        for element_id, state in states.items()
        if state.value is not None and state.options is None
    ]
    spans = matcher.split_spans([value for _element_id, value in fields])
    for (element_id, value), found in zip(fields, spans):
        if not found:
            continue
        cut = _cut_secret_start(value, matcher, literals) if states[element_id].value_truncated else None
        if cut is not None:
            # A cut value ending with a secret's start: `masked` finds that start only in the value as it is, which a
            # part replaced here would break up (the end of a card number's start read as a code's first digits).
            # The end is masked here, from the start of the parts running into it, with the cut secret's placeholder.
            cut_start, cut_secret = cut
            cut_start = min([cut_start, *(start for start, end, _secret in found if end > cut_start)])
            found = [span for span in found if span[1] <= cut_start] + [(cut_start, len(value), cut_secret)]
        parts: list[str] = []
        last = 0
        for start, end, secret in sorted(found):
            parts.append(value[last:start])
            parts.append(secrets[secret])
            last = end
        parts.append(value[last:])
        # the browser hashed the whole value: the digest could confirm a guess of the hidden part
        masked[element_id] = states[element_id].model_copy(update={"value": "".join(parts), "value_digest": None})
    return masked


def mask_states(states: Mapping[str, ElementState], secrets: Mapping[str, str]) -> dict[str, ElementState]:
    """`states` (by element id, in document order) with every secret the vault typed replaced by its placeholder:
    a secret spread over several fields (`mask_split_secrets`), then each secret in a field (`ElementState.masked`)."""
    return {element_id: state.masked(secrets) for element_id, state in mask_split_secrets(states, secrets).items()}


# `<input>` types whose live value the page description does not show: toggles (their state is `checked`), buttons
# (their value is their label), files (a fake path), hidden fields, and passwords
NO_RENDERED_VALUE_INPUTS = frozenset(
    ["checkbox", "radio", "submit", "button", "reset", "image", "hidden", "file", "password"]
)


# the shortest start of a secret masked at the end of a cut value (shorter ones match ordinary text too often)
MIN_CUT_SECRET_PREFIX = 3


def _mask_cut_secret(text: str, matcher: SecretMatcher, literals: list[str], secrets: Mapping[str, str]) -> str:
    """`text` with its secrets replaced, and the start of a secret it ends with (cut) replaced too. The end is matched
    on the text as it is, before whole secrets are replaced: replacing one secret inside another one's start (a pin
    inside a card number's groups) would break that start up and leave the rest of it visible."""
    cut = _cut_secret_start(text, matcher, literals)
    if cut is None:
        return matcher.replace(text, secrets)
    start, cut_secret = cut
    return matcher.replace(text[:start], secrets) + secrets[cut_secret]


def _cut_secret_start(text: str, matcher: SecretMatcher, literals: list[str]) -> tuple[int, str] | None:
    """Where the start of a secret that a cut `text` ends with begins (a whole secret running into it included), and
    which secret it is, or None (see `_mask_cut_secret`)."""
    # (length, secret, matched formatted): each secret's start at the end, as typed, with its whitespace collapsed
    # as rendered text shows it (a field's error message), or as the page formatted it (a card number typed as
    # digits and shown in groups), as `SecretMatcher` matches it. Both are kept: when the formatted one is skipped
    # (a whole secret with separators after it), the shorter exact one can still be a start of the same secret.
    # (length, secret, matched formatted, holds all of the secret's formatted characters)
    starts: list[tuple[int, str, bool, bool]] = []
    for literal in literals:
        exact = max(_cut_prefix_length(text, shown) for shown in (literal, " ".join(literal.split())))
        spelled, complete = formatted_start(text, literal, MIN_CUT_SECRET_PREFIX)
        if exact > 0:
            starts.append((exact, literal, False, False))
        if spelled > exact:
            starts.append((spelled, literal, True, complete))
    spans = matcher.spans(text)
    covered = bytearray(len(text))
    for match_start, match_end in spans:
        covered[match_start:match_end] = b"\x01" * (match_end - match_start)
    # the longest start first (a shorter secret's start can end a longer one's), the longer secret on a tie
    for length, cut_secret, formatted, complete in sorted(starts, key=lambda found: -found[0]):
        start = len(text) - length
        # A start whose every character of a secret is already in whole secrets (an exact username, then a space;
        # a username and a PIN side by side) is those whole secrets, which keep their own placeholders: a shorter
        # start, past them, may still be a secret's
        # the secret's own leading symbols, where a formatted start matched them as typed, are its characters, and so
        # is the start of its own trailing symbols the cut text ends with (`?` of `abcd??` in `ab cd?`)
        own_end, own_start = start, len(text)
        if formatted:
            prefix, suffix = formatted_prefix(cut_secret), formatted_suffix(cut_secret)
            if prefix and text.startswith(prefix, start):
                own_end = start + len(prefix)
            # its trailing symbols come only after all of it: `?` after `alice` is not the start of `aliceX??`'s
            if complete:
                own_start -= next((size for size in range(len(suffix), 0, -1) if text.endswith(suffix[:size])), 0)
        if not any(
            not covered[index]
            and (
                not text[index].isspace()
                if index < own_end or index >= own_start
                else not _is_separator(text[index], cut_secret, formatted)
            )
            for index in range(start, len(text))
        ):
            continue
        # a whole secret that runs into the masked end is masked with it, not split in two
        for match_start, match_end in spans:
            if match_start < start < match_end:
                start = match_start
        return start, cut_secret
    return None


def _is_separator(char: str, secret: str, formatted: bool) -> bool:
    """Whether `char`, in a start of `secret`, is a separator: of its formatted spelling (spaces, `-`, `/`...) when
    it was matched formatted; an exact start has only whitespace as separators."""
    if not formatted:
        return char.isspace()
    return not holds_content(char, formatted_keeps_symbols(secret) is not False)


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
