"""Bot completion authorization and head races, with no GitHub writes."""

import copy
import io
import json
import os
import subprocess
import zipfile
from pathlib import Path
from unittest.mock import patch

import pytest
import yaml

from scripts import complete_bot_pr as bot

HEAD = "a" * 40
OTHER = "b" * 40
ROOT = Path(__file__).resolve().parents[2]


@pytest.fixture
def fixture():
    pr = {
        "number": 42,
        "state": "open",
        "draft": False,
        "body": "<!-- bot-pr-run: 123 -->",
        "user": {"login": bot.BOT},
        "head": {"sha": HEAD, "ref": "chore/bump-submodules", "repo": {"full_name": bot.REPOSITORY}},
        "base": {"ref": "main", "repo": {"full_name": bot.REPOSITORY}},
    }
    run = {
        "repository": {"full_name": bot.REPOSITORY},
        "head_repository": {"full_name": bot.REPOSITORY},
        "head_branch": "main",
        "head_sha": OTHER,
        "event": "schedule",
        "path": bot.PRODUCERS[pr["head"]["ref"]],
        "status": "completed",
        "conclusion": "success",
    }
    manifest = {
        "GITHUB_REPOSITORY": bot.REPOSITORY,
        "GITHUB_RUN_ID": "123",
        "BRANCH": pr["head"]["ref"],
        "PR_NUMBER": "42",
        "HEAD_SHA": HEAD,
    }
    return pr, run, manifest


def bot_token(monkeypatch):
    monkeypatch.setenv("GITHUB_REPOSITORY", bot.REPOSITORY)
    monkeypatch.setenv("MERGE_GH_TOKEN", "app-token")
    monkeypatch.setenv("MERGE_APP_SLUG", bot.APP_SLUG)


def archive(manifest):
    data = io.BytesIO()
    with zipfile.ZipFile(data, "w") as zipped:
        zipped.writestr("bot-pr.json", json.dumps(manifest))
    return data.getvalue()


def attest(fixture, *, comparison="ahead", artifacts=None, jobs=None):
    pr, run, manifest = fixture
    if artifacts is None:
        artifacts = [{"id": 1, "name": "bot-pr", "expired": False, "size_in_bytes": 512}]
    responses = [run, {"status": comparison}, {"artifacts": artifacts}]
    if jobs is not None:
        responses.insert(1, {"jobs": jobs})
    with (
        patch.object(bot, "api", side_effect=responses),
        patch.object(bot, "gh", return_value=archive(manifest)),
    ):
        return bot.attested(pr)


@pytest.mark.parametrize("branch", bot.PRODUCERS)
@pytest.mark.parametrize("event", ["schedule", "workflow_dispatch"])
def test_exact_trusted_producer_head_is_owned(fixture, branch, event):
    pr, run, manifest = fixture
    pr["head"]["ref"] = manifest["BRANCH"] = branch
    run.update(path=bot.PRODUCERS[branch], event=event)
    assert bot.owned(pr)
    assert attest(fixture)


@pytest.mark.parametrize(
    "field,value",
    [("state", "closed"), ("draft", True), ("user", {"login": "attacker"})],
)
def test_closed_draft_or_other_author_cannot_merge(fixture, field, value):
    pr = fixture[0]
    pr[field] = value
    assert not bot.owned(pr)


@pytest.mark.parametrize(
    "part,field,value",
    [
        ("head", "repo", {"full_name": "attacker/notte"}),
        ("head", "repo", None),
        ("head", "sha", "invalid"),
        ("head", "ref", "feature"),
        ("base", "repo", {"full_name": "attacker/notte"}),
        ("base", "ref", "prod"),
    ],
)
def test_fork_branch_and_repository_impersonation_fail_closed(fixture, part, field, value):
    pr = fixture[0]
    pr[part][field] = value
    assert not bot.owned(pr)


@pytest.mark.parametrize(
    "field,value",
    [
        ("event", "pull_request"),
        ("event", "workflow_run"),
        ("head_branch", "feature"),
        ("repository", {"full_name": "attacker/notte"}),
        ("head_repository", {"full_name": "attacker/notte"}),
        ("path", ".github/workflows/other.yml"),
        ("conclusion", "failure"),
        ("status", "in_progress"),
    ],
)
def test_untrusted_failed_and_incomplete_producer_events_do_not_authorize(fixture, field, value):
    fixture[1][field] = value
    assert not attest(fixture)


@pytest.mark.parametrize("comparison", ["behind", "diverged"])
def test_producer_must_be_in_trusted_main_history(fixture, comparison):
    assert not attest(fixture, comparison=comparison)


@pytest.mark.parametrize("field", ["GITHUB_REPOSITORY", "GITHUB_RUN_ID", "BRANCH", "PR_NUMBER", "HEAD_SHA"])
def test_attestation_cannot_authorize_a_different_pr_or_stale_head(fixture, field):
    fixture[2][field] = "different"
    assert not attest(fixture)


@pytest.mark.parametrize("body", [None, "", "<!-- bot-pr-run: 123 -->\n<!-- bot-pr-run: 456 -->"])
def test_missing_or_ambiguous_producer_identity_is_rejected(fixture, body):
    fixture[0]["body"] = body
    with patch.object(bot, "api") as api:
        assert not bot.attested(fixture[0])
        api.assert_not_called()


def test_artifact_must_be_unique_live_and_bounded(fixture):
    item = {"id": 1, "name": "bot-pr", "expired": False, "size_in_bytes": 512}
    for artifacts in ([], [item, item], [{**item, "expired": True}], [{**item, "size_in_bytes": 4097}]):
        assert not attest(fixture, artifacts=artifacts)


def test_approval_must_be_current_and_not_blocked_or_dismissed(fixture):
    approved = {"user": {"login": "reviewer"}, "state": "APPROVED", "commit_id": HEAD}
    blocked = {**approved, "user": {"login": "other"}, "state": "CHANGES_REQUESTED"}
    for reviews, expected in (
        ([], False),
        ([approved], True),
        ([{**approved, "commit_id": OTHER}], False),
        ([approved, blocked], False),
        ([approved, {**approved, "state": "DISMISSED"}], False),
        ([blocked, {**blocked, "state": "APPROVED"}], True),
    ):
        with (
            patch.object(bot, "gh", return_value=json.dumps([reviews]).encode()),
            patch.object(bot, "reviewer_permission", return_value="write"),
        ):
            assert bot.reviewed(fixture[0]) is expected


@pytest.mark.parametrize("status", [1, 8])
def test_failed_or_pending_checks_never_merge(fixture, status):
    with patch.object(bot.subprocess, "run", return_value=subprocess.CompletedProcess([], status, b"[]")):
        assert not bot.checks_passed(fixture[0])


@pytest.mark.parametrize(
    "checks", [[], [{"name": "tests", "bucket": "skipping"}], [{"name": "other", "bucket": "pass"}]]
)
def test_required_tests_gate_must_be_present_and_pass(fixture, checks):
    with patch.object(
        bot.subprocess, "run", return_value=subprocess.CompletedProcess([], 0, json.dumps(checks).encode())
    ):
        assert not bot.checks_passed(fixture[0])


def test_checks_include_all_reported_and_all_required_checks(fixture):
    passed = subprocess.CompletedProcess([], 0, b'[{"name":"tests","bucket":"pass"}]')
    with patch.object(bot.subprocess, "run", return_value=passed) as run:
        assert bot.checks_passed(fixture[0])
        assert len(run.call_args_list) == 2
        assert "--required" not in run.call_args_list[0].args[0]
        assert "--required" in run.call_args_list[1].args[0]
    with patch.object(bot.subprocess, "run", return_value=subprocess.CompletedProcess([], 4, b"")):
        with pytest.raises(RuntimeError):
            bot.checks_passed(fixture[0])


@pytest.mark.parametrize("kind", ["attested", "extended"])
@pytest.mark.parametrize("changed", [False, True])
def test_merge_revalidates_current_head_and_uses_atomic_sha_guard(fixture, changed, monkeypatch, kind):
    monkeypatch.delenv(bot.APPROVE_TOKEN_ENV, raising=False)
    pr = fixture[0]
    current = copy.deepcopy(pr)
    if changed:
        current["head"]["sha"] = OTHER
    with (
        patch.object(bot, "api", side_effect=[pr, current]),
        patch.object(bot, "provenance", return_value=kind),
        patch.object(bot, "review_state", return_value="approved"),
        patch.object(bot, "checks_passed", return_value=True),
        patch.object(
            bot,
            "gh",
            return_value=json.dumps(
                {"headRefOid": HEAD, "mergeStateStatus": "CLEAN", "reviewDecision": "APPROVED"}
            ).encode(),
        ) as gh,
    ):
        assert bot.complete(42) is not changed
        if changed:
            gh.assert_not_called()
        else:
            args = gh.call_args.args
            assert args[:3] == ("pr", "merge", "42")
            assert args[args.index("--match-head-commit") + 1] == HEAD
            # Only the merge runs as the bot; every read before it used the workflow token.
            assert gh.call_args.kwargs == {"token_env": "MERGE_GH_TOKEN"}
            assert all(not call.kwargs for call in gh.call_args_list[:-1])
            assert "--delete-branch" not in args
            assert "--admin" not in args


def test_workflows_use_trusted_default_branch_and_no_waiting_runner():
    workflow = yaml.safe_load((ROOT / ".github/workflows/complete-bot-pr.yml").read_text())
    assert set(workflow[True]) == {"workflow_run", "check_run", "status", "schedule"}
    # Read-only, except actions: rerunning a head's CI once when no contract result arrived.
    assert workflow["permissions"] == {
        "actions": "write",
        "checks": "read",
        "contents": "read",
        "pull-requests": "read",
        "statuses": "read",
    }
    assert "github.event.workflow_run.name != 'complete-bot-pr'" in workflow["jobs"]["complete"]["if"]
    checkout = workflow["jobs"]["complete"]["steps"][0]
    assert checkout["with"] == {"ref": "${{ github.workflow_sha }}", "persist-credentials": False}
    for producer in bot.PRODUCERS.values():
        text = (ROOT / producer).read_text()
        config = yaml.safe_load(text)
        assert config["permissions"] == {"contents": "read"}
        assert "gh pr checks" not in text and "sleep 30" not in text
        assert "gh pr merge" not in text
        assert "--body-file" in text
        assert "HEAD_SHA" in text and "bot-pr.json" in text
        assert "github.ref == 'refs/heads/main'" in text
    text = (ROOT / bot.RELEASE_PRODUCER).read_text()
    job = yaml.safe_load(text)["jobs"]["next-development-version"]
    assert job["permissions"] == {"contents": "read"}
    assert "gh pr merge" not in text
    assert "<!-- bot-pr-run: %s -->" in text
    assert "HEAD_SHA" in text and "bot-pr.json" in text


@pytest.mark.parametrize(
    "field,value",
    [
        ("headRefOid", OTHER),
        ("mergeStateStatus", "BEHIND"),
        ("mergeStateStatus", "BLOCKED"),
        ("mergeStateStatus", "DIRTY"),
        ("reviewDecision", "REVIEW_REQUIRED"),
    ],
)
@pytest.mark.parametrize("kind", ["attested", "extended"])
def test_server_freshness_review_and_conversation_rules_are_not_bypassed(fixture, field, value, monkeypatch, kind):
    monkeypatch.delenv(bot.APPROVE_TOKEN_ENV, raising=False)
    pr = fixture[0]
    state = {"headRefOid": HEAD, "mergeStateStatus": "CLEAN", "reviewDecision": "APPROVED", field: value}
    with (
        patch.object(bot, "api", return_value=pr),
        patch.object(bot, "provenance", return_value=kind),
        patch.object(bot, "review_state", return_value="approved"),
        patch.object(bot, "checks_passed", return_value=True),
        patch.object(bot, "gh", return_value=json.dumps(state).encode()) as gh,
    ):
        assert not bot.complete(42)
        assert all(call.args[1] != "merge" for call in gh.call_args_list)


CLEAN = json.dumps({"headRefOid": HEAD, "mergeStateStatus": "CLEAN", "reviewDecision": "APPROVED"}).encode()


def test_writer_token_approves_the_exact_attested_head_after_checks_pass(fixture, monkeypatch):
    monkeypatch.setenv(bot.APPROVE_TOKEN_ENV, "writer-token")
    pr = fixture[0]
    with (
        patch.object(bot, "api", return_value=pr),
        patch.object(bot, "provenance", return_value="attested"),
        patch.object(bot, "checks_passed", return_value=True) as checks,
        patch.object(bot, "review_state", side_effect=["pending", "pending", "approved"]),
        patch.object(bot, "gh", return_value=CLEAN) as gh,
    ):
        assert bot.complete(42)
        checks.assert_called_once()
        approval, view, merge = gh.call_args_list
        assert approval.kwargs == {"token_env": bot.APPROVE_TOKEN_ENV}
        assert approval.args[:4] == ("api", "--method", "POST", f"repos/{bot.REPOSITORY}/pulls/42/reviews")
        assert f"commit_id={HEAD}" in approval.args and "event=APPROVE" in approval.args
        assert view.args[:2] == ("pr", "view") and not view.kwargs
        assert merge.args[:2] == ("pr", "merge") and merge.kwargs == {"token_env": "MERGE_GH_TOKEN"}


@pytest.mark.parametrize(
    "token,checks,review,changed",
    [
        ("", True, "pending", False),  # No writer token: wait for a review as before.
        ("writer-token", False, "pending", False),  # Failed or pending checks are never approved.
        ("writer-token", True, "blocked", False),  # A writer's change request stands.
        ("writer-token", True, "pending", True),  # The head moved after the checks were read.
    ],
)
def test_writer_token_never_approves_unpassed_blocked_or_moved_heads(
    fixture, monkeypatch, token, checks, review, changed
):
    monkeypatch.setenv(bot.APPROVE_TOKEN_ENV, token)
    pr = fixture[0]
    current = copy.deepcopy(pr)
    if changed:
        current["head"]["sha"] = OTHER
    with (
        patch.object(bot, "api", side_effect=[pr, current]),
        patch.object(bot, "provenance", return_value="attested"),
        patch.object(bot, "checks_passed", return_value=checks),
        patch.object(bot, "rerun_unanswered_contract", return_value=False),
        patch.object(bot, "review_state", return_value=review),
        patch.object(bot, "gh", return_value=CLEAN) as gh,
    ):
        assert not bot.complete(42)
        gh.assert_not_called()


@pytest.mark.parametrize("latest", ["blocked", "approved"])
def test_reviews_are_read_again_right_before_approving(fixture, monkeypatch, latest):
    # A change request (or another approval) posted after the first read is not overridden.
    monkeypatch.setenv(bot.APPROVE_TOKEN_ENV, "writer-token")
    pr = fixture[0]
    with (
        patch.object(bot, "api", return_value=pr),
        patch.object(bot, "provenance", return_value="attested"),
        patch.object(bot, "checks_passed", return_value=True),
        patch.object(bot, "review_state", side_effect=["pending", latest]),
        patch.object(bot, "approve") as approve,
        patch.object(bot, "gh") as gh,
    ):
        assert not bot.complete(42)
        approve.assert_not_called()
        gh.assert_not_called()


def test_an_approval_that_does_not_count_does_not_merge(fixture, monkeypatch):
    # For example a token whose user lost write access: the re-read review state stays pending.
    monkeypatch.setenv(bot.APPROVE_TOKEN_ENV, "writer-token")
    pr = fixture[0]
    with (
        patch.object(bot, "api", return_value=pr),
        patch.object(bot, "provenance", return_value="attested"),
        patch.object(bot, "checks_passed", return_value=True),
        patch.object(bot, "review_state", side_effect=["pending", "pending", "pending"]),
        patch.object(bot, "gh", return_value=b"{}") as gh,
    ):
        assert not bot.complete(42)
        assert [call.kwargs for call in gh.call_args_list] == [{"token_env": bot.APPROVE_TOKEN_ENV}]


def test_review_state_distinguishes_blocked_from_pending(fixture):
    approved = {"user": {"login": "reviewer"}, "state": "APPROVED", "commit_id": HEAD}
    for reviews, expected in (
        ([], "pending"),
        ([{**approved, "commit_id": OTHER}], "pending"),
        ([approved], "approved"),
        ([{**approved, "state": "CHANGES_REQUESTED"}], "blocked"),
    ):
        with (
            patch.object(bot, "gh", return_value=json.dumps([reviews]).encode()),
            patch.object(bot, "reviewer_permission", return_value="write"),
        ):
            assert bot.review_state(fixture[0]) == expected


def test_workflow_passes_the_optional_writer_token_from_the_main_only_environment():
    workflow = yaml.safe_load((ROOT / ".github/workflows/complete-bot-pr.yml").read_text())
    job = workflow["jobs"]["complete"]
    assert job["environment"]["name"] == "review-carryover"
    assert job["steps"][2]["env"][bot.APPROVE_TOKEN_ENV] == "${{ secrets.BOT_PR_APPROVER_TOKEN }}"


@pytest.mark.parametrize("permission", ["none", "read", "triage", "write", "maintain", "admin"])
def test_stale_authorized_review_plus_current_outsider_review_cannot_authorize(fixture, permission):
    stale = {"user": {"login": "maintainer"}, "state": "APPROVED", "commit_id": OTHER}
    current = {"user": {"login": "contributor"}, "state": "APPROVED", "commit_id": HEAD}
    with (
        patch.object(bot, "gh", return_value=json.dumps([[stale, current]]).encode()),
        patch.object(bot, "reviewer_permission", side_effect=["write", permission]),
    ):
        assert bot.reviewed(fixture[0]) is (permission in {"write", "maintain", "admin"})


def test_author_approval_never_authorizes_or_queries_permissions(fixture):
    review = {"user": {"login": bot.BOT}, "state": "APPROVED", "commit_id": HEAD}
    with (
        patch.object(bot, "gh", return_value=json.dumps([[review]]).encode()),
        patch.object(bot, "api") as api,
    ):
        assert not bot.reviewed(fixture[0])
        api.assert_not_called()


def test_latest_review_and_current_permission_both_apply(fixture):
    old = {"user": {"login": "maintainer"}, "state": "APPROVED", "commit_id": OTHER}
    for latest, permission, expected in (
        ({**old, "commit_id": HEAD}, "write", True),
        ({**old, "commit_id": HEAD}, "read", False),
        ({**old, "commit_id": HEAD, "state": "DISMISSED"}, "write", False),
        ({**old, "commit_id": HEAD, "state": "CHANGES_REQUESTED"}, "write", False),
    ):
        with (
            patch.object(bot, "gh", return_value=json.dumps([[old], [latest]]).encode()),
            patch.object(bot, "reviewer_permission", return_value=permission),
        ):
            assert bot.reviewed(fixture[0]) is expected


@pytest.mark.parametrize("head,expected", [(HEAD, True), (OTHER, False)])
def test_authenticated_trusted_app_approval_counts_with_no_author_association(fixture, head, expected):
    review = {
        "user": {"login": "greptile-apps[bot]", "id": bot.GREPTILE_BOT_ID, "type": "Bot"},
        "author_association": "NONE",
        "state": "APPROVED",
        "commit_id": head,
    }
    with (
        patch.object(bot, "gh", return_value=json.dumps([[review]]).encode()),
        patch.object(bot, "api", return_value={"id": bot.GREPTILE_APP_ID, "slug": "greptile-apps"}) as api,
    ):
        assert bot.reviewed(fixture[0]) is expected
        api.assert_called_once_with("apps/greptile-apps")


@pytest.mark.parametrize(
    "identity",
    [
        {"login": "greptile-apps[bot]", "id": 1, "type": "Bot"},
        {"login": "greptile-apps[bot]", "id": bot.GREPTILE_BOT_ID, "type": "User"},
        {"login": "another[bot]", "id": bot.GREPTILE_BOT_ID, "type": "Bot"},
    ],
)
def test_login_only_or_other_app_impersonation_cannot_authorize(fixture, identity):
    review = {"user": identity, "state": "APPROVED", "commit_id": HEAD}
    with (
        patch.object(bot, "gh", return_value=json.dumps([[review]]).encode()),
        patch.object(bot, "reviewer_permission", return_value="none"),
    ):
        assert not bot.reviewed(fixture[0])


def test_app_identity_must_still_match_pinned_github_application(fixture):
    review = {
        "user": {"login": "greptile-apps[bot]", "id": bot.GREPTILE_BOT_ID, "type": "Bot"},
        "state": "APPROVED",
        "commit_id": HEAD,
    }
    with (
        patch.object(bot, "gh", return_value=json.dumps([[review]]).encode()),
        patch.object(bot, "api", return_value={"id": 1, "slug": "greptile-apps"}),
    ):
        assert not bot.reviewed(fixture[0])


def test_unauthorized_change_request_does_not_block_trusted_app_approval(fixture):
    reviews = [
        {
            "user": {"login": "greptile-apps[bot]", "id": bot.GREPTILE_BOT_ID, "type": "Bot"},
            "state": "APPROVED",
            "commit_id": HEAD,
        },
        {"user": {"login": "outsider"}, "state": "CHANGES_REQUESTED", "commit_id": HEAD},
    ]
    with (
        patch.object(bot, "gh", return_value=json.dumps([reviews]).encode()),
        patch.object(bot, "api", return_value={"id": bot.GREPTILE_APP_ID, "slug": "greptile-apps"}),
        patch.object(bot, "reviewer_permission", return_value="read"),
    ):
        assert bot.reviewed(fixture[0])


@pytest.mark.parametrize(
    "error",
    [
        subprocess.CalledProcessError(1, ["gh", "api", "producer-run"], stderr=b"404 Not Found"),
        zipfile.BadZipFile("Corrupt producer artifact"),
        ValueError("Malformed check metadata"),
        RuntimeError("Unexpected check API error"),
    ],
)
def test_first_producer_error_does_not_block_second_and_returns_failure(monkeypatch, capsys, error):
    bot_token(monkeypatch)
    with (
        patch.object(bot, "api", side_effect=[[{"number": 42}], [{"number": 43}], []]),
        patch.object(bot, "release_pulls", return_value=[]),
        patch.object(bot, "complete", side_effect=[error, True]) as complete,
    ):
        assert bot.main() == 1
        assert [call.args for call in complete.call_args_list] == [(42,), (43,)]
        output = capsys.readouterr()
        assert "PR #43: merged" in output.out
        assert "chore/bump-submodules" in output.err
        assert type(error).__name__ in output.err
        assert str(error) in output.err


@pytest.mark.parametrize(
    "env",
    [
        {"MERGE_APP_SLUG": "other-app"},
        {"MERGE_APP_SLUG": ""},
        {"MERGE_GH_TOKEN": ""},
        {"GITHUB_REPOSITORY": "attacker/notte"},
    ],
)
def test_completion_refuses_a_token_of_another_app_or_repository(monkeypatch, env):
    bot_token(monkeypatch)
    for key, value in env.items():
        monkeypatch.setenv(key, value)
    with patch.object(bot, "api") as api, patch.object(bot, "complete") as complete:
        with pytest.raises(RuntimeError):
            bot.main()
        api.assert_not_called()
        complete.assert_not_called()


def test_bot_is_the_app_that_merges():
    # PRs are owned by the app's bot account, the identity its token pushes and opens PRs as.
    assert bot.BOT == f"{bot.APP_SLUG}[bot]" == "diffrey[bot]"
    workflow = yaml.safe_load((ROOT / ".github/workflows/complete-bot-pr.yml").read_text())
    job = workflow["jobs"]["complete"]
    assert job["environment"] == {"name": "review-carryover", "deployment": False}
    token, run = job["steps"][1], job["steps"][2]
    assert token["uses"].startswith("actions/create-github-app-token@")
    assert run["env"]["MERGE_GH_TOKEN"] == "${{ steps.app.outputs.token }}"
    assert run["env"]["MERGE_APP_SLUG"] == "${{ steps.app.outputs.app-slug }}"
    assert run["env"]["GH_TOKEN"] == "${{ github.token }}"


def test_branch_lookup_error_is_reported_after_other_branch_processed(monkeypatch, capsys):
    bot_token(monkeypatch)
    with (
        patch.object(bot, "api", side_effect=[RuntimeError("First lookup failed"), [{"number": 43}], []]),
        patch.object(bot, "release_pulls", return_value=[]),
        patch.object(bot, "complete", return_value=False) as complete,
    ):
        assert bot.main() == 1
        complete.assert_called_once_with(43)
        output = capsys.readouterr()
        assert "First lookup failed" in output.err
        assert "PR #43: left open" in output.out


def test_pending_results_are_not_errors_and_both_raised_errors_are_reported(monkeypatch, capsys):
    bot_token(monkeypatch)
    for results, expected in (([False, False], 0), ([RuntimeError("First failure"), ValueError("Second failure")], 1)):
        with (
            patch.object(bot, "api", side_effect=[[{"number": 42}], [{"number": 43}], []]),
            patch.object(bot, "release_pulls", return_value=[]),
            patch.object(bot, "complete", side_effect=results) as complete,
        ):
            assert bot.main() == expected
            assert complete.call_count == 2
            output = capsys.readouterr()
            if expected:
                assert "First failure" in output.err and "Second failure" in output.err
            else:
                assert output.err == ""
                assert output.out.count("left open") == 2


@pytest.mark.parametrize("suffix", ["@feature", "@prod", "@refs/heads/feature"])
def test_other_workflow_reference_suffixes_cannot_authorize(fixture, suffix):
    fixture[1]["path"] += suffix
    assert not attest(fixture)


@pytest.mark.parametrize("newline", [b"\n", b"\r\n"])
def test_ordinary_outsider_permission_is_200_read(newline):
    path = f"repos/{bot.REPOSITORY}/collaborators/octocat/permission"
    response = newline.join(
        [b"HTTP/2.0 200 OK", b"Content-Type: application/json", b"", b'{"permission":"read","role_name":"read"}']
    )
    with patch.object(bot, "gh", return_value=response) as gh:
        assert bot.reviewer_permission("octocat") == "read"
        gh.assert_called_once_with("api", "--include", path)


@pytest.mark.parametrize("state", ["APPROVED", "CHANGES_REQUESTED"])
@pytest.mark.parametrize("valid_review", [False, True])
def test_unavailable_reviewer_404_is_unauthorized_without_blocking_valid_approval(fixture, state, valid_review):
    reviews = [{"user": {"login": "unavailable"}, "state": state, "commit_id": HEAD}]
    if valid_review:
        reviews.append({"user": {"login": "maintainer"}, "state": "APPROVED", "commit_id": HEAD})
    missing = subprocess.CalledProcessError(
        1, ["gh", "api"], output=b'HTTP/2.0 404 Not Found\r\n\r\n{"message":"Not Found"}'
    )
    responses = [json.dumps([reviews]).encode(), missing]
    if valid_review:
        responses.append(b'HTTP/2.0 200 OK\n\n{"permission":"write"}')
    with patch.object(bot, "gh", side_effect=responses):
        assert bot.reviewed(fixture[0]) is valid_review


@pytest.mark.parametrize("status", [403, 429, 500, 503])
def test_other_permission_http_errors_propagate_even_with_a_valid_approval(fixture, status):
    reviews = [
        {"user": {"login": "unavailable"}, "state": "APPROVED", "commit_id": HEAD},
        {"user": {"login": "maintainer"}, "state": "APPROVED", "commit_id": HEAD},
    ]
    error = subprocess.CalledProcessError(1, ["gh", "api"], output=f"HTTP/2.0 {status} Error\n\n{{}}".encode())
    with patch.object(bot, "gh", side_effect=[json.dumps([reviews]).encode(), error]):
        with pytest.raises(subprocess.CalledProcessError) as raised:
            bot.reviewed(fixture[0])
        assert raised.value is error


@pytest.mark.parametrize(
    "response",
    [
        b"HTTP/2.0 200 OK\n\nnot-json",
        b"HTTP/2.0 200 OK\n\n{}",
        b"HTTP/2.0 200 OK\n\n[]",
        b'HTTP/2.0 200 OK\n\n{"permission":null}',
        b'HTTP/2.0 200 OK\n\n{"permission":true}',
        b'HTTP/2.0 200 OK\n\n{"permission":"unexpected"}',
        b'HTTP/2.0 201 Created\n\n{"permission":"write"}',
        b'{"permission":"write"}',
    ],
)
def test_malformed_permission_success_responses_remain_errors(response):
    with patch.object(bot, "gh", return_value=response):
        with pytest.raises((ValueError, KeyError, TypeError)):
            bot.reviewer_permission("reviewer")


def test_permission_404_handling_does_not_swallow_other_api_404s_or_missing_status():
    error = subprocess.CalledProcessError(1, ["gh", "api"], output=b"HTTP/2.0 404 Not Found\n\n{}")
    with patch.object(bot, "gh", side_effect=error):
        with pytest.raises(subprocess.CalledProcessError) as raised:
            bot.api("repos/nottelabs/notte/resource")
        assert raised.value is error
    for response in (b"", b"404 Not Found"):
        error = subprocess.CalledProcessError(1, ["gh", "api"], output=response, stderr=b"HTTP 404")
        with patch.object(bot, "gh", side_effect=error):
            with pytest.raises(subprocess.CalledProcessError) as raised:
                bot.reviewer_permission("reviewer")
            assert raised.value is error


RELEASE = "chore/python-version-after-v1.10.17"


def release_fixture(fixture):
    pr, run, manifest = fixture
    pr["head"]["ref"] = manifest["BRANCH"] = RELEASE
    run.update(path=bot.RELEASE_PRODUCER, event="push", head_branch="v1.10.17")
    return fixture


def test_release_tag_run_owns_its_version_branch(fixture):
    fixture = release_fixture(fixture)
    assert bot.owned(fixture[0])
    assert attest(fixture)


@pytest.mark.parametrize(
    "field,value",
    [
        ("head_branch", "main"),
        ("head_branch", "v1.10.16"),
        ("event", "schedule"),
        ("event", "workflow_dispatch"),
        ("path", ".github/workflows/bump-submodules.yml"),
    ],
)
def test_release_branch_needs_the_release_run_of_its_own_tag(fixture, field, value):
    fixture = release_fixture(fixture)
    fixture[1][field] = value
    assert not attest(fixture)


def test_fixed_branch_cannot_be_attested_by_a_release_run(fixture):
    fixture[1].update(path=bot.RELEASE_PRODUCER, event="push", head_branch="v1.10.17")
    assert not attest(fixture)


@pytest.mark.parametrize(
    "branch",
    [
        "chore/python-version-after-v1.10",
        "chore/python-version-after-v1.10.17-rc1",
        "chore/python-version-after-v01.10.17",
        "chore/python-version-after-1.10.17",
        "chore/python-version-after-v1.10.17/extra",
    ],
)
def test_other_release_like_branches_are_not_owned(fixture, branch):
    pr = fixture[0]
    pr["head"]["ref"] = branch
    assert not bot.owned(pr)


def test_release_pulls_lists_only_same_repository_version_branches():
    def pull(number, ref, repo=bot.REPOSITORY):
        return {"number": number, "head": {"ref": ref, "repo": None if repo is None else {"full_name": repo}}}

    pages = [
        [pull(1, RELEASE), pull(2, "chore/bump-submodules"), pull(3, RELEASE, "attacker/notte")],
        [pull(4, RELEASE, None), pull(5, "chore/python-version-after-v1.10.18"), pull(6, "feature")],
    ]
    with patch.object(bot, "gh", return_value=json.dumps(pages).encode()) as gh:
        assert bot.release_pulls() == [1, 5]
        args = gh.call_args.args
        assert "--paginate" in args and "--slurp" in args
        assert args[-1] == f"repos/{bot.REPOSITORY}/pulls?state=open&base=main&per_page=100"


def test_release_prs_are_completed_after_fixed_branches(monkeypatch, capsys):
    bot_token(monkeypatch)
    fixed = [[] for _ in bot.PRODUCERS]
    with (
        patch.object(bot, "api", side_effect=[*fixed]),
        patch.object(bot, "release_pulls", return_value=[50, 51]),
        patch.object(bot, "complete", side_effect=[RuntimeError("Release failure"), True]) as complete,
    ):
        assert bot.main() == 1
        assert [call.args for call in complete.call_args_list] == [(50,), (51,)]
        output = capsys.readouterr()
        assert "PR #51: merged" in output.out
        assert "Release failure" in output.err


def test_release_listing_error_is_reported_after_fixed_branches(monkeypatch, capsys):
    bot_token(monkeypatch)
    fixed = [[{"number": 42}], [], []]
    with (
        patch.object(bot, "api", side_effect=[*fixed]),
        patch.object(bot, "release_pulls", side_effect=RuntimeError("Listing failed")),
        patch.object(bot, "complete", return_value=False) as complete,
    ):
        assert bot.main() == 1
        complete.assert_called_once_with(42)
        output = capsys.readouterr()
        assert "Listing failed" in output.err
        assert "PR #42: left open" in output.out


RELEASE_JOB_PASSED = [{"name": "find", "conclusion": "success"}, {"name": "release", "conclusion": "success"}]


@pytest.mark.parametrize("event", ["push", "schedule", "workflow_dispatch"])
def test_refresher_run_on_main_owns_the_regenerated_release_branch(fixture, event):
    fixture = release_fixture(fixture)
    fixture[1].update(path=bot.RELEASE_REFRESHER, event=event, head_branch="main")
    assert attest(fixture, jobs=RELEASE_JOB_PASSED)


@pytest.mark.parametrize("failed", ["openapi", "find"])
def test_refresher_head_survives_a_failure_in_another_job(fixture, failed):
    # The OpenAPI dispatch or another PR's lookup failing must not strand the pushed version head.
    fixture = release_fixture(fixture)
    fixture[1].update(path=bot.RELEASE_REFRESHER, event="push", head_branch="main", conclusion="failure")
    jobs = [{"name": failed, "conclusion": "failure"}, {"name": "release", "conclusion": "success"}]
    assert attest(fixture, jobs=jobs)


@pytest.mark.parametrize(
    "jobs",
    [
        [{"name": "release", "conclusion": "cancelled"}],
        [{"name": "release", "conclusion": "skipped"}],
        [{"name": "release", "conclusion": None}],
        [{"name": "find", "conclusion": "success"}],
        [{"name": "release", "conclusion": "success"}, {"name": "release", "conclusion": "success"}],
    ],
)
def test_refresher_needs_exactly_one_successful_release_job(fixture, jobs):
    fixture = release_fixture(fixture)
    fixture[1].update(path=bot.RELEASE_REFRESHER, event="push", head_branch="main")
    pr, run, manifest = fixture
    with (
        patch.object(bot, "api", side_effect=[run, {"jobs": jobs}]) as api,
        patch.object(bot, "gh", return_value=archive(manifest)),
    ):
        assert not bot.attested(pr)
        assert api.call_args.args == (f"repos/{bot.REPOSITORY}/actions/runs/123/jobs?filter=latest&per_page=100",)


def test_refresher_run_must_be_complete(fixture):
    fixture = release_fixture(fixture)
    fixture[1].update(path=bot.RELEASE_REFRESHER, event="push", head_branch="main", status="in_progress")
    with patch.object(bot, "api", side_effect=[fixture[1]]):
        assert not bot.attested(fixture[0])


def test_release_tag_run_still_needs_the_whole_run_to_succeed(fixture):
    fixture = release_fixture(fixture)
    fixture[1]["conclusion"] = "failure"
    assert not attest(fixture)


@pytest.mark.parametrize(
    "field,value",
    [
        ("head_branch", "v1.10.17"),
        ("head_branch", "feature"),
        ("event", "pull_request"),
        ("event", "workflow_run"),
    ],
)
def test_refresher_attests_only_from_trusted_main_events(fixture, field, value):
    fixture = release_fixture(fixture)
    fixture[1].update(path=bot.RELEASE_REFRESHER, event="push", head_branch="main")
    fixture[1][field] = value
    assert not attest(fixture, jobs=RELEASE_JOB_PASSED)


@pytest.mark.parametrize("branch", bot.PRODUCERS)
def test_refresher_cannot_attest_fixed_branches(fixture, branch):
    pr, run, manifest = fixture
    pr["head"]["ref"] = manifest["BRANCH"] = branch
    run.update(path=bot.RELEASE_REFRESHER, event="schedule", head_branch="main")
    assert not attest(fixture, jobs=RELEASE_JOB_PASSED)


@pytest.mark.parametrize("behind_by,expected", [(0, False), (3, True)])
def test_stale_needs_an_attested_head_that_main_moved_past(fixture, behind_by, expected):
    pr = fixture[0]
    with (
        patch.object(bot, "api", side_effect=[pr, {"behind_by": behind_by}]) as api,
        patch.object(bot, "attested", return_value=True),
    ):
        assert (bot.stale(42) is not None) is expected
        assert api.call_args.args == (f"repos/{bot.REPOSITORY}/compare/main...{HEAD}",)


@pytest.mark.parametrize("change", ["manual_head", "draft", "author"])
def test_unattested_or_unowned_prs_are_never_regenerated(fixture, change):
    # A person's push or GitHub's "Update branch" moves the head off the attested commit.
    pr = fixture[0]
    if change == "draft":
        pr["draft"] = True
    elif change == "author":
        pr["user"] = {"login": "someone"}
    with (
        patch.object(bot, "api", return_value=pr) as api,
        patch.object(bot, "attested", return_value=False),
    ):
        assert bot.stale(42) is None
        api.assert_called_once()


def listing(**numbers):
    """An api stub listing one open PR per fixed branch, keyed by its update-bot-pr output."""
    branches = {key: branch for branch, key in bot.STALE_OUTPUTS.items()}

    def api(path):
        for key, number in numbers.items():
            if path.endswith(f"head=nottelabs:{branches[key]}&per_page=100"):
                return [{"number": number}]
        return []

    return api


def fixed_pr(fixture, number, branch, sha=HEAD):
    pr = copy.deepcopy(fixture[0])
    pr["number"] = number
    pr["head"]["ref"] = branch
    pr["head"]["sha"] = sha
    return pr


NO_FIXED = {"openapi": "", "submodules": "", "submodules_head": "", "llms": "", "llms_head": ""}


def test_find_stale_reports_the_refresh_pr_and_one_release_pr(fixture):
    behind = copy.deepcopy(release_fixture(copy.deepcopy(fixture))[0])
    behind["number"] = 51
    refresh = fixed_pr(fixture, 42, "chore/bump-openapi")
    with (
        patch.object(bot, "api", side_effect=listing(openapi=42)),
        patch.object(bot, "release_pulls", return_value=[52, 50, 51]),
        patch.object(bot, "stale", side_effect=[refresh, None, behind]) as stale,
        patch.object(bot, "advances", return_value=True),
    ):
        assert bot.find_stale() == (
            {
                **NO_FIXED,
                "openapi": "42",
                "release_number": "51",
                "release_branch": RELEASE,
                "release_tag": "v1.10.17",
                "release_head": HEAD,
            },
            [],
        )
        # One release PR per run: each run uploads a single bot-pr artifact.
        assert [call.args for call in stale.call_args_list] == [(42,), (50,), (51,)]


def test_find_stale_reports_nothing_for_up_to_date_prs():
    with (
        patch.object(bot, "api", side_effect=listing(openapi=42, submodules=43, llms=44)),
        patch.object(bot, "release_pulls", return_value=[50]),
        patch.object(bot, "stale", return_value=None),
        patch.object(bot, "retried") as retried,
    ):
        found, errors = bot.find_stale()
        assert set(found.values()) == {""} and errors == []
        retried.assert_not_called()


def test_find_stale_reports_submodule_and_llms_prs_with_the_heads_to_replace(fixture):
    prs = {
        43: fixed_pr(fixture, 43, "chore/bump-submodules", HEAD),
        44: fixed_pr(fixture, 44, "chore/refresh-llms", OTHER),
    }
    with (
        patch.object(bot, "api", side_effect=listing(submodules=43, llms=44)),
        patch.object(bot, "release_pulls", return_value=[]),
        patch.object(bot, "stale", side_effect=prs.get) as stale,
        patch.object(bot, "retried", return_value=False),
    ):
        found, errors = bot.find_stale()
    assert errors == []
    assert {key: found[key] for key in NO_FIXED} == {
        "openapi": "",
        "submodules": "43",
        "submodules_head": HEAD,
        "llms": "44",
        "llms_head": OTHER,
    }
    assert [call.args for call in stale.call_args_list] == [(43,), (44,)]


def test_find_stale_does_not_rerun_a_producer_that_ran_again_without_success(fixture, capsys):
    # Otherwise a failing producer would be dispatched on every main push and every hour.
    prs = {43: fixed_pr(fixture, 43, "chore/bump-submodules"), 44: fixed_pr(fixture, 44, "chore/refresh-llms")}
    with (
        patch.object(bot, "api", side_effect=listing(submodules=43, llms=44)),
        patch.object(bot, "release_pulls", return_value=[]),
        patch.object(bot, "stale", side_effect=prs.get),
        patch.object(bot, "retried", side_effect=lambda pr: pr["number"] == 43),
    ):
        found, errors = bot.find_stale()
    assert errors == []
    assert (found["submodules"], found["submodules_head"], found["llms"]) == ("", "", "44")
    assert "PR #43: its producer ran again and has not succeeded" in capsys.readouterr().out


def test_the_openapi_refresh_needs_no_head_or_retry_check(fixture):
    # openapi-bump keeps manual commits by itself and closes a PR main no longer needs.
    with (
        patch.object(bot, "api", side_effect=listing(openapi=42)),
        patch.object(bot, "release_pulls", return_value=[]),
        patch.object(bot, "stale", return_value=fixed_pr(fixture, 42, "chore/bump-openapi")),
        patch.object(bot, "retried") as retried,
    ):
        found, _ = bot.find_stale()
    assert found["openapi"] == "42" and "openapi_head" not in found
    retried.assert_not_called()


def runs(*items):
    return {
        "workflow_runs": [
            {"id": run_id, "status": status, "conclusion": conclusion} for run_id, status, conclusion in items
        ]
    }


@pytest.mark.parametrize(
    "latest,expected",
    [
        # The run that pushed this head is still the latest: rerun it on the new main.
        ((123, "completed", "success"), False),
        # A later run passed without updating the PR (nothing changed then): rerun it with the head.
        ((124, "completed", "success"), False),
        # A later run is queued or running, or failed: leave it for the next scheduled run.
        ((124, "in_progress", None), True),
        ((124, "queued", None), True),
        ((124, "completed", "failure"), True),
        ((124, "completed", "cancelled"), True),
    ],
)
def test_retried_compares_the_latest_producer_run_with_the_run_that_pushed_the_head(fixture, latest, expected):
    pr = fixture[0]
    with patch.object(bot, "api", return_value=runs(latest)) as api:
        assert bot.retried(pr) is expected
    assert api.call_args.args == (
        f"repos/{bot.REPOSITORY}/actions/workflows/bump-submodules.yml/runs?branch=main&per_page=1",
    )


def test_retried_with_no_producer_run_on_main(fixture):
    with patch.object(bot, "api", return_value=runs()):
        assert bot.retried(fixture[0]) is False


def release_pr(fixture, number, tag):
    pr = copy.deepcopy(fixture[0])
    pr["number"] = number
    pr["head"]["ref"] = f"chore/python-version-after-{tag}"
    return pr


def test_an_obsolete_release_pr_does_not_take_the_slot_of_a_later_one(fixture, capsys):
    # Main already past v1.10.16: its PR would never change, and would be chosen on every run.
    old, current = release_pr(fixture, 50, "v1.10.16"), release_pr(fixture, 51, "v1.10.17")
    with (
        patch.object(bot, "api", return_value=[]),
        patch.object(bot, "release_pulls", return_value=[51, 50]),
        patch.object(bot, "stale", side_effect=[old, current]),
        patch.object(bot, "advances", side_effect=lambda tag: tag == "v1.10.17") as advances,
    ):
        found, errors = bot.find_stale()
    assert (found["release_number"], found["release_tag"], errors) == ("51", "v1.10.17", [])
    assert [call.args for call in advances.call_args_list] == [("v1.10.16",), ("v1.10.17",)]
    assert "PR #50: main is not at v1.10.16" in capsys.readouterr().out


def test_a_failed_lookup_is_reported_and_other_prs_are_still_checked(fixture):
    current = release_pr(fixture, 51, "v1.10.17")
    with (
        patch.object(bot, "api", side_effect=RuntimeError("Listing failed")),
        patch.object(bot, "release_pulls", return_value=[50, 51]),
        patch.object(bot, "stale", side_effect=[RuntimeError("Run 9 not found"), current]),
        patch.object(bot, "advances", return_value=True),
    ):
        found, errors = bot.find_stale()
    assert found["release_number"] == "51"
    assert errors == [
        "chore/bump-submodules: RuntimeError: Listing failed",
        "chore/refresh-llms: RuntimeError: Listing failed",
        "chore/bump-openapi: RuntimeError: Listing failed",
        "PR #50: RuntimeError: Run 9 not found",
    ]


def test_a_failed_fixed_branch_lookup_does_not_hide_the_others(fixture):
    llms = fixed_pr(fixture, 44, "chore/refresh-llms")
    with (
        patch.object(bot, "api", side_effect=listing(submodules=43, llms=44)),
        patch.object(bot, "release_pulls", return_value=[]),
        patch.object(bot, "stale", side_effect=[RuntimeError("Run 9 not found"), llms]),
        patch.object(bot, "retried", return_value=False),
    ):
        found, errors = bot.find_stale()
    assert (found["submodules"], found["llms"], found["llms_head"]) == ("", "44", HEAD)
    assert errors == ["chore/bump-submodules: RuntimeError: Run 9 not found"]


def test_a_failed_release_listing_still_reports_the_refresh_pr(fixture):
    with (
        patch.object(bot, "api", side_effect=listing(openapi=42)),
        patch.object(bot, "release_pulls", side_effect=RuntimeError("Listing failed")),
        patch.object(bot, "stale", return_value=fixed_pr(fixture, 42, "chore/bump-openapi")),
    ):
        found, errors = bot.find_stale()
    assert found["openapi"] == "42" and found["release_number"] == ""
    assert errors == [f"{bot.RELEASE_BRANCH.pattern}: RuntimeError: Listing failed"]


@pytest.mark.parametrize(
    "workspace,expected",
    [("1.10.17.dev0", True), ("1.10.17.dev", True), ("1.10.17", True), ("1.10.18.dev0", False), ("1.10.16", False)],
)
def test_advances_only_when_main_is_at_the_release(tmp_path, workspace, expected):
    _ = (tmp_path / "pyproject.toml").write_text(f'[project]\nname = "notte"\nversion = "{workspace}"\n')
    (tmp_path / "packages").mkdir()
    assert bot.advances("v1.10.17", tmp_path) is expected


def test_stale_mode_writes_outputs_and_completes_nothing(monkeypatch, tmp_path):
    output = tmp_path / "output"
    monkeypatch.setenv("GITHUB_REPOSITORY", bot.REPOSITORY)
    monkeypatch.setenv("GITHUB_OUTPUT", str(output))
    monkeypatch.setattr(bot.sys, "argv", ["complete_bot_pr.py", "--stale"])
    with (
        patch.object(bot, "api") as api,
        patch.object(bot, "find_stale", return_value=({"openapi": "42", "release_number": ""}, [])),
        patch.object(bot, "complete") as complete,
    ):
        assert bot.main() == 0
        complete.assert_not_called()
        # Stale mode reads with the workflow token and needs no bot token.
        api.assert_not_called()
    assert output.read_text() == "openapi=42\nrelease_number=\n"


def test_stale_mode_records_found_prs_before_failing_on_lookup_errors(monkeypatch, tmp_path, capsys):
    output = tmp_path / "output"
    monkeypatch.setenv("GITHUB_REPOSITORY", bot.REPOSITORY)
    monkeypatch.setenv("GITHUB_OUTPUT", str(output))
    monkeypatch.setattr(bot.sys, "argv", ["complete_bot_pr.py", "--stale"])
    with (
        patch.object(bot, "api") as api,
        patch.object(bot, "find_stale", return_value=({"release_number": "51"}, ["PR #50: RuntimeError: gone"])),
    ):
        assert bot.main() == 1
        api.assert_not_called()
    assert output.read_text() == "release_number=51\n"
    assert "PR #50: RuntimeError: gone" in capsys.readouterr().err


def test_update_workflow_regenerates_from_trusted_main_only():
    text = (ROOT / bot.RELEASE_REFRESHER).read_text()
    workflow = yaml.safe_load(text)
    assert set(workflow[True]) == {"push", "schedule", "workflow_dispatch"}
    assert workflow[True]["push"] == {"branches": ["main"]}
    assert workflow["permissions"] == {"contents": "read"}
    assert workflow["concurrency"]["cancel-in-progress"] is False
    jobs = workflow["jobs"]
    assert "github.ref == 'refs/heads/main'" in jobs["find"]["if"]
    # find fails on another PR's lookup error after recording the PRs it found; those still run.
    assert jobs["openapi"]["if"] == "${{ !cancelled() && needs.find.outputs.openapi != '' }}"
    assert jobs["release"]["if"] == "${{ !cancelled() && needs.find.outputs.release_number != '' }}"
    [refresher] = [item for item in bot.producers(RELEASE) if item["path"] == bot.RELEASE_REFRESHER]
    assert refresher["job"] in jobs and jobs[refresher["job"]] is jobs["release"]
    assert jobs["find"]["steps"][0]["with"] == {"persist-credentials": False}
    assert jobs["find"]["steps"][1]["run"] == "python3 scripts/complete_bot_pr.py --stale"
    # Only the dispatch job may write, and only to start the refresh workflow on main.
    assert "permissions" not in jobs["release"]
    assert jobs["find"]["permissions"] == {"actions": "read", "contents": "read", "pull-requests": "read"}
    # find reads with the workflow token; only the release job holds the bot app's key.
    assert jobs["find"]["steps"][1]["env"]["GH_TOKEN"] == "${{ github.token }}"
    assert "environment" not in jobs["find"] and "environment" not in jobs["openapi"]
    assert jobs["release"]["environment"] == {"name": "review-carryover", "deployment": False}
    assert jobs["openapi"]["permissions"] == {"actions": "write"}
    assert "gh workflow run openapi-bump.yml" in jobs["openapi"]["steps"][0]["run"]
    assert "--ref main" in jobs["openapi"]["steps"][0]["run"]
    for job, workflow_file in (("submodules", "bump-submodules.yml"), ("llms", "refresh-llms.yml")):
        assert jobs[job]["if"] == f"${{{{ !cancelled() && needs.find.outputs.{job} != '' }}}}"
        assert jobs[job]["permissions"] == {"actions": "write"} and "environment" not in jobs[job]
        [step] = jobs[job]["steps"]
        assert step["env"]["OLD_HEAD"] == f"${{{{ needs.find.outputs.{job}_head }}}}"
        assert (
            f'gh workflow run {workflow_file} --repo "$GITHUB_REPOSITORY" --ref main -f head="$OLD_HEAD"' in step["run"]
        )
    assert "gh pr merge" not in text and "gh pr checks" not in text
    # The release regeneration is exactly the release's own step, run on main.
    release = yaml.safe_load((ROOT / bot.RELEASE_PRODUCER).read_text())["jobs"]["next-development-version"]
    name = "Advance workspace version and lockfile"
    [ours] = [step for step in jobs["release"]["steps"] if step.get("name") == name]
    [theirs] = [step for step in release["steps"] if step.get("name") == name]
    assert ours == theirs
    assert jobs["release"]["steps"][0] == release["steps"][0]
    upload = jobs["release"]["steps"][-1]
    assert upload["with"]["name"] == "bot-pr"
    assert upload["if"] == "steps.bump.outputs.owned == 'true'"


def test_every_fixed_branch_has_a_stale_output_wired_through_the_find_job():
    assert list(bot.STALE_OUTPUTS) == list(bot.PRODUCERS)
    assert bot.HEAD_INPUT < set(bot.STALE_OUTPUTS)
    outputs = yaml.safe_load((ROOT / bot.RELEASE_REFRESHER).read_text())["jobs"]["find"]["outputs"]
    for branch, key in bot.STALE_OUTPUTS.items():
        names = [key, f"{key}_head"] if branch in bot.HEAD_INPUT else [key]
        for name in names:
            assert outputs[name] == f"${{{{ steps.stale.outputs.{name} }}}}"


HEAD_PRODUCERS = [
    # (branch, producing job, its changes output, the step that pushes)
    ("chore/bump-submodules", "bump", "steps.bump.outputs.changes", "Open or update the bump pull request"),
    ("chore/refresh-llms", "refresh", "steps.generate.outputs.changes", "Open or update the refresh pull request"),
]


def producer_job(branch, job):
    workflow = yaml.safe_load((ROOT / bot.PRODUCERS[branch]).read_text())
    return workflow, workflow["jobs"][job]


def step_named(job, name):
    [step] = [step for step in job["steps"] if step.get("name") == name]
    return step


@pytest.mark.parametrize("branch,job,changes,push", HEAD_PRODUCERS)
def test_head_producers_take_the_head_to_replace_from_a_dispatch_on_main(branch, job, changes, push):
    assert branch in bot.HEAD_INPUT
    workflow, steps = producer_job(branch, job)
    triggers = workflow[True]
    assert set(triggers) == {"schedule", "workflow_dispatch"}
    assert triggers["workflow_dispatch"]["inputs"]["head"]["required"] is False
    # Pushes and closes only from main with the main-only environment's key.
    assert "github.ref == 'refs/heads/main'" in steps["if"]
    assert steps["environment"] == {"name": "review-carryover", "deployment": False}
    # A dispatch that changes nothing still needs the token, to close the PR.
    token = step_named(steps, "Create the bot token")
    assert token["if"] == f"{changes} == 'true' || inputs.head != ''"
    close = step_named(steps, "Close a PR main no longer needs")
    assert close["if"] == f"{changes} == 'false' && inputs.head != ''"
    assert close["env"] == {"GH_TOKEN": "${{ steps.app.outputs.token }}", "OLD_HEAD": "${{ inputs.head }}"}
    update = step_named(steps, push)
    assert update["if"] == f"{changes} == 'true'"
    assert update["env"]["OLD_HEAD"] == "${{ inputs.head }}"
    assert '--force-with-lease="$BRANCH:$OLD_HEAD"' in update["run"]


GIT_ENV = {
    "GIT_CONFIG_GLOBAL": os.devnull,
    "GIT_CONFIG_NOSYSTEM": "1",
    "GIT_AUTHOR_NAME": "t",
    "GIT_AUTHOR_EMAIL": "t@t",
    "GIT_COMMITTER_NAME": "t",
    "GIT_COMMITTER_EMAIL": "t@t",
}


def git_in(repo):
    def git(*args):
        return subprocess.run(
            ["git", *args], cwd=repo, env={**os.environ, **GIT_ENV}, check=True, capture_output=True, text=True
        ).stdout.strip()

    return git


def fake_gh(tmp_path, script):
    fake_bin = tmp_path / "bin"
    fake_bin.mkdir()
    gh = fake_bin / "gh"
    _ = gh.write_text("#!/bin/sh\n" + script + "exit 0\n")
    gh.chmod(0o755)
    return f"{fake_bin}:{os.environ['PATH']}"


def run_step(step, repo, path, env):
    script = step["run"].replace("${{ github.repository }}", bot.REPOSITORY)
    return subprocess.run(
        ["bash", "-e", "-c", script],
        cwd=repo,
        env={**os.environ, **GIT_ENV, "PATH": path, "GITHUB_REPOSITORY": bot.REPOSITORY, **env},
        capture_output=True,
        text=True,
    )


@pytest.mark.parametrize("branch,job,changes,push", HEAD_PRODUCERS)
@pytest.mark.parametrize("scenario", ["attested", "moved", "scheduled"])
def test_regenerated_head_replaces_only_the_head_it_was_given(tmp_path, branch, job, changes, push, scenario):
    # Real git against a local origin: main moved past the bot's head; rebuild it on the new main.
    _, steps = producer_job(branch, job)
    repo, origin = tmp_path / "repo", tmp_path / "origin.git"
    repo.mkdir()
    git = git_in(repo)
    _ = subprocess.run(["git", "init", "--quiet", "--bare", "--initial-branch=main", str(origin)], check=True)
    _ = git("init", "--quiet", "--initial-branch=main")
    target = repo / "generated.txt"
    _ = target.write_text("base\n")
    _ = git("add", ".")
    _ = git("commit", "--quiet", "-m", "base")
    _ = git("remote", "add", "origin", str(origin))
    # The producing run's head, attested on the PR.
    _ = git("checkout", "--quiet", "-b", branch)
    _ = target.write_text("bot\n")
    _ = git("commit", "--quiet", "-am", "bot")
    old_head = git("rev-parse", "HEAD")
    _ = git("push", "--quiet", "origin", branch)
    # Another PR merges first.
    _ = git("checkout", "--quiet", "main")
    _ = (repo / "feature.txt").write_text("feature\n")
    _ = git("add", "feature.txt")
    _ = git("commit", "--quiet", "-m", "feature")
    main = git("rev-parse", "HEAD")
    if scenario == "moved":
        # A person pushes after update-bot-pr found the head.
        _ = git("checkout", "--quiet", branch)
        _ = (repo / "manual.txt").write_text("manual\n")
        _ = git("add", "manual.txt")
        _ = git("commit", "--quiet", "-m", "manual")
        _ = git("push", "--quiet", "origin", branch)
        _ = git("checkout", "--quiet", "main")
    _ = git("branch", "--quiet", "-D", branch)
    remote_before = git("ls-remote", "origin", f"refs/heads/{branch}").split()[0]
    # The producer's regenerated change on the new main, staged as the earlier steps leave it.
    _ = target.write_text("regenerated\n")
    _ = git("add", "generated.txt")

    created = tmp_path / "created"
    path = fake_gh(
        tmp_path,
        f'if [ "$1 $2" = "pr create" ]; then touch "{created}"; echo https://github.com/{bot.REPOSITORY}/pull/42; fi\n',
    )
    result = run_step(
        step_named(steps, push),
        repo,
        path,
        {
            "RUNNER_TEMP": str(tmp_path),
            "GITHUB_RUN_ID": "777",
            "BRANCH": branch,
            "TARGET": "generated.txt",
            "SUMMARY": "summary",
            "STAT": "+1 -1",
            "OLD_HEAD": "" if scenario == "scheduled" else old_head,
        },
    )
    remote = git("ls-remote", "origin", f"refs/heads/{branch}").split()[0]
    manifest = tmp_path / "bot-pr.json"
    if scenario == "moved":
        assert result.returncode != 0 and "stale info" in result.stderr
        assert remote == remote_before
        assert not manifest.exists() and not created.exists()
        return
    assert result.returncode == 0, result.stderr
    head = git("rev-parse", "HEAD")
    assert remote == head != old_head
    assert git("rev-parse", "HEAD~1") == main
    assert json.loads(manifest.read_text())["HEAD_SHA"] == head


@pytest.mark.parametrize("branch,job,changes,push", HEAD_PRODUCERS)
@pytest.mark.parametrize("moved", [False, True])
def test_a_pr_main_no_longer_needs_is_closed_only_at_the_head_given(tmp_path, branch, job, changes, push, moved):
    _, steps = producer_job(branch, job)
    closed = tmp_path / "closed"
    current = OTHER if moved else HEAD
    path = fake_gh(
        tmp_path,
        f'if [ "$1 $2" = "pr list" ]; then echo "42 {current}"; fi\n'
        + f'if [ "$1 $2" = "pr close" ]; then echo "$3" > "{closed}"; fi\n',
    )
    result = run_step(
        step_named(steps, "Close a PR main no longer needs"), tmp_path, path, {"BRANCH": branch, "OLD_HEAD": HEAD}
    )
    assert result.returncode == 0, result.stderr
    if moved:
        assert not closed.exists() and "moved since it was found behind main" in result.stdout
    else:
        assert closed.read_text() == "42\n"


FIX = "c" * 40
GREPTILE = {"login": "greptile-apps[bot]", "id": bot.GREPTILE_BOT_ID, "type": "Bot"}
GREPTILE_APP = {"id": bot.GREPTILE_APP_ID, "slug": "greptile-apps"}
AHEAD = {"status": "ahead", "ahead_by": 1, "behind_by": 0}


def trace(fixture, extension=None, *, jobs=None):
    """provenance() for a producer run that pushed HEAD, with the PR's head now at FIX."""
    pr, run, manifest = fixture
    pr["head"]["sha"] = FIX
    responses = [
        run,
        {"status": "ahead"},
        {"artifacts": [{"id": 1, "name": "bot-pr", "expired": False, "size_in_bytes": 512}]},
    ]
    if jobs is not None:
        responses.insert(1, {"jobs": jobs})
    if extension is not None:
        responses.append(extension)
    with (
        patch.object(bot, "api", side_effect=responses) as api,
        patch.object(bot, "gh", return_value=archive(manifest)),
    ):
        result = bot.provenance(pr)
        calls = [call.args[0] for call in api.call_args_list]
    return result, calls


def test_commits_on_top_of_the_produced_head_extend_it(fixture):
    result, calls = trace(fixture, AHEAD)
    assert result == "extended"
    # The recorded head, not the PR body or branch, is the base of the ancestry check.
    assert calls[-1] == f"repos/{bot.REPOSITORY}/compare/{HEAD}...{FIX}"


def test_a_merge_of_main_into_the_branch_extends_the_produced_head(fixture):
    # The merge commit keeps the produced head as a parent; Greptile reviews the PR's diff against main.
    assert trace(fixture, {"status": "ahead", "ahead_by": 7, "behind_by": 0})[0] == "extended"


@pytest.mark.parametrize(
    "comparison",
    [
        {"status": "diverged", "ahead_by": 1, "behind_by": 1},  # Amended, rebased or replaced the produced commit.
        {"status": "behind", "ahead_by": 0, "behind_by": 1},  # Reset to an older commit.
        {"status": "ahead", "ahead_by": 1, "behind_by": 1},  # Inconsistent answer.
        {"status": "ahead", "ahead_by": 0, "behind_by": 0},
    ],
)
def test_a_head_that_rewrote_dropped_or_never_had_the_produced_head_is_rejected(fixture, comparison):
    assert trace(fixture, comparison)[0] is None


@pytest.mark.parametrize("sha", ["", "invalid", HEAD.upper(), None, 42])
def test_an_invalid_recorded_head_is_rejected_without_comparing(fixture, sha):
    fixture[2]["HEAD_SHA"] = sha
    result, calls = trace(fixture)
    assert result is None
    assert not any(f"...{FIX}" in call for call in calls)


@pytest.mark.parametrize("field", ["GITHUB_REPOSITORY", "GITHUB_RUN_ID", "BRANCH", "PR_NUMBER"])
def test_a_manifest_of_another_run_branch_or_pr_cannot_be_extended(fixture, field):
    fixture[2][field] = "different"
    result, calls = trace(fixture)
    assert result is None
    assert not any(f"...{FIX}" in call for call in calls)


def test_a_failed_producer_run_is_never_attested_but_a_fix_on_top_of_it_extends_it(fixture):
    # The refresh pushes a draft PR and fails when generation or the contract check fails.
    fixture[1]["conclusion"] = "failure"
    assert not attest(fixture)
    assert trace(fixture, AHEAD)[0] == "extended"


@pytest.mark.parametrize("conclusion", ["cancelled", "timed_out", "skipped", "action_required", None])
def test_producer_runs_that_may_not_have_pushed_are_never_extended(fixture, conclusion):
    fixture[1]["conclusion"] = conclusion
    pr, run, _ = fixture
    pr["head"]["sha"] = FIX
    with patch.object(bot, "api", side_effect=[run]):
        assert bot.provenance(pr) is None


def test_a_failed_release_job_head_can_be_extended_but_not_attested(fixture):
    fixture = release_fixture(fixture)
    fixture[1].update(path=bot.RELEASE_REFRESHER, event="push", head_branch="main")
    jobs = [{"name": "release", "conclusion": "failure"}]
    assert not attest(fixture, jobs=jobs)
    assert trace(fixture, AHEAD, jobs=jobs)[0] == "extended"


def extended_pr(fixture):
    pr = fixture[0]
    pr["head"]["sha"] = FIX
    return pr


def test_writer_token_never_approves_an_extended_head(fixture, monkeypatch):
    monkeypatch.setenv(bot.APPROVE_TOKEN_ENV, "writer-token")
    pr = extended_pr(fixture)
    with (
        patch.object(bot, "api", return_value=pr),
        patch.object(bot, "provenance", return_value="extended"),
        patch.object(bot, "checks_passed", return_value=True),
        patch.object(bot, "review_state", return_value="pending"),
        patch.object(bot, "approve") as approve,
        patch.object(bot, "gh") as gh,
    ):
        assert not bot.complete(42)
        approve.assert_not_called()
        gh.assert_not_called()


@pytest.mark.parametrize("token", ["", "writer-token"])
def test_extended_head_merges_once_greptile_approves_that_exact_head(fixture, monkeypatch, token):
    monkeypatch.setenv(bot.APPROVE_TOKEN_ENV, token)
    pr = extended_pr(fixture)
    reviews = [[{"user": GREPTILE, "state": "APPROVED", "commit_id": FIX}]]
    state = {"headRefOid": FIX, "mergeStateStatus": "CLEAN", "reviewDecision": "APPROVED"}
    with (
        patch.object(bot, "api", side_effect=[pr, GREPTILE_APP, pr]),
        patch.object(bot, "provenance", return_value="extended"),
        patch.object(bot, "checks_passed", return_value=True),
        patch.object(bot, "gh", side_effect=[json.dumps(reviews).encode(), json.dumps(state).encode(), b""]) as gh,
    ):
        assert bot.complete(42)
        _, view, merge = gh.call_args_list
        assert view.args[:2] == ("pr", "view") and not view.kwargs
        assert merge.args[:3] == ("pr", "merge", "42")
        assert merge.args[merge.args.index("--match-head-commit") + 1] == FIX
        assert merge.kwargs == {"token_env": "MERGE_GH_TOKEN"}
        assert all(call.kwargs.get("token_env") != bot.APPROVE_TOKEN_ENV for call in gh.call_args_list)


@pytest.mark.parametrize("approved", [HEAD, OTHER])
def test_greptile_approval_of_an_older_head_does_not_count(fixture, monkeypatch, approved):
    # HEAD is the produced head the fix was pushed on; OTHER an unrelated older head.
    monkeypatch.setenv(bot.APPROVE_TOKEN_ENV, "writer-token")
    pr = extended_pr(fixture)
    reviews = [[{"user": GREPTILE, "state": "APPROVED", "commit_id": approved}]]
    with (
        patch.object(bot, "api", side_effect=[pr, GREPTILE_APP]),
        patch.object(bot, "provenance", return_value="extended"),
        patch.object(bot, "checks_passed", return_value=True),
        patch.object(bot, "gh", return_value=json.dumps(reviews).encode()) as gh,
    ):
        assert not bot.complete(42)
        # Only the review read: no approval, no merge.
        assert len(gh.call_args_list) == 1 and not gh.call_args.kwargs


def test_the_token_approval_of_the_produced_head_does_not_carry_over_to_a_fix(fixture, monkeypatch):
    # The writer token approved the attested head before a fix was pushed on top of it.
    monkeypatch.setenv(bot.APPROVE_TOKEN_ENV, "writer-token")
    pr = extended_pr(fixture)
    reviews = [[{"user": {"login": "approver"}, "state": "APPROVED", "commit_id": HEAD}]]
    with (
        patch.object(bot, "api", return_value=pr),
        patch.object(bot, "provenance", return_value="extended"),
        patch.object(bot, "checks_passed", return_value=True),
        patch.object(bot, "reviewer_permission", return_value="write"),
        patch.object(bot, "gh", return_value=json.dumps(reviews).encode()) as gh,
    ):
        assert not bot.complete(42)
        assert len(gh.call_args_list) == 1


def test_a_writer_approval_of_the_exact_extended_head_also_merges(fixture, monkeypatch):
    monkeypatch.delenv(bot.APPROVE_TOKEN_ENV, raising=False)
    pr = extended_pr(fixture)
    reviews = [[{"user": {"login": "maintainer"}, "state": "APPROVED", "commit_id": FIX}]]
    state = {"headRefOid": FIX, "mergeStateStatus": "CLEAN", "reviewDecision": "APPROVED"}
    with (
        patch.object(bot, "api", side_effect=[pr, pr]),
        patch.object(bot, "provenance", return_value="extended"),
        patch.object(bot, "checks_passed", return_value=True),
        patch.object(bot, "reviewer_permission", return_value="write"),
        patch.object(bot, "gh", side_effect=[json.dumps(reviews).encode(), json.dumps(state).encode(), b""]) as gh,
    ):
        assert bot.complete(42)
        assert gh.call_args.args[:2] == ("pr", "merge")


def test_a_writer_change_request_blocks_greptile_approval_of_an_extended_head(fixture, monkeypatch):
    monkeypatch.setenv(bot.APPROVE_TOKEN_ENV, "writer-token")
    pr = extended_pr(fixture)
    reviews = [
        [
            {"user": GREPTILE, "state": "APPROVED", "commit_id": FIX},
            {"user": {"login": "maintainer"}, "state": "CHANGES_REQUESTED", "commit_id": FIX},
        ]
    ]
    with (
        patch.object(bot, "api", side_effect=[pr, GREPTILE_APP]),
        patch.object(bot, "provenance", return_value="extended"),
        patch.object(bot, "checks_passed", return_value=True),
        patch.object(bot, "reviewer_permission", return_value="write"),
        patch.object(bot, "gh", return_value=json.dumps(reviews).encode()) as gh,
    ):
        assert not bot.complete(42)
        assert len(gh.call_args_list) == 1


def test_an_unrelated_head_never_reads_checks_or_reviews(fixture, monkeypatch):
    monkeypatch.setenv(bot.APPROVE_TOKEN_ENV, "writer-token")
    with (
        patch.object(bot, "api", return_value=extended_pr(fixture)),
        patch.object(bot, "provenance", return_value=None),
        patch.object(bot, "checks_passed") as checks,
        patch.object(bot, "review_state") as review,
        patch.object(bot, "gh") as gh,
    ):
        assert not bot.complete(42)
        checks.assert_not_called()
        review.assert_not_called()
        gh.assert_not_called()


def test_stale_never_regenerates_over_an_extended_head(fixture):
    with (
        patch.object(bot, "api", return_value=extended_pr(fixture)),
        patch.object(bot, "provenance", return_value="extended"),
    ):
        assert bot.stale(42) is None


def test_attested_never_compares_a_head_the_producer_did_not_push(fixture):
    # stale() reads attested(): a pushed fix must not cost it a comparison, or fail it on one.
    pr, run, manifest = fixture
    pr["head"]["sha"] = FIX
    artifacts = {"artifacts": [{"id": 1, "name": "bot-pr", "expired": False, "size_in_bytes": 512}]}
    with (
        patch.object(bot, "api", side_effect=[run, {"status": "ahead"}, artifacts]) as api,
        patch.object(bot, "gh", return_value=archive(manifest)),
    ):
        assert not bot.attested(pr)
        assert api.call_count == 3


def ci_run(**fields):
    run = {
        "id": 7,
        "path": bot.CI_WORKFLOW,
        "head_sha": HEAD,
        "status": "completed",
        "conclusion": "failure",
        "run_attempt": 1,
        "run_started_at": "2026-12-14T00:01:00Z",
    }
    return {**run, **fields}


def ci_jobs(*failed):
    names = ["changes", "python / checks", "schema", "job-results", "tests"]
    return {
        "jobs": [{"name": name, "conclusion": "failure" if name in failed else "success"} for name in names]
        + [{"name": "docs", "conclusion": "skipped"}]
    }


def contract_status(**fields):
    status = {
        "context": bot.SCHEMA_CONTEXT,
        "state": "pending",
        "description": "request " + "c" * 32,
        "creator": {"login": bot.ACTIONS_BOT},
        "created_at": "2026-12-14T00:22:20Z",
    }
    return {**status, **fields}


PUBLISHER = 41898282


def published(created_at, **fields):
    """A result the consumer published, on any head."""
    result = {
        "state": "failure",
        "description": "request " + "d" * 32 + ": failed (schema 0123456789abcdef)",
        "creator": {"login": "publisher", "id": PUBLISHER},
        "created_at": created_at,
    }
    return contract_status(**{**result, **fields})


def open_pull(sha, repository=bot.REPOSITORY):
    return {"head": {"sha": sha, "ref": "feature", "repo": {"full_name": repository} if repository else None}}


def rerun(fixture, runs, jobs=None, statuses=None, current=True):
    responses = [{"workflow_runs": runs}]
    if jobs is not None:
        responses.append(jobs)
    if statuses is not None:
        responses.append(statuses)
    with (
        patch.object(bot, "api", side_effect=responses) as api,
        patch.object(bot, "gh", return_value=b"") as gh,
    ):
        result = bot.rerun_unanswered_contract(fixture[0], lambda: current)
    return result, api, gh


def test_an_unanswered_contract_request_reruns_the_failed_ci_jobs_once(fixture):
    other = {"context": "other", "state": "success", "description": "", "creator": {"login": "x"}}
    result, api, gh = rerun(fixture, [ci_run(id=3), ci_run()], ci_jobs("schema", "tests"), [other, contract_status()])
    assert result
    assert api.call_args_list[0].args[0] == (
        f"repos/{bot.REPOSITORY}/actions/runs?head_sha={HEAD}&event=pull_request&per_page=100"
    )
    # The newest CI run of the head, with the workflow token.
    gh.assert_called_once_with("api", "--method", "POST", f"repos/{bot.REPOSITORY}/actions/runs/7/rerun-failed-jobs")


@pytest.mark.parametrize(
    "status",
    [
        # The consumer published a result: a failed contract is never rerun.
        contract_status(state="failure", description="request " + "c" * 32 + ": failed (schema 0123456789abcdef)"),
        contract_status(state="success", description="request " + "c" * 32 + ": passed (schema 0123456789abcdef)"),
        # The consumer's own re-check request is in progress.
        contract_status(description="request " + "c" * 32 + ": schema changed, re-checking", creator={"login": "x"}),
        # Only the public CI job's request counts.
        contract_status(creator={"login": "someone"}),
        contract_status(creator=None),
    ],
)
def test_an_answered_or_foreign_contract_status_is_not_rerun(fixture, status):
    result, _, gh = rerun(fixture, [ci_run()], ci_jobs("schema", "tests"), [status])
    assert not result
    gh.assert_not_called()


def test_a_head_that_moved_before_the_rerun_is_not_rerun(fixture):
    # A rerun of the old head's CI would cancel the new head's schema job in its concurrency group.
    result, _, gh = rerun(fixture, [ci_run()], ci_jobs("schema", "tests"), [contract_status()], current=False)
    assert not result
    gh.assert_not_called()


def test_a_head_without_a_contract_request_is_not_rerun(fixture):
    result, _, gh = rerun(fixture, [ci_run()], ci_jobs("schema", "tests"), [])
    assert not result
    gh.assert_not_called()


@pytest.mark.parametrize(
    "run",
    [
        ci_run(run_attempt=3),  # Already rerun twice, by this script or a person.
        ci_run(run_attempt=0),
        ci_run(status="in_progress", conclusion=None),
        ci_run(conclusion="success"),
        ci_run(conclusion="cancelled"),
    ],
)
def test_only_a_first_completed_failed_ci_run_is_rerun(fixture, run):
    result, api, gh = rerun(fixture, [run])
    assert not result
    assert api.call_count == 1
    gh.assert_not_called()


@pytest.mark.parametrize("runs", [[], [ci_run(path=".github/workflows/other.yml")], [ci_run(head_sha=OTHER)]])
def test_runs_of_other_workflows_or_heads_are_not_rerun(fixture, runs):
    result, _, gh = rerun(fixture, runs)
    assert not result
    gh.assert_not_called()


@pytest.mark.parametrize("failed", [("tests",), ("python / checks", "schema", "tests"), ("changes", "schema")])
def test_a_run_with_other_failures_is_not_rerun(fixture, failed):
    result, api, gh = rerun(fixture, [ci_run()], ci_jobs(*failed))
    assert not result
    assert api.call_count == 2
    gh.assert_not_called()


@pytest.mark.parametrize("kind,expected", [("attested", 1), ("extended", 0)])
def test_failed_checks_rerun_an_unanswered_contract_only_for_attested_heads(fixture, kind, expected):
    with (
        patch.object(bot, "api", return_value=fixture[0]),
        patch.object(bot, "provenance", return_value=kind),
        patch.object(bot, "checks_passed", return_value=False),
        patch.object(bot, "rerun_unanswered_contract", return_value=True) as rerun_contract,
        patch.object(bot, "gh") as gh,
    ):
        assert not bot.complete(42)
    assert rerun_contract.call_count == expected
    gh.assert_not_called()


def test_the_rerun_targets_the_jobs_and_status_the_schema_waiter_uses():
    ci = yaml.safe_load((ROOT / bot.CI_WORKFLOW).read_text())
    assert bot.SCHEMA_JOB in ci["jobs"] and bot.CI_GATE in ci["jobs"]
    assert "scripts/ci_schema_status.py" in ci["jobs"][bot.SCHEMA_JOB]["steps"][-1]["run"]
    waiter = (ROOT / "scripts/ci_schema_status.py").read_text()
    assert f'CONTEXT = "{bot.SCHEMA_CONTEXT}"' in waiter
    assert 'description = f"request {request_id}"' in waiter and "uuid.uuid4().hex" in waiter


def second_rerun(
    fixture, monkeypatch, pulls, head_statuses, current=True, publisher=str(PUBLISHER), runs=None, recheck=None
):
    if publisher is None:
        monkeypatch.delenv(bot.PUBLISHER_ENV, raising=False)
    else:
        monkeypatch.setenv(bot.PUBLISHER_ENV, publisher)
    request = [contract_status(), contract_status(created_at="2026-12-14T00:01:29Z")]
    responses = [
        {"workflow_runs": runs or [ci_run(run_attempt=2, run_started_at="2026-12-14T00:22:00Z")]},
        ci_jobs("schema", "tests"),
        request,
        pulls,
        *head_statuses,
        recheck or request,
    ]
    with (
        patch.object(bot, "api", side_effect=responses) as api,
        patch.object(bot, "gh", return_value=b"") as gh,
    ):
        result = bot.rerun_unanswered_contract(fixture[0], lambda: current)
    return result, api, gh


def test_a_second_unanswered_attempt_is_rerun_once_the_consumer_published_since_its_request(fixture, monkeypatch):
    # The consumer's scan came back and answered another PR after this head's request.
    result, api, gh = second_rerun(
        fixture,
        monkeypatch,
        [open_pull(HEAD), open_pull(OTHER)],
        [[contract_status()], [published("2026-12-14T00:46:54Z")]],
    )
    assert result
    assert api.call_args_list[3].args[0] == f"repos/{bot.REPOSITORY}/pulls?state=open&base=main&per_page=100&page=1"
    assert api.call_args_list[5].args[0] == f"repos/{bot.REPOSITORY}/commits/{OTHER}/statuses?per_page=100&page=1"
    gh.assert_called_once_with("api", "--method", "POST", f"repos/{bot.REPOSITORY}/actions/runs/7/rerun-failed-jobs")


@pytest.mark.parametrize(
    "pulls,head_statuses",
    [
        # No open PR got a result since the request: the scans have not resumed.
        ([open_pull(OTHER)], [[published("2026-12-14T00:20:00Z")]]),
        ([open_pull(OTHER)], [[published("2026-12-14T00:22:20Z")]]),
        ([], []),
        # Only the trusted publisher's statuses, in the contract context, count.
        ([open_pull(OTHER)], [[published("2026-12-14T00:46:54Z", creator={"login": "publisher", "id": 1})]]),
        ([open_pull(OTHER)], [[published("2026-12-14T00:46:54Z", creator={"login": "publisher"})]]),
        ([open_pull(OTHER)], [[published("2026-12-14T00:46:54Z", context="other")]]),
        # The consumer scans only this repository's branches.
        ([open_pull(OTHER, "fork/notte"), open_pull(OTHER, None)], []),
    ],
)
def test_a_second_attempt_is_not_rerun_until_the_consumer_published_since_its_request(
    fixture, monkeypatch, pulls, head_statuses
):
    result, _, gh = second_rerun(fixture, monkeypatch, pulls, head_statuses)
    assert not result
    gh.assert_not_called()


@pytest.mark.parametrize("publisher", [None, "", "0", "abc"])
def test_a_second_attempt_is_not_rerun_without_the_trusted_publisher(fixture, monkeypatch, publisher):
    result, api, gh = second_rerun(fixture, monkeypatch, [open_pull(OTHER)], [], publisher=publisher)
    assert not result
    assert api.call_count == 3
    gh.assert_not_called()


def test_a_second_attempt_of_a_moved_head_is_not_rerun(fixture, monkeypatch):
    result, _, gh = second_rerun(
        fixture, monkeypatch, [open_pull(OTHER)], [[published("2026-12-14T00:46:54Z")]], current=False
    )
    assert not result
    gh.assert_not_called()


def test_the_completion_workflow_passes_the_publisher_the_schema_waiter_trusts():
    workflow = yaml.safe_load((ROOT / ".github/workflows/complete-bot-pr.yml").read_text())
    ci = yaml.safe_load((ROOT / bot.CI_WORKFLOW).read_text())
    expected = ci["jobs"][bot.SCHEMA_JOB]["steps"][-1]["env"][bot.PUBLISHER_ENV]
    assert workflow["jobs"]["complete"]["steps"][-1]["env"][bot.PUBLISHER_ENV] == expected


def test_scan_evidence_is_read_past_the_first_page_of_pulls_and_statuses(fixture, monkeypatch):
    newer = contract_status(context="other", created_at="2026-12-14T00:50:00Z")
    pulls = [open_pull(OTHER, "fork/notte")] * 100
    result, api, gh = second_rerun(
        fixture,
        monkeypatch,
        pulls,
        [[open_pull(OTHER)], [newer] * 100, [published("2026-12-14T00:46:54Z")]],
    )
    assert result
    assert [call.args[0].rsplit("&", 1)[1] for call in api.call_args_list[3:7]] == [
        "page=1",
        "page=2",
        "page=1",
        "page=2",
    ]
    gh.assert_called_once()


def test_statuses_older_than_the_request_end_a_head_s_scan(fixture, monkeypatch):
    older = contract_status(context="other", created_at="2026-12-14T00:10:00Z")
    result, api, gh = second_rerun(fixture, monkeypatch, [open_pull(OTHER)], [[older] * 100])
    assert not result
    assert api.call_count == 5
    gh.assert_not_called()


def test_reruns_count_across_every_ci_run_of_the_head(fixture, monkeypatch):
    # A reopened PR starts a new run of the same head after an earlier run was rerun twice.
    runs = [ci_run(id=3, run_attempt=3), ci_run(id=7, run_started_at="2026-12-14T00:22:00Z")]
    result, api, gh = second_rerun(fixture, monkeypatch, [open_pull(OTHER)], [], runs=runs)
    assert not result
    assert api.call_count == 1
    gh.assert_not_called()


def test_a_new_run_after_one_rerun_needs_scan_evidence(fixture, monkeypatch):
    runs = [ci_run(id=3, run_attempt=2), ci_run(id=7, run_started_at="2026-12-14T00:22:00Z")]
    result, _, gh = second_rerun(
        fixture, monkeypatch, [open_pull(OTHER)], [[published("2026-12-14T00:46:54Z")]], runs=runs
    )
    assert result
    gh.assert_called_once_with("api", "--method", "POST", f"repos/{bot.REPOSITORY}/actions/runs/7/rerun-failed-jobs")


@pytest.mark.parametrize("attempt", [1, 2])
def test_a_request_older_than_the_failed_attempt_is_not_its_timeout(fixture, attempt):
    # The attempt failed before posting its own request; the newest one is an earlier attempt's.
    run = ci_run(run_attempt=attempt, run_started_at="2026-12-14T00:30:00Z")
    result, api, gh = rerun(fixture, [run], ci_jobs("schema", "tests"), [contract_status()])
    assert not result
    assert api.call_count == 3
    gh.assert_not_called()


def test_an_answer_for_the_head_during_the_scan_lookup_is_not_rerun(fixture, monkeypatch):
    answer = published("2026-12-14T00:46:54Z")
    result, _, gh = second_rerun(fixture, monkeypatch, [open_pull(HEAD)], [[answer]], recheck=[answer])
    assert not result
    gh.assert_not_called()
