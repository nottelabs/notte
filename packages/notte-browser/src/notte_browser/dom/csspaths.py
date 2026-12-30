# functions from: https://github.com/browser-use/browser-use/blob/main/browser_use/browser/context.py
import re
from bisect import bisect_right
from collections.abc import Callable
from functools import lru_cache

from notte_core.logging import logger

# A tag name and an attribute value are the page's: the HTML parser takes any character but whitespace, `/` and `>`
# in a tag name (`<x,#evil>`, `<x[2]>`, `<x"y>`), and a value can hold anything. Every CSS selector and XPath built
# from them escapes them, so that it matches only the element it was built from.

# a tag name an XPath step names as it is; `buildDomNode.js` writes any other as `*[name()="..."]`
_PLAIN_XPATH_NAME = re.compile(r"^[a-z_][a-z0-9_.-]*$")
_XPATH_LITERAL = r"(?:\"[^\"]*\"|'[^']*')"
# an XPath step naming its element by `name()`: `*[name()="x,#evil"]`, `*[name()=concat("x", '"', "y")]`
_NAMED_XPATH_STEP = re.compile(
    rf"^\*\[name\(\)=(?P<name>{_XPATH_LITERAL}|concat\({_XPATH_LITERAL}(?:,\s*{_XPATH_LITERAL})*\))\](?P<rest>.*)$"
)


def css_ident(value: str) -> str:
    """`value` as one CSS identifier (a type selector, an id, a class), escaped as the browsers' `CSS.escape` does."""
    out: list[str] = []
    for index, char in enumerate(value):
        code = ord(char)
        if code == 0:
            out.append("\ufffd")
        elif 0x01 <= code <= 0x1F or code == 0x7F:
            out.append(f"\\{code:x} ")
        elif char.isascii() and char.isdigit() and (index == 0 or (index == 1 and value[0] == "-")):
            out.append(f"\\{code:x} ")
        elif index == 0 and char == "-" and len(value) == 1:
            out.append("\\-")
        elif code >= 0x80 or char in "-_" or (char.isascii() and char.isalnum()):
            out.append(char)
        else:
            out.append(f"\\{char}")
    return "".join(out)


def css_string(value: str) -> str:
    """`value` as a quoted CSS string (an attribute value in a selector), with its quotes, backslashes, line breaks
    and controls escaped."""
    out: list[str] = []
    for char in value:
        code = ord(char)
        if code == 0:
            out.append("\ufffd")
        elif 0x01 <= code <= 0x1F or code == 0x7F:
            out.append(f"\\{code:x} ")
        elif char in '"\\':
            out.append(f"\\{char}")
        else:
            out.append(char)
    return '"' + "".join(out) + '"'


def xpath_literal(value: str) -> str:
    """`value` as an XPath 1.0 string literal: quoted by the quote it does not hold, else a `concat()`."""
    if '"' not in value:
        return f'"{value}"'
    if "'" not in value:
        return f"'{value}'"
    return "concat(" + ", '\"', ".join(f'"{part}"' for part in value.split('"')) + ")"


def xpath_step_name(tag_name: str) -> str:
    """The name test of an XPath step for an element of tag `tag_name` (lowercase), as `buildDomNode.js` writes it."""
    if _PLAIN_XPATH_NAME.match(tag_name):
        return tag_name
    return f"*[name()={xpath_literal(tag_name)}]"


def _xpath_literal_value(literal: str) -> str:
    """The string an XPath literal or `concat()` of literals (`xpath_literal`) stands for."""
    return "".join(part[1:-1] for part in re.findall(_XPATH_LITERAL, literal))


def xpath_to_css_path(xpath: str) -> str:
    """Converts simple XPath expressions to CSS selectors."""
    if not xpath:
        return ""

    # Remove leading slash if present
    xpath = xpath.lstrip("/")

    # Split into parts (a tag name holds no `/`)
    parts: list[str] = xpath.split("/")
    css_parts = [_xpath_part_to_css(part) for part in parts if part]

    base_selector = " > ".join(css_parts)
    return base_selector


def child_css_path(parent_xpath: str, parent_css_path: str, xpath: str) -> str:
    """`xpath_to_css_path(xpath)`, extending `parent_css_path` (the CSS path of `parent_xpath`) when `xpath` is the
    parent's XPath plus one step, as an element's XPath is in the DOM payload. Converting each XPath from scratch
    would split the whole path again for every element."""
    prefix = parent_xpath + "/"
    part = xpath[len(prefix) :]
    if not xpath.startswith(prefix) or len(part) == 0 or "/" in part:
        return xpath_to_css_path(xpath)
    css_part = _xpath_part_to_css(part)
    # a parent XPath without steps has an empty CSS path, which is not joined
    return f"{parent_css_path} > {css_part}" if parent_xpath.strip("/") else css_part


# steps such as `div[3]` repeat across the elements of a page
@lru_cache(maxsize=4096)
def _xpath_part_to_css(part: str) -> str:
    named = _NAMED_XPATH_STEP.match(part)
    if named is not None:
        # a tag name that is not a plain XPath name, given by its value
        base_part, index_part = css_ident(_xpath_literal_value(named.group("name"))), named.group("rest")
    elif "[" not in part:
        return css_ident(part) if part else part
    else:
        base_part = css_ident(part[: part.find("[")])
        index_part = part[part.find("[") :]

    # Handle multiple indices
    indices = [i.strip("[]") for i in index_part.split("]")[:-1]]

    for idx in indices:
        try:
            # Handle numeric indices
            if idx.isdigit():
                index = int(idx) - 1
                base_part += f":nth-of-type({index + 1})"
            # Handle last() function
            elif idx == "last()":
                base_part += ":last-of-type"
            # Handle position() functions
            elif "position()" in idx:
                if ">1" in idx:
                    base_part += ":nth-of-type(n+2)"
        except ValueError:
            continue

    return base_part


# Define a regex pattern for valid class names in CSS
_VALID_CLASS_NAME = re.compile(r"^[a-zA-Z_][a-zA-Z0-9_-]*$")

# Expanded set of safe attributes that are stable and useful for selection
_SAFE_ATTRIBUTES = frozenset(
    {
        # Data attributes (if they're stable in your application)
        "id",
        # Standard HTML attributes
        "name",
        "type",
        "placeholder",
        # Accessibility attributes
        "aria-label",
        "aria-labelledby",
        "aria-describedby",
        "role",
        # Common form attributes
        "for",
        "autocomplete",
        "required",
        "readonly",
        # Media attributes
        "alt",
        "title",
        "src",
        # Custom stable attributes (add any application-specific ones)
        "href",
        "target",
    }
)

_DYNAMIC_ATTRIBUTES = frozenset(
    {
        "data-id",
        "data-qa",
        "data-cy",
        "data-testid",
    }
)
_SAFE_AND_DYNAMIC_ATTRIBUTES = _SAFE_ATTRIBUTES | _DYNAMIC_ATTRIBUTES


def build_csspath(
    tag_name: str,
    xpath: str,
    attributes: dict[str, str],
    highlight_index: int | None,
    include_dynamic_attributes: bool = True,
    base_selector: str | None = None,
) -> str:
    """
    Creates a CSS selector for a DOM element, handling various edge cases and special characters.

    `base_selector` is `xpath_to_css_path(xpath)` when the caller already has it.
    """
    try:
        # Get base selector from XPath
        css_selector = xpath_to_css_path(xpath) if base_selector is None else base_selector

        # Handle class attributes
        if "class" in attributes and attributes["class"] and include_dynamic_attributes:
            # Iterate through the class attribute values
            classes = attributes["class"].split()
            for class_name in classes:
                # Skip empty class names
                if not class_name.strip():
                    continue

                # Check if the class name is valid
                if _VALID_CLASS_NAME.match(class_name):
                    # Append the valid class name to the CSS selector
                    css_selector += f".{class_name}"
                else:
                    # Skip invalid class names
                    continue

        safe_attributes = _SAFE_AND_DYNAMIC_ATTRIBUTES if include_dynamic_attributes else _SAFE_ATTRIBUTES

        # Handle other attributes
        for attribute, value in attributes.items():
            if attribute == "class":
                continue

            # Skip invalid attribute names
            if not attribute.strip():
                continue

            if attribute not in safe_attributes:
                continue

            if "\x00" in value:
                # no CSS selector matches a NUL (it reads as U+FFFD): the value could select another element
                continue
            # the names are the safe ones above: only the values are the page's
            css_selector += f"[{attribute}]" if value == "" else f"[{attribute}={css_string(value)}]"

        return css_selector

    except Exception:
        logger.opt(exception=True).debug("Failed to build CSS path; using the fallback selector")
        return f"{css_ident(tag_name)}[highlight_index='{highlight_index}']"


# A selector an observation returns is built from the page's markup: its tag names, and the values of the attributes
# and the class names `build_csspath` adds to the element's CSS path. `mask_css_path` and `mask_xpath` keep a vault
# secret the page echoed there out of it (`holds_secret` tells whether a text shows one, `mask` replaces it).

# a CSS escape: a backslash and up to 6 hex digits (and one whitespace after them), or any other character
_CSS_ESCAPE = re.compile(r"\\(?:([0-9A-Fa-f]{1,6})[ \t\n\r\f]?|(.))", re.DOTALL)
# a class `build_csspath` adds (`_VALID_CLASS_NAME`), after its dot
_CLASS_TOKEN = re.compile(r"\.([a-zA-Z_][a-zA-Z0-9_-]*)")
# an attribute `build_csspath` adds: its name, then a quoted value (or none); the fallback selector quotes with `'`
_ATTRIBUTE_TOKEN = re.compile(r"""\[([^\[\]="'\\]+)(?:=("(?:[^"\\]|\\.)*"|'(?:[^'\\]|\\.)*'))?\]""", re.DOTALL)


def css_unescape(value: str) -> str:
    """`value` (an identifier or the inside of a quoted string of a selector) with its CSS escapes read."""

    def read(found: re.Match[str]) -> str:
        if found[1] is None:
            return found[2]
        code = int(found[1], 16)
        return "\ufffd" if code == 0 or code > 0x10FFFF or 0xD800 <= code <= 0xDFFF else chr(code)

    return _CSS_ESCAPE.sub(read, value)


def _css_predicates_start(path: str) -> int:
    """Where the class names and attributes `build_csspath` added to `path` start (`len(path)` when it has none): the
    first `.` or `[` that no backslash escapes. A tag name holds neither unescaped (`css_ident`), and the path's other
    characters (` > `, `:nth-of-type(2)`) neither."""
    index = 0
    while index < len(path):
        char = path[index]
        if char == "\\":
            index += 2
            continue
        if char in ".[":
            return index
        index += 1
    return len(path)


def _mask_css_tag_names(
    path: str, holds_secret: Callable[[str], bool], mask: Callable[[str], str], is_tag_name: Callable[[str], bool]
) -> str:
    """A CSS path without predicates (`html > body > x-y:nth-of-type(2)`) with each tag name that shows a secret
    `mask`ed, read unescaped and written escaped again (`css_ident`): masking the escaped spelling would leave a
    secret holding `$` or `"` in it, written `\\$`."""
    steps: list[str] = []
    for step in path.split(" > "):
        end = 0
        while end < len(step) and step[end] != ":":
            end += 2 if step[end] == "\\" else 1
        name = css_unescape(step[:end].strip())
        if not is_tag_name(name) and holds_secret(name):
            step = css_ident(mask(name)) + step[end:]
        steps.append(step)
    return " > ".join(steps)


def mask_css_path(
    path: str,
    secret_spans: Callable[[str], list[tuple[int, int]]],
    mask: Callable[[str], str],
    is_tag_name: Callable[[str], bool],
) -> str:
    """`path`, a CSS selector `build_csspath` wrote, without the class names and attributes that show a secret
    (`secret_spans`: where a text shows one), alone or spread over several (`[name="alice"][title="smith"]`): every
    secret is found in each value and in their values as written, side by side, before any is left out, so a shorter
    secret inside a longer one hides neither, and again in those left once some are left out. The path that remains still leads to the element (its steps are its XPath's). A tag name that
    shows a secret (a custom element named after it) cannot be left out: it is `mask`ed, and the selector then leads
    nowhere. A selector of another form, which `build_csspath` did not write, is `mask`ed whole, unescaped, when it
    shows a secret."""

    def holds_secret(text: str) -> bool:
        return bool(secret_spans(text))

    start = _css_predicates_start(path)
    base, rest = path[:start], path[start:]
    predicates: list[tuple[str, str]] = []
    position = 0
    while position < len(rest):
        found = _CLASS_TOKEN.match(rest, position) or _ATTRIBUTE_TOKEN.match(rest, position)
        if found is None:
            decoded = css_unescape(path)
            return mask(decoded) if holds_secret(decoded) else path
        value = found[1] if found.re is _CLASS_TOKEN else css_unescape((found[2] or "  ")[1:-1])
        predicates.append((found[0], value))
        position = found.end()
    base = _mask_css_tag_names(base, holds_secret, mask, is_tag_name)
    # each value on its own once (a secret starting with a symbol, `+1415...`, is not matched after a word ending
    # with it), then the values side by side (a secret spread over several, or a longer one around a shorter one),
    # again on those left until a pass leaves nothing more out: they can show another secret side by side. A page
    # that keeps that going (a class list repeating parts of a secret) gets no predicate kept once the passes run out
    alone = [bool(secret_spans(value)) for _token, value in predicates]
    kept = _joined_without_secrets(predicates, secret_spans, alone)
    for _ in range(_MAX_JOINED_PASSES):
        if len(kept) == len(predicates):
            return base + "".join(token for token, _value in kept)
        predicates = kept
        kept = _joined_without_secrets(predicates, secret_spans, [False] * len(predicates))
    return base


# how many times the values left side by side are matched again once one is left out
_MAX_JOINED_PASSES = 4


def _joined_without_secrets(
    predicates: list[tuple[str, str]], secret_spans: Callable[[str], list[tuple[int, int]]], alone: list[bool]
) -> list[tuple[str, str]]:
    """The `(token, value)` predicates that show no secret on their own (`alone`) and that no secret found in their
    values side by side reaches: one matcher pass over them all."""
    bounds: list[tuple[int, int]] = []
    for _token, value in predicates:
        offset = bounds[-1][1] + 1 if bounds else 0
        bounds.append((offset, offset + len(value)))
    # the matches merged into disjoint ranges in order, each value then looked up among them by bisection: a long
    # list of values and matches costs no product of the two
    merged: list[tuple[int, int]] = []
    for span_start, span_end in sorted(secret_spans(" ".join(value for _token, value in predicates))):
        if merged and span_start <= merged[-1][1]:
            merged[-1] = (merged[-1][0], max(merged[-1][1], span_end))
        else:
            merged.append((span_start, span_end))
    ends = [end for _start, end in merged]

    def reached(value_start: int, value_end: int) -> bool:
        index = bisect_right(ends, value_start)
        return index < len(merged) and merged[index][0] < value_end

    return [
        predicate
        for predicate, shown, (value_start, value_end) in zip(predicates, alone, bounds)
        if not shown and not reached(value_start, value_end)
    ]


def mask_xpath(
    xpath: str,
    holds_secret: Callable[[str], bool],
    mask: Callable[[str], str],
    is_tag_name: Callable[[str], bool],
) -> str:
    """`xpath`, an element's XPath (`/html/body/x-y[2]`, `*[name()="x,y"]`), with each tag name that shows a secret
    (`holds_secret`) `mask`ed, read from its literal and written as one again (`*[name()="..."]`): its steps hold
    nothing else of the page, and it then leads nowhere. A chain through shadow roots (` >> `) is read step by step
    too."""
    chains: list[str] = []
    for chain in xpath.split(" >> "):
        prefix = "xpath=" if chain.startswith("xpath=") else ""
        steps: list[str] = []
        for step in chain.removeprefix("xpath=").split("/"):
            named = _NAMED_XPATH_STEP.match(step)
            if named is not None:
                name, rest = _xpath_literal_value(named.group("name")), named.group("rest")
            else:
                name, rest = step.split("[", 1)[0], step[len(step.split("[", 1)[0]) :]
            if name and not is_tag_name(name) and holds_secret(name):
                step = f"*[name()={xpath_literal(mask(name))}]{rest}"
            steps.append(step)
        chains.append(prefix + "/".join(steps))
    return " >> ".join(chains)
