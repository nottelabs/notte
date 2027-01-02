"""Request URLs stay on the configured API server, whatever IDs callers pass."""

from collections.abc import Callable
from enum import Enum, StrEnum

import pytest
from notte_sdk import NotteClient
from notte_sdk._generated import operations as api
from notte_sdk.endpoints import managed_auth
from notte_sdk.endpoints.base import BaseClient, NotteEndpoint, RawResponse, path_segment
from notte_sdk.endpoints.functions import _FunctionsEndpoints  # pyright: ignore[reportPrivateUsage]
from notte_sdk.endpoints.sessions import SessionsClient, _steps_endpoint  # pyright: ignore[reportPrivateUsage]

SERVER = "https://api.example.test"
UUID = "3f2b8c1e-9a4d-4e7b-8c2a-1d5e6f7a8b9c"
RUN_UUID = "a1b2c3d4-e5f6-4a7b-8c9d-0e1f2a3b4c5d"

ABSOLUTE_URL_ID = "https://evil.test/c#"
TRAVERSAL_ID = "../../vaults/V/card#"
ESCAPED_ABSOLUTE = "https%3A%2F%2Fevil.test%2Fc%23"
ESCAPED_TRAVERSAL = "..%2F..%2Fvaults%2FV%2Fcard%23"


@pytest.fixture
def client() -> NotteClient:
    return NotteClient(api_key="test-api-key", server_url=SERVER)  # pragma: allowlist secret


def _create_run(function_id: str) -> NotteEndpoint[RawResponse]:
    return _FunctionsEndpoints._create_function_run_endpoint(function_id)  # pyright: ignore[reportPrivateUsage, reportReturnType]


def _start_run(function_id: str) -> NotteEndpoint[RawResponse]:
    return _FunctionsEndpoints._start_function_run_endpoint(function_id, RUN_UUID)  # pyright: ignore[reportPrivateUsage, reportReturnType]


def _debug_tab(session_id: str) -> NotteEndpoint[RawResponse]:
    return SessionsClient._session_debug_tab_endpoint(session_id=session_id)  # pyright: ignore[reportPrivateUsage, reportReturnType]


def _steps(session_id: str) -> NotteEndpoint[RawResponse]:
    return _steps_endpoint(session_id, cursor=None, limit=None)  # pyright: ignore[reportReturnType]


def _check(connection_id: str) -> NotteEndpoint[RawResponse]:
    return managed_auth._check_endpoint(connection_id)  # pyright: ignore[reportPrivateUsage, reportReturnType]


def _operation(operation_id: str) -> NotteEndpoint[RawResponse]:
    return managed_auth._operation_endpoint(operation_id)  # pyright: ignore[reportPrivateUsage, reportReturnType]


def _start_auth(connection_id: str) -> NotteEndpoint[RawResponse]:
    return managed_auth._start_endpoint(connection_id, "refresh", 0)  # pyright: ignore[reportPrivateUsage, reportReturnType]


def _generated_run(run_id: str) -> NotteEndpoint[RawResponse]:
    return api.download_run_payload(UUID, run_id, "input")  # pyright: ignore[reportReturnType]


# (endpoint factory, the client that sends it, the expected URL with `{}` for the escaped ID)
HAND_WRITTEN: list[tuple[Callable[[str], NotteEndpoint[RawResponse]], str, str]] = [
    (_create_run, "functions", f"{SERVER}/functions/{{}}/runs/create"),
    (_start_run, "functions", f"{SERVER}/functions/{{}}/runs/{RUN_UUID}"),
    (_debug_tab, "sessions", f"{SERVER}/sessions/{{}}/debug/tab"),
    (_steps, "sessions", f"{SERVER}/sessions/{{}}/steps"),
    (_check, "managed_auth", f"{SERVER}/managed-auth/connections/{{}}/check"),
    (_operation, "managed_auth", f"{SERVER}/managed-auth/operations/{{}}"),
    (_start_auth, "managed_auth", f"{SERVER}/managed-auth/connections/{{}}/refresh"),
]
IDS = [factory.__name__ for factory, _, _ in HAND_WRITTEN]


def _resource(client: NotteClient, name: str) -> BaseClient:
    resource: BaseClient = getattr(client, name)
    return resource


@pytest.mark.parametrize(("factory", "resource", "url"), HAND_WRITTEN, ids=IDS)
def test_uuid_ids_still_work(
    client: NotteClient, factory: Callable[[str], NotteEndpoint[RawResponse]], resource: str, url: str
) -> None:
    assert _resource(client, resource).request_path(factory(UUID)) == url.format(UUID)


@pytest.mark.parametrize(("factory", "resource", "url"), HAND_WRITTEN, ids=IDS)
@pytest.mark.parametrize(("value", "escaped"), [(ABSOLUTE_URL_ID, ESCAPED_ABSOLUTE), (TRAVERSAL_ID, ESCAPED_TRAVERSAL)])
def test_hand_written_ids_are_one_escaped_segment(
    client: NotteClient,
    factory: Callable[[str], NotteEndpoint[RawResponse]],
    resource: str,
    url: str,
    value: str,
    escaped: str,
) -> None:
    assert _resource(client, resource).request_path(factory(value)) == url.format(escaped)


@pytest.mark.parametrize("factory", [f for f, _, _ in HAND_WRITTEN] + [_generated_run], ids=IDS + ["generated"])
@pytest.mark.parametrize("value", ["", ".", "..", "id\n", "id\x00", "id\x7f"])
def test_dot_empty_and_control_ids_are_rejected(
    factory: Callable[[str], NotteEndpoint[RawResponse]], value: str
) -> None:
    with pytest.raises(ValueError, match="Invalid path parameter"):
        _ = factory(value)


def test_generated_ids_are_escaped(client: NotteClient) -> None:
    assert client.functions.request_path(_generated_run(TRAVERSAL_ID)) == (
        f"{SERVER}/functions/{UUID}/runs/{ESCAPED_TRAVERSAL}/payloads/input"
    )


def test_path_segment_keeps_ordinary_ids() -> None:
    assert path_segment(UUID) == UUID
    assert path_segment("a.b_c-d~e") == "a.b_c-d~e"
    assert path_segment("...") == "..."


@pytest.mark.parametrize(
    "path",
    [
        "https://evil.test/c",
        "http://api.example.test/sessions",
        "../vaults/V/card",
        "abc/../../vaults/V/card",
        "runs/../..",
    ],
)
def test_request_path_refuses_urls_off_the_server(client: NotteClient, path: str) -> None:
    with pytest.raises(ValueError, match="outside the API server"):
        _ = client.sessions.request_path(NotteEndpoint(path=path, response=RawResponse, method="GET"))


def test_leading_slashes_stay_on_the_server(client: NotteClient) -> None:
    endpoint = NotteEndpoint(path="//evil.test/c", response=RawResponse, method="GET")
    assert client.sessions.request_path(endpoint) == f"{SERVER}/evil.test/c"


def test_request_path_keeps_the_server_base_path() -> None:
    client = NotteClient(api_key="test-api-key", server_url=f"{SERVER}/api/v1")  # pragma: allowlist secret
    endpoint = NotteEndpoint(path="/personas/p", response=RawResponse, method="GET")
    assert client.sessions.request_path(endpoint) == f"{SERVER}/api/v1/personas/p"
    with pytest.raises(ValueError, match="outside the API server"):
        _ = client.sessions.request_path(NotteEndpoint(path="/../admin", response=RawResponse, method="GET"))


def test_dot_segments_in_the_server_url_are_resolved() -> None:
    client = NotteClient(api_key="test-api-key", server_url=f"{SERVER}/api/./v1")  # pragma: allowlist secret
    endpoint = NotteEndpoint(path="/personas/p", response=RawResponse, method="GET")
    assert client.sessions.request_path(endpoint) == f"{SERVER}/api/v1/personas/p"


@pytest.mark.parametrize(
    "path",
    [
        f"{SERVER}/api/v1/../admin",
        f"{SERVER}/api/v1/%2e%2e/admin",
        f"{SERVER}/api/v1/personas/%2E./../../admin",
        f"{SERVER}/api/v10/personas",
    ],
)
def test_absolute_paths_are_resolved_before_the_base_check(path: str) -> None:
    client = NotteClient(api_key="test-api-key", server_url=f"{SERVER}/api/v1")  # pragma: allowlist secret
    with pytest.raises(ValueError, match="outside the API server"):
        _ = client.sessions.request_path(NotteEndpoint(path=path, response=RawResponse, method="GET"))


class _Color(Enum):
    RED = ".."


class _Kind(StrEnum):
    SESSION = "sess"


class _NeverEqual(str):
    """A string that compares unequal to everything, so `value in ("..",)` cannot see its dots."""

    def __eq__(self, other: str) -> bool:  # pyright: ignore[reportIncompatibleMethodOverride]
        return False

    def __hash__(self) -> int:
        return 0

    def __iter__(self):  # pyright: ignore[reportIncompatibleMethodOverride]
        return iter(())


# Every kind of value that is not a string: what a parsed JSON field can hold, and the byte and enum types.
NotString = dict[str, str] | list[str] | int | float | bytes | bytearray | _Color
NOT_STRINGS: list[NotString] = [
    {"../../vaults/V#": ""},
    [".."],
    ["a", "b"],
    [],
    12,
    1.5,
    True,
    b"",
    b"..",
    bytearray(b".."),
    _Color.RED,
]


@pytest.mark.parametrize("factory", [f for f, _, _ in HAND_WRITTEN] + [_generated_run], ids=IDS + ["generated"])
@pytest.mark.parametrize("value", NOT_STRINGS, ids=[repr(v) for v in NOT_STRINGS])
def test_ids_that_are_not_strings_are_rejected(
    factory: Callable[[str], NotteEndpoint[RawResponse]], value: NotString
) -> None:
    with pytest.raises(TypeError, match="Invalid path parameter: an ID must be a string"):
        _ = factory(value)  # pyright: ignore[reportArgumentType]


@pytest.mark.parametrize(
    "value", [_NeverEqual(".."), _NeverEqual(""), _NeverEqual("id\n")], ids=["dots", "empty", "control"]
)
def test_string_subclasses_are_checked_as_plain_strings(value: str) -> None:
    with pytest.raises(ValueError, match="Invalid path parameter"):
        _ = path_segment(value)


def test_a_missing_id_is_not_a_segment() -> None:
    # Endpoints with an optional ID (the debug tab) leave it out of the path before this check.
    with pytest.raises(TypeError, match="an ID must be a string, not NoneType"):
        _ = path_segment(None)  # pyright: ignore[reportArgumentType]


def test_string_enums_are_their_value() -> None:
    segment = path_segment(_Kind.SESSION)
    assert segment == "sess" and type(segment) is str
