---
title: Playwright vs Notte actions
description: Compare driving a session with Playwright over CDP and with Notte's execute, observe and scrape, and mix both in one session.
type: concept
reviewed: 2026-12-08
readFirst:
  - control
related:
  - control/cdp
  - control/ai-actions
  - observability/recordings
  - reference/python/actions
---

A Notte session can be driven two ways: with Playwright directly over the Chrome DevTools Protocol (CDP), or with Notte's SDK methods `execute()`, `observe()` and `scrape()`. Both work on the same session, and you can switch between them at any step.

## Playwright over CDP

`session.page` gives you a Playwright page that connects directly to the browser over CDP.

```python file=playwright_direct.py
from notte_sdk import NotteClient

client = NotteClient()

with client.Session() as session:
    page = session.page
    page.goto("https://en.wikipedia.org/wiki/Main_Page")
    page.locator("input[name=search]:visible").first.fill("Ada Lovelace")
```

You control the Chromium browser through a CDP WebSocket connection. Most page automation APIs work over CDP, but the connection has lower fidelity than Playwright's native protocol. Check [Playwright's CDP limitations](https://playwright.dev/docs/api/class-browsertype#browser-type-connect-over-cdp) before you rely on advanced features. Local file system operations and browser launch settings also have to account for the browser being remote.

## Notte SDK methods

Notte's methods run each action through the Notte API, with AI page understanding, observability and error handling built in.

```python file=notte_sdk_methods.py
from notte_sdk import NotteClient

client = NotteClient()

with client.Session() as session:
    session.execute(type="goto", url="https://en.wikipedia.org/wiki/Main_Page")
    result = session.act("Type Ada Lovelace in the search box")
    print(result.status)
```

## Key differences

| | Playwright (`session.page`) | Notte SDK (`execute`, `observe`, `scrape`) |
| - | - | - |
| API surface | Playwright APIs supported over Chromium CDP | Action-based API |
| Dependencies | Requires the `playwright` package | Only `notte-sdk` |
| Element selection | CSS or XPath selectors you write | Natural language or selectors |
| Page understanding | You read the page yourself | `observe()` describes the page and its actions |
| Data extraction | You parse the page | Structured LLM-powered `scrape()` |
| Observability | Live viewer and optional session replay | Live viewer, optional replay and action logs |
| Error handling | Your own try/except | Automatic retries and validation |
| Network control | Intercept and modify requests and responses | Send requests from the page with `session.fetch()`, no interception |
| Execution | Playwright runs the browser-action logic on your machine over CDP | Actions run remotely through the Notte API |
| Action coverage | Chromium CDP capabilities | The documented [browser actions](/docs/reference/python/actions) |

## When Playwright fits

Use `session.page` for network control (intercept, block or modify requests and responses), event monitoring (console logs, network events, page errors), commands over a persistent CDP connection, existing Playwright code, and access to Playwright's page, context and event APIs that work over CDP. It also fits when milliseconds matter.

```python tab=Python
from notte_sdk import NotteClient

client = NotteClient()

with client.Session() as session:
    page = session.page

    # Block images for faster loading
    page.route("**/*.{png,jpg,jpeg}", lambda route: route.abort())

    # Log network traffic
    page.on("request", lambda req: print(f"→ {req.url}"))
    page.on("response", lambda res: print(f"← {res.url} ({res.status})"))

    page.goto("https://example.com")
```

```typescript tab=TypeScript
import { NotteClient } from "notte-sdk";

const client = new NotteClient();

await client.Session().use(async (session) => {
  const page = await session.page();

  // Block images for faster loading
  await page.route("**/*.{png,jpg,jpeg}", (route) => route.abort());

  // Log network traffic
  page.on("request", (req) => console.log(`→ ${req.url()}`));
  page.on("response", (res) => console.log(`← ${res.url()} (${res.status()})`));

  await page.goto("https://example.com");
});
```

## When Notte's methods fit

Use `execute()`, `observe()` and `scrape()` for AI agents that need to understand pages, structured extraction into Pydantic models, session replays and trajectory tracking, a smaller API with no Playwright knowledge, and production runs that need retries and validation.

```python
from notte_sdk import NotteClient
from pydantic import BaseModel

client = NotteClient()


class Article(BaseModel):
    title: str
    birth_year: int


with client.Session(record_session=True) as session:
    session.execute(type="goto", url="https://en.wikipedia.org/wiki/Ada_Lovelace")
    article = session.scrape(response_format=Article, instructions="Extract the article title and birth year")
    print(article)

replay = session.replay()
replay.download("automation.mp4")
```

The example enables recording explicitly. See [Recordings](/docs/observability/recordings) for replay availability.

## Mix both in one session

Use Playwright to mock a page in a test, then read it with Notte. The route only matches the test URL.

```python tab=Python
from notte_sdk import NotteClient

client = NotteClient()
with client.Session() as session:
    page = session.page
    url = "https://example.com/orders"
    page.route(url, lambda route: route.fulfill(
        content_type="text/html", body="<h1>Orders</h1><p>No orders yet</p>"
    ))
    page.goto(url)
    print(session.scrape())
```

```typescript tab=TypeScript
import { NotteClient } from "notte-sdk";

const client = new NotteClient();
await client.Session().use(async (session) => {
  const page = await session.page();
  const url = "https://example.com/orders";
  await page.route(url, route => route.fulfill({
    contentType: "text/html", body: "<h1>Orders</h1><p>No orders yet</p>",
  }));
  await page.goto(url);
  console.log(await session.scrape());
});
```

## Which one to use

| Use | When |
| - | - |
| Playwright | You need network interception or request changes, you are bringing existing Playwright scripts, latency is critical, or you listen to browser events. |
| Notte SDK | You build agents that read pages, want structured extraction, need replays for debugging, prefer an action-based API, or need built-in error handling in production. |
| Both | You need network control and AI features in the same workflow. |
