import contextlib
import io
import json
import os
import re
import subprocess
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import main as demo

LIVE = bool(os.environ.get("AGENT37_API_KEY") and os.environ.get("NOTTE_API_KEY"))
KEYS = {"AGENT37_API_KEY": "a37-test-only", "NOTTE_API_KEY": "notte-test-only"}  # pragma: allowlist secret
DOCS_PAGE = Path(__file__).resolve().parents[2] / "docs/site/content/docs/integrations/agent37.md"

# Stands in for notte-sdk in the fake sandbox. Each session shows the next list of titles in ~/pages.json.
FAKE_NOTTE = """
import json, os
from contextlib import nullcontext
from pathlib import Path
from types import SimpleNamespace

class NotteClient:
    def Session(self):
        home = Path.home()
        (home / "notte_env.json").write_text(json.dumps({k: v for k, v in os.environ.items() if k[:6] == "NOTTE_"}))
        first, *rest = json.loads((home / "pages.json").read_text())
        (home / "pages.json").write_text(json.dumps(rest))
        posts = SimpleNamespace(all_inner_texts=lambda: first)
        page = SimpleNamespace(goto=lambda url: None, locator=lambda selector: posts)
        return nullcontext(SimpleNamespace(page=page))
"""


class FakeAgent37:
    """Answers the Agent37 API. It runs sandbox commands in a local shell with its own home directory."""

    def __init__(self, home, pages, failing=(), lose_state=False):
        self.home, self.failing, self.lose_state = Path(home), failing, lose_state
        self.calls, self.commands = [], []
        (self.home / "bin").mkdir()
        (self.home / "bin/pip").write_text("#!/bin/sh\n")
        (self.home / "bin/pip").chmod(0o755)
        (self.home / "bin/notte_sdk.py").write_text(FAKE_NOTTE)
        (self.home / "pages.json").write_text(json.dumps(pages))

    def request(self, method, url, headers, json=None, timeout=None):
        sandbox_api = url.startswith("https://sandbox.agent37.app/v1/instances/sb1/")
        key = KEYS["AGENT37_API_KEY"]
        assert headers == ({"X-Agent37-Key": key} if sandbox_api else {"Authorization": f"Bearer {key}"})
        action = "create" if method == "POST" and url == demo.API else url.rsplit("/", 1)[1]
        action = "delete" if method == "DELETE" else action
        self.calls.append((action, json) if action == "create" else action)
        if action in self.failing:
            return self.response(500, {"error": f"{action} failed"})
        if action == "sleep" and self.lose_state:
            (self.home / "agent/state.json").unlink()
        return self.response(200, self.exec(json["command"]) if action == "exec" else {"id": "sb1"})

    def response(self, status, body):
        ok = status < 400

        def raise_for_status():
            if not ok:
                raise RuntimeError(f"{status} {body}")

        return SimpleNamespace(
            ok=ok, status_code=status, text=str(body), json=lambda: body, raise_for_status=raise_for_status
        )

    def exec(self, command):
        self.commands.append(command)
        path = f"{self.home / 'bin'}:{os.environ['PATH']}"
        env = {"HOME": str(self.home), "PATH": path, "PYTHONPATH": str(self.home / "bin")}
        done = subprocess.run(["sh", "-c", command], env=env, capture_output=True, text=True)
        return {"exit_code": done.returncode, "stdout": done.stdout, "stderr": done.stderr, "truncated": False}


class OfflineTests(unittest.TestCase):
    def sandbox(self, pages=(["a", "b"], ["c", "a"]), **options):
        home = tempfile.TemporaryDirectory()
        self.addCleanup(home.cleanup)
        return FakeAgent37(home.name, list(pages), **options)

    def run_main(self, sandbox, program=demo.main, **env):
        output = io.StringIO()
        clean = {name: value for name, value in os.environ.items() if not name.startswith("NOTTE_")}
        with (
            patch.dict(os.environ, {**clean, **KEYS, **env}, clear=True),
            patch("requests.request", sandbox.request),
            contextlib.redirect_stdout(output),
        ):
            try:
                program()
            finally:
                self.output = output.getvalue()

    def test_second_run_reports_only_new_posts_after_sleep(self):
        sandbox = self.sandbox()
        self.run_main(sandbox)
        create = ("create", {"auto_sleep": True, "auto_delete_seconds": 3600})
        self.assertEqual(sandbox.calls, [create, "exec", "exec", "exec", "sleep", "exec", "delete"])
        self.assertIn("Run 1, new posts: 2\n", self.output)
        self.assertIn("Run 2, new posts: 1\n", self.output)
        state = json.loads((sandbox.home / "agent/state.json").read_text())
        self.assertEqual(state, {"runs": 2, "seen": ["a", "b", "c"]})

    def test_notte_settings_go_with_the_run_and_not_to_the_disk(self):
        sandbox = self.sandbox()
        self.run_main(sandbox, NOTTE_API_URL="https://example.test")
        seen = sandbox.home / "notte_env.json"
        expected = {"NOTTE_API_KEY": KEYS["NOTTE_API_KEY"], "NOTTE_API_URL": "https://example.test"}
        self.assertEqual(json.loads(seen.read_text()), expected)
        for file in (sandbox.home / "agent").iterdir():
            self.assertNotIn(KEYS["NOTTE_API_KEY"], file.read_text())

    def test_lost_state_fails_and_deletes_the_sandbox(self):
        sandbox = self.sandbox(lose_state=True)
        with self.assertRaisesRegex(RuntimeError, "lost its state"):
            self.run_main(sandbox)
        self.assertEqual(sandbox.calls[-1], "delete")

    def test_empty_page_fails_and_deletes_the_sandbox(self):
        sandbox = self.sandbox(pages=[[]])
        with self.assertRaisesRegex(RuntimeError, "found no posts"):
            self.run_main(sandbox)
        self.assertEqual(sandbox.calls[-1], "delete")
        self.assertFalse((sandbox.home / "agent/state.json").exists())

    def test_command_error_does_not_show_the_key(self):
        sandbox = self.sandbox()
        with self.assertRaises(RuntimeError) as caught:
            self.run_main(sandbox, lambda: demo.run("sb1", "sh -c 'echo bad key $K >&2; exit 1'", {"K": "s3cret"}))
        self.assertIn("bad key ***", str(caught.exception))
        self.assertNotIn("s3cret", str(caught.exception))

    def test_failed_delete_is_an_error(self):
        with self.assertRaisesRegex(RuntimeError, "delete failed"):
            self.run_main(self.sandbox(failing={"delete"}))

    def test_failed_delete_does_not_hide_the_first_error(self):
        with self.assertRaisesRegex(RuntimeError, "sleep failed"):
            self.run_main(self.sandbox(failing={"sleep", "delete"}))
        self.assertIn("Warning: could not delete sandbox sb1", self.output)

    @unittest.skipUnless(DOCS_PAGE.exists(), "needs the docs page from the repository")
    def test_docs_page_program_runs(self):
        agent, program = re.findall(r"```python file=\S+\n(.*?)```", DOCS_PAGE.read_text(), re.S)
        self.assertEqual(agent.strip(), Path(__file__).with_name("agent.py").read_text().strip())
        sandbox = self.sandbox()
        previous = os.getcwd()
        self.addCleanup(os.chdir, previous)
        os.chdir(Path(__file__).parent)  # The page's program reads agent.py from the working directory.
        self.run_main(sandbox, lambda: exec(compile(program, str(DOCS_PAGE), "exec"), {"__name__": "__main__"}))
        reports = [json.loads(line) for line in self.output.splitlines()]
        self.assertEqual(reports, [{"run": 1, "new": ["a", "b"]}, {"run": 2, "new": ["c"]}])
        self.assertEqual(sandbox.calls[-1], "delete")


@unittest.skipUnless(LIVE, "set AGENT37_API_KEY and NOTTE_API_KEY to run the live test")
class LiveTests(unittest.TestCase):
    def test_agent_keeps_its_state_and_the_sandbox_is_deleted(self):
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            demo.main()
        created = re.search(r"Created sandbox (\S+)", output.getvalue())
        assert created
        with self.assertRaisesRegex(RuntimeError, "returned 404"):
            demo.call("GET", f"{demo.API}/{created[1]}")


if __name__ == "__main__":
    unittest.main()
