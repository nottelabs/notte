"""Client-side checks of a profile's `indexed_db` rules, mirroring the API's limits.

The start bodies these rules produce are in test_session_start_body.py.
"""

from typing import Any

import pytest
from notte_sdk.types import ProfileIndexedDbRule, SessionProfile, SessionStartRequest

PROFILE_ID = "notte-profile-0123456789abcdef"
RULE = {"origin": "https://app.example.com", "database": "auth", "stores": ["session"], "keys": ["user"]}


def test_indexed_db_needs_persist() -> None:
    rule = ProfileIndexedDbRule(origin="https://app.example.com", database="auth")
    with pytest.raises(ValueError, match="persist=True"):
        _ = SessionProfile(id=PROFILE_ID, indexed_db=[rule])
    with pytest.raises(ValueError, match="persist=True"):
        _ = SessionStartRequest(profile={"id": PROFILE_ID, "indexed_db": [RULE]})  # pyright: ignore[reportArgumentType]
    # An empty list asks for nothing, so it needs no persist.
    assert SessionProfile(id=PROFILE_ID, indexed_db=[]).indexed_db == []


@pytest.mark.parametrize(
    "rule",
    [
        {"origin": "https://app.example.com", "database": ""},
        {"origin": "https://app.example.com", "database": "d" * 257},
        {"origin": "https://app.example.com", "database": "auth", "stores": []},
        {"origin": "https://app.example.com", "database": "auth", "stores": [""]},
        {"origin": "https://app.example.com", "database": "auth", "stores": ["s"] * 17},
        {"origin": "https://app.example.com", "database": "auth", "keys": []},
        {"origin": "https://app.example.com", "database": "auth", "keys": ["k"] * 65},
        {"origin": "https://app.example.com", "database": "auth", "keys": ["k" * 1025]},
        {"origin": "https://app.example.com", "database": "auth", "pattern": "*"},
        {"database": "auth"},
    ],
    ids=[
        "empty-database",
        "long-database",
        "empty-stores",
        "empty-store-name",
        "too-many-stores",
        "empty-keys",
        "too-many-keys",
        "long-key",
        "extra-field",
        "no-origin",
    ],
)
def test_invalid_rules_are_rejected(rule: dict[str, Any]) -> None:
    with pytest.raises(ValueError):
        _ = SessionProfile(id=PROFILE_ID, persist=True, indexed_db=[rule])  # pyright: ignore[reportArgumentType]


def test_rule_limits_match_the_api() -> None:
    profile = SessionProfile(id=PROFILE_ID, persist=True, indexed_db=[RULE] * 16)  # pyright: ignore[reportArgumentType]
    assert profile.indexed_db is not None and len(profile.indexed_db) == 16
    with pytest.raises(ValueError):
        _ = SessionProfile(id=PROFILE_ID, persist=True, indexed_db=[RULE] * 17)  # pyright: ignore[reportArgumentType]
    # Keys are exact strings, so the empty string is a key. The API normalizes the origin.
    rule = ProfileIndexedDbRule(
        origin="HTTPS://App.Example.com:443/", database="d" * 256, keys=[""], stores=["s" * 256] * 16
    )
    assert rule.origin == "HTTPS://App.Example.com:443/"


def test_unset_fields_are_not_dumped() -> None:
    # Older APIs forbid unknown fields: a profile without rules must not send indexed_db, even as null.
    assert SessionProfile(id=PROFILE_ID).model_dump() == {"id": PROFILE_ID, "persist": False}
    rule = ProfileIndexedDbRule(origin="https://app.example.com", database="auth")
    assert rule.model_dump() == {"origin": "https://app.example.com", "database": "auth"}
