---
title: Hermes Agent
description: Run Hermes Agent's browser tools on a Notte cloud browser by connecting it to a session's CDP URL.
type: guide
reviewed: 2026-12-08
readFirst:
  - control/cdp
related:
  - integrations
  - integrations/openclaw
  - control/cdp
  - logins/profiles
---

[Hermes Agent](https://hermes-agent.nousresearch.com) is an open-source agent from Nous Research. Its browser tools navigate sites, interact with page elements, fill forms and extract information. Connect Hermes to a Notte browser over the Chrome DevTools Protocol (CDP) and those tools run on a cloud browser instead of a local Chrome. Hermes keeps its own accessibility-tree browser tooling: only the browser endpoint changes. You get [proxies](/docs/stealth/proxies), [CAPTCHA solving](/docs/stealth/captcha-solving), the [live view](/docs/observability/live-view), and one isolated session per task, user or worker.

## Before you begin

You need:

- A Notte API key in `NOTTE_API_KEY`, from the [API keys page](https://console.notte.cc/apikeys).
- Hermes Agent, installed with its [quickstart](https://hermes-agent.nousresearch.com/docs/getting-started/quickstart).
- Python 3.11 or later with the Notte SDK:

```bash
pip install notte-sdk
```

## Start a Notte browser

Write a small launcher that starts a Notte session and prints its CDP URL:

```python file=notte_hermes.py
from notte_sdk import NotteClient

client = NotteClient()
session = client.Session(
    proxies=True,
    solve_captchas=True,
    open_viewer=True,
)
session.start()

print(session.cdp_url())
input("Press Enter when you are finished with Hermes... ")
session.stop()
```

Run it in its own terminal, and keep it running for the whole Hermes task:

```bash
python notte_hermes.py
```

The script prints a `ws://` or `wss://` CDP URL, and opens the live view so you can watch the browser while Hermes works.

> [!WARNING]
> The CDP URL works like a credential: whoever has it controls the browser session. Do not commit it or paste it into chat, logs or tickets.

## Attach Hermes to the browser

In Hermes, run `/browser connect` with the CDP URL the launcher printed:

```text
/browser connect wss://...your-notte-session-cdp-url...
```

Then ask Hermes for a browser task as usual:

```text
Find the latest three posts on the Notte blog and summarize them.
```

Hermes keeps the browser attached for the current task. The launcher owns the session and stops it when you press Enter.

## Run Hermes in production

For long-running or concurrent deployments, start and stop a Notte session in the worker that handles each task. Pass that session's CDP URL to Hermes, keep the session open while the task runs, and stop it in a `finally` block. Each task gets its own cookies and browser state, and sessions are cleaned up when a task fails.

When a task needs to stay signed in, start the session with a [vault](/docs/logins/vaults) or a [profile](/docs/logins/profiles). Do not put website credentials in the Hermes configuration or in task prompts.

## Check that it worked

Hermes reports that the remote browser is attached, and the live view shows it working on the page. In [Sessions](https://console.notte.cc/sessions) in the Notte Console, the session is active until you press Enter in the launcher.

## Troubleshooting

### Hermes cannot connect

The CDP URL must come from the launcher that is still running. Check that its session has not timed out or been stopped, and start the launcher again if it has.

### Hermes opens a local browser instead

Run `/browser connect` again before you start the task, and check that Hermes reports the remote browser as attached.

### A site blocks the task

Start the Notte session with `proxies=True` and, where it fits, `solve_captchas=True`, as the launcher above does.

### The browser closes too early

Keep the launcher process running until the Hermes task has finished.
