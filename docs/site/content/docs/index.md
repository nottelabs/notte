---
title: Notte Developer Docs
description: Give agents cloud browsers, manage logins and proxies, and deploy web automations as self-healing functions.
type: overview
reviewed: 2026-12-12
---

We give agents the world’s best browsers to get work done on the web.

With Notte, your agent can [control a browser](/docs/control), [manage logins](/docs/logins/browser-state) and [route traffic through proxies](/docs/stealth/proxies). Turn repeatable tasks into fast, self-healing [functions](/docs/functions) you can run in production.

## Start in one step

```text tab="Coding agent"
Read https://notte.cc/skill.md and follow its setup instructions.
```

```text tab=MCP
https://api.notte.cc/mcp
```

```python tab=Python
from notte_sdk import NotteClient

with NotteClient().Session() as session:
    session.execute(type="goto", url="https://example.com")
    print(session.scrape())
```

```typescript tab=TypeScript
import { NotteClient } from "notte-sdk";

await new NotteClient().Session().use(async (session) => {
  await session.execute({ type: "goto", url: "https://example.com" });
  console.log(await session.scrape());
});
```

- **Coding agent** Paste this into Claude Code, Codex or Cursor, then approve the sign-in link. [Setup guide](/docs/get-started/agent-setup)
- **MCP** Add this URL as a remote server in your client, then sign in to Notte. [Connect your client](/docs/mcp#connect-your-client)
- **Python** Run `pip install notte-sdk` and set `NOTTE_API_KEY` to your [API key](https://console.notte.cc/apikeys). The script prints the page as Markdown and closes the session. [Python quickstart](/docs/get-started/code)
- **TypeScript** Run `npm install notte-sdk` and set `NOTTE_API_KEY` to your [API key](https://console.notte.cc/apikeys). The script prints the page as Markdown and closes the session. [TypeScript quickstart](/docs/get-started/code)

## Choose how to control a browser

- [**Playwright** Connect an existing script over CDP.](/docs/control/cdp)
- [**Puppeteer** Attach to a remote Chromium browser.](/docs/control/puppeteer)
- [**Browser controls** Click, type and upload files by selector.](/docs/control/browser-controls)
- [**AI actions** Describe a step in plain language.](/docs/control/ai-actions)
- [**Integrations** Use Browser Use, Stagehand and more.](/docs/integrations)
- [**CLI** Run browser commands in a terminal.](/docs/cli)
- [**MCP server** Give a chat assistant browser tools.](/docs/mcp)
- [**Data APIs** Extract data from a URL in one call.](/docs/data)

## Embed browsers in your app

- [**Add a live browser** Show a session inside your app with an iframe.](/docs/embed)
- [**Viewer modes** Choose input controls and optional steps.](/docs/embed/modes)
- [**Viewports and sizing** Fit a desktop or mobile browser to your app.](/docs/embed/viewports)
- [**Personal agents** Let users take over to sign in, then resume the task.](/docs/embed/personal-agents)

## Popular guides

- [**Stay signed in** Reuse a profile across sessions.](/docs/logins/profiles)
- [**Watch a session live** Follow your agent as it works.](/docs/observability/live-view)
- [**Download files** Retrieve invoices, PDFs and exports.](/docs/sessions/files)
- [**Replay a session** Find out where a run failed.](/docs/observability/recordings)
- [**Deploy a function** Turn a script into an API endpoint.](/docs/functions/deploy)
- [**Schedule a run** Automate a recurring task.](/docs/functions/schedules)

## Get help

- [**Troubleshooting** Find a fix by symptom or error.](/docs/troubleshooting)
- [**FAQ** Check billing and session limits.](/docs/faq)
- [**Email support** Share your session ID with us.](mailto:support@notte.cc)
