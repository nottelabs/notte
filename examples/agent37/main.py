"""Run a browser agent in an Agent37 sandbox, put the sandbox to sleep, and run the agent again."""

import json
import os
import shlex
from base64 import b64encode
from pathlib import Path
from typing import Any

import requests

API = "https://api.agent37.com/v1/instances"
SANDBOX_API = "https://sandbox.agent37.app/v1/instances"  # Runs commands in a sandbox.


def call(method: str, url: str, body: dict[str, Any] | None = None) -> dict[str, Any]:
    key = os.environ["AGENT37_API_KEY"]
    headers = {"X-Agent37-Key": key} if url.startswith(SANDBOX_API) else {"Authorization": f"Bearer {key}"}
    response = requests.request(method, url, headers=headers, json=body, timeout=900)
    if not response.ok:
        raise RuntimeError(f"{method} {url} returned {response.status_code}: {response.text}")
    return response.json()


def run(sandbox_id: str, command: str, env: dict[str, str] | None = None) -> str:
    """Run a command in the sandbox, which wakes it if it sleeps, and return what it printed."""
    env = env or {}
    prefix = "".join(f"{name}={shlex.quote(value)} " for name, value in env.items())
    result = call("POST", f"{SANDBOX_API}/{sandbox_id}/exec", {"command": prefix + command})
    if result["exit_code"] != 0:
        error = result["stderr"] or result["stdout"]
        for value in env.values():
            error = error.replace(value, "***")
        raise RuntimeError(f"`{command}` exited with {result['exit_code']}: {error.strip()}")
    return result["stdout"]


def install_agent(sandbox_id: str) -> None:
    code = b64encode(Path(__file__).with_name("agent.py").read_bytes()).decode()
    run(sandbox_id, f"mkdir -p ~/agent && echo {code} | base64 -d > ~/agent/agent.py")
    run(sandbox_id, "pip install -q 'notte-sdk[playwright]>=1.9.7,<2'")


def run_agent(sandbox_id: str, env: dict[str, str]) -> dict[str, Any]:
    report = json.loads(run(sandbox_id, "python3 ~/agent/agent.py", env).splitlines()[-1])
    print(f"Run {report['run']}, new posts: {len(report['new'])}")
    return report


def main() -> None:
    # The Notte key goes with each run, so the example does not write it to the sandbox's disk.
    env = {"NOTTE_API_KEY": os.environ["NOTTE_API_KEY"]}
    if api_url := os.environ.get("NOTTE_API_URL"):
        env["NOTTE_API_URL"] = api_url

    # If this script dies, the sandbox sleeps after 15 idle minutes, and Agent37 deletes it one to two hours later.
    sandbox_id = call("POST", API, {"auto_sleep": True, "auto_delete_seconds": 3600})["id"]
    try:
        print(f"Created sandbox {sandbox_id}")
        install_agent(sandbox_id)
        run_agent(sandbox_id, env)
        call("POST", f"{API}/{sandbox_id}/sleep")
        print("The sandbox sleeps")
        # The next command wakes the sandbox. The agent finds its state file again.
        if run_agent(sandbox_id, env)["run"] != 2:
            raise RuntimeError("The agent lost its state")
    except BaseException:
        # Warn about a failed delete here, so that it does not hide the first error.
        try:
            call("DELETE", f"{API}/{sandbox_id}")
        except Exception as error:
            print(f"Warning: could not delete sandbox {sandbox_id}: {error}")
        raise
    call("DELETE", f"{API}/{sandbox_id}")
    print("Sandbox deleted")


if __name__ == "__main__":
    main()
