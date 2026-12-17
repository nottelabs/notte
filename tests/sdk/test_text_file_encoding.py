"""Text files the SDK reads and writes are UTF-8 whatever the platform's default encoding.

On Windows the default is the ANSI code page (cp1252 on most western installs), not UTF-8. These
tests give every text-mode open that does not name an encoding that default, as Windows would.
"""

import builtins
import io
import json
from pathlib import Path
from typing import IO

import pytest
from notte_core.types import Cookie, SetCookiesRequest
from notte_sdk.endpoints.functions import _write_code

WINDOWS_DEFAULT = "cp1252"
CODE = 'print("→ done 🎉")\n'
COOKIE = {"name": "n", "value": "café", "domain": "example.com", "path": "/", "httpOnly": False}


@pytest.fixture(autouse=True)
def windows_default_encoding(monkeypatch: pytest.MonkeyPatch) -> None:
    real_open = io.open
    real_text_encoding = io.text_encoding

    def open_(file: str | Path | int, mode: str = "r", buffering: int = -1, encoding: str | None = None, *args: str | None, **kwargs: str | bool | None) -> IO[str] | IO[bytes]:  # fmt: skip
        if "b" not in mode and encoding is None:
            encoding = WINDOWS_DEFAULT
        return real_open(file, mode, buffering, encoding, *args, **kwargs)  # pyright: ignore[reportArgumentType, reportCallIssue]

    def text_encoding(encoding: str | None, stacklevel: int = 2) -> str:
        # pathlib resolves a missing encoding here before it calls `io.open`.
        return WINDOWS_DEFAULT if encoding is None else real_text_encoding(encoding, stacklevel)

    monkeypatch.setattr(builtins, "open", open_)
    monkeypatch.setattr(io, "open", open_)
    monkeypatch.setattr(io, "text_encoding", text_encoding)


def test_the_simulated_default_is_not_utf8(tmp_path: Path) -> None:
    path = tmp_path / "f.txt"
    with pytest.raises(UnicodeEncodeError):
        with open(path, "w") as f:
            _ = f.write(CODE)


def test_downloaded_function_code_is_written_as_utf8(tmp_path: Path) -> None:
    path = tmp_path / "function.py"
    _write_code(str(path), CODE)
    assert path.read_bytes().decode("utf-8") == CODE


def test_cookie_files_are_read_as_utf8(tmp_path: Path) -> None:
    path = tmp_path / "cookies.json"
    _ = path.write_bytes(json.dumps([COOKIE], ensure_ascii=False).encode("utf-8"))
    assert [cookie.value for cookie in Cookie.from_json(path)] == ["café"]
    assert [cookie.value for cookie in SetCookiesRequest.from_json(path).cookies] == ["café"]
