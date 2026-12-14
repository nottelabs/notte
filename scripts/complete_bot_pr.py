"""Complete bot PRs whose head descends from a bot-produced head, using trusted default-branch code.

The exact head a producing run pushed is approved here once its checks pass. A head
with other commits on top of it merges only once Greptile or a writer approves it.
"""

from __future__ import annotations

import datetime as dt
import io
import json
import os
import re
import subprocess
import sys
import zipfile
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import NotRequired, TypedDict, TypeVar, cast

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from scripts import release_version  # noqa: E402

REPOSITORY = "nottelabs/notte"
# The GitHub App that opens and pushes every bot PR, and merges it here.
APP_SLUG = "diffrey"
BOT = f"{APP_SLUG}[bot]"
GREPTILE_APP_ID = 867647
GREPTILE_BOT_ID = 165735046
# A repository writer's token. When set, it approves an attested bot head whose
# checks passed and that no authorized reviewer approved or blocked. It never
# approves a head with commits the producing run did not push.
APPROVE_TOKEN_ENV = "APPROVE_GH_TOKEN"
# Producer results that still pushed the recorded head. A refresh run fails after
# pushing a draft PR when generation or the contract check fails, so that it is
# fixed on the branch: such a head is never attested, but a fix on top of it can merge.
PUSHED_RESULTS = {"success", "failure"}
# Fixed branches opened by scheduled or dispatched runs on main.
PRODUCERS = {
    "chore/bump-submodules": ".github/workflows/bump-submodules.yml",
    "chore/refresh-llms": ".github/workflows/refresh-llms.yml",
    "chore/bump-openapi": ".github/workflows/openapi-bump.yml",
}
# The update-bot-pr output that names each fixed branch's PR once main has moved past it.
# The submodule and llms.txt producers also take the head to replace (`<output>_head`).
STALE_OUTPUTS = {
    "chore/bump-submodules": "submodules",
    "chore/refresh-llms": "llms",
    "chore/bump-openapi": "openapi",
}
HEAD_INPUT = {"chore/bump-submodules", "chore/refresh-llms"}
# One branch per release, opened by the release run of that tag.
RELEASE_PRODUCER = ".github/workflows/pypi-release.yml"
# Regenerates an owned release branch on main once main has moved past it.
RELEASE_REFRESHER = ".github/workflows/update-bot-pr.yml"
RELEASE_BRANCH = re.compile(r"chore/python-version-after-(v(?:0|[1-9][0-9]*)\.(?:0|[1-9][0-9]*)\.(?:0|[1-9][0-9]*))")
# CI's schema job requests the consumer's contract check through this commit status
# (scripts/ci_schema_status.py) and fails when no result arrives before its deadline.
CI_WORKFLOW = ".github/workflows/ci.yml"
CI_GATE = "tests"
SCHEMA_JOB = "schema"
SCHEMA_CONTEXT = "SDK schema round trip"
SCHEMA_REQUEST = re.compile(r"request [0-9a-f]{32}")
ACTIONS_BOT = "github-actions[bot]"
# The public user ID of the consumer's result publisher, the one the schema waiter trusts.
PUBLISHER_ENV = "SDK_SCHEMA_STATUS_ACTOR_ID"
# CI attempts that may be rerun when no contract result arrived. The first is rerun at
# once. Its request can fall into the same gap in the consumer's scheduled scans, so the
# second is rerun only once the consumer has published a contract status since then.
CONTRACT_RERUNS = 2


T = TypeVar("T")


class Repository(TypedDict):
    full_name: str


class User(TypedDict):
    login: str
    id: NotRequired[int]
    type: NotRequired[str]


class Base(TypedDict):
    ref: str
    repo: Repository


class Head(TypedDict):
    ref: str
    sha: str
    repo: Repository | None


class Pull(TypedDict):
    number: int
    state: str
    draft: bool
    body: str | None
    user: User
    base: Base
    head: Head


class Review(TypedDict):
    user: User
    state: str
    commit_id: str


class Status(TypedDict):
    context: str
    state: str
    description: str | None
    creator: User | None
    created_at: str


class Producer(TypedDict):
    path: str
    events: set[str]
    ref: str
    # The job that pushes the head and records it, when the run has other jobs:
    # only that job's result decides, so an unrelated job's failure keeps the head.
    job: NotRequired[str]


def producers(branch: str) -> list[Producer]:
    """The workflows, events and run refs allowed to produce this branch."""
    if branch in PRODUCERS:
        return [{"path": PRODUCERS[branch], "events": {"schedule", "workflow_dispatch"}, "ref": "main"}]
    release = RELEASE_BRANCH.fullmatch(branch)
    if release is not None:
        return [
            {"path": RELEASE_PRODUCER, "events": {"push"}, "ref": release.group(1)},
            {
                "path": RELEASE_REFRESHER,
                "events": {"push", "schedule", "workflow_dispatch"},
                "ref": "main",
                "job": "release",
            },
        ]
    return []


def gh(*args: str, token_env: str = "GH_TOKEN") -> bytes:
    """Run gh with the read token, or with the token in `token_env` for a write."""
    env = {**os.environ, "GH_TOKEN": os.environ[token_env]}
    return subprocess.check_output(["gh", *args], timeout=45, env=env)


def api(path: str):
    return json.loads(gh("api", path))


def reviewer_permission(login: str) -> str:
    try:
        response = gh("api", "--include", f"repos/{REPOSITORY}/collaborators/{login}/permission")
    except subprocess.CalledProcessError as error:
        # Only this permission lookup may treat an HTTP 404 as unauthorized.
        # Other request failures and unparseable status output remain errors.
        if isinstance(error.output, bytes):
            status = error.output.splitlines()[0] if error.output else b""
            if re.fullmatch(rb"HTTP/[0-9.]+ 404(?: [^\r\n]*)?", status):
                return "none"
        raise
    headers, body = response.replace(b"\r\n", b"\n").split(b"\n\n", 1)
    if not re.fullmatch(rb"HTTP/[0-9.]+ 200(?: [^\r\n]*)?", headers.splitlines()[0]):
        raise ValueError("Invalid reviewer permission response status")
    permission = json.loads(body)["permission"]
    if not isinstance(permission, str) or permission not in {"none", "read", "triage", "write", "maintain", "admin"}:
        raise ValueError("Invalid reviewer permission response")
    return permission


def owned(pr: Pull) -> bool:
    return (
        pr["state"] == "open"
        and not pr["draft"]
        and pr["user"]["login"] == BOT
        and pr["base"]["ref"] == "main"
        and pr["base"]["repo"]["full_name"] == REPOSITORY
        and pr["head"]["repo"] is not None
        and pr["head"]["repo"]["full_name"] == REPOSITORY
        and bool(producers(pr["head"]["ref"]))
        and re.fullmatch(r"[0-9a-f]{40}", pr["head"]["sha"]) is not None
    )


def run_marker(pr: Pull) -> str | None:
    """The producing run's ID recorded in the PR body, if it holds exactly one."""
    markers = re.findall(r"<!-- bot-pr-run: ([0-9]+) -->", pr["body"] or "")
    return markers[0] if len(markers) == 1 else None


def provenance(pr: Pull, *, extend: bool = True) -> str | None:
    """How the PR's head relates to the head its producing run pushed.

    "attested": the head is exactly that head, and the run (or its pushing job) succeeded.
    "extended": the head adds commits on top of that head (a fix pushed to the branch,
    or a merge of main into it), and the run succeeded or failed after pushing it.
    None: anything else, including a head that rewrote, dropped or never contained it.
    With `extend` False, only the exact head is checked and nothing is compared.
    """
    run_id = run_marker(pr)
    if run_id is None:
        return None
    expected = producers(pr["head"]["ref"])
    if not expected:
        return None
    run = api(f"repos/{REPOSITORY}/actions/runs/{run_id}")
    matched = [
        item
        for item in expected
        if run["head_branch"] == item["ref"] and run["event"] in item["events"] and run["path"] == item["path"]
    ]
    if not (
        run["repository"]["full_name"] == REPOSITORY
        and run["head_repository"]["full_name"] == REPOSITORY
        and len(matched) == 1
        and run["status"] == "completed"
    ):
        return None
    job = matched[0].get("job")
    if job is None:
        result = run["conclusion"]
    else:
        jobs = api(f"repos/{REPOSITORY}/actions/runs/{run_id}/jobs?filter=latest&per_page=100")
        results = [item["conclusion"] for item in jobs["jobs"] if item["name"] == job]
        result = results[0] if len(results) == 1 else None
    if result not in PUSHED_RESULTS:
        return None
    # The producer's workflow and code must have come from reviewed main history
    # (a release tag must point at a main commit).
    comparison = api(f"repos/{REPOSITORY}/compare/{run['head_sha']}...main")
    if comparison["status"] not in {"ahead", "identical"}:
        return None
    artifacts = api(f"repos/{REPOSITORY}/actions/runs/{run_id}/artifacts")
    matches = [item for item in artifacts["artifacts"] if item["name"] == "bot-pr" and not item["expired"]]
    if len(matches) != 1 or matches[0]["size_in_bytes"] > 4096:
        return None
    archive = gh("api", f"repos/{REPOSITORY}/actions/artifacts/{matches[0]['id']}/zip")
    with zipfile.ZipFile(io.BytesIO(archive)) as zipped:
        if zipped.namelist() != ["bot-pr.json"] or zipped.getinfo("bot-pr.json").file_size > 4096:
            return None
        manifest = json.loads(zipped.read("bot-pr.json"))
    try:
        produced = manifest["HEAD_SHA"]
    except (KeyError, TypeError):
        return None
    if manifest != {
        "GITHUB_REPOSITORY": REPOSITORY,
        "GITHUB_RUN_ID": run_id,
        "BRANCH": pr["head"]["ref"],
        "PR_NUMBER": str(pr["number"]),
        "HEAD_SHA": produced,
    } or not (isinstance(produced, str) and re.fullmatch(r"[0-9a-f]{40}", produced)):
        return None
    if produced == pr["head"]["sha"]:
        return "attested" if result == "success" else None
    if not extend:
        return None
    # "ahead" means the produced head is an ancestor of the current head. A force-push
    # that rewrote or dropped it reads "diverged", and a reset to an older commit "behind".
    comparison = api(f"repos/{REPOSITORY}/compare/{produced}...{pr['head']['sha']}")
    if comparison["status"] == "ahead" and comparison["behind_by"] == 0 and comparison["ahead_by"] > 0:
        return "extended"
    return None


def attested(pr: Pull) -> bool:
    return provenance(pr, extend=False) == "attested"


def review_state(pr: Pull) -> str:
    """Whether an authorized reviewer approved this head ("approved"), requested changes ("blocked"), or neither ("pending")."""
    reviews = json.loads(gh("api", "--paginate", "--slurp", f"repos/{REPOSITORY}/pulls/{pr['number']}/reviews"))
    latest: dict[str, Review] = {}
    for page in reviews:
        for review in page:
            if review["state"] in {"APPROVED", "CHANGES_REQUESTED", "DISMISSED"}:
                latest[review["user"]["login"]] = review
    authorized: list[Review] = []
    for login, review in latest.items():
        if login in {pr["user"]["login"], BOT}:
            continue
        user = review["user"]
        if login == "greptile-apps[bot]" and user.get("id") == GREPTILE_BOT_ID and user.get("type") == "Bot":
            # These immutable GitHub identities bind the review to the trusted app,
            # even when GitHub reports its author association as NONE.
            app = api("apps/greptile-apps")
            if app["id"] == GREPTILE_APP_ID and app["slug"] == "greptile-apps":
                authorized.append(review)
        else:
            if reviewer_permission(login) in {"write", "maintain", "admin"}:
                authorized.append(review)
    # A public read-only approval cannot update an older authorized approval.
    if any(review["state"] == "CHANGES_REQUESTED" for review in authorized):
        return "blocked"
    if any(review["state"] == "APPROVED" and review["commit_id"] == pr["head"]["sha"] for review in authorized):
        return "approved"
    return "pending"


def reviewed(pr: Pull) -> bool:
    return review_state(pr) == "approved"


def approve(pr: Pull) -> None:
    """Approve exactly this head as the writer whose token is in APPROVE_TOKEN_ENV."""
    _ = gh(
        "api",
        "--method",
        "POST",
        f"repos/{REPOSITORY}/pulls/{pr['number']}/reviews",
        "-f",
        f"commit_id={pr['head']['sha']}",
        "-f",
        "event=APPROVE",
        "-f",
        "body=Approved automatically: this head is the exact one its producing workflow pushed, and its checks passed.",
        token_env=APPROVE_TOKEN_ENV,
    )


def checks_passed(pr: Pull) -> bool:
    # No waiting or retries. A later completion event reconciles pending checks.
    for required in (False, True):
        args = ["gh", "pr", "checks", str(pr["number"]), "--repo", REPOSITORY, "--json", "name,bucket"]
        if required:
            args.append("--required")
        result = subprocess.run(args, capture_output=True, timeout=45, check=False)
        if result.returncode in {1, 8}:  # Failed or pending checks leave the PR open.
            return False
        if result.returncode != 0:
            raise RuntimeError("Unable to read bot PR checks")
        checks = json.loads(result.stdout)
        if not checks or any(check["bucket"] not in {"pass", "skipping"} for check in checks):
            return False
        if required and not any(check["name"] == "tests" and check["bucket"] == "pass" for check in checks):
            return False
    return True


def contract_unanswered(pr: Pull) -> Status | None:
    """The head's newest contract status when it is still the CI job's own request, with no result."""
    statuses = cast(list[Status], api(f"repos/{REPOSITORY}/commits/{pr['head']['sha']}/statuses?per_page=100"))
    # Newest first. A result, or the consumer's own re-check request, means it answered.
    for status in statuses:
        if status["context"] == SCHEMA_CONTEXT:
            creator = status["creator"]
            if (
                status["state"] == "pending"
                and creator is not None
                and creator["login"] == ACTIONS_BOT
                and SCHEMA_REQUEST.fullmatch(status["description"] or "") is not None
            ):
                return status
            return None
    return None


def paged(path: str, _item: type[T]) -> Iterator[T]:
    """Every item of a REST list `path` (which asks for 100 per page), page by page, typed as `_item`."""
    page = 1
    while True:
        items = cast(list[T], api(f"{path}&page={page}"))
        yield from items
        if len(items) < 100:
            return
        page += 1


def timestamp(value: str) -> dt.datetime:
    return dt.datetime.fromisoformat(value.replace("Z", "+00:00"))


def consumer_scanned_since(request: Status) -> bool:
    """Whether the consumer published a contract status on an open PR's head after `request`.

    Only a scan publishes, so this shows the scans run again. Without such a status
    (or without the publisher's ID) a second rerun would wait in the same gap.
    """
    publisher = os.environ.get(PUBLISHER_ENV, "")
    if not re.fullmatch(r"[1-9][0-9]*", publisher):
        return False
    since = timestamp(request["created_at"])
    for pull in paged(f"repos/{REPOSITORY}/pulls?state=open&base=main&per_page=100", Pull):
        head = pull["head"]
        if head["repo"] is None or head["repo"]["full_name"] != REPOSITORY:
            continue
        for status in paged(f"repos/{REPOSITORY}/commits/{head['sha']}/statuses?per_page=100", Status):
            # Newest first: every later status is older than the request too.
            if timestamp(status["created_at"]) <= since:
                break
            creator = status["creator"]
            if status["context"] == SCHEMA_CONTEXT and creator is not None and creator.get("id") == int(publisher):
                return True
    return False


def rerun_unanswered_contract(pr: Pull, unchanged: Callable[[], bool]) -> bool:
    """Rerun the head's CI when its schema job failed only because no contract result arrived.

    The consumer answers contract requests from a scheduled scan that GitHub can
    delay past the schema job's wait, and nothing else reruns a bot head. The first
    attempt is rerun at once; the second only once the consumer has published a
    contract status since its request (`consumer_scanned_since`), since a rerun inside
    the same gap in its scans would time out again. Reruns count across every CI run
    of the head, and the request must be the failed attempt's own. A run with any other
    failed job, a published failure, or a head already rerun twice is left alone.
    `unchanged` re-reads the PR right before the rerun: a run of an older head would
    share the schema job's concurrency group and cancel the new head's wait.
    """
    sha = pr["head"]["sha"]
    runs = api(f"repos/{REPOSITORY}/actions/runs?head_sha={sha}&event=pull_request&per_page=100")["workflow_runs"]
    ci = [run for run in runs if run["path"] == CI_WORKFLOW and run["head_sha"] == sha]
    if not ci:
        return False
    run = max(ci, key=lambda item: item["id"])
    # Reruns of this head so far, by this script or a person, in any of its CI runs.
    reruns = sum(item["run_attempt"] - 1 for item in ci)
    if (
        run["status"] != "completed"
        or run["conclusion"] != "failure"
        or run["run_attempt"] < 1
        or not 0 <= reruns < CONTRACT_RERUNS
    ):
        return False
    jobs = api(f"repos/{REPOSITORY}/actions/runs/{run['id']}/jobs?filter=latest&per_page=100")["jobs"]
    failed = {job["name"] for job in jobs if job["conclusion"] not in {"success", "skipped"}}
    if SCHEMA_JOB not in failed or not failed <= {SCHEMA_JOB, CI_GATE}:
        return False
    request = contract_unanswered(pr)
    # Only the failed attempt's own request shows that it timed out waiting.
    if request is None or timestamp(request["created_at"]) < timestamp(run["run_started_at"]):
        return False
    if reruns > 0:
        if not consumer_scanned_since(request):
            print(f"PR #{pr['number']}: no contract result arrived again; waiting for the consumer's scans to resume.")
            return False
        # The lookup takes a while: an answer for this head meanwhile is not a timeout.
        if contract_unanswered(pr) != request:
            return False
    if not unchanged():
        return False
    _ = gh("api", "--method", "POST", f"repos/{REPOSITORY}/actions/runs/{run['id']}/rerun-failed-jobs")
    print(
        f"PR #{pr['number']}: no contract result arrived for its head; reran its failed CI jobs (rerun {reruns + 1})."
    )
    return True


def complete(number: int) -> bool:
    path = f"repos/{REPOSITORY}/pulls/{number}"
    pr = cast(Pull, api(path))
    if not owned(pr):
        return False
    kind = provenance(pr)
    if kind is None:
        return False

    def unchanged() -> bool:
        current = cast(Pull, api(path))
        return owned(current) and current["head"]["sha"] == pr["head"]["sha"] and current["body"] == pr["body"]

    if not checks_passed(pr):
        if kind == "attested":
            _ = rerun_unanswered_contract(pr, unchanged)
        return False

    review = review_state(pr)
    # Approve only the attested head that passed its checks, never over a change request.
    # Commits on top of it wait for Greptile's (or a writer's) approval of that exact head.
    if kind == "attested" and review == "pending" and os.environ.get(APPROVE_TOKEN_ENV):
        # Read the reviews again right before posting, to keep the window for a new
        # change request short. The read and the post cannot be made atomic.
        if not unchanged() or review_state(pr) != "pending":
            return False
        approve(pr)
        review = review_state(pr)
    if review != "approved":
        return False
    # Revalidate ownership after reads, and let the merge API atomically enforce SHA.
    if not unchanged():
        return False
    # Keep the server's review, branch freshness and conversation rules in force.
    state = json.loads(
        gh("pr", "view", str(number), "--repo", REPOSITORY, "--json", "headRefOid,mergeStateStatus,reviewDecision")
    )
    if state != {"headRefOid": pr["head"]["sha"], "mergeStateStatus": "CLEAN", "reviewDecision": "APPROVED"}:
        return False
    _ = gh(
        "pr",
        "merge",
        str(number),
        "--repo",
        REPOSITORY,
        "--squash",
        "--match-head-commit",
        pr["head"]["sha"],
        # Reads use the workflow token; only the merge is made as the bot.
        token_env="MERGE_GH_TOKEN",
    )
    # Leave branch deletion to the repository, avoiding a race with tomorrow's push.
    return True


def release_pulls() -> list[int]:
    pages = json.loads(
        gh("api", "--paginate", "--slurp", f"repos/{REPOSITORY}/pulls?state=open&base=main&per_page=100")
    )
    return [
        pull["number"]
        for page in pages
        for pull in page
        if pull["head"]["repo"] is not None
        and pull["head"]["repo"]["full_name"] == REPOSITORY
        and RELEASE_BRANCH.fullmatch(pull["head"]["ref"]) is not None
    ]


def advances(tag: str, root: Path = ROOT) -> bool:
    """Whether the release's advance step changes this checkout of main.

    Main past the release (its version PR is obsolete) or behind it (the step
    refuses) leaves nothing to regenerate.
    """
    version = release_version.release_version(tag)
    current, _ = release_version.workspace(root)
    return current in (version, f"{version}.dev", f"{version}.dev0")


def stale(number: int) -> Pull | None:
    """The PR, if its current head is the exact attested bot head and main has moved past it.

    A head with any commit the producing run did not push (a person's push, or
    GitHub's "Update branch") is not attested, so it is never regenerated over.
    """
    pr = cast(Pull, api(f"repos/{REPOSITORY}/pulls/{number}"))
    if not owned(pr) or not attested(pr):
        return None
    comparison = api(f"repos/{REPOSITORY}/compare/main...{pr['head']['sha']}")
    return pr if comparison["behind_by"] > 0 else None


def retried(pr: Pull) -> bool:
    """Whether the producer ran on main after the run that pushed this head, and that run has not succeeded.

    Rerunning it then would queue behind a run still in progress, or retry a failing
    run on every main push and every hour; the next scheduled run retries it instead.
    """
    workflow = Path(PRODUCERS[pr["head"]["ref"]]).name
    runs = api(f"repos/{REPOSITORY}/actions/workflows/{workflow}/runs?branch=main&per_page=1")["workflow_runs"]
    if not runs:
        return False
    latest = runs[0]
    return str(latest["id"]) != run_marker(pr) and (
        latest["status"] != "completed" or latest["conclusion"] != "success"
    )


def find_stale() -> tuple[dict[str, str], list[str]]:
    """The fixed-branch PRs and one release PR (at most) that update-bot-pr regenerates on main.

    A failed lookup is reported for its own PR; the other PRs are still checked.
    """
    found = {"release_number": "", "release_branch": "", "release_tag": "", "release_head": ""}
    for branch, key in STALE_OUTPUTS.items():
        found[key] = ""
        if branch in HEAD_INPUT:
            found[f"{key}_head"] = ""
    errors: list[str] = []
    for branch, key in STALE_OUTPUTS.items():
        try:
            pulls = api(f"repos/{REPOSITORY}/pulls?state=open&base=main&head=nottelabs:{branch}&per_page=100")
            pr = stale(pulls[0]["number"]) if len(pulls) == 1 else None
            if pr is None:
                continue
            if branch in HEAD_INPUT:
                if retried(pr):
                    print(f"PR #{pr['number']}: its producer ran again and has not succeeded; not rerunning it.")
                    continue
                found[f"{key}_head"] = pr["head"]["sha"]
            found[key] = str(pr["number"])
        except Exception as error:
            errors.append(f"{branch}: {type(error).__name__}: {error}")
    try:
        numbers = sorted(release_pulls())
    except Exception as error:
        errors.append(f"{RELEASE_BRANCH.pattern}: {type(error).__name__}: {error}")
        numbers = []
    # One per run: a run uploads a single bot-pr artifact. Later runs take the next one.
    for number in numbers:
        try:
            pr = stale(number)
            release = None if pr is None else RELEASE_BRANCH.fullmatch(pr["head"]["ref"])
            if pr is None or release is None:
                continue
            if not advances(release.group(1)):
                # Otherwise this PR would take every run's single slot without changing.
                print(f"PR #{number}: main is not at {release.group(1)}; leaving it for a person.")
                continue
        except Exception as error:
            errors.append(f"PR #{number}: {type(error).__name__}: {error}")
            continue
        found.update(
            release_number=str(number),
            release_branch=pr["head"]["ref"],
            release_tag=release.group(1),
            release_head=pr["head"]["sha"],
        )
        break
    return found, errors


def main() -> int:
    if os.environ["GITHUB_REPOSITORY"] != REPOSITORY:
        raise RuntimeError("Unexpected bot repository")
    if sys.argv[1:] == ["--stale"]:
        found, errors = find_stale()
        with open(os.environ["GITHUB_OUTPUT"], "a") as output:
            for key, value in found.items():
                print(f"{key}={value}", file=output)
        for error in errors:
            print(error, file=sys.stderr)
        # The PRs found are still regenerated; the failed lookups fail this run's find job.
        return int(bool(errors))
    # The merge token must belong to the app that authors the bot PRs. An app
    # installation token cannot read GET /user, so the token step reports its slug.
    if os.environ.get("MERGE_APP_SLUG") != APP_SLUG or not os.environ.get("MERGE_GH_TOKEN"):
        raise RuntimeError("Unexpected bot authorization")
    failed = False

    def attempt(label: str, number: int) -> None:
        nonlocal failed
        try:
            print(f"PR #{number}: {'merged' if complete(number) else 'left open'}")
        except Exception as error:
            failed = True
            print(f"{label}: {type(error).__name__}: {error}", file=sys.stderr)

    for branch in PRODUCERS:
        try:
            pulls = api(f"repos/{REPOSITORY}/pulls?state=open&base=main&head=nottelabs:{branch}&per_page=100")
        except Exception as error:
            failed = True
            print(f"{branch}: {type(error).__name__}: {error}", file=sys.stderr)
            continue
        if len(pulls) == 1:
            attempt(branch, pulls[0]["number"])
    try:
        numbers = release_pulls()
    except Exception as error:
        failed = True
        print(f"{RELEASE_BRANCH.pattern}: {type(error).__name__}: {error}", file=sys.stderr)
        numbers = []
    for number in numbers:
        attempt(RELEASE_BRANCH.pattern, number)
    return int(failed)


if __name__ == "__main__":
    raise SystemExit(main())
