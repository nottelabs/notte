"""Every call in the packages that creates a file is either private (0600) or listed here.

Files written from session data (downloads, replays, cookies) can hold what a page
showed, logins included, so they go through `notte_core.config.open_private_file` or
`write_private_file`. This check fails when a new call creates a file another way, so
whether it holds session data is decided on purpose.
"""

import re
from pathlib import Path

PACKAGES = Path(__file__).resolve().parent.parent / "packages"
CREATES_FILE = re.compile(
    r"\bopen\([^)]*['\"][wxa]b?\+?['\"]|\.write_bytes\(|\.write_text\(|\bos\.open\(|\bshutil\.copy"
)

# Calls that write something other than session data, with the reason.
NOT_SESSION_DATA = {
    ("notte-core/src/notte_core/config.py", 'fd = os.open(cookie_file, os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0))'): (
        "opens for reading"
    ),
    ("notte-core/src/notte_core/cache.py", '_ = test_file.write_text("test")'): "a write probe in the cache folder",
    ("notte-core/src/notte_core/telemetry.py", 'with open(version_download_path, "w") as f:'): "the SDK version",
    (
        "notte-core/src/notte_core/telemetry.py",
        "_ = user_id_path.write_text(installation_id)  # Assign to _ to acknowledge unused result",
    ): "a random installation id",
    ("notte-core/src/notte_core/profiling.py", 'with open(output_file, "w", encoding="utf-8") as f:'): (
        "a profiling report the developer asked for"
    ),
    ("notte-sdk/src/notte_sdk/endpoints/functions.py", 'with open(path, "w", encoding="utf-8") as f:'): (
        "the caller's own function source code"
    ),
    ("notte-sdk/src/notte_sdk/endpoints/sessions.py", 'with open("cookies.json", "w", encoding="utf-8") as f:'): (
        "a docstring example"
    ),
    ("notte-sdk/src/notte_sdk/endpoints/files.py", "shutil.copyfileobj(source, output)"): (
        "copies into a file opened with 0600 just above"
    ),
}


def test_files_are_created_private_unless_they_hold_no_session_data() -> None:
    unexpected: list[tuple[str, str]] = []
    for path in sorted(PACKAGES.glob("*/src/**/*.py")):
        for line in path.read_text(encoding="utf-8").splitlines():
            code = line.strip()
            if code.startswith("#") or not CREATES_FILE.search(code) or "0o600" in code:
                continue
            key = (path.relative_to(PACKAGES).as_posix(), code)
            if key not in NOT_SESSION_DATA:
                unexpected.append(key)
    assert unexpected == []
