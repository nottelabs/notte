"""Log lines quote text from the API, web pages and function output: none of
its terminal escape sequences may reach the terminal the logs go to."""

from __future__ import annotations

import io
import json
from collections.abc import Iterator

import pytest
from loguru import logger as app_logger
from notte_core.logging import logger
from notte_core.terminal import strip_terminal_controls
from notte_sdk.endpoints.functions import _RunEvents  # pyright: ignore[reportPrivateUsage]

# Clear the screen, set the title, write the clipboard (OSC 52), hide a link
# (OSC 8), an 8-bit CSI and OSC, a carriage return, a DEL and a bell, and
# Unicode format characters that reorder text (bidi override, isolate, mark) or
# are invisible (zero-width space and joiner, byte order mark, a tag).
HOSTILE = (
    "safe\x1b[2J\u202e\u2066\u200f\u200b\u200d\ufeff\U000e0041\x1b[Htext\x1b]0;pwned\x07\x1b]52;c;ZWNobw==\x1b\\"
    "\x1b]8;;https://attacker.example/\x1b\\click\x1b]8;;\x1b\\\x9b31m\x9d0;c1title\x9c\rover\x7f\x07\ttabbed"
)
HOSTILE_STRIPPED = "safetextclickover\ttabbed"
LEFTOVERS = [
    "\x1b",
    "\x07",
    "\r",
    "\x7f",
    "\x9b",
    "\x9c",
    "\x9d",
    "attacker.example",
    "ZWNobw==",
    "pwned",
    "c1title",
    "\u202e",
    "\u2066",
    "\u200f",
    "\u200b",
    "\u200d",
    "\ufeff",
    "\U000e0041",
]


@pytest.mark.parametrize(
    ("text", "want"),
    [
        (HOSTILE, HOSTILE_STRIPPED),
        ("plain text, é ü 中文\n\tok", "plain text, é ü 中文\n\tok"),
        ("a\x9b2J\x9b31mb", "ab"),
        ("a\x9d52;c;ZWNobw==\x9cb", "ab"),
        ("a\x9d0;pwned\x07b", "ab"),
        ("a\x1b]0;pwned\x1b\\b", "ab"),
        ("a\x1b]8;;https://attacker.example/\x9cb", "ab"),
        ("a\x1bPq#0\x1b\\\x1b_pwned\x1b\\\x90q\x9cb", "ab"),
        ("a\x1b(0b", "ab"),
        ("a\x1bcb", "ab"),
        ("a\x1b]8;;https://attacker.example/\x1b\\\x1b[1m\x9b4mclick\x1b]0;pwned\x07\x1b]8;;\x1b\\b", "aclickb"),
        ("code 204815\x1b", "code 204815"),
        ("code 204815\x9b", "code 204815"),
        ("a\x85\x8d\x9ab\x7f\x07\rc", "abc"),
        # An OSC with no terminator loses only its introducer; the rest stays visible.
        ("a\x1b]8;;rest\nnext", "a8;;rest\nnext"),
        ("invoice\u202efdp.exe", "invoicefdp.exe"),
        ("a\u202ab\u202bc\u202cd\u202de\u202ef", "abcdef"),
        ("\u2066admin@notte.cc\u2069 \u2067x\u2068y\u2069", "admin@notte.cc xy"),
        ("a\u200eb\u200fc\u061cd", "abcd"),
        ("co\u200bde\u200c1\u200d2\u20603\ufeff4", "code1234"),
        ("pay\u00adpal\u180e", "paypal"),
        ("hi\U000e0001\U000e0041\U000e007f", "hi"),
        ("a\x1b]0;t\u202e\x07b", "ab"),
        (
            "\u05e9\u05dc\u05d5\u05dd \u0645\u0631\u062d\u0628\u0627 \u2764\ufe0f",
            "\u05e9\u05dc\u05d5\u05dd \u0645\u0631\u062d\u0628\u0627 \u2764\ufe0f",
        ),
    ],
)
def test_strip_terminal_controls(text: str, want: str) -> None:
    assert strip_terminal_controls(text) == want


@pytest.fixture
def captured() -> Iterator[io.StringIO]:
    buffer = io.StringIO()
    sink = app_logger.add(buffer, format="{message}", colorize=True, level="DEBUG")
    try:
        yield buffer
    finally:
        app_logger.remove(sink)


def test_notte_logger_strips_messages_and_leaves_the_app_logger_alone(captured: io.StringIO) -> None:
    logger.info(f"Execution failed with message: '{HOSTILE}'")
    logger.opt(colors=True).info("<green>colored</green> " + HOSTILE)
    app_logger.info("app \x1b[1mown\x1b[0m escapes")

    lines = captured.getvalue().splitlines()
    for line in lines[:2]:
        assert not any(s in line for s in LEFTOVERS), line
    assert lines[0] == f"Execution failed with message: '{HOSTILE_STRIPPED}'"
    assert "colored safetextclickover" in lines[1]
    assert lines[2] == "app \x1b[1mown\x1b[0m escapes", "the application's own logger is not changed"


def test_function_run_log_lines_keep_colors_and_lose_other_escapes(captured: io.StringIO) -> None:
    events = _RunEvents()
    # A function's own colors are converted to markup and still render.
    _ = events.feed("data: " + json.dumps({"type": "log", "message": "\x1b[31mred\x1b[0m and plain"}))
    assert captured.getvalue() == "\x1b[31mred\x1b[0m and plain\n"

    # A line holding other escapes is printed without them. Loguru then prints
    # it without colors, since the patcher changed the message.
    _ = captured.truncate(0), captured.seek(0)
    _ = events.feed("data: " + json.dumps({"type": "log", "message": "\x1b[31mred\x1b[0m and " + HOSTILE}))
    out = captured.getvalue()
    assert out == "red and " + HOSTILE_STRIPPED + "\n"
    for s in ["\x07", "\x7f", "\x9b", "\x9d", "attacker.example", "ZWNobw==", "pwned", "]52", "]8;;"]:
        assert s not in out, (s, out)
    assert "safetextclickover" in out
