"""Keep caller-provided variable literals and vault secrets out of later model requests in the same session."""

import re
import string
from bisect import bisect_left, bisect_right
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field, replace
from typing import Any, cast
from urllib.parse import quote

from notte_core.act.space import ObservedPage, decode_attribute_value, render_attribute_value, render_tag_name
from notte_core.credentials.matching import SecretMatcher, encoded_spellings, replace_spans
from notte_core.element_state import ElementState, cut_secret_start, mask_split_secrets

# whitespace inside a protected value as the page may show it: spaces, line breaks, or a break onto the next line of
# the rendered page, after that line's element prefix (`_[:]`, `I1[:]`)
_LINE_BREAK = r"(?:\n[ \t]*(?:[A-Z]\d+|_)\[:\]|\s)+"
# observe() renders attributes with a 60-character cap followed by an ellipsis.
# (an attribute name is read once from the start of its run of name characters, without backtracking: a page's long
# run of them with no `="` after it costs no quadratic work)
_CUT_ATTRIBUTE = re.compile(r'((?<![\w-])-*+\b[\w-]++=")([^"\n]*)\.\.\.(?=")')
# a rendered element's tag, its attributes, and a component header: what says what an element is (`_structure`)
# (a tag name as the renderer writes it: `x.button`, `x&#44;y`, `render_tag_name`)
_TAG = re.compile(r'</?(?:[^\W\d]|[:_])(?:[\w.:-]|&#\d+;)*(?:\s(?:[^<>"\n]|"[^"\n]*")*)?>')
# a `{{name}}` placeholder: a variable's, or a vault placeholder of that form
_PLACEHOLDER = re.compile(r"\{\{[A-Za-z_][A-Za-z0-9_]*\}\}")
# an action id at the start of a rendered line (`I1[:]`): what the model refers to an element by
_ACTION_ID = re.compile(r"^\s*[A-Z]\d+\[:\]", re.MULTILINE)
_ATTRIBUTE = re.compile(r'(?<![\w-])-*+\b([\w-]++)="([^"\n]*)"')
# what ends a tag name as the HTML parser reads one (`_rendered_tag_names`), and what it starts with
_TAG_NAME_END = frozenset("\t\n\f\r />")
_ASCII_LETTERS = frozenset(string.ascii_letters)
# a tag of markup read with no `<` or quote in its name and none unquoted in its attributes: the spelling of a snippet
# whose unfinished tag (`<draft <x,y>`) the HTML reading takes the next one into. Without backtracking, every character
# is scanned from at most one `<`
_PLAIN_RAW_TAG = re.compile(r"""(</?)([A-Za-z][^\t\n\f\r <>/"']*+)((?:[\t\n\f\r /](?:[^<>"']|"[^"]*"|'[^']*')*+)?>)""")

_HEADER = re.compile(r"^### Content of '[^'\n]*' component", re.MULTILINE)
# a markdown backslash escape: CommonMark lets any ASCII punctuation be escaped, and converters escape some of it
# (markdownify `*` and `_`, html2text more at the start of a line)
_MARKDOWN_ESCAPE = re.compile(r"\\([!-/:-@\[-`{-~])")
# a percent escape in a URL (`%2f`, `%2F`)
_PERCENT_ESCAPE = re.compile(r"%[0-9A-Fa-f]{2}")
# a markdown link's or image's destination, without its title (`[label](destination "title")`), with parentheses
# in pairs and backslash escapes in it (`/orders/(archived)?q=1`), or an autolink (`<https://x.org/?q=1>`). Every
# form stops at what cannot be part of it (an angle-bracket one at the next `<` too), possessively: each `](<` or `<`
# that never closes scans only to that point, never to the end of the line, which the page could repeat
_LINK_DESTINATION = re.compile(
    r"\]\((<[^<>\n]*+>|(?:[^()\s\\]|\\[^\s]|\([^()\s]*+\))*+)|<([A-Za-z][A-Za-z0-9+.\-]{1,31}:[^<>\s]*+)>"
)
# the attributes whose values say what an element is, not what the page shows
_STRUCTURAL_ATTRIBUTES = frozenset(["type", "role", "tabindex", "aria_expanded"])


def _structure(value: str) -> list[tuple[int, int]]:
    """Where `value` says what a rendered element is: the markup of its tags (names, attribute names, state flags,
    the type, role and the like) without the values of the attributes that hold the page's text, and a component
    header. A reformatted secret is not matched there, as it decides which actions are offered (an exact protected
    literal is masked there all the same). Text outside a tag, plain text included, holds no structure."""
    ranges = [(match.start(), match.end()) for match in _HEADER.finditer(value)]
    for tag in _TAG.finditer(value):
        start = tag.start()
        for attribute in _ATTRIBUTE.finditer(value, tag.start(), tag.end()):
            if attribute[1] not in _STRUCTURAL_ATTRIBUTES:
                ranges.append((start, attribute.start(2)))
                start = attribute.end(2)
        ranges.append((start, tag.end()))
    return ranges


def _rendered_markup(value: str) -> str:
    """`value`, when it holds markup, with its attribute values as the page description writes them
    (`render_attribute_value`): a protected snippet of markup is matched whole in the description."""
    return _TAG.sub(
        lambda tag: _ATTRIBUTE.sub(
            lambda found: f'{found[0][: found.start(1) - found.start()]}{found[1]}="{render_attribute_value(found[2])}"',
            tag[0],
        ),
        value,
    )


def _render_raw_tag_name(found: re.Match[str]) -> str:
    return found[1] + render_tag_name(found[2]) + found[3]


def _rendered_tag_names(value: str) -> str:
    """`value`, when it holds markup, with its tag names as the page description writes them (`render_tag_name`:
    `<x,y>` as `<x&#44;y>`). A tag is read as the HTML parser reads one: its name starts with an ASCII letter and runs
    to ASCII whitespace, `/` or `>` (a quote or a `<` in it is part of it), and its attributes run to a `>` outside a
    quoted value. Read in one pass: where each name ends and where the attributes from each position end are found
    from the right first, so every `<` costs the same, however many unfinished tags a long value holds."""
    if "<" not in value:
        return value
    size = len(value)
    # the end of a tag name at or after each position, and the `>` the attributes from each position reach (-1: none)
    name_end = [size] * (size + 1)
    tag_end = [-1] * (size + 1)
    next_quote = {'"': size, "'": size}
    for index in range(size - 1, -1, -1):
        char = value[index]
        name_end[index] = index if char in _TAG_NAME_END else name_end[index + 1]
        if char == ">":
            tag_end[index] = index
        elif char in next_quote:
            closing = next_quote[char]
            tag_end[index] = tag_end[closing + 1] if closing < size else -1
            next_quote[char] = index
        else:
            tag_end[index] = tag_end[index + 1]
    parts: list[str] = []
    written = start = 0
    while (start := value.find("<", start)) >= 0:
        name = start + 2 if value.startswith("/", start + 1) else start + 1
        if name < size and value[name] in _ASCII_LETTERS and tag_end[name_end[name]] >= 0:
            parts += [value[written:name], render_tag_name(value[name : name_end[name]])]
            written, start = name_end[name], tag_end[name_end[name]] + 1
        else:
            start += 1
    return "".join([*parts, value[written:]])


def _reached(start: int, end: int, ranges: list[tuple[int, int]]) -> list[tuple[int, int]]:
    """The `ranges` (in page order, none overlapping another: the action ids) that overlap `[start, end)`, found by
    bisection: a page with many lines and many matches costs no product of the two."""
    first = bisect_right(ranges, start, key=lambda found: found[1])
    return ranges[first : bisect_left(ranges, (end,))]


def _overlaps(start: int, end: int, ranges: list[tuple[int, int]]) -> bool:
    """`[start, end)` overlaps one of `ranges` (in page order, none overlapping another)."""
    return bool(_reached(start, end, ranges))


def _around(start: int, end: int, ranges: list[tuple[int, int]]) -> list[tuple[int, int]]:
    """`[start, end)` without the parts `ranges` cover, in pieces."""
    pieces: list[tuple[int, int]] = []
    for range_start, range_end in sorted(ranges):
        if range_end <= start or range_start >= end:
            continue
        if range_start > start:
            pieces.append((start, range_start))
        start = max(start, range_end)
    if start < end:
        pieces.append((start, end))
    return pieces


def _inside(start: int, end: int, ranges: list[tuple[int, int]]) -> bool:
    """`[start, end)` is a part of one of `ranges` other than all of it (a short secret inside a vault placeholder)."""
    return any(s <= start and end <= e and (s, e) != (start, end) for s, e in ranges)


def _cut_prefix_length(value: str, literal: str, minimum: int) -> int:
    """The length of the longest start of `literal` (from `minimum` characters) `value` ends with, 0 for none."""
    for length in range(min(len(literal), len(value)), min(minimum, len(literal)) - 1, -1):
        if length > 0 and value.endswith(literal[:length]):
            return length
    return 0


@dataclass(frozen=True)
class _Patterns:
    """The patterns of a set of replacements (`ActPrivacy._compiled`)."""

    # the replacements and vault secrets they were built from
    source: tuple[tuple[str, str], ...]
    secrets: tuple[tuple[str, str], ...]
    # the vault secrets, also as the page reformatted them (`SecretMatcher.replace_shown`)
    matcher: SecretMatcher
    # every protected literal, and the `{{name}}` placeholders, in one pattern
    literals: re.Pattern[str]
    # a protected value with other whitespace than single spaces (line breaks, repeated spaces, tabs, at its ends) as
    # the page may show it, and its placeholder
    multiline: tuple[tuple[re.Pattern[str], str], ...]
    # every literal the patterns match, with its placeholder: the protected literals, and each caller value as the
    # browser shows it once the vault secrets in it are masked (`alice@x.org` as `cooljohnny1567@x.org`)
    lookup: dict[str, str]


@dataclass
class ActPrivacy:
    # Retain old values too: callers may change a variable or omit variables on later calls.
    replacements: dict[str, str] = field(default_factory=dict, repr=False)
    # the values the vault typed, by placeholder (`remember_secrets`): also matched over fields side by side
    secrets: dict[str, str] = field(default_factory=dict, repr=False)
    # masking runs on every element and line of the page: its patterns are built once per set of replacements
    _patterns: _Patterns | None = field(default=None, init=False, repr=False, compare=False)
    # the last states masked (`states`), with the secrets they were masked with
    _states: (
        tuple[
            Mapping[str, ElementState],
            tuple[tuple[tuple[str, str], ...], tuple[tuple[str, str], ...]],
            Mapping[str, ElementState],
        ]
        | None
    ) = field(default=None, init=False, repr=False, compare=False)

    def remember(self, variables: Mapping[str, str]) -> None:
        for name, value in variables.items():
            self._protect(value, "{{" + name + "}}")

    def remember_secrets(self, replacements: Mapping[str, str]) -> None:
        """Credential values the vault already typed (read back by the live state), by vault placeholder."""
        for value, placeholder in replacements.items():
            self._protect(value, placeholder)
            if value:
                self.secrets[value] = placeholder

    def states(self, states: Mapping[str, ElementState]) -> Mapping[str, ElementState]:
        """`states` (by element id, in document order) as the models are told them: each vault secret replaced by its
        placeholder in the field values and error messages as observe masks them (`mask_states`), as typed or as the
        page reformatted it (a card number in groups, full-width digits), and each part of one spread over several
        fields (a code typed one digit per box, a card number in four boxes). `text` masks only the exact spellings,
        which a typed value is compared on (`readback`): every value or message of a state shown to a model is read
        from here, never from the page's own states."""
        if not self.secrets:
            return states
        key = (tuple(self.replacements.items()), tuple(self.secrets.items()))
        cached = self._states
        if cached is not None and cached[0] is states and cached[1] == key:
            return cached[2]
        masked: dict[str, ElementState] = {}
        for element_id, state in mask_split_secrets(states, self.secrets).items():
            value = None if state.value is None else self._state_text(state.value, cut=state.value_truncated)
            error = None if state.error is None else self._state_text(state.error, cut=state.error_truncated)
            if (value, error) == (state.value, state.error):
                masked[element_id] = state
                continue
            # the browser hashed the whole value: the digest could confirm a guess of a hidden or masked part
            digest = None if state.value_truncated or value != state.value else state.value_digest
            masked[element_id] = state.model_copy(update={"value": value, "error": error, "value_digest": digest})
        # the same page is shown several times in one step (its elements, the writer's field, the history)
        self._states = (states, key, masked)
        return masked

    def _state_text(self, value: str, *, cut: bool) -> str:
        """A field's value or error message as the models are told it: every protected value masked in one pass over
        the text as the page has it, the caller values and the exact spellings (as `text` masks them) with the vault
        secrets as typed or as the page reformatted them, anywhere in it (as observe masks a field,
        `ElementState.masked`). Overlapping matches become one (`replace_spans`), so neither value stays partly
        visible (a username inside a caller's email). A vault placeholder already in it (a secret split over several
        fields, `mask_split_secrets`) is kept whole against the vault secrets (`_kept`). With `cut` (the browser cut
        the text), a protected value it ends with the start of is masked from there, as `cut_text` and
        `ElementState.masked` mask it."""
        compiled = self._compiled()
        placeholders = self._placeholder_ranges(value)
        spans = [
            (m.start(), m.end(), text)
            for m in compiled.literals.finditer(value)
            if not self._kept(m.start(), m.end(), text := compiled.lookup.get(m.group(), m.group()), placeholders)
        ]
        spans += [(m.start(), m.end(), text) for pattern, text in compiled.multiline for m in pattern.finditer(value)]
        spans += [
            (start, end, self.secrets[secret])
            for start, end, secret in compiled.matcher.secret_spans(value)
            if not self._kept(start, end, self.secrets[secret], placeholders)
        ]
        if cut:
            start = self._cut_start(value, compiled.matcher, placeholders)
            if start is not None:
                # merged with every match it overlaps, and those they overlap (`replace_spans`): none is cut in two
                spans.append((start[0], len(value), start[1]))
        return replace_spans(value, spans, {text: text for _start, _end, text in spans}) if spans else value

    def _cut_start(
        self, value: str, matcher: SecretMatcher, placeholders: list[tuple[int, int]]
    ) -> tuple[int, str] | None:
        """Where the start of a protected value a cut `value` ends with begins, and its placeholder: a vault secret as
        the page formatted it (`cut_secret_start`), or a protected literal as typed or with its whitespace collapsed
        (`_cut_suffix`), the earliest of them. None when there is none, or it starts inside a vault placeholder."""
        found: list[tuple[int, str]] = []
        vault = cut_secret_start(value, matcher, sorted(self.secrets, key=len, reverse=True))
        if vault is not None:
            found.append((vault[0], self.secrets[vault[1]]))
        best: tuple[int, int, str] | None = None
        for literal in self.replacements:
            length = max(_cut_prefix_length(value, shown, 3) for shown in (literal, " ".join(literal.split())))
            if length > 0 and (best is None or (length, len(literal)) > best[:2]):
                best = (length, len(literal), literal)
        if best is not None:
            found.append((len(value) - best[0], self.replacements[best[2]]))
        found = [(at, text) for at, text in found if not self._kept(at, len(value), text, placeholders)]
        return min(found, key=lambda item: item[0]) if found else None

    def _placeholder_ranges(self, value: str) -> list[tuple[int, int]]:
        """Where `value` holds a vault placeholder (`4242 4242 4242 4242`, `cooljohnny1567`), which a short vault
        secret (a CVV, a PIN, a username) can be a part of (`_kept`)."""
        return [
            (m.start(), m.end())
            for placeholder in set(self.secrets.values())
            if placeholder
            for m in re.finditer(re.escape(placeholder), value)
        ]

    def _kept(self, start: int, end: int, placeholder: str, ranges: list[tuple[int, int]]) -> bool:
        """A match of `[start, end)`, masked with `placeholder`, is left as it is: a vault secret's that is a part of a
        vault placeholder of `ranges` (a CVV `424` in the card placeholder `4242 4242 4242 4242`, a username `john` in
        its own placeholder `cooljohnny1567`). Masking it would
        leave neither readable, and the placeholder is the same public text whatever the secrets. A caller value is
        always masked, and so is a match over the placeholder's edge (`_inside`)."""
        return placeholder in self.secrets.values() and _inside(start, end, ranges)

    def _protect(self, value: str, placeholder: str) -> None:
        if not value:
            return
        # also as the page description writes it in a tag name of the page, and a value holding markup with its
        # attribute values as the description writes them (attribute values are masked decoded, `_attribute_values`)
        spellings = (value, *encoded_spellings(value), render_tag_name(value))
        # (the tag names escaped too: their only spelling `_TAG` reads as a tag)
        tag_names = (_rendered_tag_names(value), _PLAIN_RAW_TAG.sub(_render_raw_tag_name, value))
        for literal in (*spellings, _rendered_markup(value), *(_rendered_markup(names) for names in tag_names)):
            self.replacements[literal] = placeholder
            # observe() caps field values at 200 UTF-16 code units. A protected
            # long value must not disclose its prefix through the capped state.
            prefix = literal.encode("utf-16-le")[:400].decode("utf-16-le", errors="surrogatepass")
            if len(prefix) < len(literal):
                self.replacements[prefix] = placeholder

    def cut_text(self, value: str) -> str:
        """`text` for a live field value the browser cut (`ElementState.value_truncated`): a protected value
        can also start at the cut, with only its first characters visible. Those are masked too (from 3
        characters: shorter starts match ordinary text too often)."""
        return self._cut_suffix(self.text(value))

    def _cut_suffix(self, value: str) -> str:
        # the literal whose start covers most of the end of `value` (the longer literal on a tie), so that a shorter
        # one inside it cannot leave the rest of its start visible; never a vault secret's starting inside a vault
        # placeholder (the end of `4242 4242 4242 4242` is no start of a PIN `4242 ...`, `_kept`)
        placeholders = self._placeholder_ranges(value)
        best: tuple[int, int, str] | None = None
        for literal in self.replacements:
            # as typed, and with its whitespace collapsed as rendered text shows it (a field's error message)
            length = max(_cut_prefix_length(value, shown, 3) for shown in (literal, " ".join(literal.split())))
            if length > 0 and self._kept(len(value) - length, len(value), self.replacements[literal], placeholders):
                continue
            if length > 0 and (best is None or (length, len(literal)) > best[:2]):
                best = (length, len(literal), literal)
        if best is None:
            return value
        return value[: len(value) - best[0]] + self.replacements[best[2]]

    def text(self, value: str) -> str:
        if not self.replacements:
            return value
        # A rendered attribute can end partway through a protected literal, including when a URL prefix
        # precedes it. Mask that suffix before models see the already-shortened HTML or labels read from it.
        # a decoded attribute value is masked as plain text: never parsed as markup again, however the page nests it
        value = self._attribute_values(value, self._flat_text)
        return self._flat_text(value)

    def _flat_text(self, value: str) -> str:
        """`text` on `value` as plain text: its attribute values are not decoded."""
        value = _CUT_ATTRIBUTE.sub(lambda match: match[1] + self._cut_suffix(match[2]) + "...", value)
        # One pass avoids replacing parts of placeholders emitted by another replacement. A vault placeholder already in
        # the text is kept whole against the vault secrets too (a CVV `424` in `4242 4242 4242 4242`, `_kept`)
        compiled = self._compiled()
        placeholders = self._placeholder_ranges(value)

        def masked(match: re.Match[str]) -> str:
            text = compiled.lookup.get(match.group(), match.group())
            return match.group() if self._kept(match.start(), match.end(), text, placeholders) else text

        value = compiled.literals.sub(masked, value)
        return self._multiline(value)

    def shown_masked(self, value: str) -> str:
        """`shown` for text read from a page `page()` already masked (an element's name, its context): the vault
        placeholders in it are kept as they are, never read as another secret."""
        return self.shown(value, masked=True)

    def shown(self, value: str, *, description: bool = False, masked: bool = False) -> str:
        """`text` for text the page shows on its own (its description, title, URL, a dialog's message), not a value
        act typed: a vault secret is also masked there as the page reformatted it (a card number in groups,
        full-width digits), as a whole word (`SecretMatcher.replace_shown`). The literals `text` masks are only the
        exact, HTML-escaped and URL-quoted spellings, which a typed value is compared on (`readback`).

        With `description`, `value` is a whole rendered page description: its action ids (`I1[:]`) are kept, what says
        what an element is (`_structure`) is never matched reformatted, and a value spread over several of its lines
        is masked with the rest (`_multiline`). A description, and text `masked` before (`shown_masked`), keeps the
        vault placeholders in it."""
        if not self.replacements or not value:
            return value
        if description:
            value = self._attribute_values(value, self.shown_masked, description=True)
        value = _CUT_ATTRIBUTE.sub(lambda match: match[1] + self._cut_suffix(match[2]) + "...", value)
        spans = self._shown_spans(value, description=description, masked=masked)
        return replace_spans(value, spans, {text: text for _start, _end, text in spans})

    def document(self, value: str) -> str:
        """`shown` for a page read as markdown (a scrape's markdown). A secret is also found where the converter
        escaped its punctuation with a backslash (`real\\_user@x.org`, `a\\*b`), whichever characters it escaped,
        and masked with the backslashes; in a percent escape of any letter case (`%2f` as `%2F`); and where it overlaps
        another secret. Text that only looks like a placeholder (`{{name}}`) protects nothing in it. A placeholder put
        in a link's destination is URL-quoted, so the link stays one (`[Order](/orders?name=John%20Doe)`)."""
        if not self.replacements or not value:
            return value
        # where the converter left out a backslash: positions in the text without them (`_unescaped_spans`)
        escaped = [match.start() - number for number, match in enumerate(_MARKDOWN_ESCAPE.finditer(value))]
        # the text as written, and with its percent escapes in upper case, as `encoded_spellings` writes them: of the
        # same length, so a position in one is the same in the other
        upper = _PERCENT_ESCAPE.sub(lambda match: match[0].upper(), value)
        spans: list[tuple[int, int, str]] = []
        for view in dict.fromkeys((value, upper)):
            spans += self._document_spans(view)
            if escaped:
                unescaped = _MARKDOWN_ESCAPE.sub(r"\1", view)
                # a position in `unescaped` is that position in the text plus the backslashes left out before it; a
                # span starting on an escaped character starts on its backslash
                spans += [
                    (start + bisect_left(escaped, start), end + bisect_right(escaped, end - 1), placeholder)
                    for start, end, placeholder in self._document_spans(unescaped)
                ]
        # in document order and apart: the one a span can reach is the last starting before its end
        destinations = [
            match.span(1) if match.group(1) is not None else match.span(2)
            for match in _LINK_DESTINATION.finditer(value)
        ]
        starts = [start for start, _end in destinations]

        def in_destination(start: int, end: int) -> bool:
            index = bisect_right(starts, end - 1) - 1
            return index >= 0 and destinations[index][1] > start

        # the same span is found in several views and passes: classified once
        spans = [
            (start, end, quote(placeholder, safe="@") if in_destination(start, end) else placeholder)
            for start, end, placeholder in dict.fromkeys(spans)
        ]
        return replace_spans(value, spans, {text: text for _start, _end, text in spans})

    def _document_spans(self, value: str) -> list[tuple[int, int, str]]:
        """`_shown_spans` for a scraped page, with every occurrence of each protected literal, overlapping ones too
        (`abcdefgh` and `fghijklmn` in `abcdefghijklmn`), and without the spans that keep text as it is: page text
        shaped like a placeholder is no placeholder the browser wrote, and must not hide a secret inside it."""
        spans = [span for span in self._shown_spans(value) if span[2] != value[span[0] : span[1]]]
        for literal, placeholder in self._compiled().lookup.items():
            start = value.find(literal)
            while start >= 0:
                spans.append((start, start + len(literal), placeholder))
                start = value.find(literal, start + 1)
        return spans

    def _shown_spans(
        self, value: str, *, description: bool = False, masked: bool = False
    ) -> list[tuple[int, int, str]]:
        """Where `shown` masks `value`: `(start, end, placeholder)`, overlapping ones included."""
        compiled = self._compiled()
        # All found on the text as shown, then merged, the widest winning: a vault secret inside a longer protected
        # literal (a username inside a caller's email) is masked with it, never leaving the rest of it visible, and
        # a placeholder already there is kept whole. A reformatted match in the line's structure is left out; an
        # exact protected literal is masked wherever it is, as `text` masks it.
        # only a rendered description holds markup: plain text (a title, a dialog's message) that looks like a tag is
        # the page's text
        structure = _structure(value) if description else []
        ids = [(m.start(), m.end()) for m in _ACTION_ID.finditer(value)] if description else []
        kept = [(id_start - 1, id_end) for id_start, id_end in ids]
        placeholders = self._placeholder_ranges(value)
        spans = [
            (m.start(), m.end(), compiled.lookup.get(m.group(), m.group()))
            for m in compiled.literals.finditer(value)
            if not _overlaps(m.start(), m.end(), ids)
            and not self._kept(m.start(), m.end(), compiled.lookup.get(m.group(), m.group()), placeholders)
        ]
        # a protected value with other whitespace than single spaces, as `_multiline` masks it; one over a line break
        # is masked on each line, around the next line's action id and the line break before it
        spans += [
            (start, end, placeholder)
            for pattern, placeholder in compiled.multiline
            for m in pattern.finditer(value)
            for start, end in _around(m.start(), m.end(), _reached(m.start(), m.end(), kept))
        ]
        spans += self._vault_spans(value, structure, ids, description or masked)
        return spans

    def _vault_spans(
        self, value: str, structure: list[tuple[int, int]], ids: list[tuple[int, int]], placeholders: bool
    ) -> list[tuple[int, int, str]]:
        """The vault secrets `shown` matches in `value` as the page reformatted them, with their placeholders."""
        # the vault placeholders the browser already wrote in a description it rendered: realistic values (`John Doe`)
        # a vault secret could match too, which would name another credential. Raw text (a title, a dialog message)
        # holds none, so a secret there is matched in full
        written = (
            [(m.start(), m.end()) for p in set(self.secrets.values()) if p for m in re.finditer(re.escape(p), value)]
            if placeholders
            else []
        )
        # a match reaching into the structure or an action id is no candidate, so it can neither be replaced nor hide a
        # shorter match next to it
        return [
            (start, end, self.secrets[secret])
            for start, end, secret in self._compiled().matcher.shown_spans(value, outside=[*structure, *ids, *written])
        ]

    def _attribute_values(self, value: str, mask: Callable[[str], str], *, description: bool = False) -> str:
        """Rendered markup (a description, an element's line) with the page's attribute values masked as the page
        wrote them: the renderer escapes them (`render_attribute_value`: `&quot;`, a line break as a space), where a
        protected value can start or end inside an escape. Each value is decoded, masked by `mask` (exact literals
        only in the attributes that say what an element is, as `shown` matches them), the end of one a cut ended
        (`...`) first, as `_CUT_ATTRIBUTE` masks it, and written again. A value a wider exact match of the markup
        itself covers whole (a protected value that is a whole snippet of it) is left to that match. A match that
        covers only part of a value is masked with all of that value, so that neither is left partly visible. With
        `description` (`shown` on a rendered description), the vault secrets `shown` matches reformatted count as
        matches too, and the action ids stay."""
        compiled = self._compiled()
        # the exact matches, and those with other whitespace (`_multiline`), on the markup as rendered
        wider = [
            (m.start(), m.end(), compiled.lookup.get(m.group(), m.group())) for m in compiled.literals.finditer(value)
        ]
        wider += [(m.start(), m.end(), text) for pattern, text in compiled.multiline for m in pattern.finditer(value)]
        ids = [(m.start(), m.end()) for m in _ACTION_ID.finditer(value)] if description else []
        if description:
            wider += self._vault_spans(value, _structure(value), ids, True)
        # one pass over the values and the matches in page order: a page that repeats a protected value costs work in
        # proportion to its size, never to the number of values times the number of matches
        wider.sort()
        spans: list[tuple[int, int, str]] = []
        # the values a match crosses into, each with all of that match (`replace_spans` merges those that overlap)
        crossed: list[tuple[int, int, str]] = []
        crossed_groups: list[tuple[int, int, str]] = []
        # the matches that start before the current value ends and end after it starts
        active: list[tuple[int, int, str]] = []
        following = 0
        for tag in _TAG.finditer(value):
            for found in _ATTRIBUTE.finditer(value, tag.start(), tag.end()):
                name, rendered = found[1], found[2]
                start, end = found.start(2), found.end(2)
                while following < len(wider) and wider[following][0] < end:
                    active.append(wider[following])
                    following += 1
                active = [match for match in active if match[1] > start]
                if any(s <= start and e >= end and (s < start or e > end) for s, e, _ in active):
                    continue
                # a match from outside the value into it (a value touching it is masked on its own, as is a match
                # inside the value)
                crossing = [(s, e, text) for s, e, text in active if s < start or e > end]
                if crossing:
                    crossed += [(min(s, start), max(e, end), text) for s, e, text in crossing]
                    continue
                cut = rendered.endswith("...")
                decoded = decode_attribute_value(rendered[:-3] if cut else rendered)
                masked = self._cut_suffix(decoded) if cut else decoded
                masked = self._flat_text(masked) if name in _STRUCTURAL_ATTRIBUTES else mask(masked)
                if masked != decoded:
                    spans.append((start, end, render_attribute_value(masked) + ("..." if cut else "")))
        if crossed:
            # a match overlapping a value masked with a crossing one would no longer match once it is replaced: it
            # is masked with it, and so on for the matches overlapping that one (a group of overlapping spans, found
            # in one pass in page order)
            group: list[tuple[int, int, str]] = []
            group_end, group_crossed = -1, False
            for span, is_crossed in sorted([(span, True) for span in crossed] + [(match, False) for match in wider]):
                if span[0] >= group_end:
                    if group_crossed:
                        crossed_groups.extend(group)
                    group, group_end, group_crossed = [], span[1], False
                group.append(span)
                group_end, group_crossed = max(group_end, span[1]), group_crossed or is_crossed
            if group_crossed:
                crossed_groups.extend(group)
            # in a description, the action ids a match over a line break reaches stay (with the line break before)
            kept = [(start - 1, end) for start, end in ids]
            for start, end, text in crossed_groups:
                spans += [(s, e, text) for s, e in _around(start, end, _reached(start, end, kept))]
        return replace_spans(value, spans, {text: text for _start, _end, text in spans}) if spans else value

    def _compiled(self) -> _Patterns:
        source = tuple(self.replacements.items())
        secrets = tuple(self.secrets.items())
        if self._patterns is None or self._patterns.source != source or self._patterns.secrets != secrets:
            matcher = SecretMatcher(self.secrets)
            # a caller value as the browser shows it, the vault secrets in it already masked (`_mask_shown`)
            vault_placeholders = set(self.secrets.values())
            lookup = dict(self.replacements)
            for literal, placeholder in self.replacements.items():
                if placeholder not in vault_placeholders:
                    _ = lookup.setdefault(matcher.replace_shown(literal, self.secrets), placeholder)
                    # and as a field shows it once `states` masked the vault secrets in it anywhere, not only as whole
                    # words (`ElementState.masked`): `jane` inside `janeprivate@x.org`
                    _ = lookup.setdefault(matcher.replace(literal, self.secrets), placeholder)
            literals = sorted(lookup, key=len, reverse=True)
            # a placeholder is kept whole, unless a caller value starts with it (`{{username}}private@x.org`): those
            # spellings are tried first, the rest after it
            leading = [key for key in literals if _PLACEHOLDER.match(key) and _PLACEHOLDER.fullmatch(key) is None]
            pattern = "|".join(
                [
                    *(re.escape(key) for key in leading),
                    _PLACEHOLDER.pattern,
                    *(re.escape(key) for key in literals if key not in leading),
                ]
            )
            multiline: list[tuple[re.Pattern[str], str]] = []
            for literal in literals:
                # accessible names and rendered text collapse and trim whitespace
                if " ".join(literal.split()) == literal:
                    continue
                parts = [re.escape(part) for part in literal.split()]
                if not parts:
                    continue
                multiline.append((re.compile(_LINE_BREAK.join(parts)), lookup[literal]))
            self._patterns = _Patterns(source, secrets, matcher, re.compile(pattern), tuple(multiline), lookup)
        return self._patterns

    def _multiline(self, value: str) -> str:
        """Mask the protected values with other whitespace than single spaces wherever the page shows them: with
        their whitespace collapsed or trimmed, or as consecutive lines of the rendered page (each with its `_[:]` /
        `I1[:]` prefix)."""
        if not self.replacements:
            return value
        for pattern, placeholder in self._compiled().multiline:
            value = pattern.sub(placeholder, value)
        return value

    def payload(self, value: Any) -> Any:
        if isinstance(value, str):
            return self.text(value)
        if isinstance(value, list):
            return [self.payload(item) for item in cast(list[Any], value)]
        if isinstance(value, dict):
            return {key: self.payload(item) for key, item in cast(dict[str, Any], value).items()}
        return value

    def page(self, page: ObservedPage) -> ObservedPage:
        # This copy supplies only display metadata/text, never action structure.
        # Preserve rendered action-ID prefixes that the model uses as references.
        if not self.replacements:
            return page
        # masked whole, not line by line: a value with a line break is rendered as two lines, and a vault match in
        # one of them must not cut it up before it is matched whole
        description = self.shown(page.description, description=True)
        url, title = self.shown(page.url), self.shown(page.title)
        # the titles around each element, read from the DOM: raw text, masked in full
        contexts = {element_id: self.shown(context) for element_id, context in page.contexts.items()}
        if (url, title, description, contexts) == (page.url, page.title, page.description, dict(page.contexts)):
            # nothing to mask: the page itself, and what was already read from it (`space._once`)
            return page
        return replace(
            page,
            url=url,
            title=title,
            description=description,
            contexts=contexts,
        )


def mask_document(document: str, secrets: Mapping[str, str]) -> str:
    """`document`, a page read as text or markdown (a scrape's markdown, before it is returned, logged or sent to a
    model), with each vault secret of `secrets` (a value -> placeholder map, the vault's `get_replacement_map()`)
    replaced by its placeholder, as observe masks the page: as typed, HTML-escaped or URL-quoted anywhere, and as the
    page reformatted it (a card number in groups, full-width digits) as a whole word (`ActPrivacy.document`)."""
    if not secrets or not document:
        return document
    privacy = ActPrivacy()
    privacy.remember_secrets(secrets)
    return privacy.document(document)
