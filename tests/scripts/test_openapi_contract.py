"""The OpenAPI contract check matches API properties to model fields through their aliases."""

import copy
import importlib.util
import io
import json
import subprocess
import threading
import urllib.error
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Annotated, Any, TypeAlias

import pytest
from pydantic import AliasChoices, BaseModel, Field

ROOT = Path(__file__).parents[2]
spec = importlib.util.spec_from_file_location("openapi_contract", ROOT / "scripts/openapi_contract.py")
assert spec and spec.loader
contract = importlib.util.module_from_spec(spec)
spec.loader.exec_module(contract)


def test_fetch_is_an_ordering_only_noop_but_keeps_real_changes(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    document = json.loads((ROOT / "tests/data/openapi-order/input.json").read_text())
    monkeypatch.setattr(contract, "REPO_ROOT", tmp_path)
    monkeypatch.setattr(contract, "SNAPSHOT", tmp_path / "openapi.json")
    monkeypatch.setattr(contract.sys, "argv", ["openapi_contract.py", "--fetch"])
    monkeypatch.setattr(contract, "download", lambda _: document)
    monkeypatch.setattr(contract, "api_version", lambda: "1")
    assert contract.main() == 0
    before = contract.SNAPSHOT.read_bytes()
    assert list(json.loads(before)["components"]["schemas"]["Zebra"]["properties"]) == ["z", "a"]
    document = json.loads(json.dumps(document), object_pairs_hook=lambda pairs: dict(reversed(pairs)))
    assert contract.main() == 0
    assert contract.SNAPSHOT.read_bytes() == before
    document["components"]["schemas"]["Zebra"]["properties"]["a"]["minimum"] = 2
    assert contract.main() == 0
    assert contract.SNAPSHOT.read_bytes() != before
    assert list(json.loads(contract.SNAPSHOT.read_text())["components"]["schemas"]["Zebra"]["properties"]) == ["a", "z"]


@pytest.mark.parametrize("change", ["add", "remove", "type", "default", "required", "constraint", "tuple", "examples"])
def test_fetch_keeps_real_contract_changes(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, change: str) -> None:
    document = json.loads((ROOT / "tests/data/openapi-order/input.json").read_text())
    snapshot = tmp_path / "openapi.json"
    original = json.dumps(document, indent=4) + "\n"
    snapshot.write_text(original)
    updated = copy.deepcopy(document)
    model = updated["components"]["schemas"]["Zebra"]
    if change == "add":
        model["properties"]["new_field"] = {"type": "boolean"}
    elif change == "remove":
        del model["properties"]["z"]
    elif change == "type":
        model["properties"]["a"]["type"] = "number"
    elif change == "default":
        model["properties"]["z"]["default"] = "changed"
    elif change == "required":
        model["required"].pop()
    elif change == "constraint":
        model["properties"]["a"]["minimum"] = 2
    elif change == "tuple":
        updated["components"]["schemas"]["Alpha"]["prefixItems"].reverse()
    else:
        updated["components"]["schemas"]["Alpha"]["examples"].reverse()
    monkeypatch.setattr(contract, "REPO_ROOT", tmp_path)
    monkeypatch.setattr(contract, "SNAPSHOT", snapshot)
    monkeypatch.setattr(contract.sys, "argv", ["openapi_contract.py", "--fetch"])
    monkeypatch.setattr(contract, "download", lambda _: updated)
    monkeypatch.setattr(contract, "api_version", lambda: "1")
    assert contract.main() == 0
    assert json.loads(snapshot.read_text()) == updated
    assert snapshot.read_text() != original


def test_fetch_dry_run_reports_real_changes_without_writing(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    document = json.loads((ROOT / "tests/data/openapi-order/input.json").read_text())
    snapshot = tmp_path / "openapi.json"
    original = json.dumps(document, indent=4) + "\n"
    snapshot.write_text(original)
    published = copy.deepcopy(document)
    monkeypatch.setattr(contract, "REPO_ROOT", tmp_path)
    monkeypatch.setattr(contract, "SNAPSHOT", snapshot)
    monkeypatch.setattr(contract.sys, "argv", ["openapi_contract.py", "--fetch", "--dry-run"])
    monkeypatch.setattr(contract, "download", lambda _: published)
    monkeypatch.setattr(contract, "api_version", lambda: document["info"]["version"])
    assert contract.main() == 0
    # Key order is not a change, as for the refresh itself.
    published = json.loads(json.dumps(document), object_pairs_hook=lambda pairs: dict(reversed(pairs)))
    assert contract.main() == 0
    published["components"]["schemas"]["Zebra"]["properties"]["a"]["minimum"] = 2
    assert contract.main() == contract.OUTDATED
    assert snapshot.read_text() == original


def test_fetch_dry_run_ignores_the_version_the_refresh_stamps(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    document = json.loads((ROOT / "tests/data/openapi-order/input.json").read_text())
    contract.stamp_api_version(document, "1.2.3")
    snapshot = tmp_path / "openapi.json"
    snapshot.write_text(json.dumps(document))
    published = copy.deepcopy(document)
    contract.stamp_api_version(published, "1.2.2")
    monkeypatch.setattr(contract, "REPO_ROOT", tmp_path)
    monkeypatch.setattr(contract, "SNAPSHOT", snapshot)
    monkeypatch.setattr(contract.sys, "argv", ["openapi_contract.py", "--fetch", "--dry-run"])
    monkeypatch.setattr(contract, "download", lambda _: published)
    monkeypatch.setattr(contract, "api_version", lambda: "1.2.3")
    assert contract.main() == 0


def test_fetch_dry_run_without_a_snapshot_is_outdated(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    snapshot = tmp_path / "openapi" / "openapi.json"
    monkeypatch.setattr(contract, "REPO_ROOT", tmp_path)
    monkeypatch.setattr(contract, "SNAPSHOT", snapshot)
    monkeypatch.setattr(contract.sys, "argv", ["openapi_contract.py", "--fetch", "--dry-run"])
    monkeypatch.setattr(contract, "download", lambda _: {"info": {"version": "1"}})
    monkeypatch.setattr(contract, "api_version", lambda: "1")
    assert contract.main() == contract.OUTDATED
    assert not snapshot.parent.exists()


def test_fetch_dry_run_writes_nothing_with_other_writes(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    document = json.loads((ROOT / "tests/data/openapi-order/input.json").read_text())
    snapshot = tmp_path / "openapi.json"
    original = json.dumps(document, indent=4) + "\n"
    snapshot.write_text(original)
    monkeypatch.setattr(contract, "REPO_ROOT", tmp_path)
    monkeypatch.setattr(contract, "SNAPSHOT", snapshot)
    monkeypatch.setattr(contract.sys, "argv", ["openapi_contract.py", "--fetch", "--dry-run", "--stamp-version"])
    monkeypatch.setattr(contract, "download", lambda _: copy.deepcopy(document))
    monkeypatch.setattr(contract, "api_version", lambda: document["info"]["version"])
    assert contract.main() == 0
    assert snapshot.read_text() == original


def _commit_snapshot(repo: Path, document: dict[str, Any], subject: str) -> None:
    snapshot = repo / "openapi" / "openapi.json"
    snapshot.parent.mkdir(exist_ok=True)
    snapshot.write_text(json.dumps(document, indent=2) + "\n")
    git = ["git", "-C", str(repo), "-c", "user.name=t", "-c", "user.email=t@example.com"]
    subprocess.run([*git, "add", "-A"], check=True)
    subprocess.run([*git, "commit", "--quiet", "--no-gpg-sign", "-m", subject], check=True)


def _snapshot_history(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, *subjects: str) -> list[dict[str, Any]]:
    """A repository whose snapshot gains one property per commit; returns each committed version."""
    subprocess.run(["git", "init", "--quiet", str(tmp_path)], check=True)
    document = json.loads((ROOT / "tests/data/openapi-order/input.json").read_text())
    contract.stamp_api_version(document, "1")
    versions = []
    for index, subject in enumerate(subjects):
        document = copy.deepcopy(document)
        document["components"]["schemas"]["Zebra"]["properties"][f"field_{index}"] = {"type": "boolean"}
        _commit_snapshot(tmp_path, document, subject)
        versions.append(document)
    monkeypatch.setattr(contract, "REPO_ROOT", tmp_path)
    monkeypatch.setattr(contract, "SNAPSHOT", tmp_path / "openapi" / "openapi.json")
    monkeypatch.setattr(contract, "api_version", lambda: "1")
    return versions


def _head(repo: Path, back: int) -> str:
    return subprocess.run(
        ["git", "-C", str(repo), "rev-parse", "--short=12", f"HEAD~{back}"], check=True, capture_output=True, text=True
    ).stdout.strip()


@pytest.mark.parametrize("dry_run", [True, False])
def test_fetch_keeps_a_snapshot_main_changed_before_the_api(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], dry_run: bool
) -> None:
    # A pull request changed the snapshot (with notte_core) after the last refresh, and a release
    # stamped it; the API still publishes the snapshot from before that pull request.
    versions = _snapshot_history(
        tmp_path,
        monkeypatch,
        "chore: refresh the OpenAPI snapshot (#1)",
        "Add pointer gesture actions (#2)",
        "chore: advance Python packages to 1.0.1.dev0 (#3)",
    )
    current = contract.SNAPSHOT.read_text()
    published = copy.deepcopy(versions[0])
    contract.stamp_api_version(published, "0.9")  # the API's own notte version
    monkeypatch.setattr(contract, "download", lambda _: copy.deepcopy(published))
    monkeypatch.setattr(contract.sys, "argv", ["openapi_contract.py", "--fetch", *(["--dry-run"] if dry_run else [])])
    monkeypatch.setenv("GITHUB_ACTIONS", "true")
    assert contract.main() == 0
    assert contract.SNAPSHOT.read_text() == current
    output = capsys.readouterr().out.splitlines()[-1]
    assert output.startswith("::warning::")
    assert f"{_head(tmp_path, 1)} Add pointer gesture actions (#2)" in output


def test_fetch_takes_a_schema_the_api_went_back_to_after_a_refresh(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # The newer snapshot came from a refresh, so the API served it: going back is a real change.
    versions = _snapshot_history(
        tmp_path,
        monkeypatch,
        "chore: refresh the OpenAPI snapshot (#1)",
        "chore: refresh the OpenAPI snapshot (#2)",
    )
    monkeypatch.setattr(contract, "download", lambda _: copy.deepcopy(versions[0]))
    monkeypatch.setattr(contract.sys, "argv", ["openapi_contract.py", "--fetch", "--dry-run"])
    assert contract.main() == contract.OUTDATED


def _fetch(monkeypatch: pytest.MonkeyPatch, published: dict[str, Any], *flags: str) -> int:
    monkeypatch.setattr(contract, "download", lambda _: copy.deepcopy(published))
    monkeypatch.setattr(contract.sys, "argv", ["openapi_contract.py", "--fetch", *flags])
    return contract.main()


def test_fetch_defers_a_mixed_schema_until_the_api_catches_up(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    # The API has a new description but does not yet serve field_1, which main added.
    versions = _snapshot_history(
        tmp_path, monkeypatch, "chore: refresh the OpenAPI snapshot (#1)", "Add pointer gesture actions (#2)"
    )
    published = copy.deepcopy(versions[0])
    published["components"]["schemas"]["Zebra"]["description"] = "Changed by the API"
    original = contract.SNAPSHOT.read_bytes()
    monkeypatch.setenv("GITHUB_ACTIONS", "true")

    for flags in (("--dry-run",), ()):
        assert _fetch(monkeypatch, published, *flags) == 0
        assert contract.SNAPSHOT.read_bytes() == original
        out = capsys.readouterr().out
        assert "::warning::" in out and "/components/schemas/Zebra/properties" in out
        assert "refresh is deferred" in out

    # Use the complete API document in API order once the held field is published.
    props = copy.deepcopy(versions[1]["components"]["schemas"]["Zebra"]["properties"])
    published["components"]["schemas"]["Zebra"]["properties"] = dict(reversed(list(props.items())))
    assert _fetch(monkeypatch, published, "--dry-run") == contract.OUTDATED
    assert contract.SNAPSHOT.read_bytes() == original
    assert _fetch(monkeypatch, published) == 0
    assert contract.SNAPSHOT.read_text() == json.dumps(published, indent=2, ensure_ascii=False) + "\n"


def test_fetch_defers_a_mixed_schema_when_main_removed_an_object(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    (before,) = _snapshot_history(tmp_path, monkeypatch, "chore: refresh the OpenAPI snapshot (#1)")
    after = copy.deepcopy(before)
    del after["components"]["schemas"]["Zebra"]
    _commit_snapshot(tmp_path, after, "Remove Zebra (#2)")
    published = copy.deepcopy(before)
    published["components"]["schemas"]["Zebra"]["description"] = "Changed by the API"
    original = contract.SNAPSHOT.read_bytes()

    assert _fetch(monkeypatch, published) == 0
    assert contract.SNAPSHOT.read_bytes() == original
    assert "/components/schemas/Zebra/properties" in capsys.readouterr().out


def test_fetch_takes_a_schema_main_never_had(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    versions = _snapshot_history(
        tmp_path, monkeypatch, "chore: refresh the OpenAPI snapshot (#1)", "Add pointer gesture actions (#2)"
    )
    published = copy.deepcopy(versions[1])
    published["components"]["schemas"]["Zebra"]["properties"]["field_1"] = {"type": "string"}
    assert _fetch(monkeypatch, published) == 0
    assert json.loads(contract.SNAPSHOT.read_text()) == published


@pytest.mark.parametrize("published_type", ["string", "integer"])
def test_fetch_checks_published_children_when_main_replaced_an_object(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], published_type: str
) -> None:
    (before,) = _snapshot_history(tmp_path, monkeypatch, "chore: refresh the OpenAPI snapshot (#1)")
    before["components"]["schemas"]["Zebra"]["additionalProperties"] = {"type": "string"}
    _commit_snapshot(tmp_path, before, "chore: refresh the OpenAPI snapshot (#2)")
    after = copy.deepcopy(before)
    after["components"]["schemas"]["Zebra"]["additionalProperties"] = False
    _commit_snapshot(tmp_path, after, "Disallow additional properties (#3)")
    original = contract.SNAPSHOT.read_bytes()
    published = copy.deepcopy(before)
    published["components"]["schemas"]["Zebra"]["additionalProperties"] = {
        "type": published_type,
        "description": "Changed by the API",
    }

    assert _fetch(monkeypatch, published) == 0
    if published_type == "string":
        assert contract.SNAPSHOT.read_bytes() == original
        assert "/components/schemas/Zebra/additionalProperties/type" in capsys.readouterr().out
    else:
        assert json.loads(contract.SNAPSHOT.read_text()) == published


def test_fetch_accepts_a_mixed_api_rollback_after_a_refresh(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    versions = _snapshot_history(
        tmp_path, monkeypatch, "chore: refresh the OpenAPI snapshot (#1)", "chore: refresh the OpenAPI snapshot (#2)"
    )
    published = copy.deepcopy(versions[0])
    published["components"]["schemas"]["Zebra"]["description"] = "Changed by the API"
    assert _fetch(monkeypatch, published) == 0
    assert json.loads(contract.SNAPSHOT.read_text()) == published


def test_fetch_uses_readable_history_even_when_the_first_snapshot_has_no_parent(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    versions = _snapshot_history(tmp_path, monkeypatch, "Initial schema", "Add pointer gesture actions (#2)")
    original = contract.SNAPSHOT.read_bytes()
    published = copy.deepcopy(versions[0])
    published["components"]["schemas"]["Zebra"]["description"] = "Changed by the API"
    assert _fetch(monkeypatch, published) == 0
    assert contract.SNAPSHOT.read_bytes() == original


def test_dry_run_requires_fetch(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(contract.sys, "argv", ["openapi_contract.py", "--dry-run"])
    with pytest.raises(SystemExit) as error:
        contract.main()
    assert error.value.code == 2


Json: TypeAlias = "str | dict[str, Json]"


def _versioned_schema(version: str) -> dict[str, Json]:
    return {
        "openapi": "3.1.0",
        "info": {"title": "Notte API", "version": version},
        "components": {
            "schemas": {
                "HealthResponse": {"properties": {"version": {"type": "string", "default": version}}},
                "FunctionVersionOriginInfo": {"properties": {"version": {"type": "string"}}},
                "RunFunctionRequest": {"properties": {"version": {"type": "string", "default": "latest"}}},
                "FunctionRollbackRequest": {"properties": {"version": {"type": "string", "default": "1.10.15"}}},
            }
        },
    }


def test_fetch_writes_the_version_the_api_reports_with_this_workspace(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # The published schema comes from the API's pinned notte (1.10.15); the round trip installs
    # this workspace (1.10.16.dev0), and the API then reports 1.10.16.
    snapshot = tmp_path / "openapi.json"
    snapshot.write_text(json.dumps(_versioned_schema("1.10.15"), indent=2) + "\n")
    (tmp_path / "pyproject.toml").write_text('[project]\nname = "notte"\nversion = "1.10.16.dev0"\n')
    monkeypatch.setattr(contract, "REPO_ROOT", tmp_path)
    monkeypatch.setattr(contract, "SNAPSHOT", snapshot)
    monkeypatch.setattr(contract, "PYPROJECT", tmp_path / "pyproject.toml")
    monkeypatch.setattr(contract.sys, "argv", ["openapi_contract.py", "--fetch"])
    monkeypatch.setattr(contract, "download", lambda _: _versioned_schema("1.10.15"))
    assert contract.main() == 0
    # Only the API's own version moves: other `version` properties keep their defaults.
    written = json.loads(snapshot.read_text())
    schemas = written["components"]["schemas"]
    assert written["info"]["version"] == "1.10.16"
    assert schemas["HealthResponse"]["properties"]["version"]["default"] == "1.10.16"
    assert schemas["FunctionRollbackRequest"]["properties"]["version"]["default"] == "1.10.15"
    assert schemas["RunFunctionRequest"]["properties"]["version"]["default"] == "latest"
    assert "default" not in schemas["FunctionVersionOriginInfo"]["properties"]["version"]
    before = snapshot.read_bytes()
    assert contract.main() == 0
    assert snapshot.read_bytes() == before


def test_stamp_version_moves_only_the_api_version_in_the_snapshot(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # The release workflow's development bump stamps the snapshot without fetching it.
    snapshot = tmp_path / "openapi.json"
    snapshot.write_text(json.dumps(_versioned_schema("1.10.18"), indent=2) + "\n")
    (tmp_path / "pyproject.toml").write_text('[project]\nname = "notte"\nversion = "1.10.19.dev0"\n')
    monkeypatch.setattr(contract, "REPO_ROOT", tmp_path)
    monkeypatch.setattr(contract, "SNAPSHOT", snapshot)
    monkeypatch.setattr(contract, "PYPROJECT", tmp_path / "pyproject.toml")
    monkeypatch.setattr(contract.sys, "argv", ["openapi_contract.py", "--stamp-version"])
    monkeypatch.setattr(contract, "download", lambda _: pytest.fail("--stamp-version must not fetch"))
    assert contract.main() == 0
    expected = _versioned_schema("1.10.18")
    expected["info"]["version"] = "1.10.19"
    expected["components"]["schemas"]["HealthResponse"]["properties"]["version"]["default"] = "1.10.19"
    assert snapshot.read_text() == json.dumps(expected, indent=2) + "\n"


def test_the_committed_snapshot_reports_this_workspace_version() -> None:
    # The schema round trip installs this workspace into the API, which then reports its version.
    # A version bump that leaves the snapshot behind fails there; run `openapi_contract.py --stamp-version`.
    snapshot = json.loads((ROOT / "openapi/openapi.json").read_text())
    version = contract.api_version()
    assert snapshot["info"]["version"] == version
    assert snapshot["components"]["schemas"]["HealthResponse"]["properties"]["version"]["default"] == version


@pytest.mark.parametrize(
    ("workspace", "reported"),
    [("1.10.16.dev0", "1.10.16"), ("1.10.16.dev", "1.10.16"), ("1.9.1.dev12", "1.9.1"), ("1.10.16", "1.10.16")],
)
def test_the_api_version_drops_only_the_dev_suffix(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, workspace: str, reported: str
) -> None:
    (tmp_path / "pyproject.toml").write_text(f'[project]\nname = "notte"\nversion = "{workspace}"\n')
    monkeypatch.setattr(contract, "PYPROJECT", tmp_path / "pyproject.toml")
    assert contract.api_version() == reported


class RunRequest(BaseModel):
    function_id: Annotated[str, Field(validation_alias=AliasChoices("workflow_id", "function_id"))]
    variables: dict[str, Any] = {}


def _schema(properties: dict[str, Any], required: list[str]) -> dict[str, Any]:
    return {"properties": properties, "required": required}


def test_a_property_read_through_a_validation_alias_is_not_drift() -> None:
    schema = _schema({"workflow_id": {"type": "string"}, "variables": {"type": "object"}}, ["workflow_id"])
    assert contract._model_drift("RunRequest", RunRequest, schema) == []  # pyright: ignore[reportPrivateUsage]


def test_both_names_served_by_the_api_map_to_one_field() -> None:
    schema = _schema(
        {"function_id": {"type": "string"}, "workflow_id": {"type": "string"}, "variables": {"type": "object"}},
        ["function_id", "workflow_id"],
    )
    assert contract._model_drift("RunRequest", RunRequest, schema) == []  # pyright: ignore[reportPrivateUsage]


def test_requiredness_is_compared_through_the_alias() -> None:
    schema = _schema({"workflow_id": {"type": "string"}, "variables": {"type": "object"}}, [])
    assert contract._model_drift("RunRequest", RunRequest, schema) == [  # pyright: ignore[reportPrivateUsage]
        "RunRequest: workflow_id (read as function_id) required api=False sdk=True"
    ]


@pytest.mark.parametrize(
    "prop",
    [
        {"anyOf": [{"type": "string"}, {"type": "null"}]},
        {"type": ["string", "null"]},
    ],
    ids=["any-of", "type-list"],
)
def test_both_ways_of_writing_a_nullable_field_are_nullable(prop: dict[str, Any]) -> None:
    assert contract._nullable(prop)  # pyright: ignore[reportPrivateUsage]


def test_a_type_list_without_null_is_not_nullable() -> None:
    assert not contract._nullable({"type": ["string", "integer"]})  # pyright: ignore[reportPrivateUsage]


def test_unknown_names_are_still_drift() -> None:
    schema = _schema({"pipeline_id": {"type": "string"}, "variables": {"type": "object"}}, ["pipeline_id"])
    assert contract._model_drift("RunRequest", RunRequest, schema) == [  # pyright: ignore[reportPrivateUsage]
        "RunRequest: api-only field pipeline_id (required)",
        "RunRequest: sdk-only field function_id",
    ]


@pytest.mark.parametrize(
    "url,authorized",
    [
        ("https://us-staging.notte.cc", True),
        ("https://us-staging.notte.cc/", True),
        ("https://us-staging.notte.cc///", True),
        ("https://preview-20-dev-test.notte.cc", True),
        ("https://api.notte.cc", True),
        ("http://us-staging.notte.cc", False),
        ("https://us-staging.notte.cc.evil.test", False),
        ("https://example.com", False),
        ("https://us-staging.notte.cc@evil.test/", False),
        ("https://us-staging.notte.cc/custom/", False),
        ("https://preview-21-dev-test.notte.cc", False),
    ],
)
@pytest.mark.parametrize("key", [None, "", "fixture-key"])
def test_schema_key_is_scoped_to_api_origins(monkeypatch, url: str, authorized: bool, key: str | None) -> None:
    if key is None:
        monkeypatch.delenv("NOTTE_API_KEY", raising=False)
    else:
        monkeypatch.setenv("NOTTE_API_KEY", key)

    class Opener:
        def open(self, request, timeout):
            assert request.full_url == f"{url.rstrip('/')}/openapi.json"
            assert request.get_header("Authorization") == ("Bearer fixture-key" if authorized and key else None)
            assert timeout == 120
            return io.StringIO('{"openapi":"3.1.0"}')

    monkeypatch.setattr(contract.urllib.request, "build_opener", lambda *handlers: Opener())
    assert contract.download(url) == {"openapi": "3.1.0"}


def test_schema_download_refuses_redirects(monkeypatch) -> None:
    monkeypatch.setenv("NOTTE_API_KEY", "fixture-key")
    paths: list[str] = []

    class Redirect(BaseHTTPRequestHandler):
        def do_GET(self):
            paths.append(self.path)
            self.send_response(302)
            self.send_header("Location", "/elsewhere")
            self.end_headers()

        def log_message(self, format, *args):
            pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), Redirect)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        with pytest.raises(urllib.error.HTTPError) as error:
            contract.download(f"http://127.0.0.1:{server.server_port}")
        assert error.value.code == 302
        assert paths == ["/openapi.json"]
    finally:
        server.shutdown()
        server.server_close()
        thread.join()
