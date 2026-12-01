"""Launch settings saved on a profile apply to a Python start that leaves them out.

The API fills every field a start request omits from the profile's saved `session_config`; a field
the request sends wins. These tests save cheap, observable settings (viewport and timeouts, no
proxies) and read the values the API applied from the start response and the session status.

Under pytest, `tests/test_notte_config.toml` configures a 1920x1080 viewport, which the SDK sends
as the caller's own setting. `test_saved_viewport_applies_with_the_packaged_config` starts sessions
in a subprocess with the packaged configuration, as installed, where the saved viewport applies.
"""

import json
import os
import subprocess
import sys
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import httpx
import pytest
from dotenv import load_dotenv
from notte_core.config import config
from notte_sdk import AsyncNotteClient, NotteClient
from notte_sdk.types import SessionResponse, SessionStartRequest

SAVED = {"viewport_width": 1111, "viewport_height": 777, "idle_timeout_minutes": 4, "max_duration_minutes": 20}
# The SDK's defaults, which the API also applies to a start without saved settings.
DEFAULTS = SessionStartRequest()


@pytest.fixture
def client() -> NotteClient:
    _ = load_dotenv()
    return NotteClient(api_key=os.getenv("NOTTE_API_KEY"))


def _api(client: NotteClient, method: str, path: str, body: dict[str, Any] | None = None) -> httpx.Response:
    """A request the SDK has no method for, with the client's server and key."""
    return httpx.request(
        method,
        f"{client.sessions.server_url.rstrip('/')}/{path}",
        headers={"Authorization": f"Bearer {client.sessions.token}"},
        json=body,
        timeout=60,
    )


@pytest.fixture
def profile_id(client: NotteClient) -> Iterator[str]:
    """A profile with `SAVED` as its saved launch settings."""
    profile = client.profiles.create(name="sdk-test-session-config")
    try:
        response = _api(client, "PUT", f"profiles/{profile.profile_id}/session-config", SAVED)
        assert response.status_code == 200, response.text
        assert response.json()["session_config"] == SAVED
        yield profile.profile_id
    finally:
        _ = client.profiles.delete(profile.profile_id)


def _viewport(response: SessionResponse) -> tuple[int | None, int | None]:
    return response.viewport_width, response.viewport_height


# A start that leaves the viewport out gets the configured one, if any, else the saved one.
CONFIGURED_OR_SAVED_VIEWPORT = (
    (config.viewport_width, config.viewport_height)
    if config.viewport_width is not None
    else (SAVED["viewport_width"], SAVED["viewport_height"])
)


def test_the_environment_serves_profile_session_config(client: NotteClient) -> None:
    # An unknown profile is a 404 naming the profile, not a missing route (404 Not Found) or a 405.
    unknown = _api(client, "GET", "profiles/notte-profile-aaaaaaaaaaaaaaaa/session-config")
    assert unknown.status_code == 404, unknown.text
    assert "notte-profile-aaaaaaaaaaaaaaaa" in unknown.json()["detail"]
    profile = client.profiles.create(name="sdk-test-session-config")
    try:
        response = _api(client, "GET", f"profiles/{profile.profile_id}/session-config")
        assert response.status_code == 200, response.text
        assert response.json() == {"profile_id": profile.profile_id, "session_config": None}
    finally:
        _ = client.profiles.delete(profile.profile_id)


def test_saved_settings_apply_when_the_start_leaves_them_out(client: NotteClient, profile_id: str) -> None:
    with client.Session(profile={"id": profile_id}, proxies=False) as session:
        assert session.response is not None
        for response in (session.response, client.sessions.status(session.session_id)):
            assert response.idle_timeout_minutes == SAVED["idle_timeout_minutes"]
            assert response.max_duration_minutes == SAVED["max_duration_minutes"]
            assert _viewport(response) == CONFIGURED_OR_SAVED_VIEWPORT


def test_the_resource_start_gets_the_saved_settings(client: NotteClient, profile_id: str) -> None:
    response = client.sessions.start(profile={"id": profile_id}, proxies=False)
    try:
        assert response.idle_timeout_minutes == SAVED["idle_timeout_minutes"]
        assert response.max_duration_minutes == SAVED["max_duration_minutes"]
        assert _viewport(response) == CONFIGURED_OR_SAVED_VIEWPORT
    finally:
        _ = client.sessions.stop(response.session_id)


@pytest.mark.asyncio
async def test_an_async_start_gets_the_saved_settings(profile_id: str) -> None:
    async with AsyncNotteClient(api_key=os.getenv("NOTTE_API_KEY")) as client:
        async with client.Session(profile={"id": profile_id}, proxies=False) as session:
            response = await session.status()
            assert response.idle_timeout_minutes == SAVED["idle_timeout_minutes"]
            assert response.max_duration_minutes == SAVED["max_duration_minutes"]
            assert _viewport(response) == CONFIGURED_OR_SAVED_VIEWPORT


def test_an_explicit_viewport_wins(client: NotteClient, profile_id: str) -> None:
    with client.Session(profile={"id": profile_id}, proxies=False, viewport_width=1280, viewport_height=720) as session:
        assert session.response is not None
        assert _viewport(session.response) == (1280, 720)
        # The fields the start left out still come from the profile.
        assert session.response.idle_timeout_minutes == SAVED["idle_timeout_minutes"]
        assert session.response.max_duration_minutes == SAVED["max_duration_minutes"]


def test_an_explicit_timeout_wins(client: NotteClient, profile_id: str) -> None:
    with client.Session(profile={"id": profile_id}, proxies=False, idle_timeout_minutes=2) as session:
        assert session.response is not None
        assert session.response.idle_timeout_minutes == 2
        assert session.response.max_duration_minutes == SAVED["max_duration_minutes"]
        assert _viewport(session.response) == CONFIGURED_OR_SAVED_VIEWPORT


def test_use_profile_config_false_ignores_the_saved_settings(client: NotteClient, profile_id: str) -> None:
    # The SDK has no `use_profile_config` field; send the start as is.
    started = _api(
        client,
        "POST",
        "sessions/start",
        {"profile": {"id": profile_id}, "proxies": False, "use_profile_config": False},
    )
    assert started.status_code == 200, started.text
    session_id = started.json()["session_id"]
    try:
        response = client.sessions.status(session_id)
        assert response.idle_timeout_minutes == DEFAULTS.idle_timeout_minutes
        assert response.max_duration_minutes == DEFAULTS.max_duration_minutes
        assert _viewport(response) == (None, None)
    finally:
        _ = client.sessions.stop(session_id)


def test_a_start_without_a_profile_gets_the_sdk_defaults(client: NotteClient) -> None:
    with client.Session(proxies=False) as session:
        assert session.response is not None
        assert session.response.idle_timeout_minutes == DEFAULTS.idle_timeout_minutes
        assert session.response.max_duration_minutes == DEFAULTS.max_duration_minutes
        assert session.response.solve_captchas == DEFAULTS.solve_captchas
        assert session.response.browser_type == DEFAULTS.browser_type
        assert _viewport(session.response) == (config.viewport_width, config.viewport_height)


_PACKAGED_CONFIG_SCRIPT = """
import asyncio, json, sys
from notte_sdk import AsyncNotteClient, NotteClient

profile_id = sys.argv[1]
fields = ("idle_timeout_minutes", "max_duration_minutes", "viewport_width", "viewport_height")

def applied(response):
    return {name: getattr(response, name) for name in fields}

with NotteClient().Session(profile={"id": profile_id}, proxies=False) as session:
    sync = applied(session.response)

async def run():
    async with AsyncNotteClient() as client:
        async with client.Session(profile={"id": profile_id}, proxies=False) as session:
            return applied(await session.status())

print(json.dumps([sync, asyncio.run(run())]))
"""


def test_saved_viewport_applies_with_the_packaged_config(profile_id: str, tmp_path: Path) -> None:
    # As installed, the SDK configures no viewport, so the profile's saved one applies.
    env = {key: value for key, value in os.environ.items() if key != "NOTTE_CONFIG_PATH"}
    result = subprocess.run(
        [sys.executable, "-I", "-c", _PACKAGED_CONFIG_SCRIPT, profile_id],
        capture_output=True,
        text=True,
        cwd=tmp_path,
        env=env,
        timeout=300,
        check=False,
    )
    assert result.returncode == 0, result.stderr
    assert json.loads(result.stdout.strip().splitlines()[-1]) == [SAVED, SAVED]
