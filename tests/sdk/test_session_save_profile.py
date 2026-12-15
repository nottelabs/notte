import json
from typing import Any
from unittest.mock import MagicMock, patch

import httpx
import pytest
from notte_sdk._generated import operations as api
from notte_sdk.endpoints.base import BaseClient
from notte_sdk.endpoints.sessions import RemoteSession, SessionsClient
from notte_sdk.types import (
    ProfileIndexedDbRule,
    ProfileResponse,
    SessionProfile,
    SessionProfileSaveRequest,
    SessionStartRequest,
)

from tests.sdk.test_async_sessions import SESSION_ROUTES, same_on_both

PROFILE = {
    "profile_id": "notte-profile-0123456789abcdef",
    "name": "github",
    "created_at": "2026-10-13T00:00:00Z",
    "updated_at": "2026-10-13T00:00:00Z",
    "persisted_domains": ["github.com"],
}


def _client() -> SessionsClient:
    client = object.__new__(SessionsClient)
    return client


def test_save_profile_endpoint_targets_session() -> None:
    endpoint = api.session_profile_save("session-id", SessionProfileSaveRequest())

    assert endpoint.path == "/sessions/session-id/profile/save"
    assert endpoint.method == "POST"
    assert endpoint.response is ProfileResponse


@pytest.mark.parametrize(
    ("data", "expected"),
    [
        ({"profile_id": "notte-profile-0123456789abcdef"}, {"profile_id": "notte-profile-0123456789abcdef"}),
        ({"name": "github"}, {"name": "github"}),
        ({}, {}),
    ],
)
def test_client_save_profile_sends_the_target(data: dict[str, str], expected: dict[str, str]) -> None:
    client = _client()
    with patch.object(BaseClient, "_send_checked", return_value=httpx.Response(200, json=PROFILE)) as request:
        profile = client.save_profile("session-id", **data)  # pyright: ignore[reportArgumentType]

    endpoint = request.call_args.args[0]
    assert endpoint.path == "/sessions/session-id/profile/save"
    assert endpoint.request.model_dump(exclude_none=True) == expected
    assert profile.profile_id == PROFILE["profile_id"]
    assert profile.persisted_domains == ["github.com"]


def test_remote_session_save_profile_forwards_only_given_target() -> None:
    session = object.__new__(RemoteSession)
    session.client = MagicMock()
    session.client.save_profile.return_value = ProfileResponse.model_validate(PROFILE)
    with patch.object(RemoteSession, "session_id", new="session-id"):
        profile = session.save_profile(name="github")

    session.client.save_profile.assert_called_once_with(session_id="session-id", name="github")
    assert profile.name == "github"


@pytest.mark.parametrize(
    "data",
    [
        {"profile_id": "existing", "name": "new"},
        {"profile_id": ""},
        {"name": ""},
        {"profile_id": "  "},
        {"name": " "},
    ],
)
def test_remote_save_profile_rejects_invalid_targets(data: dict[str, str]) -> None:
    session = object.__new__(RemoteSession)
    session.client = MagicMock()
    with pytest.raises(ValueError):
        session.save_profile(**data)
    session.client.save_profile.assert_not_called()


RULE = {"origin": "https://app.example.com", "database": "auth", "stores": ["session"], "keys": ["user"]}


@pytest.mark.parametrize(
    ("kwargs", "expected"),
    [
        # Without indexed_db the body has no such key, so older APIs see the same request.
        ({"name": "github"}, {"name": "github"}),
        ({"name": "github", "indexed_db": [RULE]}, {"name": "github", "indexed_db": [RULE]}),
        # A model rule leaves its unset stores and keys out.
        (
            {"indexed_db": [ProfileIndexedDbRule(origin="https://app.example.com", database="auth")]},
            {"indexed_db": [{"origin": "https://app.example.com", "database": "auth"}]},
        ),
        # An empty list is sent: it overrides the rules the session started with.
        ({"indexed_db": []}, {"indexed_db": []}),
    ],
    ids=["omitted", "dict-rule", "model-rule", "empty-override"],
)
def test_save_profile_sends_indexed_db(
    monkeypatch: pytest.MonkeyPatch, kwargs: dict[str, Any], expected: dict[str, Any]
) -> None:
    routes = {**SESSION_ROUTES}

    async def scenario(session: Any) -> list[Any]:
        await session.start()
        saved = await session.save_profile(**kwargs)
        await session.stop()
        return [saved]

    # The sync and async sessions send the same requests.
    exchange = same_on_both(monkeypatch, routes, scenario)
    (save,) = [call for call in exchange.calls if call.url.endswith("/profile/save")]
    assert json.loads(save.data) == expected


@pytest.mark.parametrize(
    "indexed_db",
    [
        [RULE] * 17,
        [{"origin": "https://app.example.com", "database": ""}],
        [{"origin": "https://app.example.com", "database": "d" * 257}],
        [{"origin": "https://app.example.com", "database": "auth", "stores": []}],
        [{"origin": "https://app.example.com", "database": "auth", "stores": ["s"] * 17}],
        [{"origin": "https://app.example.com", "database": "auth", "keys": []}],
        [{"origin": "https://app.example.com", "database": "auth", "keys": ["k"] * 65}],
        [{"origin": "https://app.example.com", "database": "auth", "keys": ["k" * 1025]}],
        [{"origin": "https://app.example.com", "database": "auth", "pattern": "*"}],
        [{"database": "auth"}],
    ],
    ids=[
        "too-many-rules",
        "empty-database",
        "long-database",
        "empty-stores",
        "too-many-stores",
        "empty-keys",
        "too-many-keys",
        "long-key",
        "extra-field",
        "no-origin",
    ],
)
def test_remote_save_profile_rejects_invalid_indexed_db(indexed_db: list[dict[str, Any]]) -> None:
    session = object.__new__(RemoteSession)
    session.client = MagicMock()
    with pytest.raises(ValueError):
        session.save_profile(indexed_db=indexed_db)  # pyright: ignore[reportArgumentType]
    session.client.save_profile.assert_not_called()


def test_indexed_db_on_start_needs_persist() -> None:
    rule = ProfileIndexedDbRule(origin="https://app.example.com", database="auth")
    with pytest.raises(ValueError, match="persist=True"):
        _ = SessionProfile(id="notte-profile-0123456789abcdef", indexed_db=[rule])
    with pytest.raises(ValueError, match="persist=True"):
        _ = SessionStartRequest(profile={"id": "notte-profile-0123456789abcdef", "indexed_db": [RULE]})  # pyright: ignore[reportArgumentType]
    # An empty list asks for nothing, so it needs no persist.
    assert SessionProfile(id="notte-profile-0123456789abcdef", indexed_db=[]).indexed_db == []


def test_indexed_db_rule_limits_match_the_api() -> None:
    profile = SessionProfile(id="notte-profile-0123456789abcdef", persist=True, indexed_db=[RULE] * 16)
    assert profile.indexed_db is not None and len(profile.indexed_db) == 16
    with pytest.raises(ValueError):
        _ = SessionProfile(id="notte-profile-0123456789abcdef", persist=True, indexed_db=[RULE] * 17)  # pyright: ignore[reportArgumentType]
    # Keys are exact strings: the empty string is a valid key; the origin is left to the API to normalize.
    rule = ProfileIndexedDbRule(
        origin="HTTPS://App.Example.com:443/", database="d" * 256, keys=[""], stores=["s" * 256]
    )
    assert rule.origin == "HTTPS://App.Example.com:443/"
