"""Find vault secrets in text the page shows, also when the page reformatted them.

Pages often reformat what was typed into a field: a card number `4111111111111111` is shown as
`4111 1111 1111 1111`, `4111-1111-1111-1111` or `4111/1111/1111/1111`, an expiry `12/28` as `1228`, and some
pages convert digits to full width or insert invisible characters. Screenshot masking and the masking of element
states both use `SecretMatcher`, so a secret is hidden the same way in both.

A secret matches its exact text, and every text with the same letters and digits in the same order (its
skeleton), compared after Unicode compatibility normalization (full-width `４` is `4`, any decimal digit is its
ASCII digit, `ﬃ` is `ffi`, accents and other combining marks are dropped) and case folding (`ABC` is `abc`, `ß` is
`ss`: pages change the case of what was typed too, an uppercased name or `text-transform`). Between two of those
characters the text can hold up to `MAX_SEPARATOR_GAP` other visible characters (a run of whitespace counts once),
and any number of characters that render as nothing: every Unicode default-ignorable code point, whatever its
category (zero-width spaces, joiners, soft hyphens, direction marks, the Hangul fillers, variation selectors, tags),
and control characters other than whitespace.
The blank braille pattern, which renders as blank space, is whitespace. Neither is a letter at the edge of a word. A secret
with fewer than `MIN_FORMATTED_SECRET_LENGTH` letters and digits keeps its other symbols in its skeleton (only
whitespace, dots and dashes are separators then), and one still shorter than that matches only exactly, in its own
letter case: a short run of characters matches ordinary text too often. A secret with a longer run of separators
than the text may hold (`alpha----omega`) matches its exact text in any letter case.

The text is normalized with `str.translate`, and secrets are found with regular expressions over it. Most
characters become exactly one character, so a position in the normalized text is the same position in the page's
text; only a text with a character that expands (a ligature, a Hangul syllable, `ß`) keeps a map back to its positions.
"""

import html
import re
import unicodedata
from array import array
from bisect import bisect_left, bisect_right
from collections.abc import Callable, Iterable, Iterator, Mapping, Sequence
from functools import cached_property, lru_cache
from typing import NamedTuple, TypeAlias, TypeVar
from urllib.parse import quote, quote_plus

# the most visible separators allowed between two characters of a secret (e.g. " - " between card number groups)
MAX_SEPARATOR_GAP = 3
# the shortest secret skeleton also matched in its formatted spellings
MIN_FORMATTED_SECRET_LENGTH = 4
# the most ways of reading one secret over fields with other fields left out between its parts, before the fields
# on all of them are masked whole
MAX_SPLIT_PATHS = 64
# the most steps spent looking for those ways, before the fields on any of them are masked whole: a page can hold
# many fields that each fit a piece of a secret
MAX_SPLIT_STEPS = 20_000
# the fewest letters and digits of a secret matched formatted in text the page shows on its own
# (`SecretMatcher.replace_shown`): a shorter one (an expiry `12/28`, a PIN) matches the page's own numbers too often
# (`$12, $28`)
MIN_SHOWN_FORMATTED_LENGTH = 6

# what a character that is not content becomes in the normalized text
_IGNORED = "\x00"  # an invisible format character or a combining mark: neither content nor a separator
_SEPARATOR = "\x01"  # a visible separator other than whitespace
_SPACE = " "
_NOT_CONTENT = frozenset((_IGNORED, _SEPARATOR, _SPACE))
# separators of a skeleton that keeps symbols, besides whitespace
_SYMBOL_SEPARATORS = frozenset(".-")
# between two characters of a secret: invisible characters, and up to MAX_SEPARATOR_GAP separators or whitespace runs
_GAP = rf"\x00*+(?:(?> [ \x00]*+|\x01\x00*+)){{0,{MAX_SEPARATOR_GAP}}}"

# Unicode's default-ignorable code points (`Default_Ignorable_Code_Point` in DerivedCoreProperties.txt), as inclusive
# ranges: they render as nothing (the Hangul fillers as blank space), whatever their general category. The Hangul
# fillers are letters (`Lo`), the variation selectors marks, some of these code points are not assigned yet: a page
# can put any of them between the characters of a secret.
_DEFAULT_IGNORABLE = (
    (0x00AD, 0x00AD),
    (0x034F, 0x034F),
    (0x061C, 0x061C),
    (0x115F, 0x1160),
    (0x17B4, 0x17B5),
    (0x180B, 0x180F),
    (0x200B, 0x200F),
    (0x202A, 0x202E),
    (0x2060, 0x206F),
    (0x3164, 0x3164),
    (0xFE00, 0xFE0F),
    (0xFEFF, 0xFEFF),
    (0xFFA0, 0xFFA0),
    (0xFFF0, 0xFFF8),
    (0x1BCA0, 0x1BCA3),
    (0x1D173, 0x1D17A),
    (0xE0000, 0xE0FFF),
)
_DEFAULT_IGNORABLE_STARTS = tuple(start for start, _end in _DEFAULT_IGNORABLE)
# characters that render as blank space though they are not whitespace (`str.isspace`)
_BLANK = frozenset("\u2800")  # BRAILLE PATTERN BLANK


def _is_default_ignorable(char: str) -> bool:
    code = ord(char)
    index = bisect_left(_DEFAULT_IGNORABLE_STARTS, code + 1) - 1
    return index >= 0 and code <= _DEFAULT_IGNORABLE[index][1]


def _is_invisible(char: str) -> bool:
    """Whether `char` renders as nothing of its own: a format or control character (whitespace aside, which
    `_is_blank` reads first), a combining mark or a default-ignorable code point (see `_DEFAULT_IGNORABLE`)."""
    return unicodedata.category(char) in ("Cf", "Cc") or _is_mark(char) or _is_default_ignorable(char)


def _is_blank(char: str) -> bool:
    """Whether `char` renders as blank space: whitespace, or a character drawn as a blank (`_BLANK`)."""
    return char.isspace() or char in _BLANK


def _is_word_char(char: str) -> bool:
    """Whether `char` is a letter or digit that joins a word: not one that renders as nothing or as blank space (a
    Hangul filler is a letter, `Lo`)."""
    return char.isalnum() and not _is_default_ignorable(char)


def _is_content(char: str, keep_symbols: bool = True) -> bool:
    """Whether `char` is a letter, a digit or (with `keep_symbols`) a symbol a secret can hold: not a separator,
    whitespace or an invisible character."""
    return any(part not in _NOT_CONTENT for part in _normalize_char(char, keep_symbols))


def holds_content(text: str, keep_symbols: bool = True) -> bool:
    """Whether `text` has a character a secret can hold, not only separators, whitespace or invisible characters
    (symbols are separators without `keep_symbols`)."""
    return any(_is_content(char, keep_symbols) for char in text)


def encoded_spellings(secret: str) -> tuple[str, ...]:
    """The spellings of `secret`, other than its own, that a page or a converter writes it in without reformatting it:
    HTML-escaped, and URL-quoted in a link (`real_user%40x.org`), as Python's `quote` and `quote_plus`, JavaScript's
    `encodeURIComponent` and `encodeURI` (they leave more characters as they are) and a browser's form encoding
    (`URLSearchParams`, a submitted form: `~` quoted too) write it, also once HTML-escaped (`alpha%26amp%3Bbeta`)."""
    escaped = html.escape(secret)
    spellings = (escaped, *_url_quoted(secret), *_url_quoted(escaped))
    return tuple(dict.fromkeys(spelling for spelling in spellings if spelling != secret))


def _url_quoted(value: str) -> tuple[str, ...]:
    """`value` URL-quoted in each way `encoded_spellings` names."""
    return (
        quote(value, safe=""),
        quote_plus(value),
        quote(value, safe="!'()*"),
        quote(value, safe=";/?:@&=+$,#!'()*"),
        quote_plus(value, safe="*").replace("~", "%7E"),
    )


# how many layers of encoding `decoded_views` takes off (a link inside a return link inside a JSON string is three)
MAX_DECODE_LAYERS = 8

# one escape a page, a browser or a serializer writes a character in: a run of URL percent escapes (UTF-8 bytes) and
# JavaScript's `escape()` (`%u0040`), an HTML character reference (hex, decimal or named, with or without its `;`), a
# JSON or JavaScript string escape (`\u0040`, `\u{40}`, `\x40`, `\n`) and a backslash before punctuation (markdown,
# JSON's `\/`, a string escaped twice: `\\u0040`)
_ESCAPE = (
    r"(?P<percent>(?:%[0-9A-Fa-f]{2})+)"
    r"|%[uU](?P<percent_u>[0-9A-Fa-f]{4})"
    r"|(?P<reference>&#[xX][0-9A-Fa-f]{1,8};?|&#[0-9]{1,10};?|&[A-Za-z][A-Za-z0-9]{0,31};?)"
    r"|\\u\{(?P<code_point>[0-9A-Fa-f]{1,8})\}"
    r"|\\u(?P<unit>[0-9A-Fa-f]{4})(?:\\u(?P<low>[Dd][C-Fc-f][0-9A-Fa-f]{2}))?"
    r"|\\x(?P<byte>[0-9A-Fa-f]{2})"
    r"|\\(?P<punctuation>[!-/:-@\[-`{-~])"
    r"|\\(?P<control>[nrtbf])"
)
# what a JSON or JavaScript control escape stands for
_CONTROLS = {"n": "\n", "r": "\r", "t": "\t", "b": "\b", "f": "\f"}
_ESCAPES = re.compile(_ESCAPE)
# with a browser's form encoding too: `+` is a space (`URLSearchParams`, a submitted form)
_FORM_ESCAPES = re.compile(_ESCAPE + r"|(?P<plus>\+)")
_MAY_BE_ESCAPED = frozenset("%&\\")

# markdown syntax that renders as nothing between two characters of the page's text: emphasis, strong, strikethrough
# and code delimiters (`**4****1**` for one `<b>` per digit), a link's or image's brackets with its destination and
# title (`[4](/a "t")[1](/b)`), and an inline HTML tag a converter kept (`<sup>4</sup>`). A backslash escape is the
# page's own character, never syntax. Each form stops at what cannot be part of it, possessively: a `](` that never
# closes scans only to the end of its line once
# (an underscore inside a word is the page's own, as CommonMark reads it: `user_id`)
_PARENTHESES = r"\((?:[^()\s\\]|\\\S|\((?:[^()\s\\]|\\\S)*+\))*+\)"
_MARKUP = re.compile(
    "|".join(
        [
            r"(?P<escape>\\[!-/:-@\[-`{-~])",
            r"(?P<emphasis>[*~`]++|(?<!\w)_++|(?<!_)_++(?!\w))",
            r"(?P<link_opening>!?\[)",
            r"(?P<tag_opening><[A-Za-z][A-Za-z0-9-]*+(?:\s[^<>\n]*+)?/?>)",
            r"(?P<link_closing>\]\((?:<[^<>\n]*+>|(?:[^()\s\\]|\\\S|"
            + _PARENTHESES
            + r")*+)"
            + r"(?:\s++(?:\"(?:[^\"\\\n]|\\.)*+\"|'(?:[^'\\\n]|\\.)*+'|\((?:[^()\\\n]|\\.)*+\)))?\s*+\)|\])",
            r"(?P<tag_closing></[A-Za-z][A-Za-z0-9-]*+\s*+>)",
        ]
    )
)


# the bytes that start a UTF-8 character: (its length, the lowest and highest such byte)
_UTF8_LEADS = ((1, 0x00, 0x7F), (2, 0xC2, 0xDF), (3, 0xE0, 0xEF), (4, 0xF0, 0xF4))


_Item = TypeVar("_Item")
# a position in a text, as `DecodedView` maps them: 4 bytes (a page's text is far shorter than 2**31 characters)
_POSITION = "i"


class DecodedView(NamedTuple):
    """A text read with some of its layers of encoding or markup taken off: `text`, and for each of its characters
    the range of the original text it was decoded from (`starts[i]` to `ends[i]`)."""

    text: str
    starts: "array[int]"
    ends: "array[int]"

    def original(self, start: int, end: int) -> tuple[int, int]:
        """The range of the original text that `text[start:end]` (not empty) was decoded from: all of it, whatever
        escapes or markup lie between its characters."""
        return self.starts[start], self.ends[end - 1]


def _identity_view(text: str) -> DecodedView:
    return DecodedView(text, array(_POSITION, range(len(text))), array(_POSITION, range(1, len(text) + 1)))


# what one match of an escape or of markup stands for: pieces of text, each with the part of the match (from its start)
# it was decoded from; None when the match stands for nothing and is kept as it is
_Decoded: TypeAlias = "list[tuple[str, int, int]] | None"


def _rewrite(view: DecodedView, pattern: re.Pattern[str], decode: Callable[[re.Match[str]], _Decoded]) -> DecodedView:
    """`view` with each match of `pattern` replaced by what `decode` returns for it, every character of a piece mapped
    to the whole of what that part of the match was decoded from."""
    parts: list[str] = []
    starts, ends = array(_POSITION), array(_POSITION)
    last = 0
    for match in pattern.finditer(view.text):
        pieces = decode(match)
        if pieces is None:
            continue
        start = match.start()
        parts.append(view.text[last:start])
        starts.extend(view.starts[last:start])
        ends.extend(view.ends[last:start])
        for piece, piece_start, piece_end in pieces:
            parts.append(piece)
            starts.extend([view.starts[start + piece_start]] * len(piece))
            ends.extend([view.ends[start + piece_end - 1]] * len(piece))
        last = match.end()
    if not parts:
        return view
    parts.append(view.text[last:])
    starts.extend(view.starts[last:])
    ends.extend(view.ends[last:])
    return DecodedView("".join(parts), starts, ends)


def _code_point(code: int) -> str | None:
    if 0 < code <= 0x10FFFF and not 0xD800 <= code <= 0xDFFF:
        return chr(code)
    return None


def _percent_decoded(escapes: str) -> list[tuple[str, int, int]] | None:
    """A run of percent escapes (`%72%C3%A9`) decoded as UTF-8, each character from its own escapes; a byte that starts
    no valid character is left as its escape. None when none is decoded."""
    data = bytes.fromhex(escapes.replace("%", ""))
    pieces: list[tuple[str, int, int]] = []
    decoded = False
    index = 0
    while index < len(data):
        lead = data[index]
        size = next((size for size, low, high in _UTF8_LEADS if low <= lead <= high), 0)
        try:
            if size:
                pieces.append((data[index : index + size].decode("utf-8"), 3 * index, 3 * (index + size)))
                decoded = True
        except UnicodeDecodeError:
            size = 0
        if not size:
            pieces.append((escapes[3 * index : 3 * index + 3], 3 * index, 3 * index + 3))
            size = 1
        index += size
    return pieces if decoded else None


def _decode_escape(match: re.Match[str]) -> _Decoded:
    """What one escape (`_ESCAPE`) stands for, or None when it stands for nothing (an unknown entity, an invalid code
    point)."""
    if (escapes := match["percent"]) is not None:
        return _percent_decoded(escapes)
    whole = len(match[0])
    decoded: str | None
    if (reference := match["reference"]) is not None:
        numeric = reference.startswith("&#")
        decoded = html.unescape(reference + ";" if numeric and not reference.endswith(";") else reference)
        if decoded == reference or "\ufffd" in decoded:
            return None
        # a named reference without its `;` decodes only its longest known start (`&copytext;` is `©text;`): the
        # rest stays the page's own characters
        kept = 0
        while kept < min(len(decoded), len(reference)) - 1 and decoded[-1 - kept] == reference[-1 - kept]:
            kept += 1
        if kept and not numeric:
            head = len(reference) - kept
            return [
                (decoded[:-kept], 0, head),
                *((char, head + i, head + i + 1) for i, char in enumerate(reference[head:])),
            ]
    elif (unit := match["unit"]) is not None:
        high, low = int(unit, 16), match["low"]
        if low is None:
            decoded = _code_point(high)
        elif 0xD800 <= high <= 0xDBFF:
            decoded = chr(0x10000 + (high - 0xD800) * 0x400 + int(low, 16) - 0xDC00)
        else:
            first, second = _code_point(high), _code_point(int(low, 16))
            return None if first is None or second is None else [(first, 0, 6), (second, 6, 12)]
    elif (punctuation := match["punctuation"]) is not None:
        decoded = punctuation
    elif (control := match["control"]) is not None:
        decoded = _CONTROLS[control]
    elif match.lastgroup == "plus":
        decoded = " "
    else:
        digits = match["percent_u"] or match["code_point"] or match["byte"]
        decoded = _code_point(int(digits, 16))
    return None if decoded is None else [(decoded, 0, whole)]


def _strip_markup(view: DecodedView) -> DecodedView:
    return _rewrite(view, _MARKUP, lambda match: None if match["escape"] is not None else [])


def _layers(view: DecodedView, form: bool) -> Iterator[DecodedView]:
    """`view` with one more layer of escapes taken off each time, up to `MAX_DECODE_LAYERS` (`%2540` is `%40`, then
    `@`), as long as a pass still changes it: every layer, since a secret can itself hold what looks like an escape
    (`p%40ss` shown as `p%2540ss` in a link). Built one at a time, so only the last one is kept."""
    pattern = _FORM_ESCAPES if form else _ESCAPES
    for _layer in range(MAX_DECODE_LAYERS):
        if not _MAY_BE_ESCAPED.intersection(view.text) and not (form and "+" in view.text):
            return
        decoded = _rewrite(view, pattern, _decode_escape)
        if decoded is view:
            return
        view = decoded
        yield view


def decoded_layers(text: str, *, form: bool = False) -> Iterator[DecodedView]:
    """`text` with one more layer of escapes taken off each time (`decoded_views`, without markup; with `form`, `+`
    read as a space too), built one at a time: none when it holds no escape. For a line of the page matched together
    with others, layer by layer."""
    if _MAY_BE_ESCAPED.intersection(text) or (form and "+" in text):
        yield from _layers(_identity_view(text), form=form)


def decoded_views(text: str, *, markup: bool = False) -> Iterator[DecodedView]:
    """The ways a page, a browser or a converter can have written a secret into `text` other than as it is: with every
    layer of URL percent escapes, HTML character references and JSON or JavaScript string escapes taken off, in any
    order and letter case (`real_user%2540example.com`, `real_user&#x40;example.com`, `real_user\\u0040example.com`),
    once also with `+` read as a space (form encoding); with `markup`, `text` being markdown, also with the syntax
    that renders as nothing taken out first (`**4****1****1**`, `[4](/a)[1](/b)`). Only views that differ from `text`
    and from each other, each mapping its characters back to `text` (`DecodedView.original`). They are built one at a
    time, as they are read: a page's text holds at most a few of them in memory at once, whatever its layers."""
    escaped = bool(_MAY_BE_ESCAPED.intersection(text))
    if not escaped and "+" not in text and not (markup and _MARKUP.search(text)):
        return
    identity = _identity_view(text)
    bases = [identity]
    if markup:
        stripped = _strip_markup(identity)
        if stripped is not identity:
            bases.append(stripped)
    # the views already read, by their text's hash and length: their texts and maps are not kept
    seen = {(hash(text), len(text))}

    def unseen(views: Iterable[DecodedView]) -> Iterator[DecodedView]:
        for view in views:
            key = (hash(view.text), len(view.text))
            if key not in seen:
                seen.add(key)
                yield view

    for base in bases:
        yield from unseen([base])
        plus = "+" in base.text
        for view in unseen(_layers(base, form=False)):
            plus = plus or "+" in view.text
            yield view
        # form encoding when a `+` shows in any layer (`%2B` is a `+`, which a form decodes as a space)
        if plus:
            yield from unseen(_layers(base, form=True))


def decoded_spans(
    text: str, find: Callable[[str], Iterable[tuple[int, int, _Item]]], *, markup: bool = False
) -> list[tuple[int, int, _Item]]:
    """The spans `find` returns (`(start, end, item)`) on each of `decoded_views(text)`, as ranges of `text`: a span
    covers all the escapes and markup its characters were decoded from."""
    spans: list[tuple[int, int, _Item]] = []
    widen: Callable[[int, int], tuple[int, int]] | None = None
    for view in decoded_views(text, markup=markup):
        if markup and widen is None:
            widen = _markup_widener(text)
        for start, end, item in find(view.text):
            if end > start:
                original = view.original(start, end)
                spans.append((*(widen(*original) if widen else original), item))
    return spans


def _markup_widener(text: str) -> Callable[[int, int], tuple[int, int]]:
    """For markdown `text`: a range widened over the syntax right after or before it that closes or opens what the
    range leaves open, so that masking it leaves no half of a link, tag or emphasis behind (`1234[56](/a)[78](/b)` is
    masked whole, not up to `](/b)`). Links and tags are counted apart (openings minus closings inside the range), and
    an odd number of emphasis runs inside it takes the run right after it (else before it). A range with its syntax
    balanced (`[abcdef keep](/url)`, `**Keep**abc`) is left as it is."""
    kinds = ("link", "tag", "emphasis")
    # by kind: where each of its tokens starts, the running count before each (+1 an opening, -1 a closing, +1 any
    # emphasis run), and the tokens by where they end (openings) and start (closings)
    starts: dict[str, list[int]] = {kind: [] for kind in kinds}
    counts: dict[str, list[int]] = {kind: [0] for kind in kinds}
    openings: dict[str, dict[int, int]] = {kind: {} for kind in kinds}
    closings: dict[str, dict[int, int]] = {kind: {} for kind in kinds}
    for match in _MARKUP.finditer(text):
        group = match.lastgroup
        if group is None or group == "escape":
            continue
        kind, _, side = group.partition("_")
        step = -1 if side == "closing" else 1
        starts[kind].append(match.start())
        counts[kind].append(counts[kind][-1] + step)
        if side != "closing":
            openings[kind][match.end()] = match.start()
        if side != "opening":
            closings[kind][match.start()] = match.end()

    def inside(kind: str, start: int, end: int) -> int:
        return counts[kind][bisect_left(starts[kind], end)] - counts[kind][bisect_left(starts[kind], start)]

    def widen(start: int, end: int) -> tuple[int, int]:
        for kind in ("link", "tag"):
            depth = inside(kind, start, end)
            while depth > 0 and end in closings[kind]:
                end, depth = closings[kind][end], depth - 1
            while depth < 0 and start in openings[kind]:
                start, depth = openings[kind][start], depth + 1
        if inside("emphasis", start, end) % 2:
            if end in closings["emphasis"]:
                end = closings["emphasis"][end]
            elif start in openings["emphasis"]:
                start = openings["emphasis"][start]
        return start, end

    return widen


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


def shown_formatted(secret: str) -> bool:
    """Whether `secret` is matched in its formatted spellings in text the page shows on its own
    (`SecretMatcher.replace_shown`): from `MIN_SHOWN_FORMATTED_LENGTH` letters and digits."""
    formatted = _formatted(secret)
    return formatted is not None and _shown_formatted(formatted)


def _shown_formatted(formatted: "_Formatted") -> bool:
    # a skeleton that keeps symbols has fewer than `MIN_FORMATTED_SECRET_LENGTH` letters and digits
    return not formatted.keep_symbols and len(formatted.skeleton) >= MIN_SHOWN_FORMATTED_LENGTH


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


def _fold_case(char: str) -> str:
    """`char`, a letter, case-folded (`A` is `a`, `ß` and `ẞ` are `ss`, `Σ` and `ς` are `σ`), with the combining
    marks folding can add dropped as the normalized text drops them: at least one character."""
    folded = "".join(part for part in unicodedata.normalize("NFKD", char.casefold()) if not _is_invisible(part))
    return folded or char


@lru_cache(maxsize=4096)
def _normalize_char(char: str, keep_symbols: bool, fold: bool = True) -> str:
    """What `char` becomes in the normalized text: at least one character. With `fold`, each letter its compatibility
    decomposition leaves is case-folded (`㎒` is `mhz`). Folding comes after the decomposition drops the marks, and
    changes only letters: a text that matches unfolded still matches (a combining iota subscript stays dropped; were
    `char` folded first, it would become the letter `ι`)."""
    if _is_blank(char):
        return _SPACE
    if _is_invisible(char):
        return _IGNORED
    out: list[str] = []
    for part in unicodedata.normalize("NFKD", char):
        if _is_invisible(part):
            continue
        if _is_blank(part):
            mapped = _SPACE
        elif part.isalnum():
            digit = unicodedata.decimal(part, None)
            mapped = str(digit) if digit is not None else _fold_case(part) if fold else part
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

    def __init__(self, original: str, normalize_char: Callable[[str], str]) -> None:
        self._original: str = original
        self._table: dict[int, str] = {ord(char): normalize_char(char) for char in set(original)}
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


def _normalize(text: str, keep_symbols: bool, fold: bool = True) -> _Normalized:
    return _Normalized(text, lambda char: _normalize_char(char, keep_symbols, fold))


@lru_cache(maxsize=4096)
def _fold_exact_char(char: str) -> str:
    """What `char` becomes in an exact spelling compared in any letter case: a letter case-folded (as `_fold_case`
    folds it), any other character as it is."""
    return _fold_case(char) if char.isalpha() else char


def _fold_exact(text: str) -> _Normalized:
    """`text` with its letters case-folded and every other character kept: an exact spelling in any letter case."""
    return _Normalized(text, _fold_exact_char)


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
        # whether the secret is long enough is counted before case folding: `aßb` has three characters, though
        # folded it spells `assb`
        if len(_content(_normalize(secret, keep_symbols, fold=False).text)) < MIN_FORMATTED_SECRET_LENGTH:
            continue
        normalized = _normalize(secret, keep_symbols)
        content = _content(normalized.text)
        if content:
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


def _merge_spans(spans: list[tuple[int, int, str]]) -> list[tuple[int, int, str]]:
    """`spans` of one value without overlaps: overlapping ones become one, with the secret of the widest of them."""
    merged: list[tuple[int, int, str]] = []
    widest: list[int] = []
    for start, end, secret in sorted(set(spans)):
        if merged and start < merged[-1][1]:
            last_start, last_end, last_secret = merged[-1]
            if end - start > widest[-1]:
                last_secret, widest[-1] = secret, end - start
            merged[-1] = (last_start, max(last_end, end), last_secret)
        else:
            merged.append((start, end, secret))
            widest.append(end - start)
    return merged


class _Piece(NamedTuple):
    """How one field can hold a piece of a skeleton split over several fields, as bit sets over positions in it."""

    # the field's index
    field: int
    # bit `k`: the field ends with the skeleton's first `k` characters
    starts: int
    # bit `m`: the field, all of it, holds the skeleton's characters from position `m` on, to `m + size` (short of
    # its end)
    middles: int
    # how many characters the field holds
    size: int
    # bit `m`: the field starts with the skeleton's characters from position `m` on
    ends: int


class _FieldChars(NamedTuple):
    """The characters a secret can hold in a field's value, and where a word may start or end around them."""

    content: str
    # `[i]`: a match may start at the field's `i`-th character (no letter or digit before it in the value)
    word_starts: bytes
    # `[i]`: a match may end after the field's `i`-th character (no letter or digit after it in the value)
    word_ends: bytes


def _field_chars(value: str, keep_symbols: bool) -> _FieldChars:
    """`value`'s characters a secret can hold, and where a match may start or end around them: read in `value`
    itself, as `split_spans` reads a match's edges (a character normalized into several, `㌀` into letters, is not a
    letter or digit there), past the combining marks after a character, which belong to it."""
    shown = _normalize(value, keep_symbols)
    content: list[str] = []
    word_starts, word_ends = bytearray(), bytearray()
    for position, char in enumerate(shown.text):
        if char in _NOT_CONTENT:
            continue
        start = shown.start(position)
        word_starts.append(start == 0 or not _is_word_char(value[start - 1]))
        end = shown.end(position + 1)
        while end < len(value) and _is_mark(value[end]):
            end += 1
        word_ends.append(end == len(value) or not _is_word_char(value[end]))
        content.append(char)
    return _FieldChars("".join(content), bytes(word_starts), bytes(word_ends))


def _piece_bits(chars: _FieldChars, skeleton: str, positions: Mapping[str, list[int]]) -> tuple[int, int, int] | None:
    """`_Piece`'s `starts`, `middles` and `ends` for a field's characters, or None when it holds no piece of
    `skeleton` (`positions`: where each character is in it)."""
    content, word_starts, word_ends = chars
    if not content:
        return None
    length, size = len(skeleton), len(content)
    starts = 0
    # the skeleton's first `k` characters end with the field's last one: `k - 1` holds it
    for position in positions.get(content[-1], ()):
        k = position + 1
        if k > size or k >= length:
            break
        if word_starts[size - k] and content.endswith(skeleton[:k]):
            starts |= 1 << k
    middles = 0
    if size < length - 1:
        m = skeleton.find(content, 1)
        while m > 0 and m + size < length:
            middles |= 1 << m
            m = skeleton.find(content, m + 1)
    ends = 0
    # the rest of the skeleton from `m` starts with the field's first character, and is no longer than it
    first = positions.get(content[0], [])
    for position in first[bisect_right(first, max(0, length - size - 1)) :]:
        if word_ends[length - position - 1] and content.startswith(skeleton[position:]):
            ends |= 1 << position
    return (starts, middles, ends) if starts or middles or ends else None


def _skeleton_pieces(fields: Sequence[_FieldChars], skeleton: str) -> list[_Piece]:
    """The fields (their characters, `fields`) that can hold a piece of `skeleton` split over several fields, in
    order. A piece that starts the skeleton must start a word, one that ends it must end a word, as `split_spans`
    requires of a match. Each distinct field is compared once, and only at the skeleton positions holding its first
    or last character."""
    positions: dict[str, list[int]] = {}
    for position, char in enumerate(skeleton):
        positions.setdefault(char, []).append(position)
    pieces: list[_Piece] = []
    # pages repeat fields (thousands of one-digit boxes): each distinct one is compared once
    seen: dict[_FieldChars, tuple[int, int, int] | None] = {}
    for index, chars in enumerate(fields):
        if chars not in seen:
            seen[chars] = _piece_bits(chars, skeleton, positions)
        bits = seen[chars]
        if bits is not None:
            starts, middles, ends = bits
            pieces.append(_Piece(index, starts, middles, len(chars.content), ends))
    return pieces


# the fields of a path being read, the last first: `(field, (field before it, ...))`
_PathLink: TypeAlias = "tuple[int, _PathLink] | None"


def _finishes(pieces: Sequence[_Piece]) -> list[int]:
    """`[p]`: bit `m` set when the pieces from `p` on can hold the rest of the skeleton from its position `m`,
    leaving fields out (one more entry, empty, after the last piece)."""
    finish = [0] * (len(pieces) + 1)
    for p in range(len(pieces) - 1, -1, -1):
        after = finish[p + 1]
        piece = pieces[p]
        finish[p] = after | piece.ends | (after >> piece.size & piece.middles)
    return finish


def _skeleton_paths(
    fields: Sequence[_FieldChars], skeleton: str, shown: Sequence[bool]
) -> list[tuple[int, ...]] | None:
    """The ways of reading `skeleton` over several of the fields' characters (`fields`) that leave out a field with
    a value (`shown`) between the first and the last (see `SecretMatcher._split_paths`), or None when there are more
    than `MAX_SPLIT_PATHS`, or finding them takes more than `MAX_SPLIT_STEPS` steps."""
    pieces = _skeleton_pieces(fields, skeleton)
    finish = _finishes(pieces)
    # how many fields with a value come before each field: a path leaves one out when it spans more of them (a
    # field of separators only breaks the joined values up too)
    holding = [0]
    for value_shown in shown:
        holding.append(holding[-1] + value_shown)
    paths: list[tuple[int, ...]] = []
    steps = 0
    # depth-first, with an explicit stack: a path is as long as the secret (`_PathLink`, built into a tuple once
    # complete)
    for p, piece in enumerate(pieces):
        starts = piece.starts
        while starts:
            k = starts.bit_length() - 1
            starts ^= 1 << k
            stack: list[tuple[_PathLink, int, int]] = [((piece.field, None), p + 1, k)]
            while stack:
                link, start, m = stack.pop()
                if not finish[start] >> m & 1:
                    continue
                for q in range(start, len(pieces)):
                    steps += 1
                    if steps > MAX_SPLIT_STEPS:
                        return None
                    nxt = pieces[q]
                    if nxt.ends >> m & 1:
                        path: list[int] = [nxt.field]
                        node = link
                        while node is not None:
                            path.append(node[0])
                            node = node[1]
                        path.reverse()
                        # a path leaving no field with a value out is read with every value joined
                        if holding[nxt.field + 1] - holding[path[0]] > len(path):
                            if len(paths) == MAX_SPLIT_PATHS:
                                return None
                            paths.append(tuple(path))
                    if nxt.middles >> m & 1:
                        stack.append(((nxt.field, link), q + 1, m + nxt.size))
    return paths


def _skeleton_path_fields(fields: Sequence[_FieldChars], skeleton: str) -> set[int]:
    """The fields on any way of reading `skeleton` over several of the fields' characters (`fields`), leaving
    fields out."""
    pieces = _skeleton_pieces(fields, skeleton)
    finish = _finishes(pieces)
    on_path: set[int] = set()
    # bit `m`: the pieces before this one can hold the skeleton's first `m` characters, leaving fields out
    reached = 0
    for p, piece in enumerate(pieces):
        after = finish[p + 1]
        through = reached & piece.middles
        if piece.starts & after or piece.ends & reached or through & (after >> piece.size):
            on_path.add(piece.field)
        reached |= piece.starts | through << piece.size
    return on_path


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
        # (secret, its exact spelling case-folded) for each secret also matched formatted whose formatted spellings do
        # not hold its own (more than `MAX_SEPARATOR_GAP` separators in a row, `alpha----omega`): only an exact match
        # finds it, and a page can show it in another letter case
        self._folded_exact: tuple[tuple[str, str], ...] = tuple(
            (secret, _fold_exact(secret).text)
            for secret, formatted in zip(self.secrets, self._formatted)
            if formatted is not None
            and formatted.pattern.search(_normalize(secret, formatted.keep_symbols).text) is None
        )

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

    def _folded_exact_matches(self, text: str) -> Iterator[tuple[str, int, int]]:
        """Each exact spelling in another letter case of a secret only an exact match finds (see `_folded_exact`), as
        `(secret, start, end)` in `text`, overlapping ones included."""
        if not self._folded_exact:
            return
        shown = _fold_exact(text)
        for secret, folded in self._folded_exact:
            for start in _occurrences(shown.text, folded):
                yield secret, shown.start(start), shown.end(start + len(folded))

    def contains_secret(self, text: str) -> bool:
        """Whether `text` holds a secret, as typed or formatted."""
        if any(secret in text for secret in self.secrets):
            return True
        if next(self._folded_exact_matches(text), None) is not None:
            return True
        return next(self._formatted_matches(text), None) is not None

    def _spans(self, text: str, keep: Callable[[int, int, str], bool] | None = None) -> list[tuple[int, int, str]]:
        """Where secrets are in `text`: non-overlapping `(start, end, secret)`, of the matches `keep(start, end, secret)`
        keeps (all by default).

        Every match is a candidate, overlapping ones included. Of overlapping candidates, the one covering the most
        text wins (a card number over the PIN it contains), then an exact spelling over a formatted one (a username
        typed exactly over the password whose skeleton it is), then an exact spelling as typed over one in another
        letter case (`Straße----2024` typed over the secret `STRASSE----2024`), then the longer secret."""
        # (start, end, formatted, folded: an exact spelling in another letter case, priority, secret, where a formatted
        # spelling matched the secret's own leading and trailing symbols)
        candidates: list[tuple[int, int, bool, bool, int, str, tuple[tuple[int, int], ...]]] = []
        priority = {secret: index for index, secret in enumerate(self.secrets)}

        def candidate(
            start: int,
            end: int,
            secret: str,
            formatted: bool,
            literal: tuple[tuple[int, int], ...] = (),
            folded: bool = False,
        ) -> None:
            # a combining mark after the last character belongs to it
            while end < len(text) and _is_mark(text[end]):
                end += 1
            if keep is not None and not keep(start, end, secret):
                return
            candidates.append((start, end, formatted, folded, priority[secret], secret, literal))

        for secret in self.secrets:
            for start in _occurrences(text, secret):
                candidate(start, start + len(secret), secret, formatted=False)
        for secret, start, end in self._folded_exact_matches(text):
            candidate(start, end, secret, formatted=False, folded=True)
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
        for start, end, formatted_match, _folded, rank, secret, literal in sorted(
            candidates, key=lambda c: (c[0] - c[1], c[2], c[3], c[4], c[0])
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

    def split_spans(self, values: Sequence[str], *, skip: bool = True) -> list[list[tuple[int, int, str]]]:
        """Where a secret spread over several of `values` lies in each of them, as `(start, end, secret)`: the values
        of fields in document order, such as a code typed one digit per box or a card number in four boxes of four
        digits. Each field holds only a part of the secret, which none of them matches alone, but the parts read
        together give it back.

        A secret matches the values joined in order, as typed or formatted (see the module docstring); only a match
        that takes characters of the secret from at least two values counts, and only for a secret matched also
        formatted (`MIN_FORMATTED_SECRET_LENGTH` characters, its symbols counted when it has fewer letters and
        digits): a shorter one would match parts of unrelated fields side by side too often. The match must also
        start and end at the edge of a field or of a word: an expiry `12/28` is not in `Apt 12` followed by the ZIP
        code `28202`. Other fields can lie between the parts (a text field, a checked checkbox, a slider between two
        boxes of a code): the values are also read with them left out (`_split_paths`), unless `skip` is False (text
        the page shows in a row, where any line can lie between two numbers). A secret inside a single value is left
        to `contains_secret` and `replace`."""
        found: list[list[tuple[int, int, str]]] = [[] for _ in values]
        if len(values) < 2:
            return found
        long_enough = {secret for secret, formatted in zip(self.secrets, self._formatted) if formatted is not None}
        if not long_enough:
            return found
        paths, wholly = self._split_paths(values) if skip else ([], set[tuple[int, str]]())
        for path in [range(len(values)), *paths]:
            for index, spans in zip(path, self._joined_split_spans([values[index] for index in path], long_enough)):
                found[index].extend(spans)
        for index, secret in wholly:
            found[index].append((0, len(values[index]), secret))
        return [_merge_spans(spans) for spans in found]

    def _split_paths(self, values: Sequence[str]) -> tuple[list[tuple[int, ...]], set[tuple[int, str]]]:
        """The ways of reading a secret over two of `values` or more with other fields left out between its parts, as
        the indices of the fields read, in order. On such a path the first field ends with the start of the secret,
        each next one holds the next of its characters, all of it, and the last one starts with its end (compared
        without separators; `split_spans` then matches the path's values joined). A path that leaves out no field
        with a value between its first and last field is left out: `split_spans` reads every value joined too.
        When a secret can be read in more than `MAX_SPLIT_PATHS` ways, or finding them takes more than
        `MAX_SPLIT_STEPS` steps, the second item holds `(index, secret)` for every field on one of them instead,
        which is masked whole."""
        paths: list[tuple[int, ...]] = []
        wholly: set[tuple[int, str]] = set()
        fields: dict[bool, list[_FieldChars]] = {}
        shown = [bool(value) for value in values]
        for secret, formatted in zip(self.secrets, self._formatted):
            if formatted is None:
                continue
            if formatted.keep_symbols not in fields:
                fields[formatted.keep_symbols] = [_field_chars(value, formatted.keep_symbols) for value in values]
            secret_paths = _skeleton_paths(fields[formatted.keep_symbols], formatted.skeleton, shown)
            if secret_paths is None:
                wholly.update(
                    (index, secret)
                    for index in _skeleton_path_fields(fields[formatted.keep_symbols], formatted.skeleton)
                )
            else:
                paths.extend(secret_paths)
        return list(dict.fromkeys(paths)), wholly

    def _joined_split_spans(self, values: Sequence[str], long_enough: set[str]) -> list[list[tuple[int, int, str]]]:
        """`split_spans` over `values` joined as they are, side by side."""
        found: list[list[tuple[int, int, str]]] = [[] for _ in values]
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
                and (start in edges or not _is_word_char(joined[start - 1]))
                and (end in edges or not _is_word_char(joined[end]))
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
        return _replace_spans(text, self._spans(text), replacements)

    def replace_shown(self, text: str, replacements: Mapping[str, str]) -> str:
        """`text`, which the page shows on its own (not a value typed into a field), with every secret replaced by
        `replacements[secret]`, as typed or formatted, as a whole word (`shown_spans`)."""
        return _replace_spans(text, self.shown_spans(text), replacements)

    def shown_spans(self, text: str, outside: Sequence[tuple[int, int]] = ()) -> list[tuple[int, int, str]]:
        """Where `replace_shown` replaces a secret in `text`, which the page shows on its own: `(start, end, secret)`,
        as typed or formatted, as a whole word. A page can repeat a secret outside any field (a checkout review showing
        the card number in groups, a link or a title holding it). A match reaching into one of the `outside` ranges (a
        rendered element's markup) is no candidate at all, so it cannot hide a shorter match next to it.

        A secret is replaced only where no letter or digit is right before or after it, and only when it is also
        matched formatted in a field (`MIN_FORMATTED_SECRET_LENGTH` characters, see the module docstring); one with
        fewer than `MIN_SHOWN_FORMATTED_LENGTH` letters and digits only in its exact spelling. A shorter secret, a
        short one reformatted, or one inside a longer word or number (a PIN `8472` in `84721`) would replace the
        page's own words and numbers."""
        # by secret: whether its formatted spellings are replaced too
        shown = {
            secret: _shown_formatted(formatted)
            for secret, formatted in zip(self.secrets, self._formatted)
            if formatted is not None
        }
        if not shown:
            return []

        # the `outside` ranges merged and sorted: a candidate is checked against them with one binary search
        merged: list[list[int]] = []
        for range_start, range_end in sorted(outside):
            if merged and range_start <= merged[-1][1]:
                merged[-1][1] = max(merged[-1][1], range_end)
            else:
                merged.append([range_start, range_end])
        starts = [range_start for range_start, _range_end in merged]

        def reaches_outside(start: int, end: int) -> bool:
            # the last range starting before `end` is the only one that can overlap [start, end)
            index = bisect_right(starts, end - 1) - 1
            return index >= 0 and merged[index][1] > start

        def keep(start: int, end: int, secret: str) -> bool:
            return (
                secret in shown
                and (shown[secret] or text[start:end] == secret)
                and (start == 0 or not _is_word_char(text[start - 1]))
                and (end == len(text) or not _is_word_char(text[end]))
                and not reaches_outside(start, end)
            )

        return self._spans(text, keep)


def replace_spans(text: str, spans: Iterable[tuple[int, int, str]], replacements: Mapping[str, str]) -> str:
    """`text` with each of `spans` (`(start, end, secret)`, from several matches) replaced by `replacements[secret]`;
    overlapping ones become one, with the secret of the widest of them (the longer secret on a tie: a card number
    over the PIN that is one of its groups), so no character of either stays visible."""
    merged: list[tuple[int, int, str]] = []
    # the widest of a group's spans: its width and its secret's length
    widest: list[tuple[int, int]] = []
    for start, end, secret in sorted(set(spans)):
        rank = (end - start, len(secret))
        if merged and start < merged[-1][1]:
            last_start, last_end, last_secret = merged[-1]
            if rank > widest[-1]:
                last_secret, widest[-1] = secret, rank
            merged[-1] = (last_start, max(last_end, end), last_secret)
        else:
            merged.append((start, end, secret))
            widest.append(rank)
    return _replace_spans(text, merged, replacements)


def _replace_spans(text: str, spans: Iterable[tuple[int, int, str]], replacements: Mapping[str, str]) -> str:
    parts: list[str] = []
    last = 0
    for start, end, secret in sorted(spans):
        parts.append(text[last:start])
        parts.append(replacements[secret])
        last = end
    parts.append(text[last:])
    return "".join(parts)
