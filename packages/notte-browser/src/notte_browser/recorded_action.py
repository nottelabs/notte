"""The action a session records: what an execution result, the trajectory and its callbacks hold of the action run.

An action is resolved from the element it acts on: its label, its accessible name and its selectors (its id, its
classes, its attributes, its tag name, its frames, the page URL) are the page's, and a page that received a vault
secret can show it back in any of them. The element is acted on with them as they are; what the session returns and
records of the action is `mask_recorded_action`'s copy, with the vault placeholders in their place.
"""

import html
import re
import types
import typing
from bisect import bisect_right
from collections.abc import Callable, Mapping
from typing import Literal, cast, get_args, get_origin
from urllib.parse import unquote, unquote_plus

from notte_core.act.privacy import ActPrivacy
from notte_core.actions import BaseAction
from notte_core.credentials.types import ValueWithPlaceholder
from notte_core.dom_tree import NodeSelectors
from pydantic.fields import FieldInfo

# what a field of an action holds that a record masks: a text, a form's values by field, selectors
_Masked = str | dict[str, str | ValueWithPlaceholder] | NodeSelectors

# the fields that name the action, not the page: never masked (nor a field of fixed values, `_is_fixed`)
_KEPT_FIELDS = frozenset({"type", "category", "id"})


def _is_fixed(field: FieldInfo) -> bool:
    """Whether a field takes only fixed values (`Literal`, alone or with `None`): a control (`wait_until`, a mouse
    button), never page text, which a placeholder would make invalid."""
    annotation = field.annotation
    if get_origin(annotation) is Literal:
        return True
    # `X | None`, or `Optional[X]` (`typing.Union`, one type with `types.UnionType` from Python 3.14)
    if get_origin(annotation) in (types.UnionType, getattr(typing, "Union")):
        return all(get_origin(arg) is Literal or arg is type(None) for arg in get_args(annotation))
    return False


# a CSS escape: a backslash and up to 6 hex digits (and one whitespace after them), or any other character
_CSS_ESCAPE = re.compile(r"\\(?:([0-9A-Fa-f]{1,6})[ \t\n\r\f]?|(.))", re.DOTALL)

# how many encoding layers are read off a text at most (a value URL-quoted in an attribute a selector escapes), how
# many decoded spellings of one text are read at most, and how many times a text is masked again (`_text_mask`)
_MAX_DECODED_LAYERS = 4
_MAX_DECODED_VIEWS = 32
_MAX_PASSES = 4

# from how many characters a secret is masked in any letter case wherever it is, not only as a whole word
_MIN_ANYWHERE = 8


class _NoStandIn(Exception):
    """No character is left to stand for a placeholder while a text is masked."""


def _css_unescape(value: str) -> str:
    def read(found: re.Match[str]) -> str:
        if found[1] is None:
            return found[2]
        code = int(found[1], 16)
        return "\ufffd" if code == 0 or code > 0x10FFFF or 0xD800 <= code <= 0xDFFF else chr(code)

    return _CSS_ESCAPE.sub(read, value)


# the ways a page or a selector encodes a value: a selector escapes it (`\\"`, `\\31 `), a link URL-quotes it (with
# `+` for a space in a query), markup writes it with entities
_DECODINGS: tuple[Callable[[str], str], ...] = (_css_unescape, unquote, unquote_plus, html.unescape)


def _text_mask(secrets: Mapping[str, str]) -> Callable[[str], str]:
    """What masks each secret of `secrets` (value -> placeholder) in a text read from the page: as the page wrote it
    (typed, reformatted, case changed, URL-quoted, HTML-escaped: `ActPrivacy.shown`), and under the encodings a
    selector or an attribute adds, which hide a spelling the matcher reads only decoded (a secret upper-cased then
    URL-quoted, a CSS escape inside it). A text that shows a secret only decoded is recorded decoded, masked: the
    secret cannot be masked in its encoded spelling. The placeholders already in a text are kept as they are."""
    privacy = ActPrivacy()
    privacy.remember_secrets(secrets)
    # the session's placeholders: a text masked already (a label observe returned) holds them, and a secret inside one
    # (`coolpass` in its own `mycoolpassword`, a cardholder's `john` in the username's `cooljohnny1567`) must not be
    # masked there
    kept_placeholders = sorted({placeholder for placeholder in secrets.values() if placeholder}, key=len, reverse=True)
    kept = re.compile("|".join(map(re.escape, kept_placeholders))) if kept_placeholders else None
    lowered = [secret.lower() for secret in secrets if secret]
    # each secret in any letter case, matched on the text as written (its positions are the text's)
    patterns = [
        (re.compile(re.escape(secret), re.IGNORECASE), len(secret), placeholder)
        for secret, placeholder in secrets.items()
        if secret
    ]

    def runs_past(text: str, start: int, end: int) -> bool:
        """Whether a secret (in any letter case) overlaps `text[start:end]` and does not lie inside it. Only the
        window a secret overlapping it can lie in is read: a text repeating a placeholder costs no product."""
        for pattern, length, _placeholder in patterns:
            window_end = min(len(text), end + length - 1)
            position = max(0, start - length + 1)
            while position < window_end:
                found = pattern.search(text, position, window_end)
                if found is None:
                    break
                if found.start() < start or found.end() > end:
                    return True
                position = found.start() + 1
        return False

    # every spelling of every secret the matcher knows (typed, URL-quoted, HTML-escaped, ...), in any letter case,
    # and whether it is masked wherever it is: by the length of its secret, never of its spelling (`a+b+c` URL-quoted
    # is longer than the secret)
    spellings: list[tuple[re.Pattern[str], str, bool]] = []
    for secret, placeholder in secrets.items():
        if not secret:
            continue
        spelled = ActPrivacy()
        spelled.remember_secrets({secret: placeholder})
        spellings += [
            (re.compile(re.escape(literal), re.IGNORECASE), placeholder, len(secret) >= _MIN_ANYWHERE)
            for literal in spelled.replacements
            if literal
        ]

    def secret_spans(text: str) -> list[tuple[int, int, str, bool]]:
        """Where `text` shows a secret, as written: `(start, end, placeholder, alone)`, overlapping ones included, with
        `alone` when the span is masked even where no other secret overlaps it. Every spelling of each secret in any
        letter case, and where the matcher masks the text (a secret it reads reformatted, `abcdefgh-HiddenSuffix2027`)."""
        spans: list[tuple[int, int, str, bool]] = []
        for pattern, placeholder, anywhere in spellings:
            position = 0
            while (found := pattern.search(text, position)) is not None:
                spans.append((found.start(), found.end(), placeholder, anywhere))
                position = found.start() + 1
        # A span that leaves its text as it is (text shaped like a placeholder, `{{name}}`, which the matcher keeps)
        # masks nothing and is left out: it would cover a secret the page put inside braces. The session's own
        # placeholders are kept by their stand-ins (`shown`).
        spans += [
            (start, end, placeholder, True)
            for start, end, placeholder in privacy.shown_spans(text, masked=True)
            if text[start:end] != placeholder
        ]
        return spans

    def protected(text: str) -> list[tuple[int, int]]:
        """Where `text` holds one of the session's placeholders that no secret runs past: kept as they are."""
        if kept is None:
            return []
        return [
            (found.start(), found.end())
            for found in kept.finditer(text)
            if not runs_past(text, found.start(), found.end())
        ]

    def plan(
        spans: list[tuple[int, int, str, bool]],
    ) -> tuple[list[tuple[int, int, list[str]]], list[tuple[int, int]]]:
        """What masking a text does with its secret spans (`secret_spans`), as `joined_overlaps` then the matcher do it:
        the runs of overlapping spans it replaces whole, with their placeholders (`(start, end, placeholders)`), and
        the spans the matcher masks inside the runs it leaves (a run one short secret covers, in another letter case
        inside a word: left as it is, but a secret the matcher reads in it is masked).

        A run is replaced when no single span covers it (overlapping secrets), or when the span that covers it is
        masked alone (`_MIN_ANYWHERE`, or one the matcher masks). Each run is read as it grows, in one pass: its
        bounds, its longest span and its placeholders in order (a run of many overlapping spans costs no product)."""
        replaced: list[tuple[int, int, list[str]]] = []
        left: list[tuple[int, int]] = []
        if not spans:
            return replaced, left
        # the longest span first among those starting together, a span masked alone first among equals: the run's cover
        spans = sorted(spans, key=lambda span: (span[0], span[0] - span[1], not span[3]))

        def close(
            start: int, end: int, longest: tuple[int, str, bool], members: dict[str, None], alone: list[tuple[int, int]]
        ) -> None:
            length, cover, cover_alone = longest
            if length != end - start:
                replaced.append((start, end, list(members)))
            elif cover_alone:
                replaced.append((start, end, [cover]))
            else:
                left.extend(alone)

        run_start, run_end, first, first_alone = spans[0]
        longest = (run_end - run_start, first, first_alone)
        members: dict[str, None] = {first: None}
        alone_spans: list[tuple[int, int]] = [(run_start, run_end)] if first_alone else []
        for start, end, placeholder, alone in spans[1:]:
            if start < run_end:
                run_end = max(run_end, end)
                if (end - start, alone) > longest[::2]:
                    longest = (end - start, placeholder, alone)
                members[placeholder] = None
                if alone:
                    alone_spans.append((start, end))
                continue
            close(run_start, run_end, longest, members, alone_spans)
            run_start, run_end, members = start, end, {placeholder: None}
            longest = (end - start, placeholder, alone)
            alone_spans = [(start, end)] if alone else []
        close(run_start, run_end, longest, members, alone_spans)
        return replaced, left

    def masked_characters(text: str) -> int:
        """How many characters of `text` masking it replaces (`plan`), outside the placeholders kept as they are,
        counted on the text itself (a secret that runs past a placeholder counts whole): only what is masked, never a
        match left as it is (a short secret in another letter case inside a word)."""
        # in order and apart: the one a span can lie in is the last starting at or before it
        kept_spans = protected(text)
        kept_starts = [start for start, _end in kept_spans]

        def inside_kept(start: int, end: int) -> bool:
            index = bisect_right(kept_starts, start) - 1
            return index >= 0 and end <= kept_spans[index][1]

        replaced, left = plan([span for span in secret_spans(text) if not inside_kept(span[0], span[1])])
        total, reach = sum(end - start for start, end, _placeholders in replaced), 0
        for start, end in sorted(left):
            if end > reach:
                total += end - max(start, reach)
                reach = end
        return total

    def joined_overlaps(text: str, stand: Callable[[str], str]) -> str:
        """`text` with each run of overlapping secrets (`abcdefgh` and `fghijklmn` in `abcdefghijklmn`) replaced whole
        by their placeholders: the matcher takes its matches apart, so the first would leave the rest of the second
        visible. Every spelling of each secret is found in the text as written, before anything is replaced, so an
        encoded secret around shorter ones is one run, masked whole. A run one secret covers is replaced by its
        placeholder when that secret has `_MIN_ANYWHERE` characters or more, in any letter case and wherever it is
        (`xSUP3RS3CRETPASSy`); a shorter one is left to the matcher, which masks it in another letter case only as a
        whole word, so that a short value does not rewrite unrelated words (`plan`). Each placeholder is written as
        `stand` gives it (a stand-in the matcher reads past, written back after it)."""
        # all found before anything is replaced, so a shorter secret inside a longer one cannot break it up
        replaced, _left = plan(secret_spans(text))
        if not replaced:
            return text
        parts: list[str] = []
        written = 0
        for start, end, placeholders in replaced:
            parts.extend((text[written:start], "".join(map(stand, placeholders))))
            written = end
        return "".join([*parts, text[written:]])

    def shown(text: str) -> str:
        """`privacy.shown` on `text` once its overlapping secrets are joined (`joined_overlaps`). Each of the session's
        placeholders the text already holds (`kept`), and each one the join writes, stands as a
        character neither the text nor a secret holds while the text is masked, then is written back: the matcher
        would wrap it. A kept placeholder a secret runs past is masked with the rest."""
        free = (
            char
            for char in map(chr, range(0xE000, 0xF900))
            if char not in text and not any(char in secret for secret in lowered)
        )
        stand_ins: dict[str, str] = {}

        def stand(placeholder: str) -> str:
            stand_in = stand_ins.get(placeholder) or stand_ins.setdefault(placeholder, next(free, ""))
            if not stand_in:
                # (no character left: a text holding the whole private use area)
                raise _NoStandIn
            return stand_in

        try:
            parts: list[str] = []
            written = 0
            for start, end in protected(text):
                parts += [text[written:start], stand(text[start:end])]
                written = end
            masked = privacy.shown(joined_overlaps("".join([*parts, text[written:]]), stand), masked=True)
        except _NoStandIn:
            return privacy.shown(joined_overlaps(text, lambda placeholder: placeholder), masked=True)
        for placeholder, stand_in in stand_ins.items():
            masked = masked.replace(stand_in, placeholder)
        return masked

    def views(text: str) -> list[str]:
        """`text`, then its decoded spellings, breadth first: through as many layers as `_MAX_DECODED_LAYERS`, also
        through a layer that shows no secret (a secret URL-quoted twice: `%2540`), at most `_MAX_DECODED_VIEWS`."""
        found = [text]
        seen = {text}
        frontier = [text]
        for _ in range(_MAX_DECODED_LAYERS):
            following: list[str] = []
            for view in frontier:
                for decode in _DECODINGS:
                    decoded = decode(view)
                    if decoded in seen or len(found) >= _MAX_DECODED_VIEWS:
                        continue
                    seen.add(decoded)
                    found.append(decoded)
                    following.append(decoded)
            frontier = following
        return found

    def mask(text: str) -> str:
        """`text` masked in the spelling that masks the most of it: as written, or decoded (`views`). Masking a shorter
        secret first in one spelling can break up a longer one that another spelling shows whole (`abcdefgh` in a
        password URL-quoted twice), so each spelling is masked whole and the one whose secrets cover the most of it
        (`masked_characters`) is kept, the least decoded among equals. The result is masked again, so that a secret another spelling shows is
        masked too, until a pass masks nothing more (at most `_MAX_PASSES`)."""
        current = text
        for _ in range(_MAX_PASSES):
            best, best_masked = current, 0
            for view in views(current):
                covered = masked_characters(view)
                if covered <= best_masked:
                    continue
                masked = shown(view)
                # (a spelling whose masking changes nothing is never kept: every pass would keep it again)
                if masked != view:
                    best, best_masked = masked, covered
            if best_masked <= 0:
                return current
            current = best
        return current

    return mask


def _masked_selectors(selectors: NodeSelectors, mask: Callable[[str], str]) -> NodeSelectors:
    update = {
        "css_selector": mask(selectors.css_selector),
        "xpath_selector": mask(selectors.xpath_selector),
        "iframe_parent_css_selectors": [mask(path) for path in selectors.iframe_parent_css_selectors],
        **{
            name: None if value is None else mask(value)
            for name, value in (
                ("notte_selector", selectors.notte_selector),
                ("playwright_selector", selectors.playwright_selector),
                ("python_selector", selectors.python_selector),
            )
        },
    }
    if all(getattr(selectors, name) == value for name, value in update.items()):
        return selectors
    # a copy: the selectors are the snapshot's DOM node's, which later actions are resolved with
    return selectors.model_copy(update=update)


def mask_recorded_action(action: BaseAction, secrets: Mapping[str, str]) -> BaseAction:
    """`action` as a result and the trajectory record it: with each vault secret of `secrets` (value -> placeholder,
    every secret the session typed or its vault holds) replaced by its placeholder in its label, accessible name,
    description, selectors and other texts. A copy when anything is masked: the action itself, and the selectors it
    shares with the snapshot, are left as they are. A vault value (`ValueWithPlaceholder`) is recorded as it is: it
    is written out as its placeholder. A field of fixed values (`wait_until`) is never masked."""
    if not secrets:
        return action
    mask = _text_mask(secrets)
    update: dict[str, _Masked] = {}
    for name, field in type(action).model_fields.items():
        if name in _KEPT_FIELDS or _is_fixed(field):
            continue
        value = getattr(action, name)
        if isinstance(value, str):
            masked: _Masked = mask(value)
        elif isinstance(value, dict):
            # a form's values by field: a vault value (`ValueWithPlaceholder`, not a `str`) stays as it is
            masked = {
                key: mask(item) if isinstance(item, str) else item
                for key, item in cast(dict[str, str | ValueWithPlaceholder], value).items()
            }
        elif isinstance(value, NodeSelectors):
            masked = _masked_selectors(value, mask)
        else:
            continue
        if masked != value:
            update[name] = masked
    if not update:
        return action
    return action.model_copy(update=update)
