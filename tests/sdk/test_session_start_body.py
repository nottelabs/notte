"""A session start sends only the fields its caller set.

A start that names a profile gets the profile's saved launch settings for every field the request
leaves out; a field the request sends wins. So the Python SDK must not fill in its own defaults:
each start path below has to send exactly the caller's fields, and leaving a field out has to mean
what sending the SDK default meant (checked against the API's published schema).

Browser settings in the local notte configuration (`viewport_width`, `user_agent`, `browser_type`,
`chrome_args`, `cdp_url`) configure local browsers only and are never sent. The test configuration (`tests/test_notte_config.toml`) sets a
1920x1080 viewport that no expected body contains.
"""

import asyncio
import json
import os
import subprocess
import sys
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
from notte_core.config import config
from notte_core.types import (
    ExternalProxy,
    NotteProxy,
    ProfileIndexedDbRule,
    SessionProfile,
    SessionStartRequest,
)
from notte_sdk import AsyncNotteClient, NotteClient

from tests.sdk.test_async_resources import Exchange, exchange_async, exchange_sync
from tests.sdk.test_async_sessions import CLOSED, SESSION, STOP, router
from tests.sdk.test_generated_endpoints import SERVER

REPO = Path(__file__).parents[2]
# Start fields the local configuration sets defaults for.
CONFIGURED_FIELDS = {"browser_type", "user_agent", "chrome_args", "viewport_width", "viewport_height", "cdp_url"}

START = ("POST", "/sessions/start")
ROUTES: dict[tuple[str, str], list[tuple[int, Any]]] = {START: [(200, SESSION)], STOP: [(200, CLOSED)]}
PROFILE_ID = "notte-profile-0123456789abcdef"
SECRET = "proxy-password"  # pragma: allowlist secret
INDEXED_DB_RULE = {"origin": "https://app.example.com", "database": "auth", "stores": ["session"], "keys": ["user"]}

# (id, start keyword arguments, the exact JSON body the API receives)
CASES: list[tuple[str, dict[str, Any], dict[str, Any]]] = [
    ("bare", {}, {}),
    # Profiles
    ("profile", {"profile": {"id": PROFILE_ID}}, {"profile": {"id": PROFILE_ID}}),
    (
        "profile-persist",
        {"profile": {"id": PROFILE_ID, "persist": True}},
        {"profile": {"id": PROFILE_ID, "persist": True}},
    ),
    (
        "profile-no-persist",
        {"profile": {"id": PROFILE_ID, "persist": False}},
        {"profile": {"id": PROFILE_ID, "persist": False}},
    ),
    # A validated model the caller built carries its own (default) persist flag.
    (
        "profile-model",
        {"profile": SessionProfile(id=PROFILE_ID)},
        {"profile": {"id": PROFILE_ID, "persist": False}},
    ),
    (
        "profile-indexed-db",
        {"profile": {"id": PROFILE_ID, "persist": True, "indexed_db": [INDEXED_DB_RULE]}},
        {"profile": {"id": PROFILE_ID, "persist": True, "indexed_db": [INDEXED_DB_RULE]}},
    ),
    # A rule's unset stores and keys are left out, as is an unset indexed_db (see profile-model).
    (
        "profile-model-indexed-db",
        {
            "profile": SessionProfile(
                id=PROFILE_ID,
                persist=True,
                indexed_db=[ProfileIndexedDbRule(origin="https://app.example.com", database="auth")],
            )
        },
        {
            "profile": {
                "id": PROFILE_ID,
                "persist": True,
                "indexed_db": [{"origin": "https://app.example.com", "database": "auth"}],
            }
        },
    ),
    (
        "profile-with-viewport",
        {"profile": {"id": PROFILE_ID}, "viewport_width": 1280, "viewport_height": 720},
        {"profile": {"id": PROFILE_ID}, "viewport_width": 1280, "viewport_height": 720},
    ),
    (
        "profile-with-captchas-off",
        {"profile": {"id": PROFILE_ID}, "solve_captchas": False},
        {"profile": {"id": PROFILE_ID}, "solve_captchas": False},
    ),
    # Proxies
    ("proxies-false", {"proxies": False}, {"proxies": False}),
    ("proxies-true", {"proxies": True}, {"proxies": True}),
    ("proxies-country", {"proxies": "us"}, {"proxies": "us"}),
    (
        "proxies-notte-from-country",
        {"proxies": [NotteProxy.from_country("fr")]},
        {"proxies": [{"type": "notte", "id": None, "country": "fr", "city": None}]},
    ),
    (
        "proxies-notte-id-sticky",
        {"proxies": [NotteProxy.from_country("us", proxy_id="proxy-1", sticky_session="sticky-1")]},
        {"proxies": [{"type": "notte", "id": "proxy-1", "country": "us", "city": None, "sticky_session": "sticky-1"}]},
    ),
    (
        "proxies-notte-dict",
        {"proxies": [{"type": "notte", "id": "proxy-1", "country": "de", "sticky_session": "sticky-1"}]},
        {"proxies": [{"type": "notte", "id": "proxy-1", "country": "de", "sticky_session": "sticky-1"}]},
    ),
    (
        "proxies-notte-legacy-geolocation",
        {"proxies": [{"type": "notte", "geolocation": {"country": "gb"}}]},
        {"proxies": [{"type": "notte", "geolocation": {"country": "gb"}}]},
    ),
    (
        "proxies-external-model",
        {"proxies": [ExternalProxy(server="http://proxy.example:8080", username="user", password=SECRET)]},
        {
            "proxies": [
                {
                    "type": "external",
                    "server": "http://proxy.example:8080",
                    "username": "user",
                    "password": SECRET,
                    "bypass": None,
                }
            ]
        },
    ),
    (
        "proxies-external-dict",
        {"proxies": [{"type": "external", "server": "http://proxy.example:8080"}]},
        {"proxies": [{"type": "external", "server": "http://proxy.example:8080"}]},
    ),
    # Captchas and browser
    ("captchas-off", {"solve_captchas": False}, {"solve_captchas": False}),
    ("captchas-on", {"solve_captchas": True}, {"solve_captchas": True}),
    ("browser-chrome", {"browser_type": "chrome"}, {"browser_type": "chrome"}),
    ("browser-chromium", {"browser_type": "chromium"}, {"browser_type": "chromium"}),
    (
        "browser-nightly-with-proxies",
        {"browser_type": "chrome-nightly", "proxies": True},
        {"browser_type": "chrome-nightly", "proxies": True},
    ),
    ("user-agent", {"user_agent": "test-agent/1.0"}, {"user_agent": "test-agent/1.0"}),
    ("chrome-args", {"chrome_args": ["--lang=fr"]}, {"chrome_args": ["--lang=fr"]}),
    # Viewport
    (
        "viewport",
        {"viewport_width": 1920, "viewport_height": 1080},
        {"viewport_width": 1920, "viewport_height": 1080},
    ),
    ("aspect-ratio", {"aspect_ratio": "16:9"}, {"aspect_ratio": "16:9"}),
    # Timeouts, including the legacy name
    ("idle-timeout", {"idle_timeout_minutes": 4}, {"idle_timeout_minutes": 4}),
    ("legacy-timeout-minutes", {"timeout_minutes": 5}, {"idle_timeout_minutes": 5}),
    ("max-duration", {"max_duration_minutes": 30}, {"max_duration_minutes": 30}),
    (
        "both-timeouts",
        {"idle_timeout_minutes": 10, "max_duration_minutes": 60},
        {"idle_timeout_minutes": 10, "max_duration_minutes": 60},
    ),
    # Legacy `headless=True` is accepted and not sent.
    ("legacy-headless", {"headless": True}, {}),
    # Auth, vaults and the rest of the start fields
    ("vault", {"vault_id": "vault-1"}, {"vault_id": "vault-1"}),
    ("auth-ids", {"auth_ids": ["auth-1", "auth-2"]}, {"auth_ids": ["auth-1", "auth-2"]}),
    (
        "auth-ids-retry",
        {"auth_ids": ["auth-1"], "auth_retry": 2, "wait_for_authentication": False},
        {"auth_ids": ["auth-1"], "auth_retry": 2, "wait_for_authentication": False},
    ),
    ("web-bot-auth", {"web_bot_auth": True}, {"web_bot_auth": True}),
    ("extra-headers", {"extra_http_headers": {"X-Test": "1"}}, {"extra_http_headers": {"X-Test": "1"}}),
    ("no-replay", {"record_session": False}, {"record_session": False}),
    ("no-logs", {"log_session": False}, {"log_session": False}),
    # Enabled capture is the default everywhere and is never sent (older APIs reject it).
    ("replay-and-logs-on", {"record_session": True, "log_session": True}, {}),
    ("advanced-stealth", {"advanced_stealth": True}, {"advanced_stealth": True}),
    ("ads-allowed", {"block_ads": False}, {"block_ads": False}),
    ("ads-blocked", {"block_ads": True}, {"block_ads": True}),
    ("dialog-policy", {"dialog_policy": "client"}, {"dialog_policy": "client"}),
    ("os", {"os": "macos"}, {"os": "macos"}),
    (
        "many-fields",
        {
            "profile": {"id": PROFILE_ID, "persist": True},
            "proxies": "us",
            "solve_captchas": False,
            "browser_type": "chrome",
            "idle_timeout_minutes": 7,
            "max_duration_minutes": 45,
            "block_ads": False,
        },
        {
            "profile": {"id": PROFILE_ID, "persist": True},
            "proxies": "us",
            "solve_captchas": False,
            "browser_type": "chrome",
            "idle_timeout_minutes": 7,
            "max_duration_minutes": 45,
            "block_ads": False,
        },
    ),
]
CASE_IDS = [case[0] for case in CASES]


def test_the_test_config_sets_a_viewport() -> None:
    # Every expected body below leaves it out: the configured viewport is not sent.
    assert (config.viewport_width, config.viewport_height) == (1920, 1080)


Start = Callable[[Any, dict[str, Any]], Any]


def _sync_resource(client: NotteClient, kwargs: dict[str, Any]) -> Any:
    return client.sessions.start(**kwargs)


def _sync_session(client: NotteClient, kwargs: dict[str, Any]) -> Any:
    session = client.Session(**kwargs)
    session.start()
    return session.response


def _sync_context(client: NotteClient, kwargs: dict[str, Any]) -> Any:
    with client.Session(**kwargs) as session:
        return session.response


async def _async_resource(client: AsyncNotteClient, kwargs: dict[str, Any]) -> Any:
    return await client.sessions.start(**kwargs)


async def _async_session(client: AsyncNotteClient, kwargs: dict[str, Any]) -> Any:
    session = client.Session(**kwargs)
    await session.start()
    return session.response


async def _async_context(client: AsyncNotteClient, kwargs: dict[str, Any]) -> Any:
    async with client.Session(**kwargs) as session:
        return session.response


SYNC_PATHS: dict[str, Start] = {
    "client.sessions.start": _sync_resource,
    "Session.start": _sync_session,
    "with Session": _sync_context,
}
ASYNC_PATHS: dict[str, Start] = {
    "async client.sessions.start": _async_resource,
    "async Session.start": _async_session,
    "async with Session": _async_context,
}


def _start_bodies(exchange: Exchange) -> list[dict[str, Any]]:
    assert exchange.outcome[0] == "ok", exchange.outcome
    return [json.loads(call.data) for call in exchange.calls if (call.method, call.url.removeprefix(SERVER)) == START]


def _sent(
    monkeypatch: pytest.MonkeyPatch, path: str, kwargs: dict[str, Any], routes: Any = None, max_retries: int = 0
) -> Exchange:
    handler = router(routes or ROUTES)
    if path in SYNC_PATHS:
        return exchange_sync(
            monkeypatch, handler, lambda client: SYNC_PATHS[path](client, dict(kwargs)), max_retries=max_retries
        )
    return asyncio.run(
        exchange_async(
            monkeypatch, handler, lambda client: ASYNC_PATHS[path](client, dict(kwargs)), max_retries=max_retries
        )
    )


# ---------------------------------------------------------------------------
# Exact bodies, on every start path


@pytest.mark.parametrize("path", [*SYNC_PATHS, *ASYNC_PATHS])
@pytest.mark.parametrize("kwargs,expected", [case[1:] for case in CASES], ids=CASE_IDS)
def test_start_sends_exactly_the_caller_fields(
    monkeypatch: pytest.MonkeyPatch, path: str, kwargs: dict[str, Any], expected: dict[str, Any]
) -> None:
    assert _start_bodies(_sent(monkeypatch, path, kwargs)) == [expected]


@pytest.mark.parametrize("path", [*SYNC_PATHS, *ASYNC_PATHS])
def test_bare_start_sends_no_launch_setting(monkeypatch: pytest.MonkeyPatch, path: str) -> None:
    (body,) = _start_bodies(_sent(monkeypatch, path, {"profile": {"id": PROFILE_ID}}))
    # No setting a profile can save, not even the test config's viewport.
    assert body == {"profile": {"id": PROFILE_ID}}


@pytest.mark.parametrize("path", ["Session.start", "with Session", "async Session.start", "async with Session"])
def test_session_options_are_not_start_fields(monkeypatch: pytest.MonkeyPatch, path: str) -> None:
    kwargs = {"open_viewer": False, "perception_type": "fast", "raise_on_failure": False, "proxies": False}
    assert _start_bodies(_sent(monkeypatch, path, kwargs)) == [{"proxies": False}]


@pytest.mark.parametrize("path", ["Session.start", "async Session.start"])
@pytest.mark.parametrize(
    "kwargs,expected",
    [case[1:] for case in CASES if not case[1].get("auth_ids")],
    ids=[case[0] for case in CASES if not case[1].get("auth_ids")],
)
def test_a_retried_start_sends_the_same_body(
    monkeypatch: pytest.MonkeyPatch, path: str, kwargs: dict[str, Any], expected: dict[str, Any]
) -> None:
    # The transport's retry after a 503, which tells the API did no work.
    routes = {**ROUTES, START: [(503, {"detail": "unavailable", "status": 503}), (200, SESSION)]}
    assert _start_bodies(_sent(monkeypatch, path, kwargs, routes, max_retries=1)) == [expected, expected]


@pytest.mark.parametrize(
    "kwargs,expected",
    [({}, {}), ({"proxies": "us"}, {"proxies": "us"}), ({"proxies": False}, {"proxies": False})],
    ids=["no-proxies", "country", "off"],
)
def test_scrape_starts_its_session_with_the_caller_fields(
    monkeypatch: pytest.MonkeyPatch, kwargs: dict[str, Any], expected: dict[str, Any]
) -> None:
    from notte_core.actions import GotoAction

    from tests.sdk.test_async_sessions import executed

    routes = {
        **ROUTES,
        ("POST", "/sessions/s-1/page/execute"): [(200, executed(GotoAction(url="https://example.com")))],
        ("POST", "/sessions/s-1/page/scrape"): [(200, {"markdown": "# page"})],
    }
    sync = exchange_sync(monkeypatch, router(routes), lambda client: client.scrape("https://example.com", **kwargs))
    asynchronous = asyncio.run(
        exchange_async(monkeypatch, router(routes), lambda client: client.scrape("https://example.com", **kwargs))
    )
    assert _start_bodies(sync) == _start_bodies(asynchronous) == [expected]


# ---------------------------------------------------------------------------
# Leaving a field out means what sending the SDK default meant


def _resolved(body: dict[str, Any]) -> dict[str, Any]:
    """Every field of the start request the API builds from `body`, with its defaults applied.

    Fields the local configuration sets defaults for are left out: their configured values are
    deliberately no longer sent, and their packaged defaults match the API's (see below).
    """
    request = SessionStartRequest.model_validate(body)
    return {name: getattr(request, name) for name in SessionStartRequest.model_fields if name not in CONFIGURED_FIELDS}


def _everything(kwargs: dict[str, Any]) -> dict[str, Any]:
    """The body an SDK sending every field would send: the validated request's values for all fields."""
    return _resolved(dict(kwargs))


@pytest.mark.parametrize(
    "kwargs,expected",
    [case[1:] for case in CASES if "profile" not in case[1]],
    ids=[case[0] for case in CASES if "profile" not in case[1]],
)
def test_omitted_fields_resolve_as_the_old_full_body(kwargs: dict[str, Any], expected: dict[str, Any]) -> None:
    # Without a profile nothing else can fill an omitted field: the start must resolve to the same
    # request as before, when every field was sent.
    assert _resolved(expected) == _resolved(_everything(kwargs))


def test_sdk_defaults_match_the_api_schema_defaults() -> None:
    # The API applies its own defaults to omitted fields. Each one must be the SDK's default, or
    # omitting a field would change the start. Fields whose schema has no default are nullable and
    # mean "not set" (None), or are lists that default to empty.
    # Browser settings take their SDK defaults from the local configuration, which is not sent:
    # omitting them must mean what the packaged (unconfigured) defaults mean.
    packaged = {"browser_type": "chromium", **dict.fromkeys(("user_agent", "chrome_args", "cdp_url"), None)}
    packaged |= {"viewport_width": None, "viewport_height": None}
    spec = json.loads((REPO / "openapi" / "openapi.json").read_text())
    api = spec["components"]["schemas"]["ApiSessionStartRequest"]["properties"]
    shared = SessionStartRequest.model_fields.keys() & api.keys()
    assert shared == SessionStartRequest.model_fields.keys()
    for name in sorted(shared):
        sdk_default = (
            packaged[name]
            if name in packaged
            else SessionStartRequest.model_fields[name].get_default(call_default_factory=True)
        )
        if "default" in api[name]:
            assert api[name]["default"] == sdk_default, name
        else:
            assert sdk_default in (None, []), name


# ---------------------------------------------------------------------------
# What users get: the packaged configuration sets no browser setting

_PACKAGED_CONFIG_SCRIPT = """
import asyncio, json, sys
import httpx
from notte_sdk import AsyncNotteClient, NotteClient
from notte_sdk._transport import AsyncSharedHttpClient, SharedHttpClient

session = dict(session_id="s-1", idle_timeout_minutes=3, created_at="2026-10-13T00:00:00Z",
               last_accessed_at="2026-10-13T00:00:00Z", status="active")
bodies = []

def handle(request):
    if request.url.path == "/sessions/start":
        bodies.append(json.loads(request.content))
        return httpx.Response(200, json=session)
    return httpx.Response(200, json={**session, "status": "closed"})

SharedHttpClient.get = lambda _: httpx.Client(transport=httpx.MockTransport(handle))
AsyncSharedHttpClient.get = lambda _: httpx.AsyncClient(transport=httpx.MockTransport(handle))
client = NotteClient(api_key="test-api-key", server_url="https://api.example.test")
aclient = AsyncNotteClient(api_key="test-api-key", server_url="https://api.example.test")

async def run_async(kwargs):
    await aclient.sessions.start(**kwargs)
    async with aclient.Session(**kwargs):
        pass

results = []
for kwargs in json.loads(sys.stdin.read()):
    bodies.clear()
    client.sessions.start(**kwargs)
    with client.Session(**kwargs):
        pass
    asyncio.run(run_async(kwargs))
    results.append(list(bodies))
from notte_core.config import config
settings = ("viewport_width", "viewport_height", "user_agent", "browser_type", "chrome_args", "cdp_url")
print(json.dumps({"config": {name: getattr(config, name) for name in settings}, "bodies": results}))
"""

PACKAGED_CASES = [
    case
    for case in CASES
    if case[0]
    in {
        "bare",
        "profile",
        "profile-persist",
        "profile-with-viewport",
        "proxies-false",
        "proxies-true",
        "proxies-country",
        "captchas-off",
        "browser-chrome",
        "viewport",
        "aspect-ratio",
        "legacy-timeout-minutes",
        "legacy-headless",
        "replay-and-logs-on",
        "many-fields",
    }
]


def _bodies_with_config(tmp_path: Path, cases: list[dict[str, Any]], config_toml: str | None) -> Any:
    """The start bodies of every path for each case, in a process with `config_toml` as its config.

    Returns the browser settings the process's configuration holds, and the bodies.

    Without `config_toml`, the process uses the packaged configuration, as installed.
    """
    env = {key: value for key, value in os.environ.items() if key != "NOTTE_CONFIG_PATH"}
    if config_toml is not None:
        path = tmp_path / "notte_config.toml"
        _ = path.write_text(config_toml)
        env["NOTTE_CONFIG_PATH"] = str(path)
    result = subprocess.run(
        [sys.executable, "-I", "-c", _PACKAGED_CONFIG_SCRIPT],
        input=json.dumps(cases),
        capture_output=True,
        text=True,
        cwd=tmp_path,
        env=env,
        timeout=120,
        check=False,
    )
    assert result.returncode == 0, result.stderr
    output = json.loads(result.stdout.strip().splitlines()[-1])
    return output["config"], output["bodies"]


def test_packaged_config_sends_only_the_caller_fields(tmp_path: Path) -> None:
    # Without the test config, as installed: no configured setting is added to any start.
    configured, bodies = _bodies_with_config(tmp_path, [case[1] for case in PACKAGED_CASES], None)
    assert configured == {
        "viewport_width": None,
        "viewport_height": None,
        "user_agent": None,
        "browser_type": "chromium",
        "chrome_args": None,
        "cdp_url": None,
    }
    assert len(PACKAGED_CASES) == 15
    for (name, _, expected), sent in zip(PACKAGED_CASES, bodies, strict=True):
        # sync resource, sync context manager, async resource, async context manager
        assert sent == [expected] * 4, name


CONFIGURED_TOML = """
viewport_width = 1600
viewport_height = 900
user_agent = "configured-agent/1.0"
browser_type = "chrome"
chrome_args = ["--lang=fr"]
"""
CONFIGURED_CDP_TOML = 'cdp_url = "ws://localhost:9222"\n'


@pytest.mark.parametrize(
    "kwargs,expected",
    [
        ({}, {}),
        ({"proxies": False}, {"proxies": False}),
        ({"user_agent": "explicit/2.0"}, {"user_agent": "explicit/2.0"}),
        ({"profile": {"id": PROFILE_ID}}, {"profile": {"id": PROFILE_ID}}),
        (
            {"profile": {"id": PROFILE_ID, "persist": True}, "proxies": False},
            {"profile": {"id": PROFILE_ID, "persist": True}, "proxies": False},
        ),
        # What the caller sets is still sent, and wins over the profile.
        (
            {"profile": {"id": PROFILE_ID}, "viewport_width": 1280, "viewport_height": 720},
            {"profile": {"id": PROFILE_ID}, "viewport_width": 1280, "viewport_height": 720},
        ),
        (
            {"profile": {"id": PROFILE_ID}, "browser_type": "chromium", "chrome_args": ["--lang=de"]},
            {"profile": {"id": PROFILE_ID}, "browser_type": "chromium", "chrome_args": ["--lang=de"]},
        ),
        ({"profile": None}, {}),
    ],
    ids=[
        "bare",
        "proxies-off",
        "explicit-user-agent",
        "profile",
        "profile-persist",
        "profile-explicit-viewport",
        "profile-explicit-browser",
        "profile-none",
    ],
)
def test_configured_browser_settings_are_not_sent(
    tmp_path: Path, kwargs: dict[str, Any], expected: dict[str, Any]
) -> None:
    configured, (sent,) = _bodies_with_config(tmp_path, [kwargs], CONFIGURED_TOML)
    # The process did load the custom configuration.
    assert configured == {
        "viewport_width": 1600,
        "viewport_height": 900,
        "user_agent": "configured-agent/1.0",
        "browser_type": "chrome",
        "chrome_args": ["--lang=fr"],
        "cdp_url": None,
    }
    # sync resource, sync context manager, async resource, async context manager
    assert sent == [expected] * 4


@pytest.mark.parametrize(
    "kwargs,expected",
    [({}, {}), ({"profile": {"id": PROFILE_ID}}, {"profile": {"id": PROFILE_ID}})],
    ids=["bare", "profile"],
)
def test_a_configured_cdp_url_is_not_sent(tmp_path: Path, kwargs: dict[str, Any], expected: dict[str, Any]) -> None:
    configured, (sent,) = _bodies_with_config(tmp_path, [kwargs], CONFIGURED_CDP_TOML)
    assert configured["cdp_url"] == "ws://localhost:9222"
    assert sent == [expected] * 4
