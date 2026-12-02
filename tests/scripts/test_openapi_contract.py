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


@pytest.fixture(autouse=True)
def _main_leads_in_tmp(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(contract, "MAIN_LEADS", tmp_path / "main_leads.json")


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
    monkeypatch.setattr(contract, "MAIN_LEADS", tmp_path / "openapi" / "main_leads.json")
    monkeypatch.setattr(contract, "api_version", lambda: "1")
    return versions


def _stamped(document: dict[str, Any], version: str) -> dict[str, Any]:
    document = copy.deepcopy(document)
    contract.stamp_api_version(document, version)
    return document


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
    assert capsys.readouterr().out.splitlines()[-1].startswith("::warning::")
    assert contract.superseded_by(_stamped(published, "1")) == f"{_head(tmp_path, 1)} Add pointer gesture actions (#2)"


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
    assert contract.superseded_by(versions[0]) is None


def test_fetch_takes_a_schema_main_never_had(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    versions = _snapshot_history(
        tmp_path, monkeypatch, "chore: refresh the OpenAPI snapshot (#1)", "Add pointer gesture actions (#2)"
    )
    published = copy.deepcopy(versions[0])
    published["components"]["schemas"]["Zebra"]["properties"]["slug"] = {"type": "string"}
    monkeypatch.setattr(contract, "download", lambda _: copy.deepcopy(published))
    monkeypatch.setattr(contract.sys, "argv", ["openapi_contract.py", "--fetch"])
    assert contract.main() == 0
    # The API's new field is taken; field_1, which main added since the refresh, is kept.
    expected = copy.deepcopy(versions[1])
    expected["components"]["schemas"]["Zebra"]["properties"]["slug"] = {"type": "string"}
    assert json.loads(contract.SNAPSHOT.read_text()) == expected


@pytest.mark.parametrize("dry_run", [True, False])
def test_fetch_keeps_main_leads_and_takes_the_apis_other_changes(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], dry_run: bool
) -> None:
    # A pull request added field_1 after the last refresh; the API does not serve it yet,
    # but changed something else meanwhile.
    versions = _snapshot_history(
        tmp_path, monkeypatch, "chore: refresh the OpenAPI snapshot (#1)", "Add pointer gesture actions (#2)"
    )
    published = copy.deepcopy(versions[0])
    published["components"]["schemas"]["Zebra"]["description"] = "Changed by the API"
    monkeypatch.setattr(contract, "download", lambda _: copy.deepcopy(published))
    monkeypatch.setattr(contract.sys, "argv", ["openapi_contract.py", "--fetch", *(["--dry-run"] if dry_run else [])])
    monkeypatch.setenv("GITHUB_ACTIONS", "true")
    assert contract.main() == (contract.OUTDATED if dry_run else 0)
    out = capsys.readouterr().out
    assert "::warning::" in out and "/components/schemas/Zebra/properties" in out
    if not dry_run:
        expected = copy.deepcopy(versions[1])
        expected["components"]["schemas"]["Zebra"]["description"] = "Changed by the API"
        written = json.loads(contract.SNAPSHOT.read_text())
        assert written == expected
        # Main's new key keeps its place after the key main has before it.
        assert list(written["components"]["schemas"]["Zebra"]["properties"])[-2:] == ["field_0", "field_1"]


def test_main_leads_keep_the_newest_change_when_the_api_caught_up_on_an_older_one(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Main added field_1, then made it an integer; the API serves the first of the two.
    versions = _snapshot_history(
        tmp_path, monkeypatch, "chore: refresh the OpenAPI snapshot (#1)", "Add pointer gesture actions (#2)"
    )
    snapshot = copy.deepcopy(versions[1])
    snapshot["components"]["schemas"]["Zebra"]["properties"]["field_1"] = {"type": "integer"}
    _commit_snapshot(tmp_path, snapshot, "Make field_1 an integer (#3)")
    published = copy.deepcopy(versions[1])
    published["components"]["schemas"]["Zebra"]["description"] = "Changed by the API"
    merged, kept = contract.keep_main_leads(snapshot, published)
    expected = copy.deepcopy(snapshot)
    expected["components"]["schemas"]["Zebra"]["description"] = "Changed by the API"
    assert merged == expected
    assert list(kept) == ["/components/schemas/Zebra/properties"]


def _fetch(monkeypatch: pytest.MonkeyPatch, published: dict[str, Any], *flags: str) -> int:
    monkeypatch.setattr(contract, "download", lambda _: copy.deepcopy(published))
    monkeypatch.setattr(contract.sys, "argv", ["openapi_contract.py", "--fetch", *flags])
    return contract.main()


def test_main_leads_outlive_the_refresh_that_kept_them(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    versions = _snapshot_history(
        tmp_path, monkeypatch, "chore: refresh the OpenAPI snapshot (#1)", "Add pointer gesture actions (#2)"
    )
    published = copy.deepcopy(versions[0])
    published["components"]["schemas"]["Zebra"]["description"] = "Changed by the API"
    assert _fetch(monkeypatch, published) == 0
    refreshed = json.loads(contract.SNAPSHOT.read_text())
    assert "field_1" in refreshed["components"]["schemas"]["Zebra"]["properties"]
    assert contract.MAIN_LEADS.exists()
    _commit_snapshot(tmp_path, refreshed, "chore: refresh the OpenAPI snapshot (#3)")

    # The same schema again: nothing to refresh, although the refresh commit ends the history.
    assert _fetch(monkeypatch, published, "--dry-run") == 0
    # The API changes something else: main's field_1 is still kept.
    published["components"]["schemas"]["Zebra"]["description"] = "Changed again"
    assert _fetch(monkeypatch, published) == 0
    written = json.loads(contract.SNAPSHOT.read_text())
    assert written["components"]["schemas"]["Zebra"]["description"] == "Changed again"
    assert (
        written["components"]["schemas"]["Zebra"]["properties"]
        == refreshed["components"]["schemas"]["Zebra"]["properties"]
    )
    _commit_snapshot(tmp_path, written, "chore: refresh the OpenAPI snapshot (#4)")

    # The API serves main's change: the lead is gone.
    caught_up = copy.deepcopy(written)
    caught_up["components"]["schemas"]["Zebra"]["description"] = "Changed a third time"
    assert _fetch(monkeypatch, caught_up) == 0
    assert json.loads(contract.SNAPSHOT.read_text()) == caught_up
    assert not contract.MAIN_LEADS.exists()


def test_main_leads_keep_the_apis_key_order(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    versions = _snapshot_history(
        tmp_path, monkeypatch, "chore: refresh the OpenAPI snapshot (#1)", "Add pointer gesture actions (#2)"
    )
    published = copy.deepcopy(versions[0])
    zebra = published["components"]["schemas"]["Zebra"]
    zebra["properties"] = dict(reversed(list(zebra["properties"].items())))
    zebra["description"] = "Changed by the API"
    merged, kept = contract.keep_main_leads(versions[1], published)
    assert list(kept) == ["/components/schemas/Zebra/properties"]
    api_order = list(zebra["properties"])
    expected = api_order[: api_order.index("field_0") + 1] + ["field_1"] + api_order[api_order.index("field_0") + 1 :]
    assert list(merged["components"]["schemas"]["Zebra"]["properties"]) == expected


def test_main_leads_take_a_value_main_never_had(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    versions = _snapshot_history(
        tmp_path, monkeypatch, "chore: refresh the OpenAPI snapshot (#1)", "Add pointer gesture actions (#2)"
    )
    published = copy.deepcopy(versions[1])
    published["components"]["schemas"]["Zebra"]["properties"]["field_1"] = {"type": "string"}
    merged, kept = contract.keep_main_leads(versions[1], published)
    assert merged == published
    assert kept == {}


def test_main_leads_stop_at_the_last_refresh(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    # Both commits are refreshes: the API serving an older schema is a real change.
    versions = _snapshot_history(
        tmp_path,
        monkeypatch,
        "chore: refresh the OpenAPI snapshot (#1)",
        "chore: refresh the OpenAPI snapshot (#2)",
    )
    published = copy.deepcopy(versions[0])
    published["components"]["schemas"]["Zebra"]["description"] = "Changed by the API"
    assert contract.keep_main_leads(versions[1], published) == (published, {})


def test_a_schema_is_not_superseded_without_git_history(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(contract, "REPO_ROOT", tmp_path)
    monkeypatch.setattr(contract, "SNAPSHOT", tmp_path / "openapi" / "openapi.json")
    assert contract.superseded_by({"info": {"version": "1"}}) is None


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
