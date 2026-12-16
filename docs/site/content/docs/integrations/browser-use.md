---
title: Browser Use
description: Run a Browser Use agent on a Notte cloud browser by passing the session's CDP URL to Browser Use.
type: guide
reviewed: 2026-12-08
readFirst:
  - control/cdp
related:
  - integrations
  - control/cdp
  - observability/live-view
  - stealth/proxies
---

[Browser Use](https://github.com/browser-use/browser-use) is an open-source Python library that lets an LLM drive a browser. It controls any browser it gets over the Chrome DevTools Protocol, so running it on Notte takes one change: pass the session's `cdp_url()` to Browser Use's `Browser`. The agent then runs on a Notte cloud browser with [proxies](/docs/stealth/proxies), [CAPTCHA solving](/docs/stealth/captcha-solving) and [recordings](/docs/observability/recordings), and your agent code stays the same.

## Before you begin

You need:

- A Notte API key in `NOTTE_API_KEY`, from the [API keys page](https://console.notte.cc/apikeys).
- An API key for the model that Browser Use drives. This page uses Anthropic, in `ANTHROPIC_API_KEY`.

Install the Notte SDK and Browser Use 1.0 or later. Browser Use is a Python library, so this guide is Python only.

```bash
pip install notte-sdk "browser-use>=1.0"
```

> [!NOTE]
> This page uses the Browser Use 1.0 API, which removed `BrowserProfile`. Pass `cdp_url` to `Browser` directly.

## Run an agent on a Notte session

Start a Notte session, hand its CDP URL to Browser Use, and run the agent. The `with` block stops the session when the agent finishes, even if it fails.

```python file=notte_browser_use.py
import asyncio

from browser_use import Agent, Browser, ChatAnthropic
from notte_sdk import NotteClient


async def main():
    client = NotteClient()

    with client.Session() as session:
        # Point Browser Use at the Notte cloud browser over CDP
        browser = Browser(cdp_url=session.cdp_url())

        agent = Agent(
            task="Go to https://example.com and tell me the page title.",
            llm=ChatAnthropic(model="claude-haiku-5-5"),
            browser=browser,
        )

        result = await agent.run(max_steps=5)
        print(result.final_result())

        await browser.stop()


asyncio.run(main())
```

Run it:

```bash
python notte_browser_use.py
```

Browser Use owns the page once it connects. Let it drive from there, and do not mix Notte page actions into the same run.

## Configure the browser

Set session options on `client.Session()`, as for any Notte session. For example, to exit from Germany, watch the agent live, and give it more time between steps:

```python
with client.Session(
    proxies="de",
    open_viewer=True,
    idle_timeout_minutes=10,
    max_duration_minutes=30,
) as session:
    browser = Browser(cdp_url=session.cdp_url())
```

An LLM can think for a while between two actions. If that pause is longer than `idle_timeout_minutes` (3 by default), the session closes, so raise it for long tasks. [Configuration](/docs/sessions/configuration) lists every option.

## Check that it worked

The program prints the agent's answer, `Example Domain`. With `open_viewer=True`, a browser tab shows the agent working in the [live view](/docs/observability/live-view). In [Sessions](https://console.notte.cc/sessions) in the Notte Console, the run shows as a closed session with its recording.

## Troubleshooting

### The session closes in the middle of the task

The agent paused longer than the idle timeout, or the task ran past `max_duration_minutes`. Raise both when you start the session. See [Session lifecycle](/docs/sessions/lifecycle#timeouts).

### `ImportError` for `BrowserProfile`

You use code written for Browser Use before 1.0. Pass `cdp_url` to `Browser` directly, as shown above.

### `socket hang up` or `ECONNRESET` when Browser Use connects

The CDP connection dropped before the browser answered. Run the program again, and see [CDP and Playwright](/docs/control/cdp#handle-dropped-connections) for a retry pattern.

### The agent is blocked by a CAPTCHA or bot check

Keep `solve_captchas` and proxies on (the defaults), and pick an exit country that matches the site. Watch the run in the live view to see which challenge appears. See [CAPTCHA solving](/docs/stealth/captcha-solving).
