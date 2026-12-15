---
title: Live view
description: Watch a session's browser in real time, share a view link with your team, or embed the live browser in your own app with an iframe.
type: guide
reviewed: 2026-12-08
readFirst:
  - sessions
related:
  - embed
  - observability/recordings
  - sessions/lifecycle
  - control/cdp
---

The live view streams a running session's browser to a web page, so you can watch what your code or agent does as it happens. Use it while you develop and debug, to share a run with a teammate, or to put a live browser inside your own product. After the session ends, use its [recording](/docs/observability/recordings) instead.

## Before you begin

Put your Notte API key in the `NOTTE_API_KEY` environment variable, then install the SDK.

```bash tab=Python
pip install notte-sdk
```

```bash tab=TypeScript
npm install notte-sdk
```

## Open the viewer when a session starts

Set `open_viewer=True`. The SDK opens the live view in your default browser as soon as the session starts.

```python tab=Python file=open_viewer.py
from notte_sdk import NotteClient

client = NotteClient()

with client.Session(open_viewer=True) as session:
    session.execute(type="goto", url="https://example.com")
    session.execute(type="wait", time_ms=5000)
```

```typescript tab=TypeScript file=open_viewer.ts
import { NotteClient } from "notte-sdk";

const client = new NotteClient();

await client.Session({ open_viewer: true }).use(async (session) => {
  await session.execute({ type: "goto", url: "https://example.com" });
  await session.execute({ type: "wait", time_ms: 5000 });
});
```

`open_viewer` is a local SDK option. It opens a tab on your machine and is not sent to the API, so keep it off in production, for example by tying it to an environment variable:

```python tab=Python
import os

from notte_sdk import NotteClient

client = NotteClient()

is_dev = os.getenv("ENV") == "development"
with client.Session(open_viewer=is_dev) as session:
    session.execute(type="goto", url="https://example.com")
```

```typescript tab=TypeScript
import { NotteClient } from "notte-sdk";

const client = new NotteClient();

const isDev = process.env.ENV === "development";
await client.Session({ open_viewer: isDev }).use(async (session) => {
  await session.execute({ type: "goto", url: "https://example.com" });
});
```

## Open the viewer during a session

Call `viewer()` at any point to open the live view of a running session.

```python tab=Python
with client.Session() as session:
    session.execute(type="goto", url="https://example.com")
    session.viewer()
```

```typescript tab=TypeScript
await client.Session().use(async (session) => {
  await session.execute({ type: "goto", url: "https://example.com" });
  session.viewer();
});
```

In Python you can pick the viewer type:

- `session.viewer_browser()` opens the live screencast (the default).
- `session.viewer_cdp()` opens Chrome DevTools for the session.
- `session.viewer_notebook()` shows the live view in a Jupyter cell.

You can open several at once, for example `viewer_browser()` and `viewer_cdp()` side by side.

To change the default for `open_viewer` and `viewer()`, pass `viewer_type` to the client: `SessionViewerType.BROWSER` (the default), `SessionViewerType.CDP` or `SessionViewerType.JUPYTER`.

```python
from notte_sdk import NotteClient
from notte_sdk.endpoints.sessions import SessionViewerType

client = NotteClient(viewer_type=SessionViewerType.CDP)

with client.Session(open_viewer=True) as session:  # opens the CDP viewer
    session.execute(type="goto", url="https://example.com")
```

## Share the view link

Every active session has a `viewer_url` in its status. The URL is signed for that session and stays valid for 12 hours after it is issued. It only streams while the session is active.

```python tab=Python file=share_viewer.py
from notte_sdk import NotteClient

client = NotteClient()

with client.Session() as session:
    session.execute(type="goto", url="https://example.com")
    print(session.status().viewer_url)
```

```typescript tab=TypeScript file=share_viewer.ts
import { NotteClient } from "notte-sdk";

const client = new NotteClient();

await client.Session().use(async (session) => {
  await session.execute({ type: "goto", url: "https://example.com" });
  const status = await session.status();
  console.log(status.viewer_url);
});
```

> [!WARNING]
> Share only `viewer_url`. Never share `cdp_url` or a debug URL: they give full control of the browser and its signed-in state, so treat them like credentials.

## Embed the live view in your app

To put a browser inside your product, [embed the session in an iframe](/docs/embed). Choose a [viewer mode](/docs/embed/modes), [size the viewport](/docs/embed/viewports), or [let someone take over from a personal agent](/docs/embed/personal-agents).

## Live view or recording

| | Live view | Recording |
| - | - | - |
| When | During the session | After the session ends |
| What you can do | Watch as it happens, and use the browser if the link allows it | Play it back |
| Use it for | Debugging, monitoring, demos | Archiving, sharing, post-mortems |

Use both: watch live while you develop, and download the [recording](/docs/observability/recordings) for later.

```python
from notte_sdk import NotteClient

client = NotteClient()

with client.Session(open_viewer=True) as session:
    session.execute(type="goto", url="https://example.com")

replay = session.replay()
replay.download("recording.mp4")
```

## Check that it worked

The viewer tab or iframe shows the page your session is on, and it updates as actions run. If the page is blank, check that the session is still `active` with `session.status()`.

## Troubleshooting

### The viewer shows nothing

The session has ended, so there is nothing to stream. Check `status` and `close_reason` in the session's status, and watch the [recording](/docs/observability/recordings) instead.

### The shared link stopped working

The `viewer_url` expired 12 hours after it was issued, or the session ended. Read a new `viewer_url` from the status of an active session.

### The embedded browser has empty bars

The iframe's aspect ratio differs from the session's `viewport_width` and `viewport_height`. Set the iframe's `aspect-ratio` to the viewport size.

### `viewer()` raises an error

The session has not started, or no viewer URL is available. Call `viewer()` inside the `with` block or the `use()` callback, after the session starts.
