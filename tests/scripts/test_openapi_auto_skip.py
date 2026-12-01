"""The OpenAPI refresh skips only additions the SDKs can leave out, and leaves the rest failing."""

import ast
import copy
import importlib.util
import json
import sys
from pathlib import Path
from types import ModuleType
from typing import Any

import pytest
from pydantic import BaseModel, Field

ROOT = Path(__file__).parents[2]


def _load(name: str) -> ModuleType:
    spec = importlib.util.spec_from_file_location(name, ROOT / f"scripts/{name}.py")
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module  # dataclasses resolve annotations through sys.modules
    spec.loader.exec_module(module)
    return module


skip = _load("openapi_auto_skip")
gen = _load("generate_sdk_endpoints")

REASON = skip.NEW_OPERATION_REASON
HEADER = "# Known drift between notte_core.types and openapi/openapi.json; see scripts/openapi_contract.py.\n"


def _spec(paths: dict[str, Any], schemas: dict[str, Any] | None = None) -> dict[str, Any]:
    return {"paths": paths, "components": {"schemas": schemas or {}}}


def _list_op(*params: tuple[str, bool]) -> dict[str, Any]:
    return {
        "operationId": "list_things",
        "parameters": [{"in": "query", "name": name, "required": required} for name, required in params],
    }


def _create_op() -> dict[str, Any]:
    return {
        "operationId": "create_thing",
        "requestBody": {"content": {"application/json": {"schema": {"$ref": "#/components/schemas/ThingCreate"}}}},
    }


def _create_schema(*props: str, required: tuple[str, ...] = ()) -> dict[str, Any]:
    return {"ThingCreate": {"properties": {p: {"type": "string"} for p in props}, "required": list(required)}}


@pytest.fixture
def snapshot() -> dict[str, Any]:
    return copy.deepcopy(json.loads((ROOT / "openapi/openapi.json").read_text()))


@pytest.fixture
def resources() -> dict[str, Any]:
    return json.loads((ROOT / "openapi/resources.json").read_text())


def test_new_operations_are_excluded_in_name_order() -> None:
    spec = _spec({f"/{name}": {"get": {"operationId": name}} for name in ("alpha", "beta", "delta", "zeta", "omega")})
    resources = {"beta": {"method": "get", "resource": "x"}, "delta": {"exclude": "old"}, "omega": {"exclude": "x"}}
    merged, new = skip.exclude_new_operations(spec, resources)
    assert new == ["alpha", "zeta"]
    assert list(merged) == ["alpha", "beta", "delta", "omega", "zeta"]
    assert merged["alpha"] == merged["zeta"] == {"exclude": REASON}
    assert merged["beta"] == resources["beta"]


def test_entries_of_removed_operations_are_kept_for_the_generators_to_reject() -> None:
    merged, new = skip.exclude_new_operations(_spec({}), {"gone": {"method": "get", "resource": "x"}})
    assert (merged, new) == ({"gone": {"method": "get", "resource": "x"}}, [])


def test_only_http_operations_count() -> None:
    spec = _spec({"/a": {"parameters": [], "get": {"operationId": "a"}, "head": {"operationId": "a_head"}}})
    assert skip.exclude_new_operations(spec, {})[1] == ["a"]


def _no_check(_: dict[str, Any]) -> dict[str, list[str]]:
    raise AssertionError("the keyword check runs only for new optional request fields")


def test_only_new_fields_the_python_keywords_cannot_express_are_hidden() -> None:
    previous = _spec(
        {"/things": {"get": _list_op(("page", False))}, "/new": {"post": _create_op()}}, _create_schema("name")
    )
    spec = _spec(
        {"/things": {"get": _list_op(("page", False), ("tags", False))}, "/new": {"post": _create_op()}},
        _create_schema("name", "labels"),
    )
    resources = {
        "list_things": {"method": "list", "resource": "things", "pythonHiddenKeywords": ["zz"]},
        "create_thing": {"method": "create", "resource": "things"},
    }
    new, blocking = skip.new_request_fields(previous, spec, resources)
    assert new == {"list_things": ["tags"], "create_thing": ["labels"]}
    assert blocking == []
    assert "pythonHiddenKeywords" not in resources["create_thing"]
    # `page` is not new: generation keeps failing on it rather than hiding an existing keyword.
    hidden = skip.hide_unsupported(resources, new, {"list_things": ["page", "tags"]})
    assert hidden == {"list_things": ["tags"]}
    assert resources["list_things"]["pythonHiddenKeywords"] == ["tags", "zz"]
    assert "pythonHiddenKeywords" not in resources["create_thing"]


def test_new_required_request_fields_block_and_are_not_hidden() -> None:
    previous = _spec({"/things": {"get": _list_op()}, "/new": {"post": _create_op()}}, _create_schema("name"))
    spec = _spec(
        {"/things": {"get": _list_op(("cursor", True))}, "/new": {"post": _create_op()}},
        _create_schema("name", "owner", required=("owner",)),
    )
    resources = {"list_things": {"method": "list"}, "create_thing": {"method": "create"}}
    new, blocking = skip.new_request_fields(previous, spec, resources)
    assert new == {}
    assert sorted(blocking) == ["create_thing: owner (new and required)", "list_things: cursor (new and required)"]


def test_existing_request_fields_that_become_required_block() -> None:
    previous = _spec(
        {"/things": {"get": _list_op(("page", False))}, "/new": {"post": _create_op()}}, _create_schema("name")
    )
    spec = _spec(
        {"/things": {"get": _list_op(("page", True))}, "/new": {"post": _create_op()}},
        _create_schema("name", required=("name",)),
    )
    resources = {"list_things": {"method": "list"}, "create_thing": {"method": "create"}}
    new, blocking = skip.new_request_fields(previous, spec, resources)
    assert new == {}
    assert sorted(blocking) == ["create_thing: name (now required)", "list_things: page (now required)"]


def test_a_new_field_named_like_one_in_the_other_place_blocks() -> None:
    """A required query parameter is not hidden by a body property of the same name, nor hidden with it."""
    create = {**_create_op(), "parameters": [{"in": "query", "name": "existing", "required": False}]}
    previous = _spec({"/new": {"post": create}}, _create_schema("name"))
    spec = copy.deepcopy(previous)
    spec["paths"]["/new"]["post"]["parameters"] = [
        {"in": "query", "name": "name", "required": True},
        {"in": "query", "name": "dry_run", "required": False},
    ]
    resources = {"create_thing": {"method": "create"}}
    new, blocking = skip.new_request_fields(previous, spec, resources)
    assert new == {"create_thing": ["dry_run"]}
    assert blocking == ["create_thing: name (new and required)"]
    spec["paths"]["/new"]["post"]["parameters"][0]["required"] = False
    resources = {"create_thing": {"method": "create"}}
    new, blocking = skip.new_request_fields(previous, spec, resources)
    assert new == {"create_thing": ["dry_run"]}
    assert blocking == ["create_thing: name (new in the query, also in the body)"]


def test_headers_and_first_query_parameters_are_not_hidden() -> None:
    previous = _spec(
        {"/things": {"get": _list_op(("page", False))}, "/new": {"post": _create_op()}}, _create_schema("a")
    )
    spec = copy.deepcopy(previous)
    spec["paths"]["/things"]["get"]["parameters"] += [
        {"in": "header", "name": "x-needed", "required": True},
        {"in": "header", "name": "x-optional", "required": False},
    ]
    spec["paths"]["/new"]["post"]["parameters"] = [{"in": "query", "name": "dry_run", "required": False}]
    resources = {"list_things": {"method": "list"}, "create_thing": {"method": "create"}}
    new, blocking = skip.new_request_fields(previous, spec, resources)
    assert new == {}
    assert sorted(blocking) == [
        "create_thing: dry_run (the operation's first query parameter)",
        "list_things: x-needed (new and required)",
    ]


def test_a_first_request_body_blocks_even_with_optional_properties() -> None:
    previous = _spec({"/new": {"post": {"operationId": "create_thing"}}}, _create_schema("a"))
    spec = _spec({"/new": {"post": _create_op()}}, _create_schema("a"))
    resources = {"create_thing": {"method": "create"}}
    assert skip.new_request_fields(previous, spec, resources) == (
        {},
        ["create_thing: request body (the operation's first request body)"],
    )
    assert resources == {"create_thing": {"method": "create"}}


def test_only_the_first_body_media_type_counts() -> None:
    """The Python generator binds the first media type, so a later one cannot make a required field optional."""
    create = _create_op()
    create["requestBody"]["content"]["application/x-www-form-urlencoded"] = {
        "schema": {"$ref": "#/components/schemas/ThingForm"}
    }
    schemas = {**_create_schema("name"), "ThingForm": {"properties": {"owner": {"type": "string"}}}}
    previous = _spec({"/new": {"post": create}}, schemas)
    spec = copy.deepcopy(previous)
    spec["components"]["schemas"] = {
        **_create_schema("name", "owner", required=("owner",)),
        "ThingForm": {"properties": {"owner": {"type": "string"}}},
    }
    assert skip.new_request_fields(previous, spec, {"create_thing": {"method": "create"}}) == (
        {},
        ["create_thing: owner (new and required)"],
    )


def test_excluded_and_new_operations_get_no_hidden_keywords() -> None:
    previous = _spec({"/things": {"get": _list_op()}})
    spec = _spec({"/things": {"get": _list_op(("tags", True))}, "/new": {"post": _create_op()}}, _create_schema("a"))
    resources = {"list_things": {"exclude": "no wrapper"}, "create_thing": {"exclude": REASON}}
    assert skip.new_request_fields(previous, spec, resources) == ({}, [])
    assert resources == {"list_things": {"exclude": "no wrapper"}, "create_thing": {"exclude": REASON}}


@pytest.mark.parametrize(
    ("line", "accepted"),
    [
        ("SessionResponse: api-only field tags", True),
        ("SessionResponse: api-only field brand-new", True),
        ("SessionResponse: api-only field brand-new (required)", False),
        ("SessionStartRequest: api-only field tags (required)", False),
        ("SessionResponse: sdk-only field tags", False),
        ("SessionResponse: tags required api=True sdk=False", False),
        ("SessionResponse: tags required api=False sdk=True", False),
        ("SessionResponse: tags nullable api=True sdk=False", False),
        ("SessionResponse: tags (read as labels) nullable api=False sdk=True", False),
    ],
)
def test_only_optional_api_only_fields_are_accepted(monkeypatch: pytest.MonkeyPatch, line: str, accepted: bool) -> None:
    monkeypatch.setattr(skip.contract, "drift", lambda _: [line, "Known: api-only field x"])
    assert skip.accept_additive_drift({}, {"Known: api-only field x"}) == ([line] if accepted else [])


def test_real_snapshot_additions_end_with_a_clean_contract(snapshot: dict[str, Any], resources: dict[str, Any]) -> None:
    """New operation, new optional query parameter and response field: everything is skipped."""
    spec = copy.deepcopy(snapshot)
    spec["paths"]["/profiles/{profile_id}/brand-new"] = {"get": {"operationId": "profile_brand_new"}}
    list_sessions = spec["paths"]["/sessions"]["get"]
    list_sessions["parameters"].append(
        {"in": "query", "name": "brand_new_filter", "required": False, "schema": {"type": "object"}}
    )
    spec["components"]["schemas"]["SessionResponse"]["properties"]["brand_new"] = {"type": "string"}
    known = skip.contract.known_drift()
    checked: list[dict[str, Any]] = []

    def check(table: dict[str, Any]) -> dict[str, list[str]]:
        checked.append(copy.deepcopy(table))
        return {"list_sessions": ["brand_new_filter"]}

    merged, skipped = skip.skip(snapshot, spec, copy.deepcopy(resources), known, check)
    assert skipped.operations == ["profile_brand_new"]
    assert skipped.hidden == {"list_sessions": ["brand_new_filter"]}
    assert skipped.fields == ["SessionResponse: api-only field brand_new"]
    assert skipped.blocking == skipped.errors == []
    assert merged["profile_brand_new"] == {"exclude": REASON}
    assert merged["list_sessions"]["pythonHiddenKeywords"] == ["brand_new_filter"]
    assert set(skip.contract.drift(spec)) <= known | set(skipped.fields)
    # The check sees the new operation excluded and nothing hidden yet.
    assert checked[0]["profile_brand_new"] == {"exclude": REASON}
    assert "pythonHiddenKeywords" not in checked[0]["list_sessions"]


def test_new_fields_the_python_keywords_can_express_become_keywords(
    snapshot: dict[str, Any], resources: dict[str, Any]
) -> None:
    spec = copy.deepcopy(snapshot)
    spec["paths"]["/sessions"]["get"]["parameters"].append(
        {"in": "query", "name": "brand_new_filter", "required": False, "schema": {"type": "string"}}
    )
    merged, skipped = skip.skip(snapshot, spec, copy.deepcopy(resources), skip.contract.known_drift(), lambda _: {})
    assert skipped.hidden == {}
    assert merged == resources
    assert skip.summary(skipped) == "Nothing was skipped."


def test_a_failed_keyword_check_hides_nothing_and_fails(snapshot: dict[str, Any], resources: dict[str, Any]) -> None:
    spec = copy.deepcopy(snapshot)
    spec["paths"]["/sessions"]["get"]["parameters"].append(
        {"in": "query", "name": "brand_new_filter", "required": False, "schema": {"type": "string"}}
    )

    def check(_: dict[str, Any]) -> dict[str, list[str]]:
        raise skip.KeywordCheckError("generate_sdk_endpoints.py --unsupported-keywords: boom")

    merged, skipped = skip.skip(snapshot, spec, copy.deepcopy(resources), skip.contract.known_drift(), check)
    assert skipped.hidden == {}
    assert skipped.errors == ["generate_sdk_endpoints.py --unsupported-keywords: boom"]
    assert merged == resources
    assert "boom" in skip.summary(skipped)


def test_real_snapshot_breaking_drift_is_left_failing(snapshot: dict[str, Any], resources: dict[str, Any]) -> None:
    spec = copy.deepcopy(snapshot)
    response = spec["components"]["schemas"]["SessionResponse"]
    response["properties"]["brand_new"] = {"type": "string"}
    response["required"].append("brand_new")
    removed = next(iter(name for name in response["properties"] if name in response["required"]))
    del response["properties"][removed]
    _, skipped = skip.skip(snapshot, spec, resources, skip.contract.known_drift(), _no_check)
    assert skipped.fields == []
    new = set(skip.contract.drift(spec)) - skip.contract.known_drift()
    assert "SessionResponse: api-only field brand_new (required)" in new
    assert any(line.startswith("SessionResponse: sdk-only field") for line in new)


def test_baseline_lines_go_next_to_their_model() -> None:
    text = HEADER + "Alpha: api-only field a\n# About Gamma.\nGamma: api-only field g\n# About Omega.\nOmega: x\n"
    lines = ["Alpha: api-only field b", "Beta: api-only field b", "Zulu: api-only field z", "Omega: api-only field o"]
    assert skip.add_baseline_lines(text, lines) == (
        HEADER
        + "Alpha: api-only field a\nAlpha: api-only field b\nBeta: api-only field b\n# About Gamma.\n"
        + "Gamma: api-only field g\n# About Omega.\nOmega: x\nOmega: api-only field o\nZulu: api-only field z\n"
    )


def test_baseline_line_before_every_existing_model_stays_below_the_header() -> None:
    assert skip.add_baseline_lines(HEADER + "Beta: x\n", ["Alpha: api-only field a"]) == (
        HEADER + "Alpha: api-only field a\nBeta: x\n"
    )


def test_main_writes_files_and_fails_on_blocking_fields(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    previous = _spec({"/things": {"get": _list_op(("page", False))}})
    spec = _spec(
        {"/things": {"get": _list_op(("page", False), ("tags", False))}, "/new": {"get": {"operationId": "new_thing"}}}
    )
    for name, data in (("previous.json", previous), ("openapi.json", spec)):
        (tmp_path / name).write_text(json.dumps(data))
    (tmp_path / "resources.json").write_text(json.dumps({"list_things": {"method": "list"}}, indent=2) + "\n")
    (tmp_path / "known_drift.txt").write_text(HEADER)
    monkeypatch.setattr(skip, "RESOURCES", tmp_path / "resources.json")
    monkeypatch.setattr(skip.contract, "SNAPSHOT", tmp_path / "openapi.json")
    monkeypatch.setattr(skip.contract, "BASELINE", tmp_path / "known_drift.txt")
    monkeypatch.setattr(skip.contract, "drift", lambda _: ["Thing: api-only field tags"])
    checked: list[str] = []

    def check(table: dict[str, Any]) -> dict[str, list[str]]:
        checked.append(json.dumps(table))
        return {"list_things": ["tags"]}

    monkeypatch.setattr(skip, "python_unsupported_keywords", check)
    argv = ["openapi_auto_skip.py", "--previous", str(tmp_path / "previous.json"), "--summary", str(tmp_path / "s.md")]
    monkeypatch.setattr(sys, "argv", argv)
    assert skip.main() == 0
    assert len(checked) == 1
    assert (tmp_path / "resources.json").read_text() == json.dumps(
        {"list_things": {"method": "list", "pythonHiddenKeywords": ["tags"]}, "new_thing": {"exclude": REASON}},
        indent=2,
    ) + "\n"
    assert (tmp_path / "known_drift.txt").read_text() == HEADER + "Thing: api-only field tags\n"
    report = (tmp_path / "s.md").read_text()
    assert "- `new_thing`" in report and "- `list_things`: `tags`" in report
    assert "- `Thing: api-only field tags`" in report

    spec["paths"]["/things"]["get"] = _list_op(("page", False), ("tags", False), ("cursor", True))
    (tmp_path / "openapi.json").write_text(json.dumps(spec))
    assert skip.main() == 1
    assert "- `list_things: cursor (new and required)`" in (tmp_path / "s.md").read_text()


def test_main_leaves_files_alone_when_nothing_is_new(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    spec = _spec({"/things": {"get": _list_op()}})
    (tmp_path / "openapi.json").write_text(json.dumps(spec))
    # Not json.dumps' format: an unchanged table must keep its bytes.
    (tmp_path / "resources.json").write_text('{"list_things": {"method": "list"}}')
    monkeypatch.setattr(skip, "RESOURCES", tmp_path / "resources.json")
    monkeypatch.setattr(skip.contract, "SNAPSHOT", tmp_path / "openapi.json")
    monkeypatch.setattr(skip.contract, "BASELINE", tmp_path / "missing.txt")
    monkeypatch.setattr(skip.contract, "drift", lambda _: [])
    monkeypatch.setattr(skip, "python_unsupported_keywords", _no_check)
    monkeypatch.setattr(sys, "argv", ["openapi_auto_skip.py", "--previous", str(tmp_path / "openapi.json")])
    assert skip.main() == 0
    assert (tmp_path / "resources.json").read_text() == '{"list_things": {"method": "list"}}'
    assert not (tmp_path / "missing.txt").exists()


def test_the_python_generator_leaves_hidden_keywords_out(
    snapshot: dict[str, Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    assert "    include_system: NotRequired[bool | None]\n" in gen.render_resources(snapshot)["typing.py"]
    entry = {**gen.NAMING["list_sessions"], "pythonHiddenKeywords": ["include_system"]}
    monkeypatch.setitem(gen.NAMING, "list_sessions", entry)
    typing = gen.render_resources(snapshot)["typing.py"]
    block = typing.split("class SessionListRequestDict(TypedDict):\n", 1)[1].split("\n\n", 1)[0]
    assert "page_size" in block and "include_system" not in block


def test_the_python_generator_rejects_stale_hidden_keywords(
    snapshot: dict[str, Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    entry = {**gen.NAMING["list_sessions"], "pythonHiddenKeywords": ["no_such_field"]}
    monkeypatch.setitem(gen.NAMING, "list_sessions", entry)
    with pytest.raises(gen.GenerationError, match="list_sessions: pythonHiddenKeywords lists fields"):
        _ = gen.render_resources(snapshot)


def test_the_python_generator_requires_every_operation_sharing_a_model_to_hide_its_field(
    snapshot: dict[str, Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    """Keywords are rendered per request model, so hiding a field for one operation must not drop it
    silently from another operation that renders the same model."""
    sharing = ("function_schedule_set", "function_schedules_add", "function_schedules_update")
    monkeypatch.setitem(gen.NAMING, sharing[0], {**gen.NAMING[sharing[0]], "pythonHiddenKeywords": ["cron"]})
    with pytest.raises(gen.GenerationError, match="shares request model FunctionScheduleCreateRequest"):
        _ = gen.render_resources(snapshot)
    for name in sharing[1:]:
        monkeypatch.setitem(gen.NAMING, name, {**gen.NAMING[name], "pythonHiddenKeywords": ["cron"]})
    typing = gen.render_resources(snapshot)["typing.py"]
    block = typing.split("class FunctionScheduleCreateRequestDict(TypedDict):\n", 1)[1].split("\n\n", 1)[0]
    assert "variables" in block and "cron" not in block


def test_the_python_generator_lists_every_keyword_it_cannot_express(
    snapshot: dict[str, Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    """Fields with an unsupported annotation are all listed by operation, not only the first one."""
    assert gen.unsupported_keywords(snapshot) == {}
    annotations = {
        **gen.KEYWORD_ANNOTATIONS,
        "ListSessionsParametersQuery": {
            **gen.KEYWORD_ANNOTATIONS["ListSessionsParametersQuery"],
            "include_system": "Mystery | None",
            "page_size": "dict[str, Mystery]",
        },
        "ApiSessionStartRequest": {**gen.KEYWORD_ANNOTATIONS["ApiSessionStartRequest"], "user_agent": "Mystery"},
    }
    monkeypatch.setattr(gen, "KEYWORD_ANNOTATIONS", annotations)
    with pytest.raises(gen.GenerationError, match="unsupported keyword annotation"):
        _ = gen.render_resources(snapshot)
    assert gen.unsupported_keywords(snapshot) == {
        "list_sessions": ["include_system", "page_size"],
        "session_start": ["user_agent"],
    }
    for name, fields in gen.unsupported_keywords(snapshot).items():
        monkeypatch.setitem(gen.NAMING, name, {**gen.NAMING[name], "pythonHiddenKeywords": fields})
    typing = gen.render_resources(snapshot)["typing.py"]
    block = typing.split("class SessionListRequestDict(TypedDict):\n", 1)[1].split("\n\n", 1)[0]
    assert "only_active" in block and "include_system" not in block and "page_size" not in block


def test_the_python_generator_matches_hidden_and_unsupported_keywords_by_wire_name() -> None:
    """`pythonHiddenKeywords` lists wire names, so a field codegen renamed (`schema` -> `schema_`) matches by alias."""
    source = (
        "class Probe(BaseModel):\n"
        '    schema_: Annotated[Mystery | None, Field(alias="schema")] = None\n'
        "    keep: str | None = None\n"
    )

    class Probe(BaseModel):
        schema_: str | None = Field(default=None, alias="schema")
        keep: str | None = None

    classes = {node.name: node for node in ast.parse(source).body if isinstance(node, ast.ClassDef)}
    binding = gen.Binding("models", "Probe", Probe)
    found: set[tuple[str, str]] = set()
    text = gen._keywords(binding, classes, {}, found)
    assert found == {("Probe", "schema")}
    assert "keep: NotRequired[str | None]" in text and "schema" not in text
    with pytest.raises(gen.GenerationError, match="Probe.schema_: unsupported keyword annotation"):
        _ = gen._keywords(binding, classes, {})
    assert "schema" not in gen._keywords(binding, classes, {"Probe": {"schema"}})


def test_the_unsupported_keywords_command_prints_json(
    capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(sys, "argv", ["generate_sdk_endpoints.py", "--unsupported-keywords"])
    monkeypatch.setattr(gen, "unsupported_keywords", lambda _: {"list_sessions": ["tags"]})
    assert gen.main() == 0
    assert json.loads(capsys.readouterr().out) == {"list_sessions": ["tags"]}

    def fail(_: dict[str, Any]) -> dict[str, list[str]]:
        raise gen.GenerationError("Unmapped operations: ['x']")

    monkeypatch.setattr(gen, "unsupported_keywords", fail)
    assert gen.main() == 1
    assert "Unmapped operations" in capsys.readouterr().err
