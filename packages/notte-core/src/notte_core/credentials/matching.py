"""Find vault secrets in text the page shows, also when the page reformatted them.

Pages often reformat what was typed into a field: a card number `4111111111111111` is shown as
`4111 1111 1111 1111`, `4111-1111-1111-1111` or `4111/1111/1111/1111`, an expiry `12/28` as `1228`, and some
pages convert digits to full width or insert invisible characters. Screenshot masking and the masking of element
states both use `SecretMatcher`, so a secret is hidden the same way in both.

A secret matches its exact text, and every text with the same letters and digits in the same order (its
skeleton), compared after Unicode compatibility normalization (full-width `４` is `4`, any decimal digit is its
ASCII digit, accents and other combining marks are dropped). Between two of those characters the text can hold up
to `MAX_SEPARATOR_GAP` other visible characters (a run of whitespace counts once), and any number of invisible
format characters (zero-width spaces, joiners, soft hyphens, direction marks). A secret with fewer than
`MIN_FORMATTED_SECRET_LENGTH` letters and digits keeps its other symbols in its skeleton (only whitespace, dots and
dashes are separators then), and one still shorter than that matches only exactly: a short run of characters
matches ordinary text too often.

The text is normalized one character for one character (`str.translate`), so a position in the normalized text is
the same position in the page's text, and secrets are found with regular expressions over it.
"""

import re
import unicodedata
from collections.abc import Iterable, Mapping
from functools import lru_cache
from typing import NamedTuple

# the most visible separators allowed between two characters of a secret (e.g. " - " between card number groups)
MAX_SEPARATOR_GAP = 3
# the shortest secret skeleton also matched in its formatted spellings
MIN_FORMATTED_SECRET_LENGTH = 4

# what a character that is not content becomes in the normalized text
_IGNORED = "\x00"  # an invisible format character or a combining mark: neither content nor a separator
_SEPARATOR = "\x01"  # a visible separator other than whitespace
_SPACE = " "
_NOT_CONTENT = frozenset((_IGNORED, _SEPARATOR, _SPACE))
# separators of a skeleton that keeps symbols, besides whitespace
_SYMBOL_SEPARATORS = frozenset(".-")
# between two characters of a secret: invisible characters, and up to MAX_SEPARATOR_GAP separators or whitespace runs
_GAP = rf"\x00*+(?:(?> [ \x00]*+|\x01\x00*+)){{0,{MAX_SEPARATOR_GAP}}}"


def _is_mark(char: str) -> bool:
    return unicodedata.category(char).startswith("M")


@lru_cache(maxsize=4096)
def _normalize_char(char: str, keep_symbols: bool) -> str:
    """The one character `char` becomes in the normalized text."""
    if char.isspace():
        return _SPACE
    parts = [p for p in unicodedata.normalize("NFKD", char) if unicodedata.category(p) != "Cf" and not _is_mark(p)]
    if not parts:
        return _IGNORED
    for part in parts:
        if part.isalnum():
            digit = unicodedata.decimal(part, None)
            return part if digit is None else str(digit)
    first = parts[0]
    if first.isspace():
        return _SPACE
    if keep_symbols and first not in _SYMBOL_SEPARATORS and first not in _NOT_CONTENT:
        return first
    return _SEPARATOR


def _normalize(text: str, keep_symbols: bool) -> str:
    return text.translate({ord(char): _normalize_char(char, keep_symbols) for char in set(text)})


def _skeleton(secret: str, keep_symbols: bool) -> str:
    return "".join(char for char in _normalize(secret, keep_symbols) if char not in _NOT_CONTENT)


class _Formatted(NamedTuple):
    """How a secret's formatted spellings are found."""

    pattern: re.Pattern[str]
    keep_symbols: bool
    # the secret's characters before its first and after its last skeleton character, e.g. `!` and `?` of `!abcd?`
    prefix: str
    suffix: str


def _formatted(secret: str) -> _Formatted | None:
    for keep_symbols in (False, True):
        normalized = _normalize(secret, keep_symbols)
        content = [index for index, char in enumerate(normalized) if char not in _NOT_CONTENT]
        if len(content) >= MIN_FORMATTED_SECRET_LENGTH:
            pattern = re.compile(_GAP.join(re.escape(normalized[index]) for index in content))
            return _Formatted(pattern, keep_symbols, secret[: content[0]], secret[content[-1] + 1 :])
    return None


class SecretMatcher:
    """Matches a set of secrets in text, as typed or as the page formatted them."""

    def __init__(self, secrets: Iterable[str]) -> None:
        unique = {secret for secret in secrets if secret}
        # Longest first, so that a secret containing another one is matched (and replaced) as a whole. A secret
        # holds at least the letters and digits of every secret it contains, whichever skeleton each is matched on.
        self.secrets: tuple[str, ...] = tuple(
            sorted(unique, key=lambda s: (len(_skeleton(s, keep_symbols=False)), len(s)), reverse=True)
        )
        self._exact: tuple[re.Pattern[str], ...] = tuple(re.compile(re.escape(secret)) for secret in self.secrets)
        self._formatted: tuple[_Formatted | None, ...] = tuple(_formatted(secret) for secret in self.secrets)

    def __bool__(self) -> bool:
        return bool(self.secrets)

    def _formatted_matches(self, text: str) -> Iterable[tuple[str, _Formatted, str, re.Match[str]]]:
        """Each formatted match, as `(secret, how it is found, normalized text, match)`, longer secrets first."""
        normalized: dict[bool, str] = {}
        for secret, formatted in zip(self.secrets, self._formatted):
            if formatted is None:
                continue
            if formatted.keep_symbols not in normalized:
                normalized[formatted.keep_symbols] = _normalize(text, formatted.keep_symbols)
            shown = normalized[formatted.keep_symbols]
            for match in formatted.pattern.finditer(shown):
                yield secret, formatted, shown, match

    def contains_secret(self, text: str) -> bool:
        """Whether `text` holds a secret, as typed or formatted."""
        if any(secret in text for secret in self.secrets):
            return True
        return next(iter(self._formatted_matches(text)), None) is not None

    def _spans(self, text: str) -> list[tuple[int, int, str]]:
        """Where secrets are in `text`: non-overlapping `(start, end, secret)`.

        Of overlapping matches, the one covering the most text wins (a card number over the PIN it contains), then
        an exact spelling over a formatted one (a username typed exactly over the password whose skeleton it is),
        then the longer secret."""
        # (start, end, formatted, priority, secret)
        candidates: list[tuple[int, int, bool, int, str]] = []
        priority = {secret: index for index, secret in enumerate(self.secrets)}

        def candidate(start: int, end: int, secret: str, formatted: bool) -> None:
            # a combining mark after the last character belongs to it
            while end < len(text) and _is_mark(text[end]):
                end += 1
            candidates.append((start, end, formatted, priority[secret], secret))

        for secret, exact in zip(self.secrets, self._exact):
            for match in exact.finditer(text):
                candidate(match.start(), match.end(), secret, formatted=False)
        for secret, formatted, shown, match in self._formatted_matches(text):
            start, end = match.start(), match.end()
            # the secret's leading and trailing symbols, where the page kept them (with whitespace in between)
            if formatted.prefix:
                before = start
                while before > 0 and shown[before - 1] in (_SPACE, _IGNORED):
                    before -= 1
                if text.endswith(formatted.prefix, 0, before):
                    start = before - len(formatted.prefix)
            if formatted.suffix:
                after = end
                while after < len(shown) and shown[after] in (_SPACE, _IGNORED):
                    after += 1
                if text.startswith(formatted.suffix, after):
                    end = after + len(formatted.suffix)
            candidate(start, end, secret, formatted=True)

        found: list[tuple[int, int, str]] = []
        covered = bytearray(len(text))
        for start, end, _formatted_match, _priority, secret in sorted(
            candidates, key=lambda c: (c[0] - c[1], c[2], c[3], c[0])
        ):
            if not any(covered[start:end]):
                covered[start:end] = b"\x01" * (end - start)
                found.append((start, end, secret))
        return found

    def replace(self, text: str, replacements: Mapping[str, str]) -> str:
        """`text` with every secret (as typed or formatted) replaced by `replacements[secret]`."""
        parts: list[str] = []
        last = 0
        for start, end, secret in sorted(self._spans(text)):
            parts.append(text[last:start])
            parts.append(replacements[secret])
            last = end
        parts.append(text[last:])
        return "".join(parts)
