"""Request URLs stay on the configured API server, whatever IDs callers pass."""

import ast
from collections.abc import Callable
from pathlib import Path

import pytest
from notte_sdk import NotteClient
from notte_sdk._generated import operations as api
from notte_sdk.endpoints import managed_auth, personas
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


def _create_number(persona_id: str) -> NotteEndpoint[RawResponse]:
    return personas._create_number_endpoint(persona_id, {})  # pyright: ignore[reportPrivateUsage, reportReturnType]


def _delete_number(persona_id: str) -> NotteEndpoint[RawResponse]:
    return personas._delete_number_endpoint(persona_id)  # pyright: ignore[reportPrivateUsage, reportReturnType]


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
    (_create_number, "personas", f"{SERVER}/personas/{{}}/sms/number"),
    (_delete_number, "personas", f"{SERVER}/personas/{{}}/sms/number"),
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


@pytest.mark.parametrize(("factory", "resource", "url"), HAND_WRITTEN, ids=IDS)
@pytest.mark.parametrize(
    ("value", "escaped"), [("%2e%2e", "%252e%252e"), ("%2E.", "%252E."), ("/", "%2F"), ("../x", "..%2Fx")]
)
def test_encoded_dots_and_slashes_stay_one_segment(
    client: NotteClient,
    factory: Callable[[str], NotteEndpoint[RawResponse]],
    resource: str,
    url: str,
    value: str,
    escaped: str,
) -> None:
    assert _resource(client, resource).request_path(factory(value)) == url.format(escaped)


@pytest.mark.parametrize(
    "path",
    [
        "/personas/../sms/number",
        "/personas/./sms/number",
        "/personas/%2e%2e/sms/number",
        "/personas/%2E%2e/sms/number",
        "/personas/.%2E/sms/number",
        "/personas/%2e/sms/number",
        "/personas/p/sms/number/..",
        "//../sms/number",
        "///./sms/number",
        "connections/../operations/x",
        "connections/./x",
    ],
)
def test_dot_segments_are_refused_even_under_the_base(client: NotteClient, path: str) -> None:
    # A dot segment can only come from an ID that skipped `path_segment`; resolving it would
    # send the request to another route of the same server.
    with pytest.raises(ValueError, match="dot segment"):
        _ = client.managed_auth.request_path(NotteEndpoint(path=path, response=RawResponse, method="POST"))


ENDPOINTS_DIR = Path(personas.__file__).parent


def _quote_uses(source: str) -> list[str]:
    """Every `urllib.parse.quote*` the module reaches: imported by name, or through the module or an alias of it."""
    tree = ast.parse(source)
    modules: set[str] = set()  # names bound to the urllib.parse module
    found: list[str] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            modules |= {alias.asname for alias in node.names if alias.name == "urllib.parse" and alias.asname}
        elif isinstance(node, ast.ImportFrom) and node.module == "urllib":
            modules |= {alias.asname or alias.name for alias in node.names if alias.name == "parse"}
        elif isinstance(node, ast.ImportFrom) and node.module == "urllib.parse":
            found += [
                f"from urllib.parse import {alias.name}" for alias in node.names if alias.name.startswith("quote")
            ]
    for node in ast.walk(tree):
        if isinstance(node, ast.Attribute) and node.attr.startswith("quote"):
            base = node.value
            if isinstance(base, ast.Name) and base.id in modules:
                found.append(f"{base.id}.{node.attr}")
            elif isinstance(base, ast.Attribute) and base.attr == "parse":
                found.append(f"urllib.parse.{node.attr}")
    return found


@pytest.mark.parametrize(
    "source",
    [
        "from urllib.parse import quote",
        "from urllib.parse import quote_plus as q",
        "import urllib.parse\nurllib.parse.quote(x)",
        "import urllib.parse as up\nup.quote(x)",
        "from urllib import parse\nparse.quote(x)",
        "from urllib import parse as p\np.quote_plus(x)",
    ],
)
def test_quote_scan_finds_every_import_form(source: str) -> None:
    assert _quote_uses(source)


def test_quote_scan_ignores_other_quotes() -> None:
    assert _quote_uses("import shlex\nshlex.quote(x)\nfrom urllib.parse import urlsplit") == []


def test_endpoint_modules_build_path_ids_with_path_segment() -> None:
    """Hand-written endpoints encode IDs with `path_segment`, never `urllib.parse.quote` directly."""
    offenders = [
        f"{module.name}: {use}"
        for module in sorted(ENDPOINTS_DIR.glob("*.py"))
        if module.name != "base.py"
        for use in _quote_uses(module.read_text())
    ]
    assert offenders == []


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
