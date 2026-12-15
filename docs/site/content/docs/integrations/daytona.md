---
title: Daytona
description: Test apps running in Daytona sandboxes with a Notte cloud browser, from your code or from an agent inside the sandbox.
type: guide
reviewed: 2026-12-08
related:
  - integrations/e2b
  - integrations/boat
  - integrations/boxd
  - sessions/configuration
---

[Daytona](https://www.daytona.io) runs agent code in sandboxes that start and resume in about a second. Pair it with Notte when an agent builds or runs an app in a sandbox and needs a real browser to check the result. The browser runs on Notte, so the sandbox's memory stays free for the agent's code. The [runnable Python example](https://github.com/nottelabs/notte/tree/main/examples/daytona) has the full flow.

## Before you begin

You need Python 3.11 or later, a [Daytona API key](https://app.daytona.io/dashboard/keys), and a Notte API key in `NOTTE_API_KEY`, from the [API keys page](https://console.notte.cc/apikeys). Install the SDKs:

```bash
pip install daytona "notte-sdk[playwright]" python-dotenv
```

## Open a sandbox app from your code

Serve the app from the sandbox and create a signed preview URL for its port. The URL carries its own token, so the browser needs no auth header. Daytona shows browsers a warning page on a preview URL's first load. The `X-Daytona-Skip-Preview-Warning` header, set on the session with `extra_http_headers`, skips it. `session.page` is a Playwright page connected to the Notte browser over CDP.

```python file=notte_daytona.py
from daytona import Daytona, SessionExecuteRequest
from notte_sdk import NotteClient

notte = NotteClient()
daytona = Daytona()
sandbox = daytona.create()
try:
    sandbox.fs.upload_file(b"<h1>Hello from Daytona</h1>", "/home/daytona/app/index.html")
    sandbox.process.create_session("app")
    sandbox.process.execute_session_command(
        "app", SessionExecuteRequest(command="cd /home/daytona/app && python3 -m http.server 3000", run_async=True)
    )
    # Wait until the server accepts connections.
    sandbox.process.exec("bash -c 'for i in $(seq 1 50); do curl -sf localhost:3000 > /dev/null && exit 0; sleep 0.2; done; exit 1'")
    url = sandbox.create_signed_preview_url(3000, expires_in_seconds=3600).url

    with notte.Session(extra_http_headers={"X-Daytona-Skip-Preview-Warning": "true"}) as session:
        page = session.page
        page.goto(url)
        print(page.locator("h1").inner_text())
finally:
    daytona.delete(sandbox)
```

## Drive the browser from inside the sandbox

Agents running in the sandbox can use the [Notte CLI](/docs/cli). Install it and the Notte skills. Coding agents such as Claude Code and Codex pick up the skills from `~/.agents/skills`.

```bash
curl -fsSL https://notte.cc/install-cli.sh | sh
notte skill add --yes
```

Pass `NOTTE_API_KEY` to the sandbox commands, then drive the browser. Replace the example URL with the one `create_signed_preview_url` returns:

```bash
notte sessions start --extra-http-headers '{"X-Daytona-Skip-Preview-Warning": "true"}'
notte page goto https://3000-<token>.daytonaproxy01.net
notte page fill '#title' 'Ship the Daytona example'
notte page click 'button[type=submit]'
notte page scrape --only-main-content
notte sessions stop
```

The full example stops the CLI session even when a command fails, and deletes the sandbox at the end. Its tests cover the sandbox commands and cleanup offline, and the full flow against real Daytona and Notte.

## Check that it worked

The Python program prints `Hello from Daytona`, the heading the Notte browser read from the sandbox app. The session shows in [Sessions](https://console.notte.cc/sessions) in the Notte Console, and the sandbox is deleted.

## Troubleshooting

### The browser sees a Daytona warning page instead of the app

The session started without the skip header. Pass `extra_http_headers={"X-Daytona-Skip-Preview-Warning": "true"}` to `Session()`, or `--extra-http-headers` to `notte sessions start`.
