---
title: Sessions
description: Create a cloud browser session, read its status, list your sessions and stop them.
type: guide
reviewed: 2026-12-08
related:
  - sessions/lifecycle
  - sessions/configuration
  - control
  - observability/recordings
---

A session is one isolated cloud browser with its own state, with anti-detection, proxies and CAPTCHA solving on by default. Everything in Notte happens inside one: page actions, Playwright scripts, scraping, agents and functions. This page shows how to create, read, list and stop sessions. [Session lifecycle](/docs/sessions/lifecycle) explains the states and timeouts, and [Configuration](/docs/sessions/configuration) lists every option.

## Before you begin

Put your API key in `NOTTE_API_KEY`, and install the SDK:

```bash tab=Python
pip install notte-sdk
```

```bash tab=TypeScript
npm install notte-sdk
```

## Create a session

`client.Session()` takes the session options. Starting it with `with` in Python or `use()` in TypeScript stops it when the block ends, even when your code fails. This is the safest way to run a session.

```python tab=Python file=create_session.py
from notte_sdk import NotteClient

client = NotteClient()

with client.Session(idle_timeout_minutes=5, max_duration_minutes=30) as session:
    print(session.session_id)
    session.execute(type="goto", url="https://example.com")
# the session is stopped here
```

```typescript tab=TypeScript file=create-session.mts
import { NotteClient } from "notte-sdk";

const client = new NotteClient();

await client.Session({ idle_timeout_minutes: 5, max_duration_minutes: 30 }).use(async (session) => {
  console.log(session.getId());
  await session.execute({ type: "goto", url: "https://example.com" });
});
// the session is stopped here
```

```bash tab=cURL
curl -X POST https://api.notte.cc/sessions/start \
  -H "Authorization: Bearer $NOTTE_API_KEY" \
  -H "Content-Type: application/json" \
  -d '{"idle_timeout_minutes": 5, "max_duration_minutes": 30}'
```

The response has the `session_id`, the `status` (`active`), the `cdp_url` for [Playwright or Puppeteer](/docs/control/cdp) and a `viewer_url` to [watch the browser](/docs/observability/live-view). Over the REST API, nothing stops the session for you: stop it yourself, or let a timeout stop it.

To start and stop a session in separate places in your code, call `start()` and `stop()`, and stop it in a `finally` block:

```python tab=Python
from notte_sdk import NotteClient

client = NotteClient()

session = client.Session()
session.start()
try:
    session.execute(type="goto", url="https://example.com")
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
} finally {
  await session.stop();
}
```

## Get a session

`status()` returns the session's current state: `status`, `created_at`, `last_accessed_at`, `idle_timeout_minutes`, `max_duration_minutes`, `duration` and, once it ends, `closed_at` and `close_reason`. You can read it for any session, running or ended.

```python tab=Python
from notte_sdk import NotteClient

client = NotteClient()

# from a running session object
with client.Session() as session:
    print(session.status().status)  # active

# or from any session ID
status = client.sessions.status(session.session_id)
print(status.status, status.close_reason)  # closed manual
```

```typescript tab=TypeScript
import { NotteClient } from "notte-sdk";

const client = new NotteClient();

// from a running session object
const sessionId = await client.Session().use(async (session) => {
  console.log((await session.status()).status); // active
  return session.getId()!;
});

// or from any session ID
const status = await client.sessions.status(sessionId);
console.log(status.status, status.close_reason); // closed manual
```

```bash tab=cURL
curl https://api.notte.cc/sessions/$SESSION_ID \
  -H "Authorization: Bearer $NOTTE_API_KEY"
```

In Python, `client.Session(session_id)` reconnects to a running session by its ID, so another process can keep driving it:

```python
from notte_sdk import NotteClient

client = NotteClient()

with client.Session("550e8400-e29b-41d4-a716-446655440000") as session:
    print(session.status().status)
    session.page.goto("https://example.com")
```

Leaving that `with` block stops the session, as for one you created.

## Drive the session

A session gives you three core methods, and a Playwright page over CDP:

| Method | What it does |
| - | - |
| `observe()` | Returns the page state and the actions available on it, each with an ID such as `B1`. |
| `execute()` | Runs one action on the page, such as `goto`, `click` or `fill`. See [Control interfaces](/docs/control#actions). |
| `scrape()` | Extracts the page as Markdown, or as structured data. |

```python tab=Python file=drive_session.py
from notte_sdk import NotteClient

client = NotteClient()

with client.Session() as session:
    session.execute(type="goto", url="https://www.linkedin.com/")
    print(session.observe())  # the page's actions and their IDs
    print(session.scrape())  # the page as Markdown
```

```typescript tab=TypeScript file=drive-session.mts
import { NotteClient } from "notte-sdk";

const client = new NotteClient();

await client.Session().use(async (session) => {
  await session.execute({ type: "goto", url: "https://www.linkedin.com/" });
  console.log(await session.observe()); // the page's actions and their IDs
  console.log(await session.scrape()); // the page as Markdown
});
```

To pick a step in words instead of an ID, use [`act()`](/docs/control/ai-actions). To drive the browser with Playwright or Puppeteer, see [CDP and Playwright](/docs/control/cdp). Sessions also come with [proxies](/docs/stealth/proxies), [CAPTCHA solving](/docs/stealth/captcha-solving), [stealth](/docs/stealth), [recordings](/docs/observability/recordings), [live view](/docs/observability/live-view), [profiles](/docs/logins/profiles), [cookies](/docs/sessions/cookies) and [file storage](/docs/sessions/files).

## List sessions

`list()` returns your sessions, newest first. By default it returns only active sessions, 10 per page. Set `only_active` to `false` to include ended ones, and `page` and `page_size` (up to 100) to page through them.

```python tab=Python
from notte_sdk import NotteClient

client = NotteClient()

for s in client.sessions.list(only_active=False, page_size=20):
    print(s.session_id, s.status, s.created_at)
```

```typescript tab=TypeScript
import { NotteClient } from "notte-sdk";

const client = new NotteClient();

const sessions = await client.sessions.list({ only_active: false, page_size: 20 });
for (const s of sessions) console.log(s.session_id, s.status, s.created_at);
```

```bash tab=cURL
curl "https://api.notte.cc/sessions?only_active=false&page_size=20" \
  -H "Authorization: Bearer $NOTTE_API_KEY"
```

Sessions started with [session tags](/docs/sessions/tags) (a map of up to 20 string values, set in `POST /sessions/start`) can be filtered with `tags[<key>]=<value>`, for example `?tags[user]=123`.

## Stop a session

Stop a session as soon as its work is done: a running session is billed until it stops. Stopping is idempotent, so stopping an ended session is not an error.

```python tab=Python
from notte_sdk import NotteClient

client = NotteClient()

client.sessions.stop("SESSION_ID")
```

```typescript tab=TypeScript
import { NotteClient } from "notte-sdk";

const client = new NotteClient();

await client.sessions.stop("SESSION_ID");
```

```bash tab=cURL
curl -X DELETE https://api.notte.cc/sessions/$SESSION_ID/stop \
  -H "Authorization: Bearer $NOTTE_API_KEY"
```

To stop every active session from a terminal, run `notte sessions stop --all --yes`.

## Check that it worked

Open [Sessions](https://console.notte.cc/sessions) in the Console. A running session shows as active with a live view. After you stop it, it shows as closed, and `status()` returns `closed` with `close_reason` set to `manual`.

## Troubleshooting

### `Session closed` on the next action

The session already ended, most often because it reached its idle timeout (3 minutes by default) or its maximum duration (15 minutes). Read `close_reason` with `status()`, and raise `idle_timeout_minutes` or `max_duration_minutes` for the next session. See [Session lifecycle](/docs/sessions/lifecycle#timeouts).

### `list()` does not show a session you just stopped

`list()` returns only active sessions by default. Pass `only_active=False`.

### Sessions keep running after your script crashed

Without `with` or `use()`, a crash skips `stop()`, and the session runs until its idle timeout. Use `with` or `use()`, or `try`/`finally`, and keep `idle_timeout_minutes` short.
