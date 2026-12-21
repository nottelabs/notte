import json
import os
import stat
from pathlib import Path

import pytest
from notte_browser.session import NotteSession
from notte_core.config import CookieDict, create_or_append_cookies_to_file
from notte_core.logging import logger


def cookie(name: str, value: str) -> CookieDict:
    return {"name": name, "value": value, "domain": "example.com", "path": "/", "httpOnly": False}


def test_saving_cookies_merges_one_entry_per_cookie(tmp_path: Path) -> None:
    cookie_file = tmp_path / "cookies.json"

    create_or_append_cookies_to_file(cookie_file, [cookie("a", "1"), cookie("b", "1")])
    create_or_append_cookies_to_file(cookie_file, [cookie("a", "2"), cookie("b", "1")])

    assert json.loads(cookie_file.read_text()) == [cookie("a", "2"), cookie("b", "1")]


def test_saving_keeps_cookies_another_session_saved(tmp_path: Path) -> None:
    cookie_file = tmp_path / "cookies.json"

    create_or_append_cookies_to_file(cookie_file, [cookie("a", "1")])
    create_or_append_cookies_to_file(cookie_file, [cookie("b", "1")])

    assert json.loads(cookie_file.read_text()) == [cookie("a", "1"), cookie("b", "1")]


def test_saved_cookie_file_is_private_to_its_owner(tmp_path: Path) -> None:
    cookie_file = tmp_path / "cookies.json"
    previous = os.umask(0o022)
    try:
        create_or_append_cookies_to_file(cookie_file, [cookie("a", "1")])
    finally:
        _ = os.umask(previous)

    assert stat.S_IMODE(cookie_file.stat().st_mode) == 0o600
    assert [p.name for p in tmp_path.iterdir()] == ["cookies.json"]


def test_saving_makes_an_existing_readable_cookie_file_private(tmp_path: Path) -> None:
    cookie_file = tmp_path / "cookies.json"
    _ = cookie_file.write_text(json.dumps([cookie("a", "1")]))
    cookie_file.chmod(0o644)

    create_or_append_cookies_to_file(cookie_file, [cookie("b", "1")])

    assert stat.S_IMODE(cookie_file.stat().st_mode) == 0o600
    assert json.loads(cookie_file.read_text()) == [cookie("a", "1"), cookie("b", "1")]


def test_saving_refuses_a_cookie_file_that_is_a_symlink(tmp_path: Path) -> None:
    target = tmp_path / "other.json"
    _ = target.write_text("[]")
    cookie_file = tmp_path / "cookies.json"
    cookie_file.symlink_to(target)

    with pytest.raises(ValueError, match="symlink"):
        create_or_append_cookies_to_file(cookie_file, [cookie("a", "1")])

    assert target.read_text() == "[]"
    assert cookie_file.is_symlink()


@pytest.mark.asyncio
async def test_each_session_stop_saves_the_cookies_once(tmp_path: Path) -> None:
    cookie_file = tmp_path / "cookies.json"
    for _ in range(3):
        async with NotteSession(headless=True, cookie_file=cookie_file) as session:
            await session.aset_cookies(
                cookies=[
                    {
                        "name": "sid",
                        "value": "v",
                        "domain": "example.com",
                        "path": "/",
                        "httpOnly": False,
                        "expires": -1,
                    }
                ]
            )

    saved = json.loads(cookie_file.read_text())
    assert [c["name"] for c in saved] == ["sid"]


@pytest.mark.asyncio
async def test_local_session_closes_its_browser_when_saving_cookies_fails(tmp_path: Path) -> None:
    cookie_file = tmp_path / "cookies.json"
    cookie_file.symlink_to(tmp_path / "missing.json")
    errors: list[str] = []
    sink = logger.add(lambda message: errors.append(str(message)), level="ERROR")
    try:
        async with NotteSession(headless=True, cookie_file=cookie_file) as session:
            window = session.window
    finally:
        logger.remove(sink)

    assert not window.page.context.browser.is_connected()
    assert any("Error saving cookies" in error and "symlink" in error for error in errors)
    assert cookie_file.is_symlink() and not (tmp_path / "missing.json").exists()


@pytest.mark.asyncio
async def test_cookies_differing_only_by_partition_are_both_saved(tmp_path: Path) -> None:
    cookie_file = tmp_path / "cookies.json"
    partitioned: list[CookieDict] = [
        {
            "name": "chips",
            "value": site,
            "domain": "widget.example.com",
            "path": "/",
            "httpOnly": False,
            "secure": True,
            "sameSite": "None",
            "partitionKey": f"https://{site}.example",
        }
        for site in ("first", "second")
    ]
    async with NotteSession(headless=True, cookie_file=cookie_file) as session:
        await session.aset_cookies(cookies=partitioned)

    saved = json.loads(cookie_file.read_text())
    assert sorted((c["value"], c["partitionKey"]) for c in saved if c["name"] == "chips") == [
        ("first", "https://first.example"),
        ("second", "https://second.example"),
    ]
