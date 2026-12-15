---
title: External providers
description: Run browser tools from other vendors on a Notte session over CDP, and move logins and code from another browser provider to Notte.
type: guide
reviewed: 2026-12-08
readFirst:
  - control/cdp
related:
  - get-started/migrate
  - logins/profiles
  - integrations/browser-use
  - integrations/stagehand
---

Notte sessions work with browser tools from other vendors. Any library that drives a browser over the Chrome DevTools Protocol (CDP), such as Browser Use, Stagehand, Playwright or Puppeteer, can drive a Notte session through its `cdp_url()`. The tool keeps working as before, and the session gets Notte's proxies, CAPTCHA solving and recordings. If you are moving from another browser provider, the [migration skill](/docs/get-started/migrate) moves your code, and a [profile](/docs/logins/profiles#import-state-from-another-browser) carries your logins over.

## Before you begin

Put your API key in `NOTTE_API_KEY`, and install the Notte SDK with the tool you use. For the example below:

```bash
pip install notte-sdk "browser-use>=1.0"
```

## Drive a Notte session from another tool

Start a Notte session and pass its CDP URL to the tool. This example points a [Browser Use](/docs/integrations/browser-use) agent at the session. Set `ANTHROPIC_API_KEY` for the model it uses.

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

The same pattern works for [Stagehand](/docs/integrations/stagehand), [Playwright](/docs/control/cdp) and [Puppeteer](/docs/control/puppeteer). When a tool only accepts a WebSocket URL, use the [single connect URL](/docs/control/cdp#connect-with-a-single-url): connecting starts a session and disconnecting stops it.

## Bring logins from another provider

Export the browser state from a session on your previous provider with Playwright's `storage_state()`, for example from a Browserbase Context or a Kernel profile, and import it into a Notte profile with `profiles.state_set()`. [Import state from another browser](/docs/logins/profiles#import-state-from-another-browser) has the full example.

## Move your code from another provider

The migration skill supports Browserbase + Stagehand, Kernel, Anchor Browser, Browser Use Cloud, Steel, Hyperbrowser and Skyvern. Some Notte defaults differ from other providers, such as residential proxies and ad blocking being on. [Migrate to Notte](/docs/get-started/migrate#check-the-defaults-that-differ) lists them. Notte does not offer region selection, Chrome extensions, or a remote WebDriver URL for Selenium.

## Check that it worked

The Browser Use example prints the page title, `Example Domain`. In [Sessions](https://console.notte.cc/sessions) in the Console, the run shows as a session with its recording.

## Troubleshooting

### The tool launches a local browser instead

The tool did not receive the CDP URL. Pass `session.cdp_url()` in the option the tool uses for a remote browser, such as `cdp_url` for Browser Use.

### The session closes while the tool is idle

An open CDP connection with no traffic does not count as activity. Raise `idle_timeout_minutes` when you start the session. See [Session lifecycle](/docs/sessions/lifecycle#timeouts).
