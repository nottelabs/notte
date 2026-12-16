---
title: CDP and Playwright
description: Connect Playwright or Puppeteer to a Notte session over the Chrome DevTools Protocol and drive the cloud browser with their full API.
type: guide
reviewed: 2026-12-08
readFirst:
  - control
related:
  - control/puppeteer
  - control/playwright-vs-notte
  - sessions/configuration
  - sessions/lifecycle
---

Every Notte session exposes a Chrome DevTools Protocol (CDP) URL. Playwright, Puppeteer and other CDP clients connect to it as they would to a local Chrome, and keep their whole API: locators, request interception, events, screenshots and PDFs. Notte still provides the proxies, CAPTCHA solving, recording and session limits. [Control interfaces](/docs/control) compares CDP with Notte's own session actions.

A session response carries these URLs:

| URL | Purpose | Client |
| - | - | - |
| `cdp_url` | Controls the live browser over CDP. | Playwright `connect_over_cdp()` / `connectOverCDP()`, or Puppeteer |
| `playwright_url` | Controls the live browser over the Playwright protocol, when the server supports it. | Playwright `chromium.connect()` |
| `viewer_url` | Opens the [live viewer](/docs/observability/live-view). What you can do in it depends on the link's permissions. | Your web browser |
| Replay `mp4_url` | Plays the [recording](/docs/observability/recordings) after the session. It does not control a browser. | A video player |

`playwright_url` is optional: it defaults to `None` in Python and can be absent or `null` in a server response. The field prepares the SDK for servers that offer Playwright-protocol access; it does not turn that endpoint on. When your server supplies one, use the Playwright client version that server supports. With CDP, Playwright runs its action logic on your machine and exchanges commands with the remote browser. With the Playwright protocol, that logic runs beside the browser, which can save network round trips for clicks and fills, depending on your latency and workload. The examples on this page, and `session.page`, use CDP.

## Before you begin

Put your API key in `NOTTE_API_KEY`. Then install the Notte SDK with Playwright, or with Puppeteer in Node.js:

```bash tab=Python
pip install notte-sdk playwright
```

```bash tab=TypeScript
npm install notte-sdk playwright-core
# or, for Puppeteer
npm install notte-sdk puppeteer-core
```

Use `playwright-core` and `puppeteer-core`: they connect to a remote browser and do not download one.

## Connect Playwright

Start a session, read its CDP URL and connect. A Notte session runs one browser context with one page, so use `contexts[0].pages[0]`.

```python tab=Python file=playwright_cdp.py
from notte_sdk import NotteClient
from playwright.sync_api import sync_playwright

client = NotteClient()

with client.Session() as session:
    cdp_url = session.cdp_url()
    with sync_playwright() as p:
        browser = p.chromium.connect_over_cdp(cdp_url)
        try:
            page = browser.contexts[0].pages[0]
            page.goto("https://example.com")
            print(page.title())
            page.screenshot(path="screenshot.png")
        finally:
            browser.close()
```

```typescript tab=TypeScript file=playwright-cdp.mts
import { NotteClient } from "notte-sdk";
import { chromium } from "playwright-core";

const client = new NotteClient();

await client.Session().use(async (session) => {
  const browser = await chromium.connectOverCDP(await session.cdpUrl());
  try {
    const page = browser.contexts()[0].pages()[0];
    await page.goto("https://example.com");
    console.log(await page.title());
    await page.screenshot({ path: "screenshot.png" });
  } finally {
    await browser.close();
  }
});
```

Closing the Playwright browser disconnects your client. Leaving the `with` block or `use()` stops the session. These are separate steps.

In Python, `session.page` gives you a Playwright page that is already connected, so you can skip `connect_over_cdp`. In TypeScript, `await session.page()` does the same. Prefer `session.page` for simple automation, and connect Playwright yourself when you need interception or events.

`NotteClient` gives a sync Playwright page. For async Playwright, use `AsyncNotteClient` with `async with client.Session()` and `await session.page`:

```python file=playwright_async.py
import asyncio

from notte_sdk import AsyncNotteClient


async def main():
    async with AsyncNotteClient() as client:
        async with client.Session() as session:
            page = await session.page
            await page.goto("https://example.com")
            print(f"Title: {await page.title()}")
            await page.screenshot(path="screenshot.png")


asyncio.run(main())
```

You can use Notte's own actions and Playwright on the same session at the same time. Here Playwright waits for an API response that a click triggers:

```python file=both_apis.py
from notte_sdk import NotteClient
from playwright.sync_api import sync_playwright

client = NotteClient()

with client.Session() as session:
    session.page.goto("https://example.com")

    with sync_playwright() as p:
        browser = p.chromium.connect_over_cdp(session.cdp_url())
        page = browser.contexts[0].pages[0]
        page.route("**/*.{png,jpg,jpeg}", lambda route: route.abort())
        page.goto("https://example.com/gallery")

        with page.expect_response("**/api/data") as response_info:
            page.click("button#load-data")
        print(f"API Response: {response_info.value.status}")
```

[Playwright vs Notte actions](/docs/control/playwright-vs-notte) compares the two approaches.

## Connect Puppeteer

Pass the CDP URL to `puppeteer.connect()` as `browserWSEndpoint`. Call `browser.disconnect()` when you are done, then let `use()` stop the session.

```typescript file=puppeteer-cdp.mts
import { NotteClient } from "notte-sdk";
import puppeteer from "puppeteer-core";

const client = new NotteClient();

await client.Session({ idle_timeout_minutes: 10 }).use(async (session) => {
  const browser = await puppeteer.connect({ browserWSEndpoint: await session.cdpUrl() });
  try {
    const [page] = await browser.pages();
    await page.goto("https://example.com");
    console.log(await page.title());
  } finally {
    await browser.disconnect();
  }
});
```

Without an SDK, start the session with `POST /sessions/start`, read `cdp_url` from the response, and stop it with `DELETE /sessions/{session_id}/stop`:

```bash
curl -X POST https://api.notte.cc/sessions/start \
  -H "Authorization: Bearer $NOTTE_API_KEY" \
  -H "Content-Type: application/json" \
  -d '{"idle_timeout_minutes": 10}'
```

## Connect with a single URL

When a tool only accepts a WebSocket URL, connect to `wss://api.notte.cc/sessions/connect` with your key in the query string. Connecting starts a new session, and closing the connection stops it within a few seconds.

```python tab=Python file=connect_url.py
import os
from urllib.parse import urlencode

from playwright.sync_api import sync_playwright

query = urlencode({"token": os.environ["NOTTE_API_KEY"], "max_duration_minutes": 10})
url = f"wss://api.notte.cc/sessions/connect?{query}"

with sync_playwright() as p:
    browser = p.chromium.connect_over_cdp(url)  # starts a session
    try:
        page = browser.contexts[0].pages[0]
        page.goto("https://example.com")
        print(page.title())
    finally:
        browser.close()  # stops the session
```

```typescript tab=TypeScript file=connect-url.mts
import { chromium } from "playwright-core";

const query = new URLSearchParams({
  token: process.env.NOTTE_API_KEY!,
  max_duration_minutes: "10",
});
const url = `wss://api.notte.cc/sessions/connect?${query}`;

const browser = await chromium.connectOverCDP(url); // starts a session
try {
  const page = browser.contexts()[0].pages()[0];
  await page.goto("https://example.com");
  console.log(await page.title());
} finally {
  await browser.close(); // stops the session
}
```

Puppeteer takes the same URL as `browserWSEndpoint`. See [Puppeteer](/docs/control/puppeteer) for more Puppeteer examples.

- Flat options work as query parameters: `proxies`, `max_duration_minutes`, `idle_timeout_minutes`, `viewport_width`, `viewport_height`, `solve_captchas`, `block_ads`, `dialog_policy` and `user_agent`.
- Options that take objects or lists, such as `profile`, proxy lists and `extra_http_headers`, are not supported. Neither are `record_session` and `log_session`. Use the SDK or `POST /sessions/start` for those.
- Unknown parameter names are ignored, so a misspelled option falls back to its default. When settings matter, read the session with its ID to check them.
- The handshake returns the session ID in the `X-Session-Id` header.
- A rejected connection (a bad API key, an invalid value or a refused option) returns `403` with an empty body.
- The URL contains your API key. Do not log it or share it.

## Open more pages

Open new tabs in the existing context. `browser.new_context()` is not supported over the CDP connection. To run with other settings, start another session.

```python tab=Python
from notte_sdk import NotteClient
from playwright.sync_api import sync_playwright

client = NotteClient()

with client.Session() as session:
    with sync_playwright() as p:
        browser = p.chromium.connect_over_cdp(session.cdp_url())
        context = browser.contexts[0]
        first, second = context.new_page(), context.new_page()
        first.goto("https://example.com")
        second.goto("https://www.iana.org")
        print(first.title(), second.title())
        browser.close()
```

```typescript tab=TypeScript
import { NotteClient } from "notte-sdk";
import { chromium } from "playwright-core";

const client = new NotteClient();

await client.Session().use(async (session) => {
  const browser = await chromium.connectOverCDP(await session.cdpUrl());
  const context = browser.contexts()[0];
  const [first, second] = [await context.newPage(), await context.newPage()];
  await first.goto("https://example.com");
  await second.goto("https://www.iana.org");
  console.log(await first.title(), await second.title());
  await browser.close();
});
```

## Intercept requests

Playwright's `route()` and Puppeteer's request interception work as usual. This example blocks images and logs every response.

```python tab=Python
from notte_sdk import NotteClient
from playwright.sync_api import sync_playwright

client = NotteClient()

with client.Session() as session:
    with sync_playwright() as p:
        browser = p.chromium.connect_over_cdp(session.cdp_url())
        page = browser.contexts[0].pages[0]
        page.route("**/*.{png,jpg,jpeg}", lambda route: route.abort())
        page.on("response", lambda res: print(res.status, res.url))
        page.goto("https://example.com")
        browser.close()
```

```typescript tab=TypeScript
import { NotteClient } from "notte-sdk";
import { chromium } from "playwright-core";

const client = new NotteClient();

await client.Session().use(async (session) => {
  const browser = await chromium.connectOverCDP(await session.cdpUrl());
  const page = browser.contexts()[0].pages()[0];
  await page.route("**/*.{png,jpg,jpeg}", (route) => route.abort());
  page.on("response", (res) => console.log(res.status(), res.url()));
  await page.goto("https://example.com");
  await browser.close();
});
```

### Mock a response

To test your app with a predictable result, register a route before navigation. Replace the example URL with a page in your app that requests `/api/orders`. Playwright returns the fixture without calling the orders service.

```python tab=Python
page.route("**/api/orders", lambda route: route.fulfill(json={"orders": []}))
page.goto("https://app.example.com/orders")
```

```typescript tab=TypeScript
await page.route("**/api/orders", route => route.fulfill({ json: { orders: [] } }));
await page.goto("https://app.example.com/orders");
```

## Listen to browser events

Console messages, page errors, requests and responses arrive as Playwright events.

```python tab=Python
from notte_sdk import NotteClient
from playwright.sync_api import sync_playwright

client = NotteClient()

with client.Session() as session:
    with sync_playwright() as p:
        browser = p.chromium.connect_over_cdp(session.cdp_url())
        page = browser.contexts[0].pages[0]
        page.on("console", lambda msg: print(f"Console: {msg.text}"))
        page.on("pageerror", lambda err: print(f"Error: {err}"))
        page.on("request", lambda req: print(f"Request: {req.url}"))
        page.on("response", lambda res: print(f"Response: {res.url} - {res.status}"))
        page.goto("https://example.com")
        browser.close()
```

```typescript tab=TypeScript
import { NotteClient } from "notte-sdk";
import { chromium } from "playwright-core";

const client = new NotteClient();

await client.Session().use(async (session) => {
  const browser = await chromium.connectOverCDP(await session.cdpUrl());
  try {
    const page = browser.contexts()[0].pages()[0];
    page.on("console", (msg) => console.log(`Console: ${msg.text()}`));
    page.on("pageerror", (err) => console.log(`Error: ${err}`));
    page.on("request", (req) => console.log(`Request: ${req.url()}`));
    page.on("response", (res) => console.log(`Response: ${res.url()} - ${res.status()}`));
    await page.goto("https://example.com");
  } finally {
    await browser.close();
  }
});
```

## Answer JavaScript dialogs yourself

By default (`dialog_policy="auto"`), Notte dismisses `alert`, `confirm` and `prompt` and accepts `beforeunload`. To answer them from Playwright or Puppeteer, start the session with `dialog_policy="client"` and register a handler before the page opens a dialog.

```python tab=Python
from notte_sdk import NotteClient

client = NotteClient()

with client.Session(dialog_policy="client") as session:
    page = session.page
    page.on("dialog", lambda dialog: dialog.accept())
    page.set_content("<button onclick=\"document.title = confirm('Delete?') ? 'accepted' : 'dismissed'\">Delete</button>")
    page.click("button")
    print(page.title())  # accepted
```

```typescript tab=TypeScript
import { NotteClient } from "notte-sdk";

const client = new NotteClient();

await client.Session({ dialog_policy: "client" }).use(async (session) => {
  const page = await session.page();
  page.on("dialog", (dialog) => dialog.accept());
  await page.setContent(`<button onclick="document.title = confirm('Delete?') ? 'accepted' : 'dismissed'">Delete</button>`);
  await page.click("button");
  console.log(await page.title()); // accepted
});
```

With `client`, Notte dismisses a dialog nobody answers within 10 seconds (and accepts `beforeunload`), so a forgotten dialog cannot freeze the session. While a dialog is open the page is blocked: Notte's own actions on the session, such as `execute()` and `scrape()`, wait until it is answered or the 10 seconds pass. During a Notte agent run on the session, Notte answers dialogs itself.

## Handle dropped connections

A CDP connection can drop before it is established, with `socket hang up` or `ECONNRESET`. Connecting again right away usually works, so retry once after a short delay. Do not retry an HTTP answer such as `403`, `410` or `503`: it will be the same. `session.page` already retries this way.

```python tab=Python
import time

from playwright.sync_api import Browser, Playwright

TRANSPORT_ERRORS = ("socket hang up", "ECONNRESET", "ECONNREFUSED", "ETIMEDOUT")


def connect(p: Playwright, cdp_url: str) -> Browser:
    try:
        return p.chromium.connect_over_cdp(cdp_url)
    except Exception as error:
        if not any(e in str(error).partition("\n")[0] for e in TRANSPORT_ERRORS):
            raise
    time.sleep(0.3)
    return p.chromium.connect_over_cdp(cdp_url)
```

```typescript tab=TypeScript
import { chromium, type Browser } from "playwright-core";

const TRANSPORT_ERRORS = ["socket hang up", "ECONNRESET", "ECONNREFUSED", "ETIMEDOUT"];

async function connect(cdpUrl: string): Promise<Browser> {
  try {
    return await chromium.connectOverCDP(cdpUrl);
  } catch (error) {
    const firstLine = String(error).split("\n")[0];
    if (!TRANSPORT_ERRORS.some((e) => firstLine.includes(e))) throw error;
  }
  await new Promise((resolve) => setTimeout(resolve, 300));
  return chromium.connectOverCDP(cdpUrl);
}
```

## Keep long runs alive

Sessions close after `idle_timeout_minutes` without activity and at `max_duration_minutes` in any case. Raise both for long Playwright runs.

```python tab=Python
from notte_sdk import NotteClient

client = NotteClient()

with client.Session(idle_timeout_minutes=20, max_duration_minutes=20) as session:
    pass  # long Playwright automation
```

```typescript tab=TypeScript
import { NotteClient } from "notte-sdk";

const client = new NotteClient();

await client.Session({ idle_timeout_minutes: 20, max_duration_minutes: 20 }).use(async (session) => {
  // long Playwright automation
});
```

Use context managers (`with`, `use()`) for both Notte and Playwright, so the browser connection and the session are cleaned up when your code fails.

## Port Selenium scripts

Notte has no remote WebDriver URL. Port Selenium scripts to Playwright, or to `session.page`, which is already a Playwright page:

| Selenium | Playwright on Notte |
| - | - |
| `driver.get(url)` | `page.goto(url)` |
| `driver.find_element(By.CSS_SELECTOR, "button")` | `page.locator("button")` |
| `element.click()` | `page.click("button")` |
| `element.send_keys("text")` | `page.fill("input", "text")` |
| `driver.execute_script("...")` | `page.evaluate("...")` |
| `WebDriverWait(driver, 10).until(...)` | `page.wait_for_selector("...")` |
| `driver.save_screenshot("path")` | `page.screenshot(path="path")` |

## Check that it worked

The Playwright and Puppeteer programs print `Example Domain`, and the Playwright program saves `screenshot.png`. In [Sessions](https://console.notte.cc/sessions) in the Console, the run shows as a closed session with a recording of the page load.

## Troubleshooting

### The session closes while Playwright is still connected

An open CDP connection with no traffic does not count as activity, and neither does polling the session status. After `idle_timeout_minutes` (3 by default) without a command, the session closes. Raise `idle_timeout_minutes` and `max_duration_minutes` when you start the session, or send a CDP command during long waits. See [Session lifecycle](/docs/sessions/lifecycle#timeouts).

### `browser.new_context()` fails

Each session has a single browser context. Use `browser.contexts[0]` and open pages in it, or start another session for different settings.

### `403` with an empty body on the single URL

The connection was rejected: a bad API key, an invalid value or a refused option such as `profile`. Start with only `token` and add parameters one at a time.
