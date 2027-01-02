"""A file the SDK writes at a default or caller-given name never writes through a symlink there.

A symlink already at that name (planted in a cloned repository or a shared job folder) is replaced
by the new file: the file it points to keeps its content. An existing regular file is still
overwritten, and a failed write leaves the name as it was.
"""

import ast
import asyncio
import os
import stat
from collections.abc import AsyncIterator, Iterator
from pathlib import Path

import httpx
import pytest
import requests
from notte_core.types import Cookie, ReplayResponse
from notte_sdk.endpoints.base import NotteEndpoint
from notte_sdk.errors import NotteStreamError
from pydantic import BaseModel

from tests.sdk.test_async_functions_files import LINK, STORAGE_HOST, Api
from tests.sdk.test_async_resources import exchange_async, exchange_sync

pytestmark = pytest.mark.skipif(os.name != "posix", reason="symlinks need privileges on Windows")

VICTIM = b"do not touch"


def planted(tmp_path: Path, name: str) -> tuple[Path, Path]:
    """A `name` in a work folder that is a symlink to a file outside it."""
    outside = tmp_path / "outside"
    outside.mkdir(exist_ok=True)
    victim = outside / f"victim-{name}"
    _ = victim.write_bytes(VICTIM)
    work = tmp_path / "work"
    work.mkdir(exist_ok=True)
    link = work / name
    if os.path.lexists(link):
        link.unlink()
    link.symlink_to(victim)
    return link, victim


def assert_replaced(link: Path, victim: Path, content: bytes) -> None:
    assert victim.read_bytes() == VICTIM
    assert not link.is_symlink()
    assert link.read_bytes() == content
    assert stat.S_IMODE(link.stat().st_mode) == 0o600
    assert [entry.name for entry in link.parent.iterdir() if entry.name.startswith(".notte-")] == []


# ---------------------------------------------------------------------------
# Every SDK writer goes through it


def test_replay_download(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    def get(url: str) -> requests.Response:
        response = requests.Response()
        response.status_code = 200
        response.url = url
        response._content = b"\x00mp4 bytes"
        return response

    monkeypatch.setattr(requests, "get", get)
    link, victim = planted(tmp_path, "replay.mp4")
    assert ReplayResponse(mp4_url=f"https://{STORAGE_HOST}/r.mp4").download(link) == link
    assert_replaced(link, victim, b"\x00mp4 bytes")


def test_replay_download_default_name(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    def get(url: str) -> requests.Response:
        response = requests.Response()
        response.status_code = 200
        response.url = url
        response._content = b"video"
        return response

    monkeypatch.setattr(requests, "get", get)
    link, victim = planted(tmp_path, "replay.mp4")
    monkeypatch.chdir(link.parent)
    _ = ReplayResponse(mp4_url=f"https://{STORAGE_HOST}/r.mp4").download()
    assert_replaced(link, victim, b"video")


@pytest.mark.parametrize("suffix", ["/", "/."])
def test_replay_download_refuses_a_folder_form(monkeypatch: pytest.MonkeyPatch, tmp_path: Path, suffix: str) -> None:
    def get(url: str) -> requests.Response:
        response = requests.Response()
        response.status_code = 200
        response.url = url
        response._content = b"video"
        return response

    monkeypatch.setattr(requests, "get", get)
    target = tmp_path / "replay.mp4"
    _ = target.write_bytes(b"keep")
    with pytest.raises(IsADirectoryError):
        _ = ReplayResponse(mp4_url=f"https://{STORAGE_HOST}/r.mp4").download(f"{target}{suffix}")
    with pytest.raises(IsADirectoryError):
        _ = ReplayResponse(mp4_url=f"https://{STORAGE_HOST}/r.mp4").download(f"{tmp_path / 'videos'}{suffix}")
    assert target.read_bytes() == b"keep"
    assert [entry.name for entry in tmp_path.iterdir()] == ["replay.mp4"]


def test_cookie_dump_json_refuses_a_symlink(tmp_path: Path) -> None:
    link, victim = planted(tmp_path, "cookies.json")
    cookie = Cookie(name="a", value="b", domain="example.com", path="/", httpOnly=True)
    with pytest.warns(DeprecationWarning), pytest.raises(ValueError, match="symlink"):
        _ = Cookie.dump_json([cookie], link)
    assert victim.read_bytes() == VICTIM


def test_function_code_download(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    api = Api({("GET", "/functions/f-1"): LINK, ("GET", "storage"): b"print('hi')\n"})
    link, victim = planted(tmp_path, "sync.py")
    exchange = exchange_sync(monkeypatch, api, lambda client: client.Function("f-1").download(str(link)))
    assert exchange.outcome[0] == "ok", exchange.outcome
    assert_replaced(link, victim, b"print('hi')\n")
    link, victim = planted(tmp_path, "async.py")
    exchange = asyncio.run(exchange_async(monkeypatch, api, lambda client: client.Function("f-1").download(str(link))))
    assert exchange.outcome[0] == "ok", exchange.outcome
    assert_replaced(link, victim, b"print('hi')\n")


def test_request_download(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    api = Api({("GET", "storage"): b"x" * 20000})
    url = f"https://{STORAGE_HOST}/file.bin"
    link, victim = planted(tmp_path, "sync.bin")
    exchange = exchange_sync(monkeypatch, api, lambda client: client.sessions.request_download(url, str(link)))
    assert exchange.outcome == ("ok", True)
    assert_replaced(link, victim, b"x" * 20000)
    link, victim = planted(tmp_path, "async.bin")
    exchange = asyncio.run(
        exchange_async(monkeypatch, api, lambda client: client.sessions.request_download(url, str(link)))
    )
    assert exchange.outcome == ("ok", True)
    assert_replaced(link, victim, b"x" * 20000)


def test_failed_request_download_keeps_the_existing_file(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    def failing(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, stream=Broken())

    target = tmp_path / "file.bin"
    url = f"https://{STORAGE_HOST}/file.bin"
    for run in (
        lambda: exchange_sync(monkeypatch, failing, lambda client: client.sessions.request_download(url, str(target))),
        lambda: asyncio.run(
            exchange_async(monkeypatch, failing, lambda client: client.sessions.request_download(url, str(target)))
        ),
    ):
        _ = target.write_bytes(b"previous")
        exchange = run()
        assert exchange.outcome[:2] == ("error", NotteStreamError)
        # The bytes written before the failure went to the temporary file, which is removed.
        assert target.read_bytes() == b"previous"
        assert [entry.name for entry in tmp_path.iterdir()] == ["file.bin"]


class Broken(httpx.SyncByteStream, httpx.AsyncByteStream):
    """A body that fails after more than one download chunk (8 KiB), so the writer has written."""

    def __iter__(self) -> Iterator[bytes]:
        yield b"x" * 20000
        raise httpx.ReadError("connection reset")

    async def __aiter__(self) -> AsyncIterator[bytes]:
        yield b"x" * 20000
        raise httpx.ReadError("connection reset")


def test_request_file_output(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    endpoint = NotteEndpoint(path="s-1/replay", response=BaseModel, method="GET")
    content = b"\x00\x00\x00\x18ftypmp42"

    def handle(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, content=content)

    link, victim = planted(tmp_path, "sync.mp4")
    _ = exchange_sync(monkeypatch, handle, lambda client: client.sessions._request_file(endpoint, "mp4", str(link)))
    assert_replaced(link, victim, content)
    link, victim = planted(tmp_path, "async.mp4")
    _ = asyncio.run(
        exchange_async(monkeypatch, handle, lambda client: client.sessions._request_file(endpoint, "mp4", str(link)))
    )
    assert_replaced(link, victim, content)


# ---------------------------------------------------------------------------
# A new writer must not open a caller's path by name

ROOT = Path(__file__).resolve().parents[1]
# Each of these writes a name nobody else controls, or opens it so that a symlink is refused.
ALLOWED = {
    "packages/notte-core/src/notte_core/local_file.py": "the helper itself",
    "packages/notte-core/src/notte_core/config.py": "cookie files: O_EXCL|O_NOFOLLOW in a private folder, then replaced",
    "packages/notte-core/src/notte_core/telemetry.py": "fixed names in the user's own cache folder",
    "packages/notte-core/src/notte_core/cache.py": "a probe file in the user's own home cache folder",
    "packages/notte-sdk/src/notte_sdk/endpoints/files.py": "O_EXCL, which refuses a symlink",
    "packages/notte-browser/src/notte_browser/files.py": "O_EXCL ('xb'), which refuses a symlink",
}


def _writes_by_name(call: ast.Call) -> bool:
    """`open(name, "w"...)`, `path.write_bytes(...)`/`write_text(...)` or `os.open(name, O_WRONLY...)` without O_EXCL."""
    function = call.func
    if isinstance(function, ast.Attribute) and function.attr in {"write_bytes", "write_text"}:
        return True
    if isinstance(function, ast.Name) and function.id == "open":
        mode = call.args[1] if len(call.args) > 1 else next((k.value for k in call.keywords if k.arg == "mode"), None)
        return isinstance(mode, ast.Constant) and isinstance(mode.value, str) and bool(set(mode.value) & set("wa+"))
    if isinstance(function, ast.Attribute) and function.attr == "open" and ast.unparse(function.value) == "os":
        flags = ast.unparse(call.args[1]) if len(call.args) > 1 else ""
        return ("O_WRONLY" in flags or "O_RDWR" in flags) and "O_EXCL" not in flags
    return False


def test_no_writer_opens_a_path_by_name() -> None:
    found: list[str] = []
    for path in sorted((ROOT / "packages").glob("*/src/**/*.py")):
        relative = path.relative_to(ROOT).as_posix()
        if relative in ALLOWED:
            continue
        tree = ast.parse(path.read_text(encoding="utf-8"))
        found += [
            f"{relative}:{node.lineno}"
            for node in ast.walk(tree)
            if isinstance(node, ast.Call) and _writes_by_name(node)
        ]
    # Write through `notte_core.local_file` (`write_replacing`, `replace_file`) instead.
    assert found == []
