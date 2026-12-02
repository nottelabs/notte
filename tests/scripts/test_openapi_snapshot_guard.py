"""Only the refresh changes openapi/openapi.json: a pull request may match the published schema or restamp it."""

import copy
import json
import subprocess
from pathlib import Path
from typing import Any

import pytest

from scripts import openapi_snapshot_guard as guard

SNAPSHOT: dict[str, Any] = {
    "openapi": "3.1.0",
    "info": {"title": "Notte API", "version": "1.10.22"},
    "paths": {"/sessions/start": {"post": {"operationId": "session_start"}}},
    "components": {
        "schemas": {
            "HealthResponse": {"properties": {"version": {"type": "string", "default": "1.10.22"}}},
            "ScrapeRequest": {"properties": {"os": {"enum": ["windows", "macos"]}}},
        }
    },
}


def git(repo: Path, *args: str) -> str:
    return subprocess.run(["git", "-C", str(repo), *args], check=True, capture_output=True, text=True).stdout.strip()


def commit(repo: Path, spec: dict[str, Any] | None, message: str) -> str:
    path = repo / guard.SNAPSHOT
    if spec is None:
        path.unlink()
    else:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(spec, indent=2) + "\n")
    git(repo, "add", "-A")
    git(repo, "commit", "--allow-empty", "-qm", message)
    return git(repo, "rev-parse", "HEAD")


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    git(tmp_path, "init", "-q", "-b", "main")
    git(tmp_path, "config", "user.email", "test@example.com")
    git(tmp_path, "config", "user.name", "test")
    git(tmp_path, "config", "commit.gpgsign", "false")
    commit(tmp_path, SNAPSHOT, "base")
    return tmp_path


def with_android(spec: dict[str, Any]) -> dict[str, Any]:
    spec = copy.deepcopy(spec)
    spec["components"]["schemas"]["ScrapeRequest"]["properties"]["os"]["enum"].append("android")
    return spec


def with_version(spec: dict[str, Any], version: str) -> dict[str, Any]:
    spec = copy.deepcopy(spec)
    spec["info"]["version"] = version
    spec["components"]["schemas"]["HealthResponse"]["properties"]["version"]["default"] = version
    return spec


def test_a_pull_request_that_leaves_the_snapshot_alone_passes(repo: Path) -> None:
    base = git(repo, "rev-parse", "HEAD")
    (repo / "README.md").write_text("docs\n")
    git(repo, "add", "-A")
    git(repo, "commit", "-qm", "docs")
    ok, message = guard.check(repo, base, "HEAD", with_android(SNAPSHOT))
    assert ok, message


def test_a_hand_edit_ahead_of_the_published_schema_fails(repo: Path) -> None:
    base = git(repo, "rev-parse", "HEAD")
    head = commit(repo, with_android(SNAPSHOT), "add android by hand")
    ok, message = guard.check(repo, base, head, SNAPSHOT)
    assert not ok
    assert "schema ScrapeRequest: differs" in message
    assert "Change the API first" in message


def test_a_refresh_to_the_published_schema_passes_whatever_version_it_stamps(repo: Path) -> None:
    base = git(repo, "rev-parse", "HEAD")
    head = commit(repo, with_version(with_android(SNAPSHOT), "1.10.23"), "chore: refresh the OpenAPI snapshot")
    ok, message = guard.check(repo, base, head, with_version(with_android(SNAPSHOT), "1.10.21"))
    assert ok, message


def test_a_version_bump_passes_while_the_published_schema_differs(repo: Path) -> None:
    base = git(repo, "rev-parse", "HEAD")
    head = commit(repo, with_version(SNAPSHOT, "1.10.23"), "chore: advance Python packages")
    ok, message = guard.check(repo, base, head, with_android(SNAPSHOT))
    assert ok, message
    assert "only its version" in message


def test_a_refresh_older_than_the_published_schema_fails(repo: Path) -> None:
    base = git(repo, "rev-parse", "HEAD")
    head = commit(repo, with_android(SNAPSHOT), "chore: refresh the OpenAPI snapshot")
    newer = with_android(SNAPSHOT)
    newer["paths"]["/scrape"] = {"post": {"operationId": "scrape"}}
    ok, message = guard.check(repo, base, head, newer)
    assert not ok
    assert "path /scrape: missing from the snapshot" in message


def test_main_moving_ahead_of_an_old_branch_is_not_the_branch_s_change(repo: Path) -> None:
    git(repo, "checkout", "-qb", "feature")
    (repo / "README.md").write_text("docs\n")
    git(repo, "add", "-A")
    git(repo, "commit", "-qm", "docs")
    git(repo, "checkout", "-q", "main")
    main = commit(repo, with_android(SNAPSHOT), "chore: refresh the OpenAPI snapshot")
    ok, message = guard.check(repo, main, "feature", SNAPSHOT)
    assert ok, message


def test_deleting_the_snapshot_fails(repo: Path) -> None:
    base = git(repo, "rev-parse", "HEAD")
    head = commit(repo, None, "drop the snapshot")
    ok, _ = guard.check(repo, base, head, SNAPSHOT)
    assert not ok
