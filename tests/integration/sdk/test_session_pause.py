"""Pause and resume against the live API. Not every session can pause: `pausable` says what to expect."""

import os
import time

import pytest
from dotenv import load_dotenv
from notte_sdk import AsyncNotteClient, NotteClient
from notte_sdk.errors import NotteAPIError


def test_pause_and_resume_keep_the_page() -> None:
    _ = load_dotenv()
    client = NotteClient(api_key=os.getenv("NOTTE_API_KEY"))
    with client.Session(proxies=False, max_duration_minutes=5) as session:
        with pytest.raises(NotteAPIError) as not_paused:
            session.resume()
        assert (not_paused.value.status_code, not_paused.value.error_class) == (409, "SessionNotPausedError")

        _ = session.page.goto("https://example.com")
        session.page.evaluate("window.kept = 41")
        if not session.status().pausable:
            with pytest.raises(NotteAPIError) as refused:
                session.pause()
            assert (refused.value.status_code, refused.value.error_class) == (409, "SessionNotPausableError")
            assert session.page.evaluate("window.kept") == 41, "a refused pause keeps the page connected"
            return

        session.pause()
        assert session.status().status == "paused"
        with pytest.raises(RuntimeError, match="is paused: call resume"):
            _ = session.page
        session.resume()
        assert session.status().status == "active"
        assert session.page.evaluate("window.kept") == 41
        assert session.execute(type="goto", url="https://example.com").success
        # By ID, as another client would: the page opened before is replaced.
        _ = client.sessions.pause(session.session_id)
        with pytest.raises(RuntimeError, match="is paused: call resume"):
            _ = session.page
        _ = client.sessions.resume(session.session_id)
        assert session.page.url == "https://example.com/"
        # Leaving the block stops a paused session.
        session.pause()
    # The stop answers before the session's record closes.
    deadline = time.monotonic() + 30
    while (status := session.status().status) == "paused" and time.monotonic() < deadline:
        time.sleep(1)
    assert status == "closed"


@pytest.mark.asyncio
async def test_async_pause_and_resume_keep_the_page() -> None:
    _ = load_dotenv()
    client = AsyncNotteClient(api_key=os.getenv("NOTTE_API_KEY"))
    async with client.Session(proxies=False, max_duration_minutes=5) as session:
        page = await session.page
        _ = await page.goto("https://example.com")
        await page.evaluate("window.kept = 41")
        if not (await session.status()).pausable:
            with pytest.raises(NotteAPIError) as refused:
                await session.pause()
            assert refused.value.error_class == "SessionNotPausableError"
            return
        await session.pause()
        await session.resume()
        assert await (await session.page).evaluate("window.kept") == 41
        _ = await client.sessions.pause(session.session_id)
        _ = await client.sessions.resume(session.session_id)
        assert await (await session.page).evaluate("window.kept") == 41
