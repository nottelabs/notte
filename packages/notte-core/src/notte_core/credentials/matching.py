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
"""

import unicodedata
from collections.abc import Iterable, Mapping
from typing import NamedTuple

# the most visible separators allowed between two characters of a secret (e.g. " - " between card number groups)
MAX_SEPARATOR_GAP = 3
# the shortest secret skeleton also matched in its formatted spellings
MIN_FORMATTED_SECRET_LENGTH = 4
# the separators of a skeleton that keeps symbols, besides whitespace
_SYMBOL_SEPARATORS = frozenset(".-")


class _Skeleton(NamedTuple):
    """The letters and digits (and, if kept, other symbols) of a text, normalized, with where each one is."""

    text: str
    # index in the original text of each character of `text`
    positions: tuple[int, ...]
    # visible separators between each character of `text` and the one before it
    gaps: tuple[int, ...]


def _is_mark(char: str) -> bool:
    return unicodedata.category(char).startswith("M")


def _skeleton(text: str, *, keep_symbols: bool = False) -> _Skeleton:
    chars: list[str] = []
    positions: list[int] = []
    gaps: list[int] = []
    gap = 0
    in_space = False
    for index, char in enumerate(text):
        for part in unicodedata.normalize("NFKD", char):
            if unicodedata.category(part) == "Cf" or _is_mark(part):
                # invisible format characters and combining marks are neither content nor separators
                continue
            if part.isspace():
                if not in_space:
                    gap += 1
                in_space = True
            elif part.isalnum() or (keep_symbols and part not in _SYMBOL_SEPARATORS):
                digit = unicodedata.decimal(part, None)
                chars.append(part if digit is None else str(digit))
                positions.append(index)
                gaps.append(gap)
                gap = 0
                in_space = False
            else:
                gap += 1
                in_space = False
    return _Skeleton("".join(chars), tuple(positions), tuple(gaps))


def _formatted_skeleton(secret: str) -> tuple[str, bool] | None:
    """The skeleton a secret's formatted spellings are matched on, and whether it keeps symbols."""
    for keep_symbols in (False, True):
        skeleton = _skeleton(secret, keep_symbols=keep_symbols).text
        if len(skeleton) >= MIN_FORMATTED_SECRET_LENGTH:
            return skeleton, keep_symbols
    return None


def _occurrences(text: str, sub: str) -> Iterable[int]:
    start = text.find(sub)
    while start >= 0:
        yield start
        start = text.find(sub, start + 1)


class SecretMatcher:
    """Matches a set of secrets in text, as typed or as the page formatted them."""

    def __init__(self, secrets: Iterable[str]) -> None:
        formatted = {secret: _formatted_skeleton(secret) for secret in secrets if secret}

        def size(secret: str) -> tuple[int, int]:
            skeleton = formatted[secret]
            return (len(secret) if skeleton is None else len(skeleton[0]), len(secret))

        # longest first, so that a secret containing another one is matched (and replaced) as a whole
        self.secrets: tuple[str, ...] = tuple(sorted(formatted, key=size, reverse=True))
        self._skeletons: tuple[tuple[str, bool] | None, ...] = tuple(formatted[secret] for secret in self.secrets)

    def __bool__(self) -> bool:
        return bool(self.secrets)

    def _spans(self, text: str, *, first_only: bool = False) -> list[tuple[int, int, str]]:
        """Where secrets are in `text`: non-overlapping `(start, end, secret)`, longer secrets first."""
        found: list[tuple[int, int, str]] = []
        # which characters of `text` a found secret covers: checking a span costs its length, not the spans found
        covered = bytearray(len(text))
        text_skeletons: dict[bool, _Skeleton] = {}

        def add(start: int, end: int, secret: str) -> bool:
            # a combining mark after the last character belongs to it
            while end < len(text) and _is_mark(text[end]):
                end += 1
            if any(covered[start:end]):
                return False
            covered[start:end] = b"\x01" * (end - start)
            found.append((start, end, secret))
            return True

        for secret, formatted in zip(self.secrets, self._skeletons):
            for start in _occurrences(text, secret):
                if add(start, start + len(secret), secret) and first_only:
                    return found
            if formatted is None:
                continue
            skeleton, keep_symbols = formatted
            if keep_symbols not in text_skeletons:
                text_skeletons[keep_symbols] = _skeleton(text, keep_symbols=keep_symbols)
            shown = text_skeletons[keep_symbols]
            for start in _occurrences(shown.text, skeleton):
                end = start + len(skeleton)
                if all(gap <= MAX_SEPARATOR_GAP for gap in shown.gaps[start + 1 : end]):
                    if add(shown.positions[start], shown.positions[end - 1] + 1, secret) and first_only:
                        return found
        return found

    def contains_secret(self, text: str) -> bool:
        """Whether `text` holds a secret, as typed or formatted."""
        return bool(self._spans(text, first_only=True))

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
