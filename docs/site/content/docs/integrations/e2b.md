---
title: E2B
description: Test apps running in E2B sandboxes with a Notte cloud browser, from your code or from an agent inside the sandbox.
type: guide
reviewed: 2026-12-08
related:
  - integrations/daytona
  - integrations/boat
  - integrations/boxd
  - cli
---

[E2B](https://e2b.dev) runs code in isolated cloud sandboxes. Pair it with Notte when an agent builds or runs an app in a sandbox and needs a real browser to check the result. The browser runs on Notte, so the sandbox installs no Chromium. The [runnable Python example](https://github.com/nottelabs/notte/tree/main/examples/e2b) has the full flow.

## Before you begin

You need Python 3.11 or later, an [E2B API key](https://e2b.dev/dashboard?tab=keys), and a Notte API key in `NOTTE_API_KEY`, from the [API keys page](https://console.notte.cc/apikeys). Install the SDKs:

```bash
pip install e2b "notte-sdk[playwright]" python-dotenv
```

## Open a sandbox app from your code

Serve the app from the sandbox, then open its public URL with a Notte session. `session.page` is a Playwright page connected to the Notte browser over CDP.

```python file=notte_e2b.py
from e2b import Sandbox
from notte_sdk import NotteClient

notte = NotteClient()
sandbox = Sandbox.create(timeout=300)
try:
    sandbox.files.write("/home/user/app/index.html", "<h1>Hello from E2B</h1>")
    sandbox.commands.run("python3 -m http.server 8000", cwd="/home/user/app", background=True)
    # Wait until the server accepts connections.
    sandbox.commands.run("for i in $(seq 1 50); do curl -sf localhost:8000 > /dev/null && exit 0; sleep 0.2; done; exit 1")
    url = f"https://{sandbox.get_host(8000)}"

    with notte.Session() as session:
        page = session.page
        page.goto(url)
        print(page.locator("h1").inner_text())
finally:
    sandbox.kill()
```

## Drive the browser from inside the sandbox

Agents running in the sandbox can use the [Notte CLI](/docs/cli). Install it and the Notte skills. Coding agents such as Claude Code and Codex pick up the skills from `~/.agents/skills`.

```bash
curl -fsSL https://notte.cc/install-cli.sh | sh
notte skill add --yes
```

Pass `NOTTE_API_KEY` to the sandbox commands, then drive the browser:

```bash
notte sessions start
notte page goto https://8000-<sandbox-id>.e2b.app
notte page fill '#title' 'Ship the E2B example'
notte page click 'button[type=submit]'
notte page scrape --only-main-content
notte sessions stop
```

The full example stops the CLI session even when a command fails, and kills the sandbox at the end. Its tests cover the sandbox commands and cleanup offline, and the full flow against real E2B and Notte.

## Check that it worked

The Python program prints `Hello from E2B`, the heading the Notte browser read from the sandbox app. The session shows in [Sessions](https://console.notte.cc/sessions) in the Notte Console, and the sandbox is killed.
