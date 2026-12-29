"""Text from the API, web pages and function output, made safe for a terminal."""

from __future__ import annotations

import unicodedata


def _is_text(c: str) -> bool:
    o = ord(c)
    if c in "\n\t":
        return True
    if o < 0x20 or o == 0x7F or 0x80 <= o <= 0x9F:
        return False
    # Unicode format characters (category Cf) change how the text reads without
    # being seen: bidirectional overrides, embeddings, isolates and marks reorder
    # the characters around them, and zero-width spaces and joiners, the byte
    # order mark, the soft hyphen and tag characters are invisible.
    return o < 0xAD or unicodedata.category(c) != "Cf"


def _string_terminator_end(s: str, start: int) -> int:
    """Index just past the BEL or ST that ends a control string at `start`, or -1.

    -1 when the text ends or another control character comes first, so stripping
    stays one pass over the text.
    """
    for j in range(start, len(s)):
        o = ord(s[j])
        if o == 0x07 or o == 0x9C:
            return j + 1
        if o == 0x1B and j + 1 < len(s) and s[j + 1] == "\\":
            return j + 2
        if o < 0x20 or 0x7F <= o <= 0x9F:
            return -1
    return -1


def strip_terminal_controls(s: str) -> str:
    """Remove everything a terminal would act on instead of display.

    That is escape sequences in their 7-bit (ESC-introduced) and 8-bit (C1)
    forms, including OSC strings such as window titles, hyperlinks and clipboard
    writes, and every other C0 or C1 control character and DEL. Newlines and tabs
    stay. An OSC or DCS string that reaches another control character before its
    terminator loses only its introducer, so the rest of the text stays visible.
    Unicode format characters (bidirectional controls, zero-width and other
    invisible characters) are removed too.
    """
    if all(_is_text(c) for c in s):
        return s
    out: list[str] = []
    i, n = 0, len(s)
    while i < n:
        c = s[i]
        if _is_text(c):
            out.append(c)
            i += 1
            continue
        intro, nxt = ord(c), i + 1
        if intro == 0x1B and nxt < n:
            o = ord(s[nxt])
            if 0x40 <= o <= 0x5F:
                # ESC [, ESC ], ... are the 7-bit forms of the C1 controls.
                intro, nxt = o + 0x40, nxt + 1
            elif 0x20 <= o <= 0x2F:
                # Intermediate bytes, then a final byte (charset selection).
                while nxt < n and 0x20 <= ord(s[nxt]) <= 0x2F:
                    nxt += 1
                if nxt < n and 0x30 <= ord(s[nxt]) <= 0x7E:
                    nxt += 1
            elif 0x30 <= o <= 0x7E:
                # Two-character escapes such as ESC 7 or ESC c.
                nxt += 1
        if intro == 0x9B:  # CSI: parameter and intermediate bytes, then a final byte
            while nxt < n and 0x20 <= ord(s[nxt]) <= 0x3F:
                nxt += 1
            if nxt < n and 0x40 <= ord(s[nxt]) <= 0x7E:
                nxt += 1
        elif intro in (0x90, 0x98, 0x9D, 0x9E, 0x9F):  # DCS, SOS, OSC, PM, APC: a string up to BEL or ST
            end = _string_terminator_end(s, nxt)
            if end > 0:
                nxt = end
        i = nxt
    return "".join(out)
