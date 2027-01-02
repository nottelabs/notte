"""Every call in the packages that creates a file is either private (0600) or listed here.

Files written from session data (downloads, replays, cookies) can hold what a page
showed, logins included, so they go through `notte_core.config.open_private_file` or
`write_private_file`. This check fails when a new call creates a file another way, so
whether it holds session data is decided on purpose. It reads whole calls from the
syntax tree, so a call split across lines is seen like any other.
"""

import ast
from pathlib import Path

PACKAGES = Path(__file__).resolve().parent.parent / "packages"

# Calls that write something other than session data, with the reason.
NOT_SESSION_DATA = {
    ("notte-core/src/notte_core/config.py", "os.open(cookie_file, os.O_RDONLY | getattr(os, 'O_NOFOLLOW', 0))"): (
        "opens for reading"
    ),
    ("notte-core/src/notte_core/cache.py", "test_file.write_text('test')"): "a write probe in the cache folder",
    ("notte-core/src/notte_core/telemetry.py", "open(version_download_path, 'w')"): "the SDK version",
    ("notte-core/src/notte_core/telemetry.py", "user_id_path.write_text(installation_id)"): "a random installation id",
    ("notte-core/src/notte_core/profiling.py", "open(output_file, 'w', encoding='utf-8')"): (
        "a profiling report the developer asked for"
    ),
    ("notte-sdk/src/notte_sdk/endpoints/functions.py", "open(path, 'w', encoding='utf-8')"): (
        "the caller's own function source code"
    ),
    ("notte-sdk/src/notte_sdk/endpoints/files.py", "shutil.copyfileobj(source, output)"): (
        "copies into a file opened with 0600 just above"
    ),
}


def _mode(call: ast.Call, position: int = 1) -> str | None:
    """The literal mode string of an `open(...)` call, or None when it has none.

    The mode is the second argument of `open(path, mode)` and the first of `path.open(mode)`.
    """
    candidates = [call.args[position]] if len(call.args) > position else []
    candidates += [keyword.value for keyword in call.keywords if keyword.arg == "mode"]
    for node in candidates:
        if isinstance(node, ast.Constant) and isinstance(node.value, str):
            return node.value
    return "r" if not candidates else "?"  # a computed mode is checked like a write


def creates_file(call: ast.Call) -> bool:
    function = call.func
    if isinstance(function, ast.Name) and function.id == "open":
        return any(flag in (_mode(call) or "r") for flag in "wxa+?")
    if isinstance(function, ast.Attribute):
        if function.attr in {"write_bytes", "write_text"}:
            return True
        owner = function.value.id if isinstance(function.value, ast.Name) else None
        if owner == "os" and function.attr == "open":
            return True
        if owner == "shutil" and function.attr.startswith("copy"):
            return True
        if owner == "io" and function.attr == "open":
            return any(flag in (_mode(call) or "r") for flag in "wxa+?")
        if function.attr == "open" and owner != "os":  # Path.open(mode); Image.open(data) and the like read
            mode = _mode(call, position=0)
            return mode not in {None, "?"} and any(flag in mode for flag in "wxa+")
    return False


def passes_private_mode(call: ast.Call, source: str) -> bool:
    """Whether the call is `os.open(path, flags, 0o600)`: the mode argument, written as 0o600."""
    modes = [call.args[2]] if len(call.args) > 2 else []
    modes += [keyword.value for keyword in call.keywords if keyword.arg == "mode"]
    return any(ast.get_source_segment(source, node) == "0o600" for node in modes)


def file_creating_calls(source: str) -> list[str]:
    calls = [node for node in ast.walk(ast.parse(source)) if isinstance(node, ast.Call) and creates_file(node)]
    return [ast.unparse(call) for call in calls if not (_is_os_open(call) and passes_private_mode(call, source))]


def _is_os_open(call: ast.Call) -> bool:
    """`os.open`: the only call whose third argument is a file mode (`open`'s is buffering)."""
    function = call.func
    return (
        isinstance(function, ast.Attribute)
        and function.attr == "open"
        and isinstance(function.value, ast.Name)
        and function.value.id == "os"
    )


def test_files_are_created_private_unless_they_hold_no_session_data() -> None:
    unexpected: list[tuple[str, str]] = []
    for path in sorted(PACKAGES.glob("*/src/**/*.py")):
        relative = path.relative_to(PACKAGES).as_posix()
        for code in file_creating_calls(path.read_text(encoding="utf-8")):
            if (relative, code) not in NOT_SESSION_DATA:
                unexpected.append((relative, code))
    assert unexpected == []


def test_a_call_split_across_lines_is_seen() -> None:
    source = 'with open(\n    path,\n    "wb",\n) as output:\n    pass\n# open(path, "wb")\n'
    assert file_creating_calls(source) == ["open(path, 'wb')"]


def test_only_the_mode_argument_counts() -> None:
    source = (
        "os.open(path, flags, 0o600)\nos.open(path, 384)\nos.open(path, flags, 384)\n"
        "open(path, 'wb', 384)\nopen(path, 'wb', 0o600)\n"
    )
    assert file_creating_calls(source) == [
        "os.open(path, 384)",
        "os.open(path, flags, 384)",
        "open(path, 'wb', 384)",
        "open(path, 'wb', 384)",
    ]


def test_path_open_writes_are_seen() -> None:
    source = 'path.open("wb")\npath.open(mode="a")\npath.open()\npath.open("rb")\n'
    assert file_creating_calls(source) == ["path.open('wb')", "path.open(mode='a')"]
