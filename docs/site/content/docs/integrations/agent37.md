---
title: Agent37
description: Run a browser agent in an Agent37 sandbox that keeps its files between runs, with the browser on Notte.
type: guide
reviewed: 2026-12-29
related:
  - integrations/boxd
  - integrations/e2b
  - sessions/configuration
  - cli
---

[Agent37](https://www.agent37.com) runs agents in persistent Linux sandboxes. A sandbox can sleep between runs, and its files stay on its disk. Pair it with Notte when an agent browses on a schedule and must remember what it saw. The agent and its files live in the sandbox, and the browser runs on Notte with [stealth](/docs/stealth), [residential proxies](/docs/stealth/proxies) and [CAPTCHA solving](/docs/stealth/captcha-solving) available. The [runnable Python example](https://github.com/nottelabs/notte/tree/main/examples/agent37) has tests and stricter error handling.

## Before you begin

You need Python 3.11 or later, an [Agent37 API key](https://www.agent37.com/dashboard/cloud/api-keys) in `AGENT37_API_KEY`, and a Notte API key in `NOTTE_API_KEY`, from the [API keys page](https://console.notte.cc/apikeys). Your computer only needs `requests`. The program installs the Notte SDK in the sandbox.

```bash
pip install requests
```

## Write the agent

Save this file as `agent.py`. It opens the Notte blog in a Notte browser and reports the posts that are new since its last run. It keeps the titles it has seen in `state.json`, next to the script. Replace the page and the selector with your own.

```python file=agent.py
"""Report the Notte blog posts that are new since the last run.

This file runs inside the Agent37 sandbox. The browser runs at Notte.
"""

import json
from pathlib import Path

from notte_sdk import NotteClient

STATE = Path(__file__).with_name("state.json")

state = json.loads(STATE.read_text()) if STATE.exists() else {"runs": 0, "seen": []}

with NotteClient().Session() as session:
    # session.page is a Playwright page connected to the Notte browser over CDP.
    page = session.page
    page.goto("https://www.notte.cc/blog")
    titles = page.locator("a[href^='/blog/'] h3").all_inner_texts()
if not titles:
    raise SystemExit("The browser found no posts")

new = [title for title in titles if title not in state["seen"]]
state = {"runs": state["runs"] + 1, "seen": state["seen"] + new}
STATE.write_text(json.dumps(state))
print(json.dumps({"run": state["runs"], "new": new}))
```

## Run the agent in a sandbox

Save this program next to `agent.py` and run it. It copies the agent into a new sandbox and runs it. It then puts the sandbox to sleep and runs the agent again. The second command wakes the sandbox.

```python file=run_agent.py
import os
from base64 import b64encode
from pathlib import Path
from shlex import quote

import requests

API = "https://api.agent37.com/v1/instances"
KEY = os.environ["AGENT37_API_KEY"]


def api(method, path="", body=None):
    response = requests.request(method, API + path, headers={"Authorization": f"Bearer {KEY}"}, json=body, timeout=120)
    response.raise_for_status()
    return response.json()


def run(sandbox_id, command):
    # Commands go to the sandbox host, with the key in its own header.
    url = f"https://sandbox.agent37.app/v1/instances/{sandbox_id}/exec"
    response = requests.request("POST", url, headers={"X-Agent37-Key": KEY}, json={"command": command}, timeout=900)
    response.raise_for_status()
    result = response.json()
    if result["exit_code"] != 0:
        raise RuntimeError(result["stderr"] or result["stdout"])
    return result["stdout"]


# The Notte key goes with each run, so this program does not write it to the sandbox's disk.
names = [name for name in ("NOTTE_API_KEY", "NOTTE_API_URL") if os.environ.get(name)]
env = " ".join(f"{name}={quote(os.environ[name])}" for name in names)

if __name__ == "__main__":
    code = b64encode(Path("agent.py").read_bytes()).decode()
    sandbox_id = api("POST", body={"auto_sleep": True, "auto_delete_seconds": 3600})["id"]
    try:
        run(sandbox_id, f"mkdir -p ~/agent && echo {code} | base64 -d > ~/agent/agent.py")
        run(sandbox_id, "pip install -q 'notte-sdk[playwright]'")
        print(run(sandbox_id, f"{env} python3 ~/agent/agent.py"), end="")
        api("POST", f"/{sandbox_id}/sleep")
        print(run(sandbox_id, f"{env} python3 ~/agent/agent.py"), end="")
    finally:
        api("DELETE", f"/{sandbox_id}")
```

The agent's process can read the Notte key. If the program dies before the delete, `auto_sleep` puts the sandbox to sleep after 15 idle minutes, and `auto_delete_seconds` deletes it one to two hours later.

## Keep the agent for later

Deleting the sandbox deletes its files. To keep the agent, create the sandbox without `auto_delete_seconds`, do not delete it, and store its id. A cron job or your backend can then run it with that id:

```python
from run_agent import env, run

print(run("your-sandbox-id", f"{env} python3 ~/agent/agent.py"), end="")
```

Start one run at a time, because two runs at once would overwrite each other's `state.json`. Each command wakes the sandbox, and `auto_sleep` puts it back to sleep after 15 idle minutes.

## Check that it worked

The program prints one line of JSON for each run. The second line has `"run": 2` and lists only posts that the first run did not see, so `new` is often empty. Both browsers show in [Sessions](https://console.notte.cc/sessions) in the Notte Console.
