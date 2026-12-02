import datetime as dt
import json
import re
from typing import Any, get_args

import pytest
from notte_core.actions import BrowserAction, ClickAction
from notte_core.config import PlaywrightProxySettings
from notte_core.observation import Observation, Screenshot
from notte_core.snapshot import SnapshotMetadata, ViewportData
from notte_core.space import ActionSpace, SpaceCategory
from notte_sdk.types import (
    ObserveResponse,
    ReplayResponse,
    SessionOs,
    SessionResponse,
    SessionStartRequest,
)
from pydantic import BaseModel, ValidationError


def test_observation_fields_match_response_types():
    """
    Ensure all fields in Observation have corresponding fields in ObserveResponseDict/ObserveResponse.
    This test will fail if a new field is added to Observation but not to the response types.
    """
    # Get all field names from Observation
    observation_fields = Observation.model_fields.keys()

    # Remove internal fields that start with '_'
    observation_fields = {f for f in observation_fields if not f.startswith("_")}

    # Create a sample observation with all fields filled
    sample_data = {
        "metadata": {
            "url": "https://example.com",
            "title": "Test Page",
            "timestamp": dt.datetime.now(),
            "viewport": {
                "scroll_x": 0,
                "scroll_y": 0,
                "viewport_width": 1000,
                "viewport_height": 1000,
                "total_width": 1000,
                "total_height": 1000,
            },
            "tabs": [],
        },
        "screenshot": {"raw": Observation.empty().screenshot.raw},
        "data": {
            "markdown": "test data",
        },
        "progress": {
            "current_step": 0,
            "max_steps": 10,
        },
    }

    # Try to create ObserveResponseDict with these fields
    response_dict = {
        "started_at": dt.datetime.now(),
        "ended_at": dt.datetime.now(),
        **sample_data,
        "space": {
            "description": "test space",
            "interaction_actions": [],
            "category": None,
            "browser_actions": BrowserAction.list(),
        },
    }

    # This will raise a type error if any required fields are missing
    response = ObserveResponse.model_validate(response_dict)

    # Check that all Observation fields exist in ObserveResponse
    response_fields = set(response.model_fields.keys())
    missing_fields = observation_fields - response_fields

    assert not missing_fields, f"Fields {missing_fields} exist in Observation but not in ObserveResponse"


class _TestSchema(BaseModel):
    key: str
    value: int


class TestSchemaList(BaseModel):
    items: list[_TestSchema]


def test_observe_response_from_observation():
    obs = Observation(
        started_at=dt.datetime.now(),
        ended_at=dt.datetime.now(),
        metadata=SnapshotMetadata(
            url="https://www.google.com",
            title="Google",
            timestamp=dt.datetime.now(),
            viewport=ViewportData(
                scroll_x=0,
                scroll_y=0,
                viewport_width=1000,
                viewport_height=1000,
                total_width=1000,
                total_height=1000,
            ),
            tabs=[],
        ),
        screenshot=Screenshot(raw=Observation.empty().screenshot.raw),
        space=ActionSpace(
            description="test space",
            category=SpaceCategory.OTHER,
            interaction_actions=[
                ClickAction(
                    id="L0",
                    description="my_test_description_0",
                    category="my_test_category_0",
                ),
                ClickAction(
                    id="L1",
                    description="my_test_description_1",
                    category="my_test_category_1",
                ),
            ],
        ),
    )

    response = obs
    assert response.metadata.title == "Google"
    assert response.metadata.url == "https://www.google.com"
    assert response.screenshot.raw == Observation.empty().screenshot.raw
    assert response.space is not None
    assert response.space.description == "test space"
    assert response.space.category == "other"
    assert obs.space is not None
    assert response.space.interaction_actions == obs.space.interaction_actions


def test_replay_response():
    replay = ReplayResponse(
        mp4_url="https://example.com/replay.mp4",
        playlist_content="#EXTM3U\n#EXT-X-VERSION:3",
        expires_at="2024-03-21T00:00:00Z",
        video_start_ms=0,
        video_duration_ms=5000,
    )
    assert replay.mp4_url == "https://example.com/replay.mp4"
    assert replay.playlist_content == "#EXTM3U\n#EXT-X-VERSION:3"
    assert replay.expires_at == "2024-03-21T00:00:00Z"
    assert replay.video_start_ms == 0
    assert replay.video_duration_ms == 5000

    # Presigned URLs should be hidden from repr
    r = repr(replay)
    assert "example.com/replay.mp4" not in r
    assert "#EXTM3U" not in r

    # All fields optional except inheriting from SdkResponse
    minimal = ReplayResponse()
    assert minimal.mp4_url is None
    assert minimal.expires_at is None


@pytest.mark.parametrize(
    "proxies",
    [
        True,
        [{"type": "notte"}],
        [{"type": "notte", "country": "us"}],
    ],
)
def test_default_proxy_settings_notte(proxies: list[dict[str, Any]]):
    """Test Notte proxy settings including backward compatibility with old geolocation syntax."""
    proxy_settings = SessionStartRequest.model_validate({"proxies": proxies})
    with pytest.raises(NotImplementedError, match="Notte proxy only supported in cloud"):
        proxy_settings.playwright_proxy


def test_default_proxy_settings_external():
    proxy_settings = SessionStartRequest.model_validate(
        {"proxies": [{"type": "external", "server": "http://localhost:8080"}]}
    )
    assert proxy_settings.playwright_proxy == PlaywrightProxySettings(
        server="http://localhost:8080", bypass=None, username=None, password=None
    )


@pytest.mark.parametrize("proxies", [False, []])
def test_default_proxy_should_be_disabled(proxies: list[dict[str, Any]]):
    proxy_settings = SessionStartRequest.model_validate({"proxies": proxies})
    assert proxy_settings.playwright_proxy is None


def test_multiple_proxies_should_raise_error():
    with pytest.raises(ValueError, match="Multiple proxies are not supported yet. Got 2 proxies."):
        request = SessionStartRequest.model_validate({"proxies": [{"type": "notte"}, {"type": "notte"}]})
        _ = request.playwright_proxy


def test_unknown_proxy_type_should_raise_error():
    with pytest.raises(ValidationError, match="validation errors for SessionStartRequest"):
        _ = SessionStartRequest.model_validate({"proxies": [{"type": "unknown"}]})


def test_cdp_url_with_headless_false_should_raise_error(monkeypatch):
    assert_start_api_validation(monkeypatch, {"cdp_url": "ws://localhost:9222", "headless": False})


def test_cdp_url_does_not_send_configured_viewport_defaults():
    request = SessionStartRequest.from_data({"cdp_url": "ws://localhost:9222"})
    payload = request.model_dump(exclude_none=True)

    assert "viewport_width" not in payload
    assert "viewport_height" not in payload
    assert "proxies" not in payload
    assert request.proxies is False


def test_cdp_url_rejects_notte_proxies(monkeypatch):
    assert_start_api_validation(monkeypatch, {"cdp_url": "ws://localhost:9222", "proxies": True})


@pytest.mark.parametrize("width,height", [(1920, 1080), (1280, 720)])
def test_cdp_url_rejects_explicit_viewport(monkeypatch, width: int, height: int):
    assert_start_api_validation(
        monkeypatch, {"cdp_url": "ws://localhost:9222", "viewport_width": width, "viewport_height": height}
    )


def test_cdp_url_accepts_explicit_none_viewport():
    request = SessionStartRequest(cdp_url="ws://localhost:9222", viewport_width=None, viewport_height=None)
    assert request.viewport_width is None
    assert request.viewport_height is None


def test_remote_headless_true_is_accepted_for_legacy_sdks_but_not_serialized():
    request = SessionStartRequest.from_data({"headless": True})
    assert "headless" not in request.model_dump()


def test_advanced_stealth_is_public_but_headless_response_is_hidden_from_schema():
    assert "advanced_stealth" in SessionStartRequest.model_json_schema()["properties"]
    assert "advanced_stealth" not in SessionStartRequest().model_dump()
    assert SessionStartRequest(advanced_stealth=True).model_dump()["advanced_stealth"] is True
    assert "headless" not in SessionStartRequest.model_json_schema()["properties"]
    assert "headless" not in SessionResponse.model_json_schema()["properties"]
    assert _session_response(dt.timedelta()).model_dump()["headless"] is True


def test_os_is_sent_only_when_set():
    assert "os" in SessionStartRequest.model_json_schema()["properties"]
    assert "os" not in SessionStartRequest().model_dump()
    assert SessionStartRequest(os="macos").model_dump()["os"] == "macos"
    with pytest.raises(ValueError):
        _ = SessionStartRequest.model_validate({"os": "linux"})


def test_session_os_accepts_android():
    assert "android" in get_args(SessionOs)
    assert "android" in str(SessionStartRequest.model_json_schema()["properties"]["os"])
    assert SessionStartRequest(os="android").model_dump()["os"] == "android"


def _sent_start_payload(monkeypatch, data: dict[str, Any]) -> dict[str, Any]:
    from notte_sdk import NotteClient
    from notte_sdk.errors import NotteAPIError

    from tests.sdk.test_generated_endpoints import fake

    api = fake(monkeypatch, {"detail": "stop after sending"}, 422)
    with pytest.raises(NotteAPIError):
        NotteClient(api_key="test").sessions.start(**data)  # pragma: allowlist secret
    assert len(api.calls) == 1
    return json.loads(api.calls[0].data)


def test_android_start_does_not_send_default_viewport(monkeypatch):
    payload = _sent_start_payload(monkeypatch, {"os": "android"})
    assert payload["os"] == "android"
    assert "viewport_width" not in payload
    assert "viewport_height" not in payload

    request = SessionStartRequest(os="android")
    assert request.viewport_width is None
    assert request.viewport_height is None
    assert "viewport_width" not in request.model_dump(exclude_none=True)


def test_android_validation_leaves_the_callers_dict_alone():
    data = {"os": "android"}
    _ = SessionStartRequest.model_validate(data)
    assert data == {"os": "android"}
    # Reused for a desktop session, it still gets the default viewport.
    data["os"] = "windows"
    assert SessionStartRequest.model_validate(data).viewport_width == SessionStartRequest().viewport_width


@pytest.mark.parametrize("os", ["windows", "macos", None])
def test_other_os_start_sends_only_the_callers_viewport(monkeypatch, os: str | None):
    # A remote start sends only the caller's fields: the API applies its own viewport defaults.
    payload = _sent_start_payload(monkeypatch, {} if os is None else {"os": os})
    assert "viewport_width" not in payload
    assert "viewport_height" not in payload
    assert payload.get("os") == os

    sized = {"viewport_width": 1280, "viewport_height": 720}
    payload = _sent_start_payload(monkeypatch, sized if os is None else {"os": os, **sized})
    assert (payload["viewport_width"], payload["viewport_height"]) == (1280, 720)


def test_android_start_sends_explicit_viewport(monkeypatch):
    # The API refuses an explicit viewport for an android session with a clear error.
    payload = _sent_start_payload(monkeypatch, {"os": "android", "viewport_width": 412, "viewport_height": 915})
    assert payload["viewport_width"] == 412
    assert payload["viewport_height"] == 915


@pytest.mark.parametrize(
    "extra",
    [{"viewport_width": 412, "viewport_height": 915}, {"aspect_ratio": "16:9"}],
)
def test_android_request_rejects_explicit_viewport(extra: dict[str, Any]):
    with pytest.raises(ValueError, match="os='android' cannot be set together with"):
        _ = SessionStartRequest.model_validate({"os": "android", **extra})


# ABNF `duration` rule from RFC 3339 Appendix A, which is what JSON Schema's
# `duration` format is defined against. Integer components only.
RFC_3339_DURATION = re.compile(r"^P(?!$)((\d+Y)?(\d+M)?(\d+D)?(T(?=\d)(\d+H)?(\d+M)?(\d+S)?)?|(\d+W)?)$")


def _session_response(duration: dt.timedelta) -> SessionResponse:
    now = dt.datetime.now(dt.UTC)
    return SessionResponse(
        session_id="0d5b2f2f-0f6e-4c1e-9d4b-3a1f1f0b2c3d",
        idle_timeout_minutes=3,
        created_at=now,
        last_accessed_at=now,
        status="active",
        duration=duration,
        headless=True,
    )


@pytest.mark.parametrize("mode", ["validation", "serialization"])
def test_session_duration_schema_declares_no_format(mode: Any):
    """`duration` must not claim a `format` its serialized value cannot satisfy.

    Pydantic annotates timedelta as `format: "duration"`, but we serialize with
    sub-second precision, which RFC 3339 Appendix A does not allow. Clients that
    assert formats (e.g. the MCP SDKs via ajv-formats) reject the whole payload.
    """
    schema = SessionResponse.model_json_schema(mode=mode)["properties"]["duration"]
    assert schema["type"] == "string"
    assert "format" not in schema


def test_session_duration_keeps_sub_second_precision():
    """The wire value is unchanged: a sub-second ISO 8601 duration that round-trips."""
    response = _session_response(dt.timedelta(seconds=41.286072))
    serialized = response.model_dump(mode="json")["duration"]

    assert serialized == "PT41.286072S"
    # The value is deliberately outside the RFC 3339 grammar; that is why the
    # `format` assertion is dropped rather than the precision.
    assert RFC_3339_DURATION.match(serialized) is None
    assert SessionResponse.model_validate_json(response.model_dump_json()).duration == response.duration


def test_session_response_serializes_error_close_reason():
    response = _session_response(dt.timedelta(seconds=1)).model_copy(
        update={"status": "closed", "close_reason": "error"}
    )

    assert response.model_dump(mode="json")["close_reason"] == "error"
    assert SessionResponse.model_validate_json(response.model_dump_json()).close_reason == "error"


def assert_start_api_validation(monkeypatch, data):
    from notte_sdk import NotteClient
    from notte_sdk.errors import NotteAPIError

    from tests.sdk.test_generated_endpoints import fake

    api = fake(monkeypatch, {"detail": "invalid session input"}, 422)
    with pytest.raises(NotteAPIError) as error:
        NotteClient(api_key="test").sessions.start(**data)  # pragma: allowlist secret
    assert error.value.status_code == 422
    assert len(api.calls) == 1
