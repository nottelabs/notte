"""Find vault secrets in text the page shows, also when the page reformatted them.

Pages often reformat what was typed into a field: a card number `4111111111111111` is shown as
`4111 1111 1111 1111`, `4111-1111-1111-1111` or `4111/1111/1111/1111`, an expiry `12/28` as `1228`, and some
pages convert digits to full width or insert invisible characters. Screenshot masking and the masking of element
states both use `SecretMatcher`, so a secret is hidden the same way in both.

A secret matches its exact text, and every text with the same letters and digits in the same order (its
skeleton), compared after Unicode compatibility normalization (full-width `４` is `4`, any decimal digit is its
ASCII digit, accents and other combining marks are dropped). Between two of those characters the text can hold up
to `MAX_SEPARATOR_GAP` other visible characters (a run of whitespace counts once), and any number of invisible
format characters (zero-width spaces, joiners, soft hyphens, direction marks). Secrets whose skeleton is shorter
than `MIN_FORMATTED_SECRET_LENGTH` characters match only exactly: a short run of characters matches ordinary text
too often.
"""

import unicodedata
from collections.abc import Iterable, Mapping
from typing import NamedTuple

# the most visible separators allowed between two characters of a secret (e.g. " - " between card number groups)
MAX_SEPARATOR_GAP = 3
# the shortest secret skeleton also matched in its formatted spellings
MIN_FORMATTED_SECRET_LENGTH = 4


class _Skeleton(NamedTuple):
    """The letters and digits of a text, normalized, with where each one is in the text."""

    text: str
    # index in the original text of each character of `text`
    positions: tuple[int, ...]
    # visible separators between each character of `text` and the one before it
    gaps: tuple[int, ...]


def _skeleton(text: str) -> _Skeleton:
    chars: list[str] = []
    positions: list[int] = []
    gaps: list[int] = []
    gap = 0
    in_space = False
    for index, char in enumerate(text):
        for part in unicodedata.normalize("NFKD", char):
            category = unicodedata.category(part)
            if category == "Cf" or category.startswith("M"):
                # invisible format characters and combining marks are neither content nor separators
                continue
            if part.isalnum():
                digit = unicodedata.decimal(part, None)
                chars.append(part if digit is None else str(digit))
                positions.append(index)
                gaps.append(gap)
                gap = 0
                in_space = False
            elif part.isspace():
                if not in_space:
                    gap += 1
                in_space = True
            else:
                gap += 1
                in_space = False
    return _Skeleton("".join(chars), tuple(positions), tuple(gaps))


def _occurrences(text: str, sub: str) -> Iterable[int]:
    start = text.find(sub)
    while start >= 0:
        yield start
        start = text.find(sub, start + 1)


class SecretMatcher:
    """Matches a set of secrets in text, as typed or as the page formatted them."""

    def __init__(self, secrets: Iterable[str]) -> None:
        skeletons = {secret: _skeleton(secret).text for secret in secrets if secret}
        # longest first, so that a secret containing another one is matched (and replaced) as a whole
        self.secrets: tuple[str, ...] = tuple(
            sorted(skeletons, key=lambda s: (len(skeletons[s]), len(s)), reverse=True)
        )
        self._skeletons: tuple[str | None, ...] = tuple(
            skeleton if len(skeleton) >= MIN_FORMATTED_SECRET_LENGTH else None
            for skeleton in (skeletons[secret] for secret in self.secrets)
        )

    def __bool__(self) -> bool:
        return bool(self.secrets)

    def _spans(self, text: str, *, first_only: bool = False) -> list[tuple[int, int, str]]:
        """Where secrets are in `text`: non-overlapping `(start, end, secret)`, longer secrets first."""
        found: list[tuple[int, int, str]] = []
        text_skeleton: _Skeleton | None = None

        def add(start: int, end: int, secret: str) -> None:
            if all(end <= other_start or start >= other_end for other_start, other_end, _ in found):
                found.append((start, end, secret))

        for secret, skeleton in zip(self.secrets, self._skeletons):
            for start in _occurrences(text, secret):
                add(start, start + len(secret), secret)
            if skeleton is not None:
                if text_skeleton is None:
                    text_skeleton = _skeleton(text)
                for start in _occurrences(text_skeleton.text, skeleton):
                    end = start + len(skeleton)
                    if all(gap <= MAX_SEPARATOR_GAP for gap in text_skeleton.gaps[start + 1 : end]):
                        add(text_skeleton.positions[start], text_skeleton.positions[end - 1] + 1, secret)
            if first_only and found:
                break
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
