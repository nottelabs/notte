"""Files written from session data are readable by their owner only, whatever the umask.

Downloads, replays and cookie files can hold what a page showed, logins included, so
another local user must not be able to read them (mode 0600 rather than 0644 under
the usual umask 022).
"""

import os
import stat
import warnings
from collections.abc import Iterator
from pathlib import Path

import httpx
import pytest
import requests
from notte_browser import files as browser_files
from notte_core.config import open_private_file
from notte_core.types import Cookie, ReplayResponse
from notte_sdk import AsyncNotteClient, NotteClient
from notte_sdk.endpoints import base

pytestmark = pytest.mark.skipif(os.name != "posix", reason="Windows has no mode bits")


@pytest.fixture(autouse=True)
def usual_umask() -> Iterator[None]:
    previous = os.umask(0o022)
    try:
        yield
    finally:
        _ = os.umask(previous)


def mode(path: Path) -> int:
    return stat.S_IMODE(path.stat().st_mode)


def replay_response(monkeypatch: pytest.MonkeyPatch) -> ReplayResponse:
    def get(url: str) -> requests.Response:
        response = requests.Response()
        response.status_code = 200
        response.url = url
        response._content = b"mp4 bytes"
        return response

    monkeypatch.setattr(requests, "get", get)
    return ReplayResponse(mp4_url="https://storage.example/replay.mp4")


def test_replay_download_is_private(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    saved = replay_response(monkeypatch).download(tmp_path / "replay.mp4")

    assert saved.read_bytes() == b"mp4 bytes"
    assert mode(saved) == 0o600


def test_replay_download_makes_a_replaced_readable_file_private(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    target = tmp_path / "replay.mp4"
    _ = target.write_bytes(b"old replay, longer than the new one")
    target.chmod(0o644)

    _ = replay_response(monkeypatch).download(target)

    assert target.read_bytes() == b"mp4 bytes"
    assert mode(target) == 0o600


def test_cookie_dump_json_is_private(tmp_path: Path) -> None:
    target = tmp_path / "cookies.json"
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", DeprecationWarning)
        written = Cookie.dump_json(
            [Cookie(name="sid", value="secret", domain="example.com", path="/", httpOnly=True)], target
        )

    assert written == len(target.read_text(encoding="utf-8"))
    assert mode(target) == 0o600


@pytest.mark.parametrize("hard_links", [True, False])
def test_local_browser_download_is_private(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, hard_links: bool) -> None:
    if not hard_links:

        def no_link(src: str | os.PathLike[str], dst: str | os.PathLike[str]) -> None:
            raise PermissionError(1, "Operation not permitted")

        monkeypatch.setattr(browser_files.os, "link", no_link)

    saved = browser_files._write_new_download(tmp_path / "statement.pdf", b"from page")  # pyright: ignore[reportPrivateUsage]

    assert saved.read_bytes() == b"from page"
    assert mode(saved) == 0o600


def test_sdk_file_writes_are_private(tmp_path: Path) -> None:
    target = tmp_path / "file.bin"
    base._write_file(str(target), b"content")  # pyright: ignore[reportPrivateUsage]

    assert mode(target) == 0o600


def test_sdk_request_download_is_private(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    sessions = NotteClient(api_key="test-api-key").sessions  # pragma: allowlist secret
    http = httpx.Client(transport=httpx.MockTransport(lambda request: httpx.Response(200, content=b"data")))
    monkeypatch.setattr(type(sessions), "http", property(lambda self: http))
    target = tmp_path / "download.bin"

    assert sessions.request_download("https://storage.example/download.bin", str(target))

    assert target.read_bytes() == b"data"
    assert mode(target) == 0o600


@pytest.mark.asyncio
async def test_async_sdk_request_download_is_private(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    sessions = AsyncNotteClient(api_key="test-api-key").sessions  # pragma: allowlist secret
    http = httpx.AsyncClient(transport=httpx.MockTransport(lambda request: httpx.Response(200, content=b"data")))
    monkeypatch.setattr(type(sessions), "http", property(lambda self: http))
    target = tmp_path / "download.bin"

    assert await sessions.request_download("https://storage.example/download.bin", str(target))

    assert target.read_bytes() == b"data"
    assert mode(target) == 0o600


def test_existing_file_that_cannot_be_made_private_keeps_its_content(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    target = tmp_path / "replay.mp4"
    _ = target.write_bytes(b"old replay")

    def refuse(fd: int, mode: int) -> None:
        raise PermissionError(1, "Operation not permitted")

    monkeypatch.setattr(os, "fchmod", refuse)
    with pytest.raises(PermissionError):
        _ = replay_response(monkeypatch).download(target)

    assert target.read_bytes() == b"old replay"


def test_files_are_private_under_a_umask_that_masks_the_owner(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    _ = os.umask(0o277)
    saved = replay_response(monkeypatch).download(tmp_path / "replay.mp4")

    assert mode(saved) == 0o600
    assert saved.read_bytes() == b"mp4 bytes"


def test_failed_exclusive_open_leaves_no_file(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    def refuse(fd: int, mode: int) -> None:
        raise PermissionError(1, "Operation not permitted")

    monkeypatch.setattr(os, "fchmod", refuse)
    target = tmp_path / "statement.pdf"
    with pytest.raises(PermissionError):
        _ = open_private_file(target, exclusive=True)

    assert not target.exists()
