---
title: Your own code
description: Start a Notte session from Python or TypeScript, open a page with Playwright or the Notte session API, and stop the session.
type: get-started
reviewed: 2026-12-08
related:
  - sessions
  - control/cdp
  - control/ai-actions
  - get-started/migrate
---

Your code starts a session with the Notte SDK, drives its browser with Playwright over CDP or with Notte's own session actions, and stops the session when it is done. This page runs a first program both ways. To let a coding agent drive the browser for you, start with [Agent setup](/docs/get-started/agent-setup). To start from a ready-made workflow, browse the [templates](https://www.notte.cc/templates). Moving from another browser provider? See [Migrate to Notte](/docs/get-started/migrate).

## Before you begin

You need:

- A Notte account. Sign up at [console.notte.cc](https://console.notte.cc).
- An API key from [API keys](https://console.notte.cc/apikeys) in the Console, in the `NOTTE_API_KEY` environment variable:

```bash
export NOTTE_API_KEY=your_api_key_here
```

- Python 3.11 or later, or Node.js 20 or later.

Install the SDK and Playwright:

```bash tab=Python
pip install notte-sdk playwright
```

```bash tab=TypeScript
npm install notte-sdk playwright-core
```

The browser runs in Notte, so you do not run `playwright install`.

## Open a page with Playwright

This program starts a session, connects Playwright to its CDP URL, opens Google and saves a screenshot.

```python tab=Python file=first_program.py
import os

from notte_sdk import NotteClient
from playwright.sync_api import sync_playwright

client = NotteClient()

with client.Session(idle_timeout_minutes=2) as session:
    cdp_url = session.cdp_url()

    with sync_playwright() as p:
        browser = p.chromium.connect_over_cdp(cdp_url)
        try:
            page = browser.contexts[0].pages[0]
            page.goto("https://www.google.com")
            page.screenshot(path=os.environ.get("NOTTE_SCREENSHOT_PATH", "screenshot.png"))
        finally:
            browser.close()
```

```typescript tab=TypeScript file=first-program.mts
import { chromium } from 'playwright-core';
import { NotteClient } from 'notte-sdk';

const notte = new NotteClient();

await notte.Session({ idle_timeout_minutes: 2 }).use(async (session) => {
  const status = await session.status();
  const cdpUrl = status.cdp_url;

  if (!cdpUrl) {
    throw new Error('Session did not return a cdp_url');
  }

  const browser = await chromium.connectOverCDP(cdpUrl);

  try {
    const page = browser.contexts()[0].pages()[0];
    await page.goto('https://www.google.com');
    await page.screenshot({ path: process.env.NOTTE_SCREENSHOT_PATH || 'screenshot.png' });
  } finally {
    await browser.close();
  }
});
```

Run it:

```bash tab=Python
python first_program.py
```

```bash tab=TypeScript
npx tsx first-program.mts
```

A Notte session has one browser context with one page, so the program uses `contexts[0].pages[0]`. The `with` block in Python and `use()` in TypeScript stop the session when the block ends, even when a step fails, so Notte stops billing for it.

## Open a page with the session API

You can also drive the page without a CDP client. `execute()` runs one action through the API, and `scrape()` returns the page as Markdown.

```python tab=Python file=session_api.py
from notte_sdk import NotteClient

client = NotteClient()

with client.Session() as session:
    session.execute(type="goto", url="https://example.com")
    print(session.scrape())
```

```typescript tab=TypeScript file=session-api.mts
import { NotteClient } from "notte-sdk";

const client = new NotteClient();

await client.Session().use(async (session) => {
  await session.execute({ type: "goto", url: "https://example.com" });
  console.log(await session.scrape());
});
```

[Control interfaces](/docs/control) compares the two approaches, and [AI actions](/docs/control/ai-actions) adds natural-language steps on top of them.

## Stop the session yourself

When a `with` block or `use()` does not fit your code, start and stop the session explicitly. Stop it in a `finally` block.

```python tab=Python
from notte_sdk import NotteClient

client = NotteClient()

session = client.Session()
session.start()
try:
    session.execute(type="goto", url="https://example.com")
    print(session.session_id)
finally:
    session.stop()
```

```typescript tab=TypeScript
import { NotteClient } from "notte-sdk";

const client = new NotteClient();

const session = client.Session();
await session.start();
try {
  await session.execute({ type: "goto", url: "https://example.com" });
  console.log(session.getId());
} finally {
  await session.stop();
}
```

A session you forget to stop keeps running until its idle timeout, 3 minutes by default. [Session lifecycle](/docs/sessions/lifecycle) explains the timeouts.

## Check that it worked

The Playwright program saves `screenshot.png` in your working directory unless you set `NOTTE_SCREENSHOT_PATH`.

The session API program prints the page as Markdown, with the heading "Example Domain" and the page's paragraph.

Open [Sessions](https://console.notte.cc/sessions) in the Console. Each run shows as a closed session. Open it to watch the recording.

## Set up your coding agent

A coding agent writes better Notte code with the Notte skill loaded. Paste this prompt into Claude Code, Codex or Cursor:

```text
Read https://notte.cc/skill.md and follow its setup instructions.
```

The skill installs the CLI, signs in and teaches the agent to try a task in a live session before it writes code. [Agent setup](/docs/get-started/agent-setup) explains each step.

## Troubleshooting

### `401` or an authentication error when the session starts

The SDK did not find a valid key. Check that `NOTTE_API_KEY` is set in the shell that runs the program, or pass it as `NotteClient(api_key=...)` in Python or `new NotteClient({ apiKey })` in TypeScript.

### `socket hang up` or `ECONNRESET` when Playwright connects

The connection dropped before the browser answered. Connect again once after a short delay. [CDP and Playwright](/docs/control/cdp#handle-dropped-connections) has a helper that does this.
