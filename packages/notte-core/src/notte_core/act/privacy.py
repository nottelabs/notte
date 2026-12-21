"""Keep caller-provided variable literals and vault secrets out of later model requests in the same session."""

import html
import re
from collections.abc import Mapping
from dataclasses import dataclass, field, replace
from typing import Any, cast
from urllib.parse import quote, quote_plus

from notte_core.act.space import ObservedPage
from notte_core.element_state import ElementState, mask_split_secrets

# whitespace inside a protected value as the page may show it: spaces, line breaks, or a break onto the next line of
# the rendered page, after that line's element prefix (`_[:]`, `I1[:]`)
_LINE_BREAK = r"(?:\n[ \t]*(?:[A-Z]\d+|_)\[:\]|\s)+"
# observe() renders attributes with a 60-character cap followed by an ellipsis.
_CUT_ATTRIBUTE = re.compile(r'(\b[\w-]+=")([^"\n]*)\.\.\.(?=")')


def _cut_prefix_length(value: str, literal: str, minimum: int) -> int:
    """The length of the longest start of `literal` (from `minimum` characters) `value` ends with, 0 for none."""
    for length in range(min(len(literal), len(value)), min(minimum, len(literal)) - 1, -1):
        if length > 0 and value.endswith(literal[:length]):
            return length
    return 0


@dataclass(frozen=True)
class _Patterns:
    """The patterns of a set of replacements (`ActPrivacy._compiled`)."""

    # the replacements they were built from
    source: tuple[tuple[str, str], ...]
    # every protected literal, and the `{{name}}` placeholders, in one pattern
    literals: re.Pattern[str]
    # a protected value with other whitespace than single spaces (line breaks, repeated spaces, tabs, at its ends) as
    # the page may show it, and its placeholder
    multiline: tuple[tuple[re.Pattern[str], str], ...]


@dataclass
class ActPrivacy:
    # Retain old values too: callers may change a variable or omit variables on later calls.
    replacements: dict[str, str] = field(default_factory=dict, repr=False)
    # the values the vault typed, by placeholder (`remember_secrets`): also matched over fields side by side
    secrets: dict[str, str] = field(default_factory=dict, repr=False)
    # masking runs on every element and line of the page: its patterns are built once per set of replacements
    _patterns: _Patterns | None = field(default=None, init=False, repr=False, compare=False)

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
        """`states` (by element id, in document order) with each part of a vault secret spread over several fields
        (a code typed one digit per box, a card number in four boxes) replaced by its placeholder: `text` masks one
        value at a time, and no field holds such a secret alone (`mask_split_secrets`)."""
        return mask_split_secrets(states, self.secrets) if self.secrets else states

    def _protect(self, value: str, placeholder: str) -> None:
        if not value:
            return
        for literal in (value, html.escape(value), quote(value, safe=""), quote_plus(value)):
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
        for literal in sorted(self.replacements, key=len, reverse=True):
            # as typed, and with its whitespace collapsed as rendered text shows it (a field's error message)
            length = max(_cut_prefix_length(value, shown, 3) for shown in (literal, " ".join(literal.split())))
            if length > 0:
                return value[: len(value) - length] + self.replacements[literal]
        return value

    def text(self, value: str) -> str:
        if not self.replacements:
            return value
        # A rendered attribute can end partway through a protected literal, including when a URL prefix
        # precedes it. Mask that suffix before models see the already-shortened HTML or labels read from it.
        value = _CUT_ATTRIBUTE.sub(lambda match: match[1] + self._cut_suffix(match[2]) + "...", value)
        # One pass avoids replacing parts of placeholders emitted by another replacement.
        value = self._compiled().literals.sub(lambda match: self.replacements.get(match.group(), match.group()), value)
        return self._multiline(value)

    def _compiled(self) -> _Patterns:
        source = tuple(self.replacements.items())
        if self._patterns is None or self._patterns.source != source:
            literals = sorted(self.replacements, key=len, reverse=True)
            pattern = r"\{\{[A-Za-z_][A-Za-z0-9_]*\}\}|" + "|".join(re.escape(key) for key in literals)
            multiline: list[tuple[re.Pattern[str], str]] = []
            for literal in literals:
                # accessible names and rendered text collapse and trim whitespace
                if " ".join(literal.split()) == literal:
                    continue
                parts = [re.escape(part) for part in literal.split()]
                if not parts:
                    continue
                multiline.append((re.compile(_LINE_BREAK.join(parts)), self.replacements[literal]))
            self._patterns = _Patterns(source, re.compile(pattern), tuple(multiline))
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
        description = "\n".join(
            match[1] + self.text(match[2])
            if (match := re.match(r"^(\s*[A-Z]\d+\[:\])(.*)$", line))
            else self.text(line)
            for line in page.description.split("\n")
        )
        # a value with a line break is rendered as two lines: mask it across them too
        description = self._multiline(description)
        url, title = self.text(page.url), self.text(page.title)
        if (url, title, description) == (page.url, page.title, page.description):
            # nothing to mask: the page itself, and what was already read from it (`space._once`)
            return page
        return replace(
            page,
            url=url,
            title=title,
            description=description,
        )
