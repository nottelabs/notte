---
title: Session lifecycle
description: A session runs from its start until you stop it or a timeout passes. Learn its states, how to pause it, how it ends, its timeouts, and what remains after it stops.
type: concept
reviewed: 2026-12-24
readFirst:
  - sessions
related:
  - sessions
  - sessions/configuration
  - observability/recordings
  - logins/profiles
---

A session runs from its start until you stop it, its idle timeout passes, or it reaches its maximum duration. Notte bills the browser for that time, so a session you forget keeps costing money until a timeout ends it.

## States

![A session starts directly or passes through authentication, becomes active and ends when stopped, timed out or interrupted by an error.](/session-lifecycle.svg)

A session's `status` is one of these values:

| `status` | Meaning |
| - | - |
| `authenticating` | The session started with [Managed Auth](/docs/logins/browser-state) connections in `auth_ids`, and the login is still running. |
| `active` | The browser runs. You can send actions, connect over CDP and watch it. |
| `paused` | You [paused the session](#pause-and-resume). Its browser is stopped and waits for a resume. |
| `closed` | The session ended normally, usually because you stopped it. |
| `timed_out` | The session reached its idle timeout or its maximum duration. |
| `error` | The session hit an error and ended unexpectedly. |

A session is `active` once the start call returns, or `authenticating` first when you pass `auth_ids` and the SDK does not wait for the login. It can switch between `active` and `paused`. It then ends once, as `closed`, `timed_out` or `error`, and never becomes `active` again. To keep working, start a new session. To keep its logins, start the new one from a [profile](/docs/logins/profiles).

## Pause and resume

Pause a session to wait for a person, an approval or another system without paying for an idle browser. Resuming continues where the browser stopped, with the same `session_id`.

Not every session can pause. Read `pausable` in the session's status first: it is `true` when this session can pause, and `false` or missing when it cannot. It does not check [how many sessions](#limits-of-a-pause) your workspace already holds paused.

```python tab=Python
from notte_sdk import NotteClient

client = NotteClient()
with client.Session(max_duration_minutes=30) as session:
    session.execute(type="goto", url="https://example.com")
    if session.status().pausable:
        session.pause()
        input("Press Enter to continue.")
        session.resume()
    print(session.page.url)  # https://example.com/
```

```typescript tab=TypeScript
import { NotteClient } from "notte-sdk";
import { createInterface } from "node:readline/promises";

const client = new NotteClient();
await client.Session({ max_duration_minutes: 30 }).use(async (session) => {
  await session.execute({ type: "goto", url: "https://example.com" });
  if ((await session.status()).pausable) {
    await session.pause();
    const prompt = createInterface({ input: process.stdin, output: process.stdout });
    await prompt.question("Press Enter to continue.");
    prompt.close();
    await session.resume();
  }
  console.log((await session.page()).url()); // https://example.com/
});
```

```bash tab=CLI
notte sessions status "$SESSION_ID" -o json | jq .pausable
notte sessions pause "$SESSION_ID"
notte sessions resume "$SESSION_ID"
```

```bash tab=cURL
curl -X POST "https://api.notte.cc/sessions/$SESSION_ID/pause" \
  -H "Authorization: Bearer $NOTTE_API_KEY"

curl -X POST "https://api.notte.cc/sessions/$SESSION_ID/resume" \
  -H "Authorization: Bearer $NOTTE_API_KEY"
```

The `with` block and `use()` stop a paused session too when they end. To leave a session paused after your program exits, start it with `start()`, then pause and resume it by ID with `client.sessions.pause(session_id)` and `client.sessions.resume(session_id)`.

**What is kept.** The browser's memory is saved, so open tabs, the state of each page, cookies and logins are as you left them. Connections do not survive: CDP clients are disconnected, and a site can drop its own connections or expire a login while the session is paused. The resumed session has a new `cdp_url`. The SDKs reconnect when you open `session.page` again; other CDP clients must read the new URL from the resume response.

**While it is paused.** Page actions, CDP connections and live view do not work. You can read its status, resume it or stop it. It does not count toward your concurrent sessions, and lists of active sessions leave it out: use `only_active=false`, or `notte sessions list --all`.

**What you pay.** Paused time is not billed. Browser time before the pause and after the resume is.

### Limits of a pause

**How long.** Neither timeout runs while a session is paused, and resuming restarts the idle timeout. All pauses of a session together can last 24 hours minus its `max_duration_minutes`: 23 hours for a maximum of 60 minutes, and nothing for 1440, so that session cannot pause. When this time is used up, a paused session closes with `close_reason` `max_duration`.

**How many.** Your plan limits how many sessions a workspace can hold paused at once, 10 by default. The next pause returns `429` until you resume or stop one.

### When a pause or resume is refused

A refused pause changes nothing, except where the table says so. The response's `X-Error-Class` header names the reason, which the SDKs expose as `error_class` (Python) and `errorClass` (TypeScript) on `NotteAPIError`.

| Status | Error class | Meaning |
| - | - | - |
| `409` | `SessionNotPausableError` | This session cannot pause. The message says why. |
| `429` | `PausedSessionsLimitError` | The workspace already holds as many paused sessions as its plan allows. |
| `409` | `SessionNotPausedError` | You resumed a session that is not paused. |
| `409` | `SessionPauseExpiredError` | The session was paused too long, and it closed. Start a new one. |
| `409` | `SessionNotResumableError` | The saved browser was lost, and the session closed. Start a new one. |
| `503` | `SessionPauseUnavailableError` | Nothing changed. Try again. |
| `503` | `SessionPauseUnconfirmedError` | The session is marked paused. Resume it to continue, or stop it. |
| `503` | `SessionResumeUnconfirmedError` | The session is still paused. Try again. |

A resume is checked like a start: at your limit of concurrent sessions it returns `429`, and the session stays paused.

These sessions cannot pause:

- A session that is not `active`: still authenticating, closing or already paused.
- A session whose [Managed Auth](/docs/logins/browser-state) connections save their state when it closes.
- A session started with `browser_size` `large`.
- A session whose maximum duration leaves no time to pause.
- A session whose browser does not support pausing. You cannot choose this at the start, so handle `pausable: false` by keeping the session open, or by [saving a profile](/docs/logins/profiles) and starting a new session later.

## How a session ends

Each ended session has a `close_reason`, and `closed_at` records when it ended. Both are `null` while the session runs.

| `close_reason` | What ended the session |
| - | - |
| `manual` | You stopped it through the API, an SDK, the CLI or the Console. |
| `idle_timeout` | Nothing drove it for `idle_timeout_minutes`. |
| `max_duration` | It reached `max_duration_minutes`. |
| `error` | It failed, or your code stopped it with `close_reason="error"`. |
| `unknown` | Notte has no record of why it ended. |

Stop a session as soon as the work is done. In the SDKs, Python's `with client.Session()` and TypeScript's `client.Session().use()` stop the session when the block ends, even when your code throws. Over the REST API, call `DELETE /sessions/{session_id}/stop`. Stopping is idempotent: stopping a session that already ended is not an error.

A [single-URL CDP connection](/docs/control/cdp#connect-with-a-single-url) is the exception: closing the WebSocket stops the session.

## From start to cleanup

In the Python SDK, a session goes through these steps:

1. **Create.** `client.Session(idle_timeout_minutes=5)` only builds the object. Nothing runs yet, and there is no response.
2. **Start.** `with session:` or `session.start()` creates the remote browser, opens the live viewer if you passed `open_viewer=True`, and loads cookies from `cookie_file` if you passed one. The status is `active`.
3. **Use.** `execute()`, `observe()`, `scrape()`, `act()` and `session.page` drive the browser.
4. **End.** `session.stop()` gives `closed`, and a timeout gives `timed_out`.
5. **Clean up.** The SDK saves cookies to `cookie_file`, closes Playwright connections and releases the cloud resources.

```python file=lifecycle.py
import time

from notte_sdk import NotteClient

client = NotteClient()

with client.Session(
    open_viewer=True,
    idle_timeout_minutes=5,
    max_duration_minutes=30,
    cookie_file="cookies.json",  # loaded at start, saved at the end
) as session:
    print(f"Session created: {session.session_id}")
    page = session.page
    page.goto("https://example.com")
    print(f"Page title: {page.title()}")
    page.screenshot(path="screenshot.png")
    time.sleep(3)
# stopped here, and cookies saved to cookies.json
```

The `with` block and `use()` stop the session even when your code raises. When you start and stop it yourself, put `stop()` in a `finally` block. A `with` block does not run on a hard kill of the process; for `Ctrl+C`, install a `SIGINT` handler that exits normally (for example `signal.signal(signal.SIGINT, lambda sig, frame: sys.exit(0))`) so the block can still stop the session. Before a long operation, you can check that `session.status().status` is still `active`.

## Stop on Ctrl+C

Keep the session inside the context manager and catch `KeyboardInterrupt` outside it. Python exits the block and requests cleanup before your handler runs. A hard process kill skips this cleanup, so set a maximum duration as a fallback.

```python
from notte_sdk import NotteClient

client = NotteClient()
try:
    with client.Session(max_duration_minutes=10) as session:
        session.execute(type="goto", url="https://example.com")
        input("Press Enter to finish or Ctrl+C to cancel.")
except KeyboardInterrupt:
    print("Cancelled")
```

## Timeouts

Two limits end a session that you do not stop. Neither runs while the session is [paused](#pause-and-resume). You set both when you start the session, in minutes, and you cannot change them on a running session.

| Option | Default | Maximum | Ends the session |
| - | - | - | - |
| `idle_timeout_minutes` | 3 | 30 | After this long without any operation. Each operation resets it. |
| `max_duration_minutes` | 15 | [Plan limit](/docs/platform/limits), up to 1440 | After this long in total, whatever the activity. |

`idle_timeout_minutes` cannot be larger than `max_duration_minutes`, so raise the maximum first for long workflows. Set the idle timeout to cover the longest pause between two operations, such as a slow page load or an agent thinking.

What counts as activity:

- An SDK, API or CLI page action, such as `execute()`, `scrape()` or `act()`.
- A CDP command sent by Playwright, Puppeteer or another client.

What does not:

- An open CDP connection with no traffic. A Playwright script that holds the connection and waits is closed after the idle timeout.
- Polling the session status.

> [!TIP]
> The CLI and the MCP server use the same defaults. For a long agent task, start the session with `--idle-timeout-minutes 15 --max-duration-minutes 60`.

## What you pay for

Notte bills browser time for a session from its start until it ends, without the time it was [paused](#pause-and-resume), so the billed time never passes `max_duration_minutes`. On top of browser time, a session can add proxy traffic (`network_request_bytes` and `network_response_bytes` in its status), CAPTCHA solves, and LLM usage for [AI actions](/docs/control/ai-actions). Your plan sets the rates. [Usage](https://console.notte.cc) in the Console shows the totals.

The cheapest session ends as soon as its work is done. Stop it explicitly, and keep `idle_timeout_minutes` short as a safety net.

## What remains after a session stops

An ended session has no browser. Actions, CDP connections and live view fail. The session record stays, with its `session_id`, `status`, `close_reason` and timestamps, and `status()` still returns it.

These stay available after the stop:

- The [recording](/docs/observability/recordings): `GET /sessions/{session_id}/replay` returns an MP4 URL once the replay is finalized. Sessions started with `record_session: false` have none.
- The steps the session ran, and its network logs, unless it started with `log_session: false`.
- Files the session downloaded or you uploaded to it.
- A [profile](/docs/logins/profiles) the session was started with `persist: true` holds the state saved at the stop. A profile you saved earlier with `save_profile()` is unchanged.

To wait until all this is stored before you read it, stop the session with the `wait` query parameter on `DELETE /sessions/{session_id}/stop`. The call then answers once the last steps are stored, the replay is finalized and the browser is released.
