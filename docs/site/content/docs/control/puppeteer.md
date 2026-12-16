---
title: Puppeteer
description: Connect Puppeteer to a Notte session over CDP, and use its interception, events, screenshots and PDFs on the cloud browser.
type: guide
reviewed: 2026-12-08
readFirst:
  - control/cdp
related:
  - control/cdp
  - sessions/lifecycle
  - sessions/configuration
  - reference/api/sessions
---

Every Notte session exposes a Chrome DevTools Protocol (CDP) URL that Puppeteer can connect to. Start the session with the TypeScript SDK, the Python SDK or the REST API, then hand its CDP URL to `puppeteer.connect()`. Use Puppeteer when your code already lives in Node.js and you want its API for request interception, events, performance metrics or PDFs. For Python, Playwright over [CDP](/docs/control/cdp) is the better fit. [Control interfaces](/docs/control) compares CDP with Notte's own session actions.

## Before you begin

Put your API key in `NOTTE_API_KEY`, and install `puppeteer-core` with the Notte SDK in your Node.js project:

```bash
npm install puppeteer-core notte-sdk
```

Use `puppeteer-core`, not `puppeteer`: you connect to a remote browser, so you do not need a local one.

## Connect from the TypeScript SDK

Start a session, read its CDP URL with `session.cdpUrl()`, and connect. `session.use()` stops the session when the callback finishes. The `connect()` helper retries once when the connection drops before the server answers (see [Handle dropped connections](#handle-dropped-connections)).

```typescript file=puppeteer-sdk.mts
import puppeteer, { type Browser } from "puppeteer-core";
import { NotteClient } from "notte-sdk";

// Network failures before the WebSocket upgrade. An HTTP answer (403, 410, 503) is not one of them.
const TRANSPORT_ERRORS = [
  "socket hang up",
  "ECONNRESET",
  "ECONNREFUSED",
  "ETIMEDOUT",
  "Client network socket disconnected before secure TLS connection was established",
];

// Connect Puppeteer, once more if the connection dropped before the server answered.
async function connect(browserWSEndpoint: string): Promise<Browser> {
  try {
    return await puppeteer.connect({ browserWSEndpoint });
  } catch (error) {
    // Puppeteer rejects with a WebSocket error event, not an Error: read its message
    const message = String((error as { message?: unknown }).message ?? error);
    if (!TRANSPORT_ERRORS.some((transportError) => message.includes(transportError))) throw error;
  }
  await new Promise((resolve) => setTimeout(resolve, 300));
  return puppeteer.connect({ browserWSEndpoint });
}

const client = new NotteClient(); // reads NOTTE_API_KEY

// use() starts the session and always stops it when the callback ends
await client.Session({ idle_timeout_minutes: 10 }).use(async (session) => {
  const browser = await connect(await session.cdpUrl());
  try {
    const [page] = await browser.pages();
    await page.goto("https://example.com");
    console.log("Title:", await page.title());
  } finally {
    await browser.disconnect();
  }
});
```

## Connect from Python

Start the session in Python and pass its CDP URL to a Node.js Puppeteer script. The Python `with` block stops the session after the script exits.

```python file=start_session.py
import subprocess

from notte_sdk import NotteClient

client = NotteClient()

with client.Session(idle_timeout_minutes=10) as session:
    cdp_url = session.cdp_url()

    # Pass the CDP URL to the Node.js script
    result = subprocess.run(["node", "puppeteer_script.js", cdp_url], capture_output=True, text=True)
    print(result.stdout)
```

```javascript file=puppeteer_script.js
const puppeteer = require("puppeteer-core");

async function main() {
  const cdpUrl = process.argv[2];
  const browser = await puppeteer.connect({ browserWSEndpoint: cdpUrl });

  // A Notte session has one default page
  const [page] = await browser.pages();
  await page.goto("https://example.com");
  console.log("Title:", await page.title());
  await page.screenshot({ path: "screenshot.png" });

  await browser.disconnect();
}

main().catch(console.error);
```

The remaining examples on this page are scripts of this shape: they read the CDP URL from `process.argv[2]`, so you can start the session from either SDK or the REST API.

## Connect without an SDK

Start the session with `POST /sessions/start`, read `cdp_url` and `session_id` from the response, and stop it with `DELETE /sessions/{session_id}/stop`. Keep the stop in `finally` so it runs when the scrape fails.

```typescript file=scrape.mts
import puppeteer from "puppeteer-core";

const API = "https://api.notte.cc";
const headers = {
  Authorization: `Bearer ${process.env.NOTTE_API_KEY}`,
  "Content-Type": "application/json",
};

const sessionResponse = await fetch(`${API}/sessions/start`, {
  method: "POST",
  headers,
  body: JSON.stringify({
    proxies: true, // residential proxies
    solve_captchas: false,
    idle_timeout_minutes: 10,
  }),
});
const { cdp_url, session_id } = await sessionResponse.json();

try {
  const browser = await puppeteer.connect({ browserWSEndpoint: cdp_url });
  const [page] = await browser.pages();

  await page.goto("https://example.com/products", { waitUntil: "networkidle2" });

  const products = await page.evaluate(() =>
    Array.from(document.querySelectorAll(".product")).map((item) => ({
      title: item.querySelector(".title")?.textContent,
      price: item.querySelector(".price")?.textContent,
      url: item.querySelector("a")?.href,
    })),
  );
  console.log("Scraped products:", products);

  await browser.disconnect();
} finally {
  await fetch(`${API}/sessions/${session_id}/stop`, { method: "DELETE", headers });
}
```

Read the key from `process.env.NOTTE_API_KEY` on your server. Never ship it to a browser.

## Connect with a single URL

Pass `wss://api.notte.cc/sessions/connect?token=<NOTTE_API_KEY>` as `browserWSEndpoint` to `puppeteer.connect()`. Connecting starts a new session, and `browser.disconnect()` or `browser.close()` stops it within a few seconds. See [Connect with a single URL](/docs/control/cdp#connect-with-a-single-url) for the supported query parameters and limits.

## Intercept requests

Puppeteer's request interception works as usual. This script blocks images, stylesheets and fonts.

```javascript
const puppeteer = require("puppeteer-core");

async function main() {
  const browser = await puppeteer.connect({ browserWSEndpoint: process.argv[2] });
  const [page] = await browser.pages();

  await page.setRequestInterception(true);
  page.on("request", (request) => {
    if (["image", "stylesheet", "font"].includes(request.resourceType())) {
      request.abort();
    } else {
      request.continue();
    }
  });

  await page.goto("https://example.com");
  console.log("Page loaded without images");

  await browser.disconnect();
}

main().catch(console.error);
```

## Fill forms and read the page

Type, click, wait for navigation and evaluate JavaScript in the page.

```javascript
const puppeteer = require("puppeteer-core");

async function main() {
  const browser = await puppeteer.connect({ browserWSEndpoint: process.argv[2] });
  const [page] = await browser.pages();

  await page.goto("https://example.com/login");
  await page.type('input[name="email"]', "user@example.com");
  await page.type('input[name="password"]', "password123");
  await page.click('button[type="submit"]');
  await page.waitForNavigation();

  const title = await page.title();
  const content = await page.evaluate(() => document.querySelector("h1")?.textContent);
  console.log("Title:", title);
  console.log("Content:", content);

  await browser.disconnect();
}

main().catch(console.error);
```

To keep real passwords out of your code, attach a [vault](/docs/logins/vaults) to the session.

## Open more pages

Create pages with `browser.newPage()` and close the ones you no longer need.

```javascript
const puppeteer = require("puppeteer-core");

async function main() {
  const browser = await puppeteer.connect({ browserWSEndpoint: process.argv[2] });

  const page1 = await browser.newPage();
  const page2 = await browser.newPage();
  await page1.goto("https://example.com");
  await page2.goto("https://google.com");
  console.log("Page 1:", await page1.title());
  console.log("Page 2:", await page2.title());

  await page2.close();
  await browser.disconnect();
}

main().catch(console.error);
```

## Listen to browser events

Console messages, page errors, requests and responses arrive as Puppeteer events.

```javascript
const puppeteer = require("puppeteer-core");

async function main() {
  const browser = await puppeteer.connect({ browserWSEndpoint: process.argv[2] });
  const [page] = await browser.pages();

  page.on("console", (msg) => console.log("Browser console:", msg.text()));
  page.on("pageerror", (error) => console.error("Page error:", error.message));
  page.on("request", (request) => console.log("Request:", request.url()));
  page.on("response", (response) => console.log("Response:", response.url(), response.status()));

  await page.goto("https://example.com");
  await browser.disconnect();
}

main().catch(console.error);
```

## Answer JavaScript dialogs yourself

By default Notte answers JavaScript dialogs itself. To accept or dismiss them from Puppeteer, start the session with `dialog_policy: "client"` and register `page.on("dialog", (dialog) => dialog.accept())` before the page opens one. A dialog nobody answers within 10 seconds is dismissed. See [Answer JavaScript dialogs yourself](/docs/control/cdp#answer-javascript-dialogs-yourself) for the full behavior.

## Take screenshots and PDFs

```javascript
const puppeteer = require("puppeteer-core");

async function main() {
  const browser = await puppeteer.connect({ browserWSEndpoint: process.argv[2] });
  const [page] = await browser.pages();

  await page.goto("https://example.com");
  await page.screenshot({ path: "screenshot.png", fullPage: true });
  await page.pdf({ path: "page.pdf", format: "A4", printBackground: true });
  console.log("Screenshot and PDF saved");

  await browser.disconnect();
}

main().catch(console.error);
```

## Set the session timeout

A session closes after `idle_timeout_minutes` without activity, and at `max_duration_minutes` in any case. An open CDP connection with no traffic does not count as activity. Raise both for long Puppeteer runs.

```python
from notte_sdk import NotteClient

client = NotteClient()

with client.Session(idle_timeout_minutes=20, max_duration_minutes=20) as session:
    # long Puppeteer operations
    pass
```

## Handle dropped connections

CDP connections can be interrupted. Catch connection errors around `puppeteer.connect()`, and put browser operations inside `try/finally` so errors still reach your session cleanup.

A connection can also drop before it is established, with `socket hang up` or `ECONNRESET`. Connecting again right away usually works, so retry such a failure once after a short delay, as the `connect()` helper in [Connect from the TypeScript SDK](#connect-from-the-typescript-sdk) does. Do not retry an HTTP answer such as `403`, `410` or `503` (`Unexpected server response`): connecting again gets the same answer.

Call `browser.disconnect()` in `finally`. For a session started with the SDK or the REST API, also stop the Notte session, or use `session.use()`: disconnecting the client and stopping the session are separate steps. A session opened with a [single URL](#connect-with-a-single-url) stops when you disconnect.

## Check that it worked

The first program prints `Title: Example Domain`. The script in [Connect from Python](#connect-from-python) also saves `screenshot.png`. In [Sessions](https://console.notte.cc/sessions) in the Console, the run shows as a closed session with its recording.

## Troubleshooting

### `socket hang up` or `ECONNRESET` on connect

The connection dropped before the server answered. Retry once after a short delay with the `connect()` helper.

### `Unexpected server response: 403`, `410` or `503`

The server answered the connection with an error, for example because the session already ended or the key is wrong. Do not retry with the same URL; start a new session.

### The session keeps running after the script ends

`browser.disconnect()` only disconnects Puppeteer. Stop the session with `DELETE /sessions/{session_id}/stop`, or start it with `session.use()` or a Python `with` block.

### The session closes during a long wait

The idle timeout passed with no CDP traffic. Raise `idle_timeout_minutes` when you start the session. See [Session lifecycle](/docs/sessions/lifecycle#timeouts).
