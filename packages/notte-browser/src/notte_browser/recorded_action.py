"""The action a session records: what an execution result, the trajectory and its callbacks hold of the action run.

An action is resolved from the element it acts on: its label, its accessible name and its selectors (its id, its
classes, its attributes, its tag name, its frames, the page URL) are the page's, and a page that received a vault
secret can show it back in any of them. The element is acted on with them as they are; what the session returns and
records of the action is `mask_recorded_action`'s copy, with the vault placeholders in their place.
"""

import html
import re
from collections.abc import Callable, Mapping
from urllib.parse import unquote, unquote_plus

from notte_core.act.privacy import ActPrivacy
from notte_core.actions import BaseAction
from notte_core.dom_tree import NodeSelectors

# the fields that name the action, not the page: never masked
_KEPT_FIELDS = frozenset({"type", "category", "id"})

# a CSS escape: a backslash and up to 6 hex digits (and one whitespace after them), or any other character
_CSS_ESCAPE = re.compile(r"\\(?:([0-9A-Fa-f]{1,6})[ \t\n\r\f]?|(.))", re.DOTALL)

# how many encoding layers are read off a text at most (a value URL-quoted in an attribute a selector escapes)
_MAX_DECODED_LAYERS = 4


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
    # the placeholders that hold one of their own secrets (`coolpass` in `mycoolpassword`): a text masked already (a
    # label observe returned) holds them, and masking them again would wrap them (`mymycoolpasswordword`)
    holding = sorted(
        {placeholder for secret, placeholder in secrets.items() if secret and placeholder and secret in placeholder},
        key=len,
        reverse=True,
    )
    kept = re.compile("|".join(map(re.escape, holding))) if holding else None
    lowered = [secret.lower() for secret in secrets if secret]
    # each secret in any letter case, matched on the text as written (its positions are the text's)
    patterns = [(re.compile(re.escape(secret), re.IGNORECASE), len(secret)) for secret in secrets if secret]

    def runs_past(text: str, start: int, end: int) -> bool:
        """Whether a secret (in any letter case) overlaps `text[start:end]` and does not lie inside it. Only the
        window a secret overlapping it can lie in is read: a text repeating a placeholder costs no product."""
        for pattern, length in patterns:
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

    def shown(text: str) -> str:
        if kept is None:
            return privacy.shown(text, masked=True)
        # each such placeholder stands as a character neither the text nor a secret holds while the text is masked,
        # then is written back; one a secret runs past is masked with the rest
        free = (
            char
            for char in map(chr, range(0xE000, 0xF900))
            if char not in text and not any(char in secret for secret in lowered)
        )
        stand_ins: dict[str, str] = {}
        parts: list[str] = []
        written = 0
        for found in kept.finditer(text):
            if runs_past(text, found.start(), found.end()):
                continue
            stand_in = stand_ins.get(found[0]) or stand_ins.setdefault(found[0], next(free, ""))
            if not stand_in:
                return privacy.shown(text, masked=True)
            parts += [text[written : found.start()], stand_in]
            written = found.end()
        masked = privacy.shown("".join([*parts, text[written:]]), masked=True)
        for placeholder, stand_in in stand_ins.items():
            masked = masked.replace(stand_in, placeholder)
        return masked

    def mask(text: str) -> str:
        masked = shown(text)
        for _ in range(_MAX_DECODED_LAYERS):
            decoded = next(
                (view for view in (decode(masked) for decode in _DECODINGS) if view != masked and shown(view) != view),
                None,
            )
            if decoded is None:
                return masked
            masked = shown(decoded)
        return masked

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
    is written out as its placeholder."""
    if not secrets:
        return action
    mask = _text_mask(secrets)
    update: dict[str, object] = {}
    for name in type(action).model_fields:
        if name in _KEPT_FIELDS:
            continue
        value: object = getattr(action, name)
        masked: object = value
        if isinstance(value, str):
            masked = mask(value)
        elif isinstance(value, NodeSelectors):
            masked = _masked_selectors(value, mask)
        if masked != value:
            update[name] = masked
    if not update:
        return action
    return action.model_copy(update=update)
