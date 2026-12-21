"""Find vault secrets in text the page shows, also when the page reformatted them.

Pages often reformat what was typed into a field: a card number `4111111111111111` is shown as
`4111 1111 1111 1111`, `4111-1111-1111-1111` or `4111/1111/1111/1111`, an expiry `12/28` as `1228`, and some
pages convert digits to full width or insert invisible characters. Screenshot masking and the masking of element
states both use `SecretMatcher`, so a secret is hidden the same way in both.

A secret matches its exact text, and every text with the same letters and digits in the same order (its
skeleton), compared after Unicode compatibility normalization (full-width `４` is `4`, any decimal digit is its
ASCII digit, `ﬃ` is `ffi`, accents and other combining marks are dropped). Between two of those characters the
text can hold up to `MAX_SEPARATOR_GAP` other visible characters (a run of whitespace counts once), and any number
of invisible format characters (zero-width spaces, joiners, soft hyphens, direction marks). A secret with fewer
than `MIN_FORMATTED_SECRET_LENGTH` letters and digits keeps its other symbols in its skeleton (only whitespace,
dots and dashes are separators then), and one still shorter than that matches only exactly: a short run of
characters matches ordinary text too often.

The text is normalized with `str.translate`, and secrets are found with regular expressions over it. Most
characters become exactly one character, so a position in the normalized text is the same position in the page's
text; only a text with a character that expands (a ligature, a Hangul syllable) keeps a map back to its positions.
"""

import re
import unicodedata
from array import array
from bisect import bisect_right
from collections.abc import Callable, Iterable, Iterator, Mapping, Sequence
from functools import cached_property, lru_cache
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


def _is_content(char: str, keep_symbols: bool = True) -> bool:
    """Whether `char` is a letter, a digit or (with `keep_symbols`) a symbol a secret can hold: not a separator,
    whitespace or an invisible character."""
    return any(part not in _NOT_CONTENT for part in _normalize_char(char, keep_symbols))


def holds_content(text: str, keep_symbols: bool = True) -> bool:
    """Whether `text` has a character a secret can hold, not only separators, whitespace or invisible characters
    (symbols are separators without `keep_symbols`)."""
    return any(_is_content(char, keep_symbols) for char in text)


def formatted_prefix(secret: str) -> str:
    """The characters of `secret` before the first one its formatted spellings match (`!` of `!abcd`, `-` of
    `-abcd12`): kept as they are typed when the page shows them, so they are the secret's own."""
    formatted = _formatted(secret)
    return "" if formatted is None else formatted.prefix


def formatted_suffix(secret: str) -> str:
    """The characters of `secret` after the last one its formatted spellings match (`??` of `abcd??`): kept as they
    are typed when the page shows them, so they are the secret's own."""
    formatted = _formatted(secret)
    return "" if formatted is None else formatted.suffix


def formatted_keeps_symbols(secret: str) -> bool | None:
    """Whether the formatted spellings of `secret` keep its symbols (`/` is then part of it, not a separator), or
    None when it is matched only exactly."""
    formatted = _formatted(secret)
    return None if formatted is None else formatted.keep_symbols


def _is_exact_content(char: str) -> bool:
    """Whether `char`, in a secret's exact spelling, is a character of it: any visible one, `.` and `-` too, in any
    of their compatibility forms (full-width `．` and `－`)."""
    return _is_content(char) or any(part in _SYMBOL_SEPARATORS for part in unicodedata.normalize("NFKD", char))


def _shows_content(
    text: str, covered: bytearray, start: int, end: int, keep_symbols: bool | None, literal: tuple[tuple[int, int], ...]
) -> bool:
    """Whether `text[start:end]`, a candidate, has a character of its secret at a position `covered` does not mark.
    `keep_symbols` is how the candidate was matched: None for an exact spelling (every visible character is the
    secret's), else as its formatted spelling reads symbols. `literal` are the ranges where a formatted spelling
    matched the secret's own leading and trailing symbols as typed (`!` and `?` of `!abcd?`): read as exact there.
    Only the positions left uncovered are read (`bytearray.find`), so a candidate inside covered text costs one
    search."""
    index = covered.find(0, start, end)
    while index >= 0:
        char = text[index]
        exact = keep_symbols is None or any(lo <= index < hi for lo, hi in literal)
        if _is_exact_content(char) if exact else _is_content(char, keep_symbols is True):
            return True
        index = covered.find(0, index + 1, end)
    return False


def _is_mark(char: str) -> bool:
    return unicodedata.category(char).startswith("M")


@lru_cache(maxsize=4096)
def _normalize_char(char: str, keep_symbols: bool) -> str:
    """What `char` becomes in the normalized text: at least one character."""
    if char.isspace():
        return _SPACE
    out: list[str] = []
    for part in unicodedata.normalize("NFKD", char):
        if unicodedata.category(part) == "Cf" or _is_mark(part):
            continue
        if part.isspace():
            mapped = _SPACE
        elif part.isalnum():
            digit = unicodedata.decimal(part, None)
            mapped = part if digit is None else str(digit)
        elif keep_symbols and part not in _SYMBOL_SEPARATORS and part not in _NOT_CONTENT:
            mapped = part
        else:
            mapped = _SEPARATOR
        # one character expanding to several separators (`…`) is still one separator
        if not (mapped in (_SPACE, _SEPARATOR) and out and out[-1] == mapped):
            out.append(mapped)
    return "".join(out) or _IGNORED


class _Normalized:
    """A text normalized for matching, and where each of its characters comes from."""

    def __init__(self, original: str, keep_symbols: bool) -> None:
        self._original: str = original
        self._table: dict[int, str] = {ord(char): _normalize_char(char, keep_symbols) for char in set(original)}
        self.text: str = original.translate(self._table)
        self.original_length: int = len(original)

    @cached_property
    def origins(self) -> "array[int] | None":
        """The index in the original text of each normalized character; None when each character became exactly
        one (none becomes zero). Built only when a match's position is needed."""
        if len(self.text) == self.original_length:
            return None
        origins = array("q")
        for index, char in enumerate(self._original):
            origins.extend([index] * len(self._table[ord(char)]))
        return origins

    def start(self, index: int) -> int:
        """The position in the original text where the normalized text's `index` starts."""
        origins = self.origins
        if origins is None:
            return index
        return origins[index] if index < len(origins) else self.original_length

    def end(self, index: int) -> int:
        """The position in the original text where the normalized text before `index` ends."""
        origins = self.origins
        if origins is None:
            return index
        return origins[index - 1] + 1 if index > 0 else 0


def _normalize(text: str, keep_symbols: bool) -> _Normalized:
    return _Normalized(text, keep_symbols)


def _content(normalized: str) -> list[int]:
    return [index for index, char in enumerate(normalized) if char not in _NOT_CONTENT]


class _Formatted(NamedTuple):
    """How a secret's formatted spellings are found."""

    pattern: re.Pattern[str]
    keep_symbols: bool
    # the characters the pattern matches, in order (separators and invisible characters left out)
    skeleton: str
    # the secret's characters before its first and after its last skeleton character, e.g. `!` and `?` of `!abcd?`
    prefix: str
    suffix: str


def _formatted(secret: str) -> _Formatted | None:
    for keep_symbols in (False, True):
        normalized = _normalize(secret, keep_symbols)
        content = _content(normalized.text)
        if len(content) >= MIN_FORMATTED_SECRET_LENGTH:
            pattern = re.compile(_GAP.join(re.escape(normalized.text[index]) for index in content))
            prefix = secret[: normalized.start(content[0])]
            suffix = secret[normalized.end(content[-1] + 1) :]
            skeleton = "".join(normalized.text[index] for index in content)
            return _Formatted(pattern, keep_symbols, skeleton, prefix, suffix)
    return None


def _occurrences(text: str, sub: str) -> Iterator[int]:
    """Every start of `sub` in `text`, overlapping ones included."""
    start = text.find(sub)
    while start >= 0:
        yield start
        start = text.find(sub, start + 1)


def _gap_end(text: str, position: int) -> int | None:
    """Where the gap allowed between two characters of a secret (`_GAP`) that starts at `position` of a normalized
    text ends, or None when it holds more than `MAX_SEPARATOR_GAP` separators."""
    end = len(text)
    while position < end and text[position] == _IGNORED:
        position += 1
    separators = 0
    while position < end and text[position] in (_SPACE, _SEPARATOR):
        # one separator, or a run of whitespace, with the invisible characters after it (and inside the run)
        run = (_SPACE, _IGNORED) if text[position] == _SPACE else (_IGNORED,)
        position += 1
        while position < end and text[position] in run:
            position += 1
        separators += 1
    return position if separators <= MAX_SEPARATOR_GAP else None


def formatted_start(text: str, secret: str, min_length: int) -> tuple[int, bool]:
    """The length of the end of `text` that is a formatted spelling (see the module docstring) of the start of
    `secret`, from `min_length` of its skeleton characters (0 when there is none), and whether it holds all of them.
    A value the browser cut can end inside a secret the page reformatted: `... 4111 1111 1111 111` is the start of
    `4111111111111111`."""
    formatted = _formatted(secret)
    if formatted is None:
        return 0, False
    shown = _normalize(text, formatted.keep_symbols)
    normalized, skeleton = shown.text, formatted.skeleton
    end = len(normalized)
    # A scan rather than a pattern per start length: skeleton characters are never separators or invisible, so
    # skipping a gap is never ambiguous. The earliest start that reaches the end is the longest.
    for start in range(end):
        position, matched = start, 0
        while True:
            gap = _gap_end(normalized, position) if matched else position
            if gap is None:
                break
            if gap == end:
                # the text ends inside the secret (separators right before the end are part of its spelling)
                if matched < min_length:
                    break
                origin = shown.start(start)
                # the secret's leading symbols, where the page kept them (as `SecretMatcher` replaces them)
                if formatted.prefix:
                    before = start
                    while before > 0 and normalized[before - 1] in (_SPACE, _IGNORED):
                        before -= 1
                    if text.endswith(formatted.prefix, 0, shown.end(before)):
                        origin = shown.end(before) - len(formatted.prefix)
                return len(text) - origin, matched == len(skeleton)
            if matched == len(skeleton) or normalized[gap] != skeleton[matched]:
                break
            position, matched = gap + 1, matched + 1
    return 0, False


class SecretMatcher:
    """Matches a set of secrets in text, as typed or as the page formatted them."""

    def __init__(self, secrets: Iterable[str]) -> None:
        unique = {secret for secret in secrets if secret}
        # Longest first, so that a secret containing another one is matched (and replaced) as a whole. A secret
        # holds at least the letters and digits of every secret it contains, whichever skeleton each is matched on.
        self.secrets: tuple[str, ...] = tuple(
            sorted(unique, key=lambda s: (len(_content(_normalize(s, False).text)), len(s)), reverse=True)
        )
        self._formatted: tuple[_Formatted | None, ...] = tuple(_formatted(secret) for secret in self.secrets)

    def __bool__(self) -> bool:
        return bool(self.secrets)

    def _formatted_matches(self, text: str) -> Iterator[tuple[str, _Formatted, _Normalized, re.Match[str]]]:
        """Each formatted match, overlapping ones included, as `(secret, how it is found, normalized text, match)`,
        longer secrets first."""
        normalized: dict[bool, _Normalized] = {}
        for secret, formatted in zip(self.secrets, self._formatted):
            if formatted is None:
                continue
            if formatted.keep_symbols not in normalized:
                normalized[formatted.keep_symbols] = _normalize(text, formatted.keep_symbols)
            shown = normalized[formatted.keep_symbols]
            match = formatted.pattern.search(shown.text)
            while match is not None:
                yield secret, formatted, shown, match
                match = formatted.pattern.search(shown.text, match.start() + 1)

    def contains_secret(self, text: str) -> bool:
        """Whether `text` holds a secret, as typed or formatted."""
        if any(secret in text for secret in self.secrets):
            return True
        return next(self._formatted_matches(text), None) is not None

    def _spans(self, text: str, keep: Callable[[int, int, str], bool] | None = None) -> list[tuple[int, int, str]]:
        """Where secrets are in `text`: non-overlapping `(start, end, secret)`, of the matches `keep(start, end, secret)`
        keeps (all by default).

        Every match is a candidate, overlapping ones included. Of overlapping candidates, the one covering the most
        text wins (a card number over the PIN it contains), then an exact spelling over a formatted one (a username
        typed exactly over the password whose skeleton it is), then the longer secret."""
        # (start, end, formatted, priority, secret, where a formatted spelling matched the secret's own leading and
        # trailing symbols)
        candidates: list[tuple[int, int, bool, int, str, tuple[tuple[int, int], ...]]] = []
        priority = {secret: index for index, secret in enumerate(self.secrets)}

        def candidate(
            start: int, end: int, secret: str, formatted: bool, literal: tuple[tuple[int, int], ...] = ()
        ) -> None:
            # a combining mark after the last character belongs to it
            while end < len(text) and _is_mark(text[end]):
                end += 1
            if keep is not None and not keep(start, end, secret):
                return
            candidates.append((start, end, formatted, priority[secret], secret, literal))

        for secret in self.secrets:
            for start in _occurrences(text, secret):
                candidate(start, start + len(secret), secret, formatted=False)
        for secret, formatted, shown, match in self._formatted_matches(text):
            start, end = shown.start(match.start()), shown.end(match.end())
            own_symbols: list[tuple[int, int]] = []
            # the secret's leading and trailing symbols, where the page kept them (with whitespace in between)
            if formatted.prefix:
                before = match.start()
                while before > 0 and shown.text[before - 1] in (_SPACE, _IGNORED):
                    before -= 1
                if text.endswith(formatted.prefix, 0, shown.end(before)):
                    start = shown.end(before) - len(formatted.prefix)
                    own_symbols.append((start, shown.end(before)))
            if formatted.suffix:
                after = match.end()
                while after < len(shown.text) and shown.text[after] in (_SPACE, _IGNORED):
                    after += 1
                if text.startswith(formatted.suffix, shown.start(after)):
                    end = shown.start(after) + len(formatted.suffix)
                    own_symbols.append((shown.start(after), end))
            candidate(start, end, secret, formatted=True, literal=tuple(own_symbols))

        found: list[tuple[int, int, str]] = []
        covered = bytearray(len(text))
        # (start, end, how the candidate was matched: None exactly, else whether its formatted spelling keeps
        # symbols, where it matched the secret's own leading and trailing symbols)
        left: list[tuple[int, int, bool | None, tuple[tuple[int, int], ...]]] = []
        for start, end, formatted_match, rank, secret, literal in sorted(
            candidates, key=lambda c: (c[0] - c[1], c[2], c[3], c[0])
        ):
            if not any(covered[start:end]):
                covered[start:end] = b"\x01" * (end - start)
                found.append((start, end, secret))
            elif (how := self._formatted[rank] if formatted_match else None) is None:
                left.append((start, end, None, ()))
            else:
                left.append((start, end, how.keep_symbols, literal))
        # A candidate left out overlaps one that won. When it holds a character of a secret that no winner covers
        # (the end of one secret is the start of another, `abc` and `cdef` in `abcdef`; or a spelling that bridges
        # two occurrences, `111 1` in `1111 1111`), that character would stay visible: the candidate is replaced
        # together with the winners it overlaps, by the placeholder of the widest of them.
        extra = [
            (start, end)
            for start, end, keep_symbols, literal in left
            if _shows_content(text, covered, start, end, keep_symbols, literal)
        ]
        if not extra:
            return found
        # (start, end, rank among the winners: the widest first, None for an extra candidate)
        ranges = sorted(
            [(start, end, rank) for rank, (start, end, _secret) in enumerate(found)]
            + [(start, end, None) for start, end in extra]
        )
        # overlapping ranges in groups: [start, end, rank of the widest winner in the group]
        groups: list[list[int]] = []
        for start, end, rank in ranges:
            if groups and start < groups[-1][1]:
                group = groups[-1]
                group[1] = max(group[1], end)
                if rank is not None and (group[2] < 0 or rank < group[2]):
                    group[2] = rank
            else:
                groups.append([start, end, -1 if rank is None else rank])
        # every group holds a winner (an extra candidate overlaps one), so its rank is set
        return [(start, end, found[rank][2]) for start, end, rank in groups]

    def split_spans(self, values: Sequence[str]) -> list[list[tuple[int, int, str]]]:
        """Where a secret spread over several of `values` lies in each of them, as `(start, end, secret)`: the values
        of fields side by side, in document order, such as a code typed one digit per box or a card number in four
        boxes of four digits. Each field holds only a part of the secret, which none of them matches alone, but the
        parts read together give it back.

        A secret matches the values joined in order, as typed or formatted (see the module docstring); only a match
        that takes characters of the secret from at least two values counts, and only for a secret matched also
        formatted (`MIN_FORMATTED_SECRET_LENGTH` characters, its symbols counted when it has fewer letters and
        digits): a shorter one would match parts of unrelated fields side by side too often. The match must also start and end at the edge of a field or of a word: an expiry
        `12/28` is not in `Apt 12` followed by the ZIP code `28202`. A secret inside a single value is left to
        `contains_secret` and `replace`."""
        found: list[list[tuple[int, int, str]]] = [[] for _ in values]
        if len(values) < 2:
            return found
        long_enough = {secret for secret, formatted in zip(self.secrets, self._formatted) if formatted is not None}
        if not long_enough:
            return found
        joined = "".join(values)
        starts: list[int] = []
        offset = 0
        for value in values:
            starts.append(offset)
            offset += len(value)
        edges = {*starts, len(joined)}

        def keep(start: int, end: int, secret: str) -> bool:
            # a match inside one value is a whole secret there: it competes with the split ones, so a split secret
            # overlapping it never replaces a part of it that its own masking would then miss
            if bisect_right(starts, start) == bisect_right(starts, end - 1):
                return True
            return (
                secret in long_enough
                and (start in edges or not joined[start - 1].isalnum())
                and (end in edges or not joined[end].isalnum())
            )

        # A range over several values holds a split match kept above (matches inside one value never reach another):
        # all of it is masked, with the placeholder of the widest secret in it
        for start, end, secret in self._spans(joined, keep):
            parts: list[tuple[int, int, int]] = []
            # only the values the match covers, from the last one starting at or before it
            index = bisect_right(starts, start) - 1
            while index < len(values) and starts[index] < end:
                value_start = starts[index]
                part_start, part_end = max(start, value_start), min(end, value_start + len(values[index]))
                if part_start < part_end and holds_content(joined[part_start:part_end]):
                    parts.append((index, part_start - value_start, part_end - value_start))
                index += 1
            if len(parts) >= 2:
                for index, part_start, part_end in parts:
                    found[index].append((part_start, part_end, secret))
        return found

    def split_indices(self, values: Sequence[str]) -> set[int]:
        """The indices of `values` that hold a part of a secret spread over several of them (see `split_spans`)."""
        return {index for index, spans in enumerate(self.split_spans(values)) if spans}

    def spans(self, text: str) -> list[tuple[int, int]]:
        """Where `replace` replaces a secret in `text`: the start and end of each occurrence, in order."""
        return sorted((start, end) for start, end, _secret in self._spans(text))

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
