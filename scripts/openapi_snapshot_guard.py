#!/usr/bin/env python3
"""Fail a pull request that changes openapi/openapi.json to anything but the published API schema.

The snapshot describes the hosted API, which publishes its schema on the `openapi-schema`
branch; only the refresh (`openapi-bump.yml`) writes it here. A hand edit that runs ahead of
the API is reverted by the next refresh, together with the SDK code generated from it. To
change the schema, change the API first: once it publishes the new schema, the refresh
brings it here and regenerates both SDKs.

A pull request passes when it leaves the snapshot unchanged, changes only the version the
snapshot reports (a release's version bump), or makes it equal to the published schema.
Versions are ignored: the refresh stamps this workspace's version (`openapi_contract.py`).

    python3 scripts/openapi_snapshot_guard.py --base BASE_SHA --head HEAD_SHA --published openapi.json
"""

from __future__ import annotations

import argparse
import copy
import json
import subprocess
import sys
from pathlib import Path
from typing import Any, cast

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT))

from scripts.openapi_order import comparison_json  # noqa: E402

SNAPSHOT = "openapi/openapi.json"
# At most this many differing paths or schemas are listed in the failure.
MAX_LISTED = 20

JsonObject = dict[str, Any]


def _git(repo: Path, *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(["git", "-C", str(repo), *args], capture_output=True, text=True)


def _snapshot_at(repo: Path, rev: str) -> JsonObject | None:
    shown = _git(repo, "show", f"{rev}:{SNAPSHOT}")
    return cast(JsonObject, json.loads(shown.stdout)) if shown.returncode == 0 else None


def without_version(spec: JsonObject) -> JsonObject:
    """`spec` without the version the API reports (`info.version`, `HealthResponse`'s default)."""
    spec = copy.deepcopy(spec)
    cast(JsonObject, spec.setdefault("info", {}))["version"] = ""
    health = cast(JsonObject, spec.get("components", {}).get("schemas", {}).get("HealthResponse", {}))
    prop = cast(JsonObject, health.get("properties", {}).get("version", {}))
    if "default" in prop:
        prop["default"] = ""
    return spec


def same_schema(left: JsonObject, right: JsonObject) -> bool:
    return comparison_json(without_version(left)) == comparison_json(without_version(right))


def differences(snapshot: JsonObject, published: JsonObject) -> list[str]:
    """The paths and component schemas where `snapshot` differs from `published`."""
    snapshot, published = without_version(snapshot), without_version(published)
    found: list[str] = []
    sections = (
        ("path", cast(JsonObject, snapshot.get("paths", {})), cast(JsonObject, published.get("paths", {}))),
        (
            "schema",
            cast(JsonObject, snapshot.get("components", {}).get("schemas", {})),
            cast(JsonObject, published.get("components", {}).get("schemas", {})),
        ),
    )
    for kind, ours, theirs in sections:
        for name in sorted(ours.keys() | theirs.keys()):
            if name not in theirs:
                found.append(f"{kind} {name}: not in the published schema")
            elif name not in ours:
                found.append(f"{kind} {name}: missing from the snapshot")
            elif comparison_json(ours[name]) != comparison_json(theirs[name]):
                found.append(f"{kind} {name}: differs")
    if not found:
        found.append("other top-level fields differ")
    return found


def check(repo: Path, base: str, head: str, published: JsonObject) -> tuple[bool, str]:
    merge_base = _git(repo, "merge-base", base, head)
    if merge_base.returncode != 0:
        raise RuntimeError(f"git merge-base {base} {head} failed: {merge_base.stderr.strip()}")
    start = merge_base.stdout.strip()
    if _git(repo, "diff", "--quiet", start, head, "--", SNAPSHOT).returncode == 0:
        return True, f"{SNAPSHOT} is unchanged."
    after = _snapshot_at(repo, head)
    if after is None:
        return False, f"{SNAPSHOT} was deleted; only the refresh (openapi-bump.yml) writes it."
    before = _snapshot_at(repo, start)
    if before is not None and same_schema(after, before):
        return True, f"{SNAPSHOT} changes only its version."
    if same_schema(after, published):
        return True, f"{SNAPSHOT} matches the published API schema."
    listed = differences(after, published)
    lines = [
        f"{SNAPSHOT} differs from the published API schema (`openapi-schema` branch):",
        *(f"  - {line}" for line in listed[:MAX_LISTED]),
        *([f"  - and {len(listed) - MAX_LISTED} more"] if len(listed) > MAX_LISTED else []),
        "",
        "Only the refresh (openapi-bump.yml) writes this file: a hand edit is reverted by the next refresh.",
        "Change the API first. Once it publishes the new schema, the refresh brings it here and",
        "regenerates both SDKs; build the SDK change on top of that.",
        "",
        "On a refresh PR, a newer schema was published since it ran. A bot-only refresh PR is",
        "updated by rerunning openapi-bump.yml. One with manual commits is left alone by the",
        "refresh: fetch the published schema on its branch and regenerate, keeping your fixes:",
        "  git fetch origin openapi-schema && mkdir -p /tmp/schema &&",
        "  git show FETCH_HEAD:openapi.json > /tmp/schema/openapi.json &&",
        "  make openapi-fetch OPENAPI_URL=file:///tmp/schema &&",
        "  uv run --no-sync python scripts/openapi_auto_skip.py && make sdk-generate-all docs-sdk",
        "or close the PR so the refresh opens a new one.",
    ]
    return False, "\n".join(lines)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    _ = parser.add_argument("--base", required=True, help="the pull request's base commit")
    _ = parser.add_argument("--head", required=True, help="the pull request's head commit")
    _ = parser.add_argument("--published", required=True, type=Path, help="the published openapi.json")
    _ = parser.add_argument("--repo", type=Path, default=REPO_ROOT, help=argparse.SUPPRESS)
    args = parser.parse_args()
    published = cast(JsonObject, json.loads(cast(Path, args.published).read_text()))
    ok, message = check(cast(Path, args.repo), cast(str, args.base), cast(str, args.head), published)
    print(message)
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
