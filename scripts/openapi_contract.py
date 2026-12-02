#!/usr/bin/env python3
"""Check that the API's OpenAPI schema matches the hand-written wire models.

The models in ``notte_core.types`` are the source of truth: notte-api imports them and
FastAPI renders them into ``openapi.json``. Drift appears when the API overrides or
extends a model instead of changing it here. This script diffs every model against the
schema of the same name (fields, required, nullable) and compares the result with the
known drift recorded in ``openapi/known_drift.txt``:

- a new drift line fails: change the model here (or record it on purpose with
  ``--update-baseline``);
- a drift line that disappeared is reported so the baseline can shrink.

    uv run --no-sync python scripts/openapi_contract.py --check                # committed snapshot
    uv run --no-sync python scripts/openapi_contract.py --check --against URL  # live API (release gate)
    uv run --no-sync python scripts/openapi_contract.py --fetch [--url URL]    # refresh the snapshot
    uv run --no-sync python scripts/openapi_contract.py --fetch --dry-run [--url URL]  # exit 3 if it would change
    uv run --no-sync python scripts/openapi_contract.py --stamp-version        # after a version bump
    uv run --no-sync python scripts/openapi_contract.py --update-baseline

The API reports the installed ``notte`` package's version, without a ``.devN`` suffix, as
its schema version (``info.version`` and ``HealthResponse``'s ``version`` default). The
schema round trip installs this repository's packages into the API, so ``--fetch`` writes
this workspace's version there instead of the version of the notte commit the API pins.
``--stamp-version`` writes it into the committed snapshot without fetching, for the release
workflow's development version bump: the round trip otherwise reports the old version as drift.

``--fetch`` keeps the snapshot when the schema is the snapshot from before a commit that changed it
since the last refresh (``superseded_by``): main changed the contract before the API serves it. When
the API changed other things meanwhile, it keeps main's value at each path the schema still has from
before such a commit and takes the rest (``keep_main_leads``). It records those paths with the API's
values in ``openapi/main_leads.json``, so the next refresh still keeps them after this one lands.
"""

from __future__ import annotations

import argparse
import copy
import enum
import inspect
import json
import os
import re
import subprocess
import sys
import tomllib
import types
import typing
import urllib.request
from email.message import Message
from pathlib import Path
from typing import IO, Any, TypeAlias, cast

from notte_core import types as wire_types
from pydantic import AliasChoices, BaseModel
from pydantic.fields import FieldInfo
from typing_extensions import override

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT))

from scripts.openapi_order import JsonValue, comparison_json  # noqa: E402

SNAPSHOT = REPO_ROOT / "openapi" / "openapi.json"
PYPROJECT = REPO_ROOT / "pyproject.toml"
BASELINE = REPO_ROOT / "openapi" / "known_drift.txt"
# Paths the last refresh kept from main because the API did not serve main's change yet.
MAIN_LEADS = REPO_ROOT / "openapi" / "main_leads.json"
DEFAULT_URL = "https://us-staging.notte.cc"
# `--fetch --dry-run` exit status when the snapshot would change (1 stays an error).
OUTDATED = 3
# Subject of the commit a refresh PR lands (openapi-bump.yml's TITLE; a squash merge appends " (#N)").
REFRESH_SUBJECT = "chore: refresh the OpenAPI snapshot"
# At most this many of the snapshot's commits are read to recognize a schema main moved past.
HISTORY_LIMIT = 50


class _NoSchemaRedirect(urllib.request.HTTPRedirectHandler):
    @override
    def redirect_request(
        self, req: urllib.request.Request, fp: IO[bytes], code: int, msg: str, headers: Message, newurl: str
    ) -> None:
        return None


# Model name -> schema name, where the API names the schema differently.
SCHEMA_NAMES = {
    "SessionStartRequest": "ApiSessionStartRequest",
    "GetFunctionResponse": "FunctionResponse",
    "GetFunctionWithLinkResponse": "FunctionWithLinkResponse",
}

JsonObject = dict[str, Any]


def download(url: str) -> JsonObject:
    url = url.rstrip("/")
    endpoint = f"{url}/openapi.json"
    print(f"Fetching {endpoint}")
    # The API's edge rejects urllib's default User-Agent.
    headers = {"User-Agent": "notte-openapi-contract"}
    # Use the existing key only at known HTTPS API origins. Custom schema
    # hosts must not receive it, and redirects must not forward it elsewhere.
    if url in {
        "https://api.notte.cc",
        "https://us-prod.notte.cc",
        "https://us-staging.notte.cc",
        "https://us-dev.notte.cc",
        "https://us-dev-test.notte.cc",
        *(f"https://preview-{slot}-dev-test.notte.cc" for slot in range(1, 21)),
    } and (key := os.getenv("NOTTE_API_KEY")):
        headers["Authorization"] = f"Bearer {key}"
    request = urllib.request.Request(endpoint, headers=headers)
    opener = urllib.request.build_opener(_NoSchemaRedirect())
    with opener.open(request, timeout=120) as response:
        return cast(JsonObject, json.load(response))


def api_version() -> str:
    """The version the API reports with this workspace's notte installed, as notte-api's `API_VERSION`.

    The installed version is normalized (`1.10.16.dev` installs as `1.10.16.dev0`), so a bare `.dev` goes too.
    """
    version = cast(str, tomllib.loads(PYPROJECT.read_text())["project"]["version"])
    return re.sub(r"\.dev\d*$", "", version)


def stamp_api_version(spec: JsonObject, version: str) -> None:
    """Write `version` where the API renders its own version: `info.version` and `HealthResponse`'s default."""
    cast(JsonObject, spec["info"])["version"] = version
    health = cast(JsonObject, spec.get("components", {}).get("schemas", {}).get("HealthResponse", {}))
    prop = cast(JsonObject, health.get("properties", {}).get("version", {}))
    if "default" in prop:
        prop["default"] = version


def _git(*args: str) -> str:
    return subprocess.run(["git", "-C", str(REPO_ROOT), *args], check=True, capture_output=True, text=True).stdout


def superseded_by(spec: JsonObject) -> str | None:
    """The commit that moved main's snapshot past `spec`, when `spec` is the snapshot from before it.

    A pull request here can change the snapshot together with notte_core before the API serves
    the change (a new action, a new field). Until the API installs that notte commit, the schema it
    publishes is the snapshot from before the pull request, and refreshing from it would revert the
    change and break the SDK code that uses it. Only commits since the last refresh count: a refresh
    records what the API served, so a schema equal to the snapshot from before a refresh is the API
    going back, a real change. Returns "<sha> <subject>", or None, also without git history.

    The API catching up records nothing (the refresh finds no change), so a later schema equal to the
    snapshot from before such a commit is kept too. That is how the API looks when it pins a notte
    commit without the change again, for example a reverted dependency bump: it lags main as before.
    The run says so as a warning, and the monorepo's refresh gate warns while the snapshot and the
    published schema keep differing after a refresh.
    """
    target = comparison_json(spec)
    path = SNAPSHOT.relative_to(REPO_ROOT).as_posix()
    try:
        log = _git("log", f"--max-count={HISTORY_LIMIT}", "--format=%H%x1f%s", "HEAD", "--", path)
        for line in log.splitlines():
            sha, subject = line.split("\x1f", 1)
            if subject.startswith(REFRESH_SUBJECT):
                return None
            # Fails when the commit added the snapshot or a shallow checkout lacks its parent.
            before = cast(JsonObject, json.loads(_git("show", f"{sha}^:{path}")))
            stamp_api_version(before, api_version())
            if comparison_json(before) == target:
                return f"{sha[:12]} {subject}"
    except (OSError, subprocess.CalledProcessError, ValueError, KeyError):
        return None
    return None


def _snapshots_since_refresh() -> list[JsonValue]:
    """Main's snapshot before each commit that changed it since the last refresh, newest first.

    Stamped with this workspace's version, as `superseded_by` compares them. Empty without git history.
    """
    path = SNAPSHOT.relative_to(REPO_ROOT).as_posix()
    snapshots: list[JsonValue] = []
    try:
        log = _git("log", f"--max-count={HISTORY_LIMIT}", "--format=%H%x1f%s", "HEAD", "--", path)
        for line in log.splitlines():
            sha, subject = line.split("\x1f", 1)
            if subject.startswith(REFRESH_SUBJECT):
                break
            before = cast(JsonObject, json.loads(_git("show", f"{sha}^:{path}")))
            stamp_api_version(before, api_version())
            snapshots.append(cast(JsonValue, before))
    except (OSError, subprocess.CalledProcessError, ValueError, KeyError):
        return []
    return snapshots


class _Missing(enum.Enum):
    MISSING = enum.auto()


# A key one of the documents does not have.
_MISSING = _Missing.MISSING
_Node: TypeAlias = JsonValue | _Missing


def _same(left: _Node, right: _Node) -> bool:
    if isinstance(left, _Missing) or isinstance(right, _Missing):
        return left is right
    return comparison_json(left) == comparison_json(right)


def _key_order(ours: dict[str, JsonValue], theirs: dict[str, JsonValue]) -> list[str]:
    """The API's declared order, with keys only main has after the key main has before them."""
    ours_keys = list(ours)
    order = list(theirs)
    for index, key in enumerate(ours_keys):
        if key not in order:
            previous = next((k for k in reversed(ours_keys[:index]) if k in order), None)
            order.insert(order.index(previous) + 1 if previous is not None else 0, key)
    return order


def _in_api_order(ours: JsonValue, theirs: _Node) -> JsonValue:
    """Main's value, with its objects' keys in the API's order where the API has them."""
    if not (isinstance(ours, dict) and isinstance(theirs, dict)):
        return ours
    return {key: _in_api_order(ours[key], theirs.get(key, _MISSING)) for key in _key_order(ours, theirs) if key in ours}


def _keep_leads(
    ours: _Node,
    theirs: _Node,
    earlier: list[_Node],
    pending: dict[str, _Node],
    pointer: str,
    kept: dict[str, _Node],
) -> _Node:
    if pointer in pending:
        earlier = [*earlier, pending[pointer]]
    if _same(ours, theirs):
        return theirs
    # The API still serves what main had here before a commit since the last refresh: main leads.
    if any(_same(theirs, value) for value in earlier):
        kept[pointer or "/"] = theirs
        return _MISSING if isinstance(ours, _Missing) else _in_api_order(ours, theirs)
    if not (isinstance(ours, dict) and isinstance(theirs, dict)):
        return theirs
    merged: dict[str, JsonValue] = {}
    for key in _key_order(ours, theirs):
        value = _keep_leads(
            ours.get(key, _MISSING),
            theirs.get(key, _MISSING),
            [v.get(key, _MISSING) if isinstance(v, dict) else _MISSING for v in earlier],
            pending,
            f"{pointer}/{key.replace('~', '~0').replace('/', '~1')}",
            kept,
        )
        if not isinstance(value, _Missing):
            merged[key] = value
    return merged


def _pending_leads() -> dict[str, _Node]:
    """The paths the last refresh kept from main, with what the API served there (`MAIN_LEADS`)."""
    if not MAIN_LEADS.exists():
        return {}
    leads = cast(dict[str, dict[str, JsonValue]], json.loads(MAIN_LEADS.read_text()))
    return {pointer: lead["api"] if "api" in lead else _MISSING for pointer, lead in leads.items()}


def write_main_leads(kept: dict[str, _Node]) -> None:
    """Record the paths a refresh kept from main, so the next refresh still sees them as main's lead.

    The refresh commit stops the history `keep_main_leads` reads, and the snapshot it lands has
    main's values there, not the API's. Without a lead, the file is removed.
    """
    if not kept:
        MAIN_LEADS.unlink(missing_ok=True)
        return
    leads = {pointer: {} if isinstance(api, _Missing) else {"api": api} for pointer, api in kept.items()}
    _ = MAIN_LEADS.write_text(json.dumps(leads, indent=2, ensure_ascii=False) + "\n")


def keep_main_leads(snapshot: JsonObject, spec: JsonObject) -> tuple[JsonObject, dict[str, _Node]]:
    """`spec` with main's snapshot kept wherever the API still serves what main had before a later commit.

    `superseded_by` covers a schema that is wholly an earlier snapshot. The API can also change
    something else meanwhile (a description, a new operation), and taking its schema as is would
    revert main's lead there. This keeps main's value at each JSON path (array values whole) where
    the schema equals main's snapshot from before a commit since the last refresh, or the value the
    API served where the last refresh kept main's (`MAIN_LEADS`), and the API's value everywhere
    else. Returns the merged schema and the JSON pointers kept from main, with the API's values there.
    """
    earlier: list[_Node] = list(_snapshots_since_refresh())
    pending = _pending_leads()
    if not earlier and not pending:
        return spec, {}
    ours = copy.deepcopy(snapshot)
    stamp_api_version(ours, api_version())
    kept: dict[str, _Node] = {}
    merged = _keep_leads(ours, spec, earlier, pending, "", kept)
    return cast(JsonObject, merged), kept


def _schema(schemas: JsonObject, name: str) -> JsonObject | None:
    # FastAPI splits a model used both ways into `-Input` / `-Output` schemas.
    for candidate in (SCHEMA_NAMES.get(name, name), f"{name}-Output", f"{name}-Input"):
        if candidate in schemas:
            return cast(JsonObject, schemas[candidate])
    return None


def _nullable(prop: JsonObject) -> bool:
    # OpenAPI 3.1 writes a nullable field either as an `anyOf` with a null branch
    # (FastAPI) or as a type list such as ["string", "null"] (the Go API).
    types_ = prop.get("type")
    if isinstance(types_, list) and "null" in types_:
        return True
    branches = cast(list[JsonObject], prop.get("anyOf", []))
    return any(branch.get("type") == "null" for branch in branches)


def _wire_names(field_name: str, field: FieldInfo) -> list[str]:
    """Every key a field reads on the wire: its name, its alias and its validation aliases.

    A field such as `function_id` with `validation_alias=AliasChoices("workflow_id", "function_id")`
    matches an API property named either way, so a legacy name the API still serves is not drift.
    """
    names = [field_name]
    if field.alias is not None:
        names.append(field.alias)
    alias = field.validation_alias
    choices = alias.choices if isinstance(alias, AliasChoices) else [alias] if alias is not None else []
    for choice in choices:
        if isinstance(choice, str):
            names.append(choice)
        elif isinstance(first := choice.path[0], str):  # an `AliasPath` reads a nested key: match its top level
            names.append(first)
    return names


def _model_drift(name: str, model: type[BaseModel], schema: JsonObject) -> list[str]:
    props = cast(JsonObject, schema.get("properties", {}))
    required = set(cast(list[str], schema.get("required", [])))
    owner = {
        wire: field_name for field_name, field in model.model_fields.items() for wire in _wire_names(field_name, field)
    }
    drift = [f"{name}: api-only field {k}{' (required)' if k in required else ''}" for k in props if k not in owner]
    drift += [
        f"{name}: sdk-only field {field_name}"
        for field_name, field in model.model_fields.items()
        if not any(wire in props for wire in _wire_names(field_name, field))
    ]
    for prop_name in sorted(props.keys() & owner.keys()):
        field_name = owner[prop_name]
        field, prop = model.model_fields[field_name], cast(JsonObject, props[prop_name])
        label = prop_name if prop_name == field_name else f"{prop_name} (read as {field_name})"
        if (prop_name in required) != field.is_required():
            drift.append(f"{name}: {label} required api={prop_name in required} sdk={field.is_required()}")
        sdk_nullable = types.NoneType in typing.get_args(field.annotation)
        if _nullable(prop) != sdk_nullable:
            drift.append(f"{name}: {label} nullable api={_nullable(prop)} sdk={sdk_nullable}")
    return drift


def drift(spec: JsonObject) -> list[str]:
    schemas = cast(JsonObject, spec["components"]["schemas"])
    lines: list[str] = []
    for name, obj in sorted(vars(wire_types).items()):
        if not (inspect.isclass(obj) and issubclass(obj, BaseModel) and obj.__module__ == wire_types.__name__):
            continue
        if (schema := _schema(schemas, name)) is not None:
            lines += _model_drift(name, obj, schema)
    return lines


def known_drift() -> set[str]:
    if not BASELINE.exists():
        return set()
    return {line for line in BASELINE.read_text().splitlines() if line and not line.startswith("#")}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    _ = parser.add_argument("--fetch", action="store_true", help="refresh the committed snapshot from --url")
    _ = parser.add_argument("--url", default=DEFAULT_URL, help=f"API base URL for --fetch (default: {DEFAULT_URL})")
    _ = parser.add_argument(
        "--dry-run",
        action="store_true",
        help=f"with --fetch, write nothing and exit {OUTDATED} if the snapshot would change",
    )
    _ = parser.add_argument(
        "--stamp-version", action="store_true", help="write this workspace's API version into the committed snapshot"
    )
    _ = parser.add_argument("--check", action="store_true", help="fail on drift that is not in the baseline")
    _ = parser.add_argument("--against", metavar="URL", help="check a live API instead of the snapshot")
    _ = parser.add_argument("--update-baseline", action="store_true", help="record the current drift as known")
    args = parser.parse_args()
    if args.dry_run and not args.fetch:
        parser.error("--dry-run requires --fetch")

    if args.fetch:
        spec = download(args.url)
        stamp_api_version(spec, api_version())
        previous = json.loads(SNAPSHOT.read_text()) if SNAPSHOT.exists() else None
        unchanged = comparison_json(previous) == comparison_json(spec)
        superseded = None if unchanged or previous is None else superseded_by(spec)
        # An annotation on the run in GitHub Actions, so a kept snapshot is visible without the log.
        prefix = "::warning::" if os.getenv("GITHUB_ACTIONS") == "true" else ""
        kept: dict[str, _Node] = {}
        if not unchanged and not superseded and previous is not None:
            spec, kept = keep_main_leads(cast(JsonObject, previous), spec)
            if kept:
                print(
                    f"{prefix}{args.url} still serves what main's {SNAPSHOT.relative_to(REPO_ROOT)} had before "
                    + "a later change at "
                    + ", ".join(kept)
                    + "; main is ahead of the API there, so main's values are kept"
                )
                if comparison_json(previous) == comparison_json(spec):
                    superseded = "a commit since the last refresh"
        if unchanged:
            print(f"{SNAPSHOT.relative_to(REPO_ROOT)} is unchanged (ignoring object-key order)")
        elif superseded:
            print(
                f"{prefix}{args.url} serves {SNAPSHOT.relative_to(REPO_ROOT)} from before {superseded}; "
                + "main is ahead of the API, so the snapshot is kept"
            )
        elif args.dry_run:
            print(f"{SNAPSHOT.relative_to(REPO_ROOT)} is out of date with {args.url}")
        else:
            # Keep the API's declared order. Sorting is only for the comparison.
            SNAPSHOT.parent.mkdir(parents=True, exist_ok=True)
            _ = SNAPSHOT.write_text(json.dumps(spec, indent=2, ensure_ascii=False) + "\n")
            write_main_leads(kept)
            print(f"wrote {SNAPSHOT.relative_to(REPO_ROOT)}")
        if args.dry_run:
            return 0 if unchanged or superseded else OUTDATED

    if args.stamp_version:
        spec = cast(JsonObject, json.loads(SNAPSHOT.read_text()))
        stamp_api_version(spec, api_version())
        _ = SNAPSHOT.write_text(json.dumps(spec, indent=2, ensure_ascii=False) + "\n")
        print(f"stamped {SNAPSHOT.relative_to(REPO_ROOT)} with version {api_version()}")

    if args.update_baseline:
        lines = drift(cast(JsonObject, json.loads(SNAPSHOT.read_text())))
        header = "# Known drift between notte_core.types and openapi/openapi.json; see scripts/openapi_contract.py.\n"
        _ = BASELINE.write_text(header + "".join(f"{line}\n" for line in lines))
        print(f"wrote {BASELINE.relative_to(REPO_ROOT)} ({len(lines)} entries)")
        return 0

    if not args.check:
        return 0

    source = args.against or str(SNAPSHOT.relative_to(REPO_ROOT))
    spec = download(args.against) if args.against else cast(JsonObject, json.loads(SNAPSHOT.read_text()))
    current, known = set(drift(spec)), known_drift()
    for line in sorted(known - current):
        print(f"resolved (remove from the baseline): {line}")
    if new := sorted(current - known):
        for line in new:
            print(f"new drift: {line}", file=sys.stderr)
        print(
            f"The wire models don't match {source}. Change notte_core.types (the source of truth) so the API "
            + "uses the same models, or record the drift with --update-baseline.",
            file=sys.stderr,
        )
        return 1
    print(f"The wire models match {source} (known drift: {len(current)}).")
    return 0


if __name__ == "__main__":
    sys.exit(main())
