"""Find vault secrets in text the page shows, also when the page reformatted them.

Pages often reformat what was typed into a field: a card number `4111111111111111` is shown as
`4111 1111 1111 1111` or `4111-1111-1111-1111`, a phone number gets dots. Screenshot masking and the
masking of element states both use `SecretMatcher`, so a secret is hidden the same way in both.

A secret matches its exact text and every spelling that differs from it only by spaces (any whitespace),
dashes and dots between its other characters. Secrets shorter than `MIN_FORMATTED_SECRET_LENGTH` characters
once those are removed match only exactly: a short run of characters matches ordinary text too often.
"""

import re
from collections.abc import Iterable, Mapping

# characters a page adds or removes when it formats a value: whitespace, dashes and dots
_SEPARATORS = re.compile(r"[\s.\-]+")
# separators allowed between two characters of a secret (e.g. " - " between card number groups)
_SEPARATOR_GAP = r"[\s.\-]{0,3}"
# the shortest secret, without separators, also matched in its formatted spellings
MIN_FORMATTED_SECRET_LENGTH = 4


def compact_secret(text: str) -> str:
    """`text` without its whitespace, dashes and dots."""
    return _SEPARATORS.sub("", text)


def _secret_pattern(secret: str) -> str:
    compact = compact_secret(secret)
    if len(compact) < MIN_FORMATTED_SECRET_LENGTH:
        return re.escape(secret)
    formatted = _SEPARATOR_GAP.join(re.escape(char) for char in compact)
    # the exact spelling too: a secret with a longer run of separators than the gap allows still matches itself
    return f"(?:{re.escape(secret)}|{formatted})"


class SecretMatcher:
    """Matches a set of secrets in text, as typed or as the page formatted them."""

    def __init__(self, secrets: Iterable[str]) -> None:
        # longest first, so that a secret containing another one is matched (and replaced) as a whole
        self.secrets: tuple[str, ...] = tuple(
            sorted(
                {secret for secret in secrets if secret}, key=lambda s: (len(compact_secret(s)), len(s)), reverse=True
            )
        )
        self._pattern: re.Pattern[str] | None = (
            re.compile("|".join(f"({_secret_pattern(secret)})" for secret in self.secrets)) if self.secrets else None
        )

    def __bool__(self) -> bool:
        return self._pattern is not None

    def contains_secret(self, text: str) -> bool:
        """Whether `text` holds a secret, as typed or formatted."""
        return self._pattern is not None and self._pattern.search(text) is not None

    def replace(self, text: str, replacements: Mapping[str, str]) -> str:
        """`text` with every secret (as typed or formatted) replaced by `replacements[secret]`."""
        if self._pattern is None:
            return text

        def substitute(match: re.Match[str]) -> str:
            # each alternative is one group: the last group matched is the secret found
            index = match.lastindex
            return match.group(0) if index is None else replacements[self.secrets[index - 1]]

        return self._pattern.sub(substitute, text)
