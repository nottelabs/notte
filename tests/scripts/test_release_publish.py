import json
import os
import shutil
import subprocess
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).parents[2]


def test_release_workflow_builds_before_uploading_and_publishing() -> None:
    workflow = yaml.safe_load((ROOT / ".github/workflows/pypi-release.yml").read_text())
    steps = workflow["jobs"]["build"]["steps"]
    names = [step.get("name") for step in steps]

    assert (
        names.index("Build Python distributions")
        < names.index("Store the distribution packages")
        < names.index("Publish to PyPI")
    )

    publish = next(step for step in steps if step.get("name") == "Publish to PyPI")
    command = publish["run"]
    assert "uv publish" in command
    assert "--check-url https://pypi.org/simple" in command
    assert "twine" not in command
    assert "--token" not in command
    assert publish["env"] == {"UV_PUBLISH_TOKEN": "${{ secrets.UV_PUBLISH_TOKEN }}"}


def test_manual_release_uses_uv_environment_credentials() -> None:
    build_script = (ROOT / "build.sh").read_text()

    assert "uv publish" in build_script
    assert "--check-url https://pypi.org/simple" in build_script
    assert "twine upload" not in build_script
    assert "--token" not in build_script


def _load_workflow(name: str) -> dict:
    return yaml.safe_load((ROOT / ".github/workflows" / name).read_text())


def _triggers(workflow: dict) -> dict:
    # PyYAML parses the bare `on:` key as the boolean True.
    return workflow.get("on", workflow.get(True))


def test_python_and_node_releases_share_the_same_tag() -> None:
    python = _load_workflow("pypi-release.yml")
    node = _load_workflow("node-sdk-publish.yml")

    assert _triggers(python) == {"push": {"tags": ["v*"]}}
    assert _triggers(node)["push"] == _triggers(python)["push"]
    assert _triggers(node)["workflow_dispatch"]["inputs"]["version"]["required"] is True

    text = (ROOT / ".github/workflows/node-sdk-publish.yml").read_text()
    assert "node-sdk-v" not in text, "node releases must not use a separate tag prefix"
    assert "NODE_SDK_PUBLISH_ENABLED" not in text, "node publishing must not be gated behind a variable"
    assert "release:" not in text, "node releases are triggered by the tag push, like the python release"


def test_node_release_publishes_the_tag_version_with_provenance() -> None:
    workflow = _load_workflow("node-sdk-publish.yml")
    publish_job = workflow["jobs"]["publish"]
    publish_steps = publish_job["steps"]
    publish_names = [step.get("name") for step in publish_steps]
    verify_job = workflow["jobs"]["verify"]
    verify_steps = verify_job["steps"]

    assert publish_job["permissions"]["id-token"] == "write"
    assert publish_job["environment"] == "npm"
    assert publish_job["outputs"]["version"] == "${{ steps.version.outputs.version }}"
    assert workflow["defaults"]["run"]["working-directory"] == "node-sdk"

    setup = next(step for step in publish_steps if str(step.get("uses", "")).startswith("actions/setup-node@"))
    assert "cache" not in setup["with"]
    assert "cache-dependency-path" not in setup["with"]

    version = next(step for step in publish_steps if step.get("name") == "Set release version")
    assert version["env"] == {
        "RELEASE_TAG": "${{ github.event_name == 'workflow_dispatch' && inputs.version || github.ref_name }}"
    }
    assert 'RELEASE_VERSION="${RELEASE_TAG#v}"' in version["run"]
    assert 'npm version "$RELEASE_VERSION" --no-git-tag-version' in version["run"]

    assert (
        publish_names.index("Set release version")
        < publish_names.index("Smoke-test built package exports")
        < publish_names.index("Publish to npm")
    )
    assert publish_names[-1] == "Publish to npm", "no code should run after publishing in the OIDC job"

    publish = next(step for step in publish_steps if step.get("name") == "Publish to npm")
    assert 'npm view "notte-sdk@${RELEASE_VERSION}" version' in publish["run"]
    assert "npm publish --access public --provenance" in publish["run"]
    assert "NODE_AUTH_TOKEN" not in yaml.safe_dump(workflow)
    assert "NPM_TOKEN" not in yaml.safe_dump(workflow)

    assert verify_job["needs"] == "publish"
    assert verify_job["permissions"] == {}
    verify = next(step for step in verify_steps if step.get("name") == "Install the package from npm")
    assert verify["env"] == {"RELEASE_VERSION": "${{ needs.publish.outputs.version }}"}
    assert (
        'npm install --ignore-scripts --prefer-online --no-audit --no-fund "notte-sdk@${RELEASE_VERSION}"'
        in verify["run"]
    )


def test_python_release_install_check_refreshes_the_pypi_index() -> None:
    workflow = _load_workflow("pypi-release.yml")
    steps = workflow["jobs"]["build"]["steps"]
    install = next(step for step in steps if step.get("name") == "Install the package from PyPI")

    # uv caches the simple index (max-age=600) during `uv publish --check-url`,
    # so without --refresh the freshly uploaded version is invisible to the check.
    assert 'uv pip install --refresh "notte==${RELEASE_TAG}"' in install["run"]


def test_node_package_keeps_a_dev_placeholder_version() -> None:
    import json

    package = json.loads((ROOT / "node-sdk/package.json").read_text())
    assert package["name"] == "notte-sdk"
    assert package["version"] == "0.0.0-dev", "the release version is set from the tag in CI"


@pytest.mark.parametrize("build_exit_code", [0, 42])
def test_node_release_dry_run_restores_existing_manifest_changes(tmp_path: Path, build_exit_code: int) -> None:
    sdk = tmp_path / "node-sdk"
    sdk.mkdir()
    for name in ("Makefile", "package.json", "package-lock.json"):
        shutil.copyfile(ROOT / "node-sdk" / name, sdk / name)

    package = sdk / "package.json"
    lock = sdk / "package-lock.json"
    package.write_text(package.read_text() + "\npre-existing package edit\n")
    lock.write_text(lock.read_text() + "\npre-existing lock edit\n")
    original_package = package.read_bytes()
    original_lock = lock.read_bytes()

    fake_bin = tmp_path / "bin"
    fake_bin.mkdir()
    fake_npm = fake_bin / "npm"
    fake_npm.write_text(
        "#!/bin/sh\n"
        'if [ "$1" = version ]; then\n'
        "  printf changed-by-npm-version > package.json\n"
        "  printf changed-by-npm-version > package-lock.json\n"
        "  exit 0\n"
        "fi\n"
        f'if [ "$1" = run ]; then exit {build_exit_code}; fi\n'
        "exit 0\n"
    )
    fake_npm.chmod(0o755)
    fake_node = fake_bin / "node"
    fake_node.write_text("#!/bin/sh\nexit 0\n")
    fake_node.chmod(0o755)

    env = os.environ.copy()
    env["PATH"] = f"{fake_bin}:{env['PATH']}"
    result = subprocess.run(
        ["make", "release", "1.9.0"],
        cwd=sdk,
        env=env,
        check=False,
        capture_output=True,
        text=True,
    )

    assert (result.returncode == 0) is (build_exit_code == 0)
    assert package.read_bytes() == original_package
    assert lock.read_bytes() == original_lock


def test_release_tag_guard_runs_before_node_publish_and_python_build() -> None:
    node = _load_workflow("node-sdk-publish.yml")["jobs"]["publish"]["steps"]
    names = [step.get("name") for step in node]
    guard = next(step for step in node if step.get("name") == "Validate shared release tag")
    assert guard["if"] == "github.event_name == 'push'"
    assert guard["working-directory"] == "."
    assert 'release_version.py validate "$RELEASE_TAG"' in guard["run"]
    assert names.index("Validate shared release tag") < names.index("Publish to npm")
    build = (ROOT / "build.sh").read_text()
    assert build.index('release_version.py release "$version"') < build.index("uv build")
    assert "set -euo pipefail" in build


def test_development_bump_waits_for_successful_publish_and_opens_reviewable_pr() -> None:
    workflow = _load_workflow("pypi-release.yml")
    job = workflow["jobs"]["next-development-version"]
    assert job["needs"] == "build"
    assert job["concurrency"]["cancel-in-progress"] is False
    assert "GH_TOKEN" not in job["env"]
    write_step = next(step for step in job["steps"] if step.get("name") == "Open version bump pull request")
    # The bot app opens the PR, so its checks run; its key comes from the review-carryover environment.
    assert write_step["env"]["GH_TOKEN"] == "${{ steps.app.outputs.token }}"
    assert job["environment"] == {"name": "review-carryover", "deployment": False}
    token = next(step for step in job["steps"] if step.get("id") == "app")
    assert token["uses"].startswith("actions/create-github-app-token@")
    assert token["with"]["private-key"] == "${{ secrets.REVIEW_CARRYOVER_APP_PRIVATE_KEY }}"
    checkout = job["steps"][0]
    assert checkout["with"]["ref"] == "${{ github.event.repository.default_branch }}"
    assert checkout["with"]["persist-credentials"] is False
    assert "token" not in checkout["with"]
    assert "gh auth setup-git" in write_step["run"]
    commands = "\n".join(step.get("run", "") for step in job["steps"])
    assert 'release_version.py next "$RELEASE_TAG"' in commands
    assert "uv lock" in commands
    # The API reports the workspace version in its schema; the snapshot and its generated SDK follow it.
    advance = next(step for step in job["steps"] if step.get("name") == "Advance workspace version and lockfile")
    assert (
        advance["run"].index('release_version.py next "$RELEASE_TAG"')
        < advance["run"].index("uv lock")
        < advance["run"].index("openapi_contract.py --stamp-version")
        < advance["run"].index("make sdk-codegen")
    )
    assert "gh pr create" in commands
    assert "--state all" in commands
    assert "gh pr merge" not in commands


@pytest.mark.parametrize("scenario", ["new", "existing_branch", "existing_pr", "no_changes"])
def test_bump_pr_creation_and_recovery(tmp_path: Path, scenario: str) -> None:
    workflow = _load_workflow("pypi-release.yml")
    step = next(
        step
        for step in workflow["jobs"]["next-development-version"]["steps"]
        if step.get("name") == "Open version bump pull request"
    )
    (tmp_path / "pyproject.toml").write_text('[project]\nversion = "1.9.2.dev0"\n')
    fake_bin = tmp_path / "bin"
    fake_bin.mkdir()
    log = tmp_path / "commands.log"
    for tool, behavior in {
        "git": """case "$1" in
  diff) [ "$SCENARIO" = no_changes ]; exit $? ;;
  ls-remote) [ "$SCENARIO" = existing_branch ]; exit $? ;;
esac
""",
        "gh": """if [ "$1 $2" = 'pr list' ] && [ "$SCENARIO" = existing_pr ]; then
  echo 'https://github.com/nottelabs/notte/pull/1234'
fi
if [ "$1 $2" = 'pr create' ]; then
  test -s "$RUNNER_TEMP/python-version-pr.md" || exit 1
fi
""",
    }.items():
        script = fake_bin / tool
        script.write_text(f'#!/bin/sh\nprintf "{tool} %s\\n" "$*" >> "$COMMAND_LOG"\n' + behavior + "exit 0\n")
        script.chmod(0o755)
    result = subprocess.run(
        ["bash", "-e", "-c", step["run"]],
        cwd=tmp_path,
        env={
            **os.environ,
            "PATH": f"{fake_bin}:{os.environ['PATH']}",
            "COMMAND_LOG": str(log),
            "SCENARIO": scenario,
            "RUNNER_TEMP": str(tmp_path),
            "RELEASE_TAG": "v1.9.1",
            "BASE_BRANCH": "main",
        },
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0, result.stderr
    commands = log.read_text()
    assert ("gh pr create" in commands) == (scenario in ("new", "existing_branch"))
    assert ("git push" in commands) == (scenario == "new")
    if scenario == "new":
        assert "git push origin chore/python-version-after-v1.9.1" in commands
    assert "gh pr merge" not in commands


def test_bump_pr_commits_the_stamped_snapshot_and_generated_sdk(tmp_path: Path) -> None:
    # Real git against a local origin: the bump commit must carry every file the advance step changes.
    workflow = _load_workflow("pypi-release.yml")
    step = next(
        step
        for step in workflow["jobs"]["next-development-version"]["steps"]
        if step.get("name") == "Open version bump pull request"
    )
    repo = tmp_path / "repo"
    generated = repo / "packages/notte-sdk/src/notte_sdk/_generated"
    generated.mkdir(parents=True)
    (repo / "openapi").mkdir()
    files = {
        "pyproject.toml": '[project]\nversion = "{v}.dev0"\n',
        "packages/notte-sdk/pyproject.toml": '[project]\nversion = "{v}.dev0"\n',
        "uv.lock": "notte {v}.dev0\n",
        "openapi/openapi.json": '{{"info": {{"version": "{v}"}}}}\n',
        "packages/notte-sdk/src/notte_sdk/_generated/models.py": 'VERSION = "{v}"\n',
        "packages/notte-sdk/src/notte_sdk/_generated/endpoints.py": "# Notte API {v}\n",
    }
    for path, text in files.items():
        (repo / path).write_text(text.format(v="1.9.1"))
    git_env = {
        **os.environ,
        "GIT_CONFIG_GLOBAL": os.devnull,
        "GIT_CONFIG_NOSYSTEM": "1",
        "GIT_AUTHOR_NAME": "t",
        "GIT_AUTHOR_EMAIL": "t@t",
        "GIT_COMMITTER_NAME": "t",
        "GIT_COMMITTER_EMAIL": "t@t",
    }
    origin = tmp_path / "origin.git"
    for command in (
        ["git", "init", "--quiet", "--bare", "--initial-branch=main", str(origin)],
        ["git", "init", "--quiet", "--initial-branch=main"],
        ["git", "add", "."],
        ["git", "commit", "--quiet", "-m", "base"],
        ["git", "remote", "add", "origin", str(origin)],
        ["git", "push", "--quiet", "origin", "main"],
    ):
        _ = subprocess.run(command, cwd=repo, env=git_env, check=True, capture_output=True)
    for path, text in files.items():
        (repo / path).write_text(text.format(v="1.9.2"))
    fake_bin = tmp_path / "bin"
    fake_bin.mkdir()
    gh = fake_bin / "gh"
    gh.write_text(
        "#!/bin/sh\n"
        + "if [ \"$1 $2\" = 'pr create' ]; then echo 'https://github.com/nottelabs/notte/pull/1234'; fi\n"
        + "exit 0\n"
    )
    gh.chmod(0o755)
    result = subprocess.run(
        ["bash", "-e", "-c", step["run"]],
        cwd=repo,
        env={
            **git_env,
            "PATH": f"{fake_bin}:{os.environ['PATH']}",
            "RUNNER_TEMP": str(tmp_path),
            "GITHUB_OUTPUT": str(tmp_path / "output"),
            "GITHUB_REPOSITORY": "nottelabs/notte",
            "GITHUB_RUN_ID": "1",
            "RELEASE_TAG": "v1.9.1",
            "BASE_BRANCH": "main",
        },
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0, result.stderr
    branch = "chore/python-version-after-v1.9.1"
    pushed = _git(repo, "--git-dir", str(origin), "diff", "--name-only", "main", branch).splitlines()
    assert sorted(pushed) == sorted(files)
    assert _git(repo, "status", "--porcelain") == ""


@pytest.mark.parametrize("scenario", ["attested", "moved", "no_changes"])
def test_regenerated_bump_replaces_only_the_attested_head(tmp_path: Path, scenario: str) -> None:
    # Real git against a local origin: main moved past the bot's bump; regenerate it on the new main.
    workflow = _load_workflow("update-bot-pr.yml")
    step = next(
        step
        for step in workflow["jobs"]["release"]["steps"]
        if step.get("name") == "Replace the version bump PR's head"
    )
    branch = "chore/python-version-after-v1.9.1"
    repo = tmp_path / "repo"
    (repo / "packages/notte-sdk/src/notte_sdk/_generated").mkdir(parents=True)
    (repo / "openapi").mkdir()
    files = {
        "pyproject.toml": '[project]\nversion = "{v}.dev0"\n',
        "packages/notte-sdk/pyproject.toml": '[project]\nversion = "{v}.dev0"\n',
        "uv.lock": "notte {v}.dev0\n",
        "openapi/openapi.json": '{{"info": {{"version": "{v}"}}}}\n',
        "packages/notte-sdk/src/notte_sdk/_generated/models.py": 'VERSION = "{v}"\n',
    }

    def write(version: str) -> None:
        for path, text in files.items():
            (repo / path).write_text(text.format(v=version))

    git_env = {
        **os.environ,
        "GIT_CONFIG_GLOBAL": os.devnull,
        "GIT_CONFIG_NOSYSTEM": "1",
        "GIT_AUTHOR_NAME": "t",
        "GIT_AUTHOR_EMAIL": "t@t",
        "GIT_COMMITTER_NAME": "t",
        "GIT_COMMITTER_EMAIL": "t@t",
    }

    def git(*args: str) -> str:
        return subprocess.run(
            ["git", *args], cwd=repo, env=git_env, check=True, capture_output=True, text=True
        ).stdout.strip()

    origin = tmp_path / "origin.git"
    _ = subprocess.run(["git", "init", "--quiet", "--bare", "--initial-branch=main", str(origin)], check=True)
    _ = git("init", "--quiet", "--initial-branch=main")
    write("1.9.1")
    _ = git("add", ".")
    _ = git("commit", "--quiet", "-m", "base")
    _ = git("remote", "add", "origin", str(origin))
    # The release run's bump, attested at this head.
    _ = git("checkout", "--quiet", "-b", branch)
    write("1.9.2")
    _ = git("commit", "--quiet", "-am", "bump")
    old_head = git("rev-parse", "HEAD")
    _ = git("push", "--quiet", "origin", branch)
    # Another PR merges first.
    _ = git("checkout", "--quiet", "main")
    (repo / "feature.txt").write_text("feature\n")
    _ = git("add", "feature.txt")
    _ = git("commit", "--quiet", "-m", "feature")
    _ = git("push", "--quiet", "origin", "main")
    main = git("rev-parse", "HEAD")
    if scenario == "moved":
        # A person pushes after the find job checked the head.
        _ = git("checkout", "--quiet", branch)
        (repo / "manual.txt").write_text("manual\n")
        _ = git("add", "manual.txt")
        _ = git("commit", "--quiet", "-m", "manual")
        _ = git("push", "--quiet", "origin", branch)
        _ = git("checkout", "--quiet", "main")
    # The job checks out main only.
    _ = git("branch", "--quiet", "-D", branch)
    remote_before = git("ls-remote", "origin", f"refs/heads/{branch}").split()[0]
    if scenario != "no_changes":
        write("1.9.2")  # The advance step's result on the new main.

    fake_bin = tmp_path / "bin"
    fake_bin.mkdir()
    edited = tmp_path / "edited.md"
    gh = fake_bin / "gh"
    gh.write_text(
        "#!/bin/sh\n"
        + "if [ \"$1\" = api ]; then printf 'After publishing v1.9.1.\\n\\n<!-- bot-pr-run: 123 -->\\n'; fi\n"
        + f'if [ "$1 $2" = "pr edit" ]; then cp "$5" "{edited}"; fi\n'
        + "exit 0\n"
    )
    gh.chmod(0o755)
    output = tmp_path / "output"
    result = subprocess.run(
        ["bash", "-e", "-c", step["run"]],
        cwd=repo,
        env={
            **git_env,
            "PATH": f"{fake_bin}:{os.environ['PATH']}",
            "RUNNER_TEMP": str(tmp_path),
            "GITHUB_OUTPUT": str(output),
            "GITHUB_REPOSITORY": "nottelabs/notte",
            "GITHUB_RUN_ID": "777",
            "RELEASE_TAG": "v1.9.1",
            "BRANCH": branch,
            "PR_NUMBER": "51",
            "OLD_HEAD": old_head,
        },
        capture_output=True,
        text=True,
    )
    remote = git("ls-remote", "origin", f"refs/heads/{branch}").split()[0]
    manifest = tmp_path / "bot-pr.json"
    if scenario != "attested":
        assert (result.returncode == 0) is (scenario == "no_changes"), result.stderr
        if scenario == "moved":
            assert "stale info" in result.stderr
        assert remote == remote_before
        assert not manifest.exists() and not edited.exists()
        assert not output.exists()
        return
    assert result.returncode == 0, result.stderr
    head = git("rev-parse", "HEAD")
    assert remote == head != old_head
    assert git("rev-parse", "HEAD~1") == main
    assert sorted(git("diff", "--name-only", "main", head).splitlines()) == sorted(files)
    assert git("status", "--porcelain") == ""
    assert edited.read_text() == "After publishing v1.9.1.\n\n<!-- bot-pr-run: 777 -->\n"
    assert json.loads(manifest.read_text()) == {
        "GITHUB_REPOSITORY": "nottelabs/notte",
        "GITHUB_RUN_ID": "777",
        "BRANCH": branch,
        "PR_NUMBER": "51",
        "HEAD_SHA": head,
    }
    assert output.read_text() == "owned=true\n"


def _prepare_step(name: str) -> dict:
    steps = _load_workflow("prepare-release.yml")["jobs"]["draft"]["steps"]
    return next(step for step in steps if step.get("name") == name)


def test_prepare_release_checks_everything_before_drafting_the_release() -> None:
    workflow = _load_workflow("prepare-release.yml")
    job = workflow["jobs"]["draft"]
    steps = job["steps"]
    names = [step.get("name") for step in steps]

    assert list(_triggers(workflow)) == ["workflow_dispatch"]
    inputs = _triggers(workflow)["workflow_dispatch"]["inputs"]
    assert inputs["version"]["required"] is True
    assert inputs["target_sha"]["required"] is False
    assert "github.ref == 'refs/heads/main'" in job["if"]
    assert workflow["permissions"] == {"contents": "read"}
    assert job["permissions"] == {"contents": "write"}
    assert steps[0]["with"]["persist-credentials"] is False
    assert steps[0]["with"]["fetch-depth"] == 0

    # A failing check stops the job before the draft: no step may run past a failure.
    assert not any("continue-on-error" in step or "if" in step for step in steps)
    assert (
        names.index("Check out the commit to release")
        < names.index("Check the version and the workspace")
        < names.index("Check the release is not published yet")
        < names.index("Draft the release")
    )
    assert names[-1] == "Draft the release"
    # Production may not serve the release's wire models yet; publish-release.yml checks them.
    assert "openapi-check-prod" not in yaml.safe_dump(workflow)

    draft = _prepare_step("Draft the release")["run"]
    assert 'gh release create "$TAG" --draft --target "$TARGET"' in draft
    assert "--generate-notes" in draft
    assert "gh release create" not in "\n".join(step.get("run", "") for step in steps[:-1])


def _git(cwd: Path, *args: str) -> str:
    return subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True, text=True).stdout.strip()


@pytest.mark.parametrize("target", ["main", "ancestor", "empty", "other", "short"])
def test_prepare_release_checks_out_only_a_main_commit(tmp_path: Path, target: str) -> None:
    _ = _git(tmp_path, "init", "--quiet", "--initial-branch=main")
    for message in ("first", "second"):
        _ = _git(
            tmp_path,
            "-c",
            "user.name=t",
            "-c",
            "user.email=t@t",
            "-c",
            "commit.gpgsign=false",
            "commit",
            "--quiet",
            "--allow-empty",
            "-m",
            message,
        )
    main = _git(tmp_path, "rev-parse", "HEAD")
    ancestor = _git(tmp_path, "rev-parse", "HEAD~1")
    _ = _git(tmp_path, "checkout", "--quiet", "-b", "side", ancestor)
    _ = _git(
        tmp_path,
        "-c",
        "user.name=t",
        "-c",
        "user.email=t@t",
        "-c",
        "commit.gpgsign=false",
        "commit",
        "--quiet",
        "--allow-empty",
        "-m",
        "side",
    )
    other = _git(tmp_path, "rev-parse", "HEAD")
    _ = _git(tmp_path, "checkout", "--quiet", "main")
    requested = {"main": main, "ancestor": ancestor, "empty": "", "other": other, "short": ancestor[:12]}[target]
    output = tmp_path.parent / f"{tmp_path.name}-output"
    output.touch()
    result = subprocess.run(
        ["bash", "-c", _prepare_step("Check out the commit to release")["run"]],
        cwd=tmp_path,
        env={**os.environ, "TARGET_SHA": requested, "GITHUB_SHA": main, "GITHUB_OUTPUT": str(output)},
        capture_output=True,
        text=True,
    )
    expected = {"main": main, "ancestor": ancestor, "empty": main}.get(target)
    assert (result.returncode == 0) is (expected is not None), result.stdout + result.stderr
    assert output.read_text() == (f"sha={expected}\n" if expected else "")
    if expected:
        assert _git(tmp_path, "rev-parse", "HEAD") == expected


@pytest.mark.parametrize(
    ("version", "tag"), [("1.9.1", "v1.9.1"), ("v1.9.1", "v1.9.1"), ("1.9", None), ("1.9.2", None)]
)
def test_prepare_release_accepts_only_the_workspace_version(tmp_path: Path, version: str, tag: str | None) -> None:
    (tmp_path / "scripts").mkdir()
    shutil.copyfile(ROOT / "scripts/release_version.py", tmp_path / "scripts/release_version.py")
    (tmp_path / "pyproject.toml").write_text('[project]\nname = "notte"\nversion = "1.9.1.dev0"\n')
    (tmp_path / "packages").mkdir()
    output = tmp_path / "output"
    output.touch()
    result = subprocess.run(
        ["bash", "-c", _prepare_step("Check the version and the workspace")["run"]],
        cwd=tmp_path,
        env={**os.environ, "VERSION": version, "GITHUB_OUTPUT": str(output)},
        capture_output=True,
        text=True,
    )
    assert (result.returncode == 0) is (tag is not None), result.stderr
    assert output.read_text() == (f"tag={tag}\n" if tag else "")


TARGET = "a" * 40
OTHER = "b" * 40


def _fake_release_api(tmp_path: Path, tags: str, releases: str) -> dict[str, str]:
    """Stand in for `gh api ... --jq`, printing what the filters would select."""
    fake_bin = tmp_path / "bin"
    fake_bin.mkdir()
    (tmp_path / "tags").write_text(tags)
    (tmp_path / "releases").write_text(releases)
    gh = fake_bin / "gh"
    gh.write_text(
        f"""#!/bin/sh
case "$*" in
  *matching-refs/tags/*) cat {tmp_path / "tags"} ;;
  *releases*) cat {tmp_path / "releases"} ;;
esac
exit 0
"""
    )
    gh.chmod(0o755)
    output = tmp_path / "output"
    output.touch()
    return {
        **os.environ,
        "PATH": f"{fake_bin}:{os.environ['PATH']}",
        "GITHUB_REPOSITORY": "nottelabs/notte",
        "GITHUB_OUTPUT": str(output),
    }


def _release(id: int, draft: bool, target: str) -> str:
    return f"{id}\t{str(draft).lower()}\t{target}\thttps://github.com/nottelabs/notte/releases/{id}\n"


@pytest.mark.parametrize(
    ("tags", "releases", "kept", "stale"),
    [
        ("", "", "", ""),
        ("refs/tags/v1.9.1\n", "", None, None),
        ("", _release(1, False, TARGET), None, None),
        ("", _release(1, True, TARGET), "https://github.com/nottelabs/notte/releases/1", ""),
        ("", _release(1, True, OTHER), "", "1"),
        (
            "",
            _release(1, True, OTHER) + _release(2, True, TARGET),
            "https://github.com/nottelabs/notte/releases/2",
            "1",
        ),
    ],
)
def test_prepare_release_keeps_a_draft_of_the_same_commit_and_replaces_others(
    tmp_path: Path, tags: str, releases: str, kept: str | None, stale: str | None
) -> None:
    env = _fake_release_api(tmp_path, tags, releases)
    result = subprocess.run(
        ["bash", "-c", _prepare_step("Check the release is not published yet")["run"]],
        env={**env, "TAG": "v1.9.1", "TARGET": TARGET},
        capture_output=True,
        text=True,
    )
    assert (result.returncode == 0) is (kept is not None), result.stdout + result.stderr
    if kept is None:
        assert "v1.9.1 already exists" in result.stdout
        return
    assert (tmp_path / "output").read_text() == f"kept={kept}\nstale={stale}\n"


def _publish_step(name: str) -> dict:
    steps = _load_workflow("publish-release.yml")["jobs"]["publish"]["steps"]
    return next(step for step in steps if step.get("name") == name)


def test_publish_release_checks_production_before_publishing_as_the_bot_app() -> None:
    workflow = _load_workflow("publish-release.yml")
    job = workflow["jobs"]["publish"]
    steps = job["steps"]
    names = [step.get("name") for step in steps]

    assert list(_triggers(workflow)) == ["workflow_dispatch"]
    inputs = _triggers(workflow)["workflow_dispatch"]["inputs"]
    assert inputs["version"]["required"] is True
    assert inputs["target_sha"]["required"] is True
    assert "github.ref == 'refs/heads/main'" in job["if"]
    assert workflow["permissions"] == {"contents": "read"}
    # The workflow token lists draft releases only with push access.
    assert job["permissions"] == {"contents": "write"}
    assert not any("continue-on-error" in step or "if" in step for step in steps)

    checkout = next(step for step in steps if str(step.get("uses", "")).startswith("actions/checkout@"))
    assert checkout["with"] == {"ref": "${{ inputs.target_sha }}", "persist-credentials": False}
    assert (
        names.index("Find the draft")
        < names.index("Check the version and the workspace")
        < names.index("Check the wire models against production")
        < names.index("Publish the draft")
    )
    assert names[-1] == "Publish the draft"
    assert "make openapi-check-prod" in _publish_step("Check the wire models against production")["run"]

    # Only the publish step holds the bot app's token, so the tag push starts the release workflows.
    publish = _publish_step("Publish the draft")
    assert publish["env"]["GH_TOKEN"] == "${{ steps.app.outputs.token }}"
    assert job["environment"] == {"name": "review-carryover", "deployment": False}
    token = _publish_step("Create the bot token")
    assert names.index("Check the wire models against production") < names.index("Create the bot token")
    assert token["with"]["permission-contents"] == "write"
    assert "-F draft=false" in publish["run"]
    # Publish exactly the draft the lookup found and the tag it validated.
    assert publish["env"]["ID"] == "${{ steps.draft.outputs.id }}"
    assert publish["env"]["TAG"] == "${{ steps.draft.outputs.tag }}"
    others = [step for step in steps if step.get("name") not in {"Publish the draft", "Create the bot token"}]
    assert "steps.app.outputs" not in yaml.safe_dump(others)
    assert "secrets." not in yaml.safe_dump(others)


@pytest.mark.parametrize(
    ("tags", "releases", "draft", "error"),
    [
        ("", _release(7, True, TARGET), "7", None),
        ("", _release(6, True, OTHER) + _release(7, True, TARGET), "7", None),
        ("", "", None, "No draft v1.9.1 targets"),
        ("", _release(6, True, OTHER), None, "No draft v1.9.1 targets"),
        ("", _release(7, False, TARGET), None, "already published"),
        ("refs/tags/v1.9.1\n", _release(7, True, TARGET), None, "exists without a published release"),
    ],
)
def test_publish_release_requires_a_draft_of_the_deployed_commit(
    tmp_path: Path, tags: str, releases: str, draft: str | None, error: str | None
) -> None:
    env = _fake_release_api(tmp_path, tags, releases)
    result = subprocess.run(
        ["bash", "-c", _publish_step("Find the draft")["run"]],
        env={**env, "VERSION": "1.9.1", "TARGET_SHA": TARGET},
        capture_output=True,
        text=True,
    )
    assert (result.returncode == 0) is (draft is not None), result.stdout + result.stderr
    if error:
        assert error in result.stdout
    else:
        assert (tmp_path / "output").read_text() == f"tag=v1.9.1\nid={draft}\n"


def test_publish_release_rejects_a_short_sha(tmp_path: Path) -> None:
    env = _fake_release_api(tmp_path, "", _release(7, True, TARGET))
    result = subprocess.run(
        ["bash", "-c", _publish_step("Find the draft")["run"]],
        env={**env, "VERSION": "1.9.1", "TARGET_SHA": TARGET[:12]},
        capture_output=True,
        text=True,
    )
    assert result.returncode != 0
    assert "40-character" in result.stdout


def test_preparation_and_publication_never_overlap_or_drop_a_request() -> None:
    for name in ("prepare-release.yml", "publish-release.yml"):
        assert _load_workflow(name)["concurrency"] == {"group": "release", "cancel-in-progress": False, "queue": "max"}


def _fake_release_writes(tmp_path: Path, fail_on: str = "") -> dict[str, str]:
    """Stand in for `gh`, recording each call and failing the one matching `fail_on`."""
    fake_bin = tmp_path / "bin"
    fake_bin.mkdir()
    gh = fake_bin / "gh"
    gh.write_text(
        f"""#!/bin/sh
printf '%s\\n' "$*" >> {tmp_path / "calls"}
case "$*" in
  *{fail_on or "never-match"}*) exit 1 ;;
  "release create"*) echo https://github.com/nottelabs/notte/releases/tag/untagged-9 ;;
  *-F\ draft=false*) echo https://github.com/nottelabs/notte/releases/tag/v1.9.1 ;;
esac
exit 0
"""
    )
    gh.chmod(0o755)
    (tmp_path / "calls").touch()
    summary = tmp_path / "summary"
    summary.touch()
    return {
        **os.environ,
        "PATH": f"{fake_bin}:{os.environ['PATH']}",
        "GITHUB_REPOSITORY": "nottelabs/notte",
        "GITHUB_STEP_SUMMARY": str(summary),
        "TAG": "v1.9.1",
    }


def _calls(tmp_path: Path) -> list[str]:
    return (tmp_path / "calls").read_text().splitlines()


@pytest.mark.parametrize(
    ("kept", "stale", "calls"),
    [
        ("", "", [f"release create v1.9.1 --draft --target {TARGET} --title v1.9.1 --generate-notes"]),
        (
            "",
            "1 3",
            [
                "api -X DELETE repos/nottelabs/notte/releases/1",
                "api -X DELETE repos/nottelabs/notte/releases/3",
                f"release create v1.9.1 --draft --target {TARGET} --title v1.9.1 --generate-notes",
            ],
        ),
        ("https://github.com/nottelabs/notte/releases/2", "1", ["api -X DELETE repos/nottelabs/notte/releases/1"]),
    ],
)
def test_prepare_release_deletes_only_stale_drafts_then_drafts_once(
    tmp_path: Path, kept: str, stale: str, calls: list[str]
) -> None:
    env = _fake_release_writes(tmp_path)
    result = subprocess.run(
        ["bash", "-c", _prepare_step("Draft the release")["run"]],
        env={**env, "TARGET": TARGET, "KEPT": kept, "STALE": stale},
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0, result.stdout + result.stderr
    assert _calls(tmp_path) == calls


def test_prepare_release_does_not_draft_after_a_failed_deletion(tmp_path: Path) -> None:
    env = _fake_release_writes(tmp_path, fail_on="releases/1")
    result = subprocess.run(
        ["bash", "-c", _prepare_step("Draft the release")["run"]],
        env={**env, "TARGET": TARGET, "KEPT": "", "STALE": "1 3"},
        capture_output=True,
        text=True,
    )
    assert result.returncode != 0
    assert _calls(tmp_path) == ["api -X DELETE repos/nottelabs/notte/releases/1"]


@pytest.mark.parametrize("fails", [False, True])
def test_publish_release_publishes_only_the_found_draft(tmp_path: Path, fails: bool) -> None:
    env = _fake_release_writes(tmp_path, fail_on="releases/7" if fails else "")
    result = subprocess.run(
        ["bash", "-c", _publish_step("Publish the draft")["run"]],
        env={**env, "ID": "7", "TARGET_SHA": TARGET},
        capture_output=True,
        text=True,
    )
    assert _calls(tmp_path) == ["api -X PATCH repos/nottelabs/notte/releases/7 -F draft=false --jq .html_url"]
    assert (result.returncode != 0) is fails, result.stdout + result.stderr
    assert ("Published v1.9.1" in (tmp_path / "summary").read_text()) is not fails
