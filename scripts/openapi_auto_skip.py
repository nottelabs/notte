#!/usr/bin/env python3
"""Skip what a schema refresh adds that the SDKs don't cover yet, so the refresh can land by itself.

Run by `.github/workflows/openapi-bump.yml` after it writes the new snapshot and before it runs
the generators and the contract check. Compared with the snapshot at `HEAD`:

- an operation with no entry in `openapi/resources.json` gets `{"exclude": NEW_OPERATION_REASON}`:
  both SDKs keep only their generated low-level call for it, with no resource method;
- a new optional request field (query parameter or body property) of a mapped operation becomes
  a Python keyword, as it would without this script, unless the Python generator cannot express its
  annotation (`generate_sdk_endpoints.py --unsupported-keywords`, run on freshly generated models);
  then it is added to the entry's `pythonHiddenKeywords`, so the Python SDK offers no keyword for it;
- a new optional field the API has and the wire model in `notte_core.types` lacks
  (`<Model>: api-only field <name>`) is recorded in `openapi/known_drift.txt`. Responses ignore
  unknown fields and requests can leave it out, so no SDK call changes.

A request field of a mapped operation that is new and required, that became required, or that
is new in the query and the body at once cannot be skipped: existing SDK calls would not send
it, or hiding one would hide the other. The script lists it and exits 1, and the workflow keeps
the refresh a draft. It also exits 1, hiding nothing, when the keyword check itself fails. Anything
else is left for the generators and the contract check to fail on: an operation the API removed
(its stale entry fails both generators), a required API-only field, an SDK-only field, and a
required or nullable mismatch.

Adding SDK support for something skipped later is a normal pull request: replace the `exclude`
with a resource method, drop the name from `pythonHiddenKeywords` (with a `KEYWORD_ANNOTATIONS`
entry in generate_sdk_endpoints.py), or add the field to the model and drop its baseline line.

When there are new optional request fields, the script regenerates the Python models
(`scripts/generate_sdk_models.py`) to check them; the workflow's next step regenerates them anyway.

    uv run --no-sync python scripts/openapi_auto_skip.py [--previous PATH] [--summary PATH]
"""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from collections.abc import Callable, Collection, Mapping
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, cast

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT))

from scripts import openapi_contract as contract  # noqa: E402

RESOURCES = REPO_ROOT / "openapi" / "resources.json"
NEW_OPERATION_REASON = "New in the API; no SDK wrapper yet."
HIDDEN_KEY = "pythonHiddenKeywords"
# The HTTP methods both generators read operations from (`METHOD_ORDER` in
# generate_sdk_endpoints.py, `checkCoverage` in node-sdk/scripts/generate-resources.mjs).
METHODS = ("get", "post", "put", "patch", "delete")
# Only an optional API-only field is additive; ` (required)` after the name does not match.
# The name is the wire name, which can hold characters a Python name cannot (`brand-new`).
ADDITIVE_DRIFT = re.compile(r"[A-Za-z0-9_]+: api-only field \S+")

JsonObject = dict[str, Any]
# Given `openapi/resources.json` as it will be written, the request fields of each mapped operation
# the Python keywords cannot express (`generate_sdk_endpoints.unsupported_keywords`).
KeywordCheck = Callable[[JsonObject], Mapping[str, Collection[str]]]


class KeywordCheckError(RuntimeError):
    """The keyword check could not run (for example another generation error)."""


@dataclass
class Skipped:
    operations: list[str] = field(default_factory=list)
    # New optional request fields left out of the Python keywords, by operation.
    hidden: dict[str, list[str]] = field(default_factory=dict)
    fields: list[str] = field(default_factory=list)
    # Request fields of mapped operations that cannot be skipped, as "<operation>: <field> (<why>)".
    blocking: list[str] = field(default_factory=list)
    # Why the keyword check failed, if it did.
    errors: list[str] = field(default_factory=list)


def operations(spec: JsonObject) -> dict[str, JsonObject]:
    return {
        cast(str, operation["operationId"]): cast(JsonObject, operation)
        for item in cast(JsonObject, spec["paths"]).values()
        for method, operation in cast(JsonObject, item).items()
        if method in METHODS
    }


def request_fields(spec: JsonObject, operation: JsonObject) -> dict[tuple[str, str], bool]:
    """The query and header parameters and body properties an operation takes, keyed by
    ("query" | "header" | "body", name), each with whether it is required."""
    params = cast(list[JsonObject], operation.get("parameters", []))
    fields = {
        (cast(str, p["in"]), cast(str, p["name"])): bool(p.get("required"))
        for p in params
        if p.get("in") in ("query", "header")
    }
    content = cast(JsonObject, cast(JsonObject, operation.get("requestBody", {})).get("content", {}))
    # The Python generator binds only the first media type (`_parse` in generate_sdk_endpoints.py).
    for media in list(content.values())[:1]:
        schema = cast(JsonObject, cast(JsonObject, media).get("schema", {}))
        # The generators bind only referenced body schemas (an inline body fails them).
        if not isinstance(ref := schema.get("$ref"), str):
            continue
        body = cast(JsonObject, spec["components"]["schemas"][ref.rsplit("/", 1)[-1]])
        required = set(cast(list[str], body.get("required", [])))
        fields |= {("body", name): name in required for name in cast(JsonObject, body.get("properties", {}))}
    return fields


def exclude_new_operations(spec: JsonObject, resources: JsonObject) -> tuple[JsonObject, list[str]]:
    """`resources` with an `exclude` entry for every operation it lacks, and those operations.

    Existing entries keep their order; a new one goes before the first entry whose name sorts after
    it, as the file is kept in name order. Entries for operations the spec no longer has are kept,
    so the generators still fail on them.
    """
    new = sorted(operations(spec).keys() - resources.keys())
    if not new:
        return resources, []
    merged: JsonObject = {}
    pending = list(new)
    for name, entry in resources.items():
        while pending and pending[0] < name:
            merged[pending.pop(0)] = {"exclude": NEW_OPERATION_REASON}
        merged[name] = entry
    for name in pending:
        merged[name] = {"exclude": NEW_OPERATION_REASON}
    return merged, new


def new_request_fields(
    previous: JsonObject, spec: JsonObject, resources: JsonObject
) -> tuple[dict[str, list[str]], list[str]]:
    """Each mapped operation's new optional request fields, and the request fields that cannot be skipped.

    The second list holds new required fields, fields that became required, a new field whose name
    the request also has in the other place (`pythonHiddenKeywords` would hide both), and the first
    query parameters or request body of an operation (the Node method's arguments shift). A new
    optional header is in neither: the Python generator rejects headers an entry does not list.
    """
    before, after = operations(previous), operations(spec)
    new_fields: dict[str, list[str]] = {}
    blocking: list[str] = []
    for name, operation in after.items():
        entry = cast(JsonObject | None, resources.get(name))
        if entry is None or entry.get("exclude") or name not in before:
            continue
        old, new = request_fields(previous, before[name]), request_fields(spec, operation)
        blocking += [
            f"{name}: {key[1]} (now required)" for key in sorted(old.keys() & new.keys()) if new[key] > old[key]
        ]
        optional: list[str] = []
        first_query = not any(place == "query" for place, _ in old)
        if "requestBody" in operation and "requestBody" not in before[name]:
            blocking.append(f"{name}: request body (the operation's first request body)")
            continue
        for key in sorted(new.keys() - old.keys()):
            place, field = key
            other = ("body" if place == "query" else "query", field)
            if new[key]:
                blocking.append(f"{name}: {field} (new and required)")
            elif place == "header":
                continue
            elif place == "query" and first_query:
                blocking.append(f"{name}: {field} (the operation's first query parameter)")
            elif other in new:
                blocking.append(f"{name}: {field} (new in the {place}, also in the {other[0]})")
            else:
                optional.append(field)
        if optional:
            new_fields[name] = optional
    return new_fields, blocking


def hide_unsupported(
    resources: JsonObject, new_fields: dict[str, list[str]], unsupported: Mapping[str, Collection[str]]
) -> dict[str, list[str]]:
    """Add the new fields the Python keywords cannot express to their entry's `pythonHiddenKeywords`.

    Returns the hidden fields by operation. The other new fields are generated as before (usually a
    keyword). An unsupported field that is not new is not hidden: generation keeps failing on it.
    """
    hidden: dict[str, list[str]] = {}
    for name, fields in new_fields.items():
        if hide := [f for f in fields if f in unsupported.get(name, ())]:
            entry = cast(JsonObject, resources[name])
            entry[HIDDEN_KEY] = sorted({*cast(list[str], entry.get(HIDDEN_KEY, [])), *hide})
            hidden[name] = hide
    return hidden


def _model(line: str) -> str:
    return line.split(": ", 1)[0]


def add_baseline_lines(text: str, lines: list[str]) -> str:
    """`text` (known_drift.txt) with `lines` added next to the lines of the same model.

    A line goes after the model's last line, or, for a model with no line yet, before the first
    line of a model that sorts after it (and before the comments above that line), else at the end.
    """
    rows = text.splitlines()
    for line in lines:
        model = _model(line)
        entries = [i for i, row in enumerate(rows) if row and not row.startswith("#")]
        if same := [i for i in entries if _model(rows[i]) == model]:
            at = same[-1] + 1
        elif later := [i for i in entries if _model(rows[i]) > model]:
            at = later[0]
            # Row 0 is the file's header comment; the others above a line belong to it.
            while at > 1 and rows[at - 1].startswith("#"):
                at -= 1
        else:
            at = len(rows)
        rows.insert(at, line)
    return "".join(f"{row}\n" for row in rows)


def accept_additive_drift(spec: JsonObject, known: set[str]) -> list[str]:
    """New drift lines that only say the API has an optional field the wire model lacks."""
    return [line for line in contract.drift(spec) if line not in known and ADDITIVE_DRIFT.fullmatch(line)]


def skip(
    previous: JsonObject, spec: JsonObject, resources: JsonObject, known: set[str], check: KeywordCheck
) -> tuple[JsonObject, Skipped]:
    """`check` runs only when a mapped operation has new optional request fields."""
    resources, new_operations = exclude_new_operations(spec, resources)
    new_fields, blocking = new_request_fields(previous, spec, resources)
    errors: list[str] = []
    unsupported: Mapping[str, Collection[str]] = {}
    if new_fields:
        try:
            unsupported = check(resources)
        except KeywordCheckError as e:
            errors.append(str(e))
    hidden = {} if errors else hide_unsupported(resources, new_fields, unsupported)
    return resources, Skipped(new_operations, hidden, accept_additive_drift(spec, known), blocking, errors)


def summary(skipped: Skipped) -> str:
    parts: list[str] = []
    if skipped.blocking:
        parts.append("Request fields of operations the SDKs wrap that cannot be skipped:")
        parts += [f"- `{line}`" for line in skipped.blocking]
        parts.append("")
    if skipped.errors:
        parts.append("Could not check which new request fields the Python keywords can express, so none was hidden:")
        parts += ["```", *skipped.errors, "```", ""]
    if not (skipped.operations or skipped.hidden or skipped.fields):
        parts.append("Nothing was skipped.")
        return "\n".join(parts)
    parts.append(
        "Skipped by `scripts/openapi_auto_skip.py`, with no SDK support added (a later pull request can add it):"
    )
    if skipped.operations:
        parts.append(f'\nNew operations excluded in `openapi/resources.json` ("{NEW_OPERATION_REASON}"):')
        parts += [f"- `{name}`" for name in skipped.operations]
    if skipped.hidden:
        parts.append(
            f"\nNew optional request fields left out of the Python keywords, whose generator cannot express them (`{HIDDEN_KEY}`):"
        )
        parts += [f"- `{name}`: {', '.join(f'`{f}`' for f in fields)}" for name, fields in skipped.hidden.items()]
    if skipped.fields:
        parts.append("\nNew optional API-only fields recorded in `openapi/known_drift.txt`:")
        parts += [f"- `{line}`" for line in skipped.fields]
    return "\n".join(parts)


def _previous_snapshot() -> JsonObject:
    path = contract.SNAPSHOT.relative_to(REPO_ROOT).as_posix()
    shown = subprocess.run(
        ["git", "-C", str(REPO_ROOT), "show", f"HEAD:{path}"], check=True, capture_output=True, text=True
    )
    return cast(JsonObject, json.loads(shown.stdout))


def _dump(resources: JsonObject) -> str:
    return json.dumps(resources, indent=2, ensure_ascii=False) + "\n"


def python_unsupported_keywords(resources: JsonObject) -> dict[str, list[str]]:
    """Write `resources`, regenerate the Python models from the snapshot and ask the generator which
    request fields its keywords cannot express (`generate_sdk_endpoints.py --unsupported-keywords`)."""
    _ = RESOURCES.write_text(_dump(resources))
    out = ""
    for command in (
        ["scripts/generate_sdk_models.py"],
        ["scripts/generate_sdk_endpoints.py", "--unsupported-keywords"],
    ):
        run = subprocess.run([sys.executable, *command], cwd=REPO_ROOT, capture_output=True, text=True)
        if run.returncode:
            raise KeywordCheckError(f"{' '.join(command)}: {run.stderr.strip() or f'exit {run.returncode}'}")
        out = run.stdout
    try:
        return cast(dict[str, list[str]], json.loads(out))
    except json.JSONDecodeError as e:
        raise KeywordCheckError(f"generate_sdk_endpoints.py --unsupported-keywords printed no JSON: {e}") from e


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    _ = parser.add_argument("--previous", type=Path, help="the snapshot before the refresh (default: HEAD's)")
    _ = parser.add_argument("--summary", type=Path, help="also write the Markdown summary to this file")
    args = parser.parse_args()

    previous = cast(JsonObject, json.loads(args.previous.read_text())) if args.previous else _previous_snapshot()
    spec = cast(JsonObject, json.loads(contract.SNAPSHOT.read_text()))
    original = RESOURCES.read_text()
    resources, skipped = skip(
        previous,
        spec,
        cast(JsonObject, json.loads(original)),
        contract.known_drift(),
        python_unsupported_keywords,
    )
    # The keyword check writes the table; rewrite it either way so an unchanged one keeps its bytes.
    _ = RESOURCES.write_text(_dump(resources) if skipped.operations or skipped.hidden else original)
    if skipped.fields:
        _ = contract.BASELINE.write_text(add_baseline_lines(contract.BASELINE.read_text(), skipped.fields))
    report = summary(skipped)
    print(report)
    if args.summary:
        _ = args.summary.write_text(report + "\n")
    return 1 if skipped.blocking or skipped.errors else 0


if __name__ == "__main__":
    sys.exit(main())
