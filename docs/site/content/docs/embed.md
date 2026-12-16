---
title: Embed browsers in your app
description: Start a cloud browser on your server and display it in a Next.js app with a session-scoped viewer URL.
type: guide
related:
  - embed/modes
  - embed/viewports
  - embed/personal-agents
---

Give your users a browser alongside a chat, inside a dashboard or on a dedicated page. Your server starts a Notte session and your app displays its `viewer_url` in an iframe. The agent and the user see the same tabs, logins and page state.

Try the [live Next.js demo](https://notte-iframe-demo.vercel.app/) or [read its source](https://github.com/nottelabs/notte-iframe-demo).

## Before you begin

Set `NOTTE_API_KEY` on your server and install the SDK.

```bash tab=Python
pip install notte-sdk
```

```bash tab=TypeScript
npm install notte-sdk
```

## Get the viewer URL

If your agent already has a running session, read its status and reuse the URL. Otherwise, start one on the server.

```python tab=Python
from notte_sdk import NotteClient

session = NotteClient().Session(viewport_width=1440, viewport_height=900)
session.start()
viewer_url = session.status().viewer_url
```

```typescript tab=TypeScript
import { NotteClient } from "notte-sdk";

const session = new NotteClient().Session({
  viewport_width: 1440,
  viewport_height: 900,
});
await session.start();
const viewerUrl = (await session.status()).viewer_url;
```

Keep the session running while the iframe is open. A Python `with` block or TypeScript `use()` callback stops the session when it exits.

> [!WARNING]
> Treat the signed viewer URL as a credential. Only return it to the user who owns the session. Keep the API key and CDP URL on the server.

## Embed it in a Next.js app

This standalone example starts a new session on demand. Before exposing this route to users, authenticate the request and store the session ID against the signed-in user on your server.

```typescript file=app/api/session/route.ts
import { NextResponse } from "next/server";
import { NotteClient } from "notte-sdk";

export async function POST() {
  const notte = new NotteClient({ apiKey: process.env.NOTTE_API_KEY! });
  const session = notte.Session({
    max_duration_minutes: 15,
    viewport_width: 1440,
    viewport_height: 900,
  });
  await session.start();

  const status = await session.status();
  if (!status.viewer_url) {
    await session.stop();
    return NextResponse.json({ error: "Viewer unavailable" }, { status: 503 });
  }
  const url = new URL(status.viewer_url);
  url.searchParams.set("mode", "embed-minimal");
  url.searchParams.set("interactive", "1");
  return NextResponse.json({ viewerUrl: url.href }, {
    headers: { "Cache-Control": "no-store" },
  });
}
```

```tsx file=app/page.tsx
"use client";
import { useState } from "react";

export default function Home() {
  const [viewerUrl, setViewerUrl] = useState<string | null>(null);

  const [starting, setStarting] = useState(false);
  const [error, setError] = useState(false);

  async function start() {
    setStarting(true);
    setError(false);
    try {
      const res = await fetch("/api/session", { method: "POST" });
      if (!res.ok) throw new Error("Viewer unavailable");
      setViewerUrl((await res.json()).viewerUrl);
    } catch {
      setError(true);
    } finally {
      setStarting(false);
    }
  }

  return (
    <main>
      {!viewerUrl && (
        <button onClick={start} disabled={starting}>
          {starting ? "Starting…" : "Start browser"}
        </button>
      )}
      {error && <p role="alert">Could not start the browser. Try again.</p>}

      {viewerUrl && (
        <iframe
          title="Live browser"
          src={viewerUrl}
          style={{ width: "100%", aspectRatio: "1440 / 900", border: "none" }}
        />
      )}
    </main>
  );
}
```

Click the button and the iframe fills with a live remote browser that you can use.

## Change how the viewer looks

The example uses `embed-minimal` so your app provides the surrounding controls. For a visible address bar, switch to `theatre`. [Compare all four viewer modes](/docs/embed/modes).

## Match the viewport to the iframe

The 1440 × 900 browser above fits a 16:10 frame. When the container narrows, the stream scales down. [Size the iframe](/docs/embed/viewports) for smaller panels or [start a mobile browser](/docs/embed/mobile).

## Stop the session

Removing the iframe leaves the browser running. Give your app a **Stop browser** action that checks session ownership and stops the session on your server. If your server still holds the session object, call its stop method.

```python tab=Python
session.stop()
```

```typescript tab=TypeScript
await session.stop();
```

For separate HTTP requests, use the stored session ID with [Stop a session](/docs/reference/api/sessions#stop-a-session). The demo route also sets a 15-minute maximum lifetime.

## Check that it worked

Click **Start browser**. The iframe shows the browser, and the session appears as active in [Sessions](https://console.notte.cc/sessions) in the Console. After you stop it, the iframe stops streaming.

## Troubleshooting

### The embedded browser has empty bars

The session's viewport and the iframe have different aspect ratios. Set the iframe's `aspect-ratio` to `viewport_width / viewport_height`.

### The iframe is blank

The session is no longer active, or the URL was issued more than 12 hours ago. Start a new session and use its `viewer_url`.

### Users cannot type or click in the embed

The URL has `interactive=0`, which turns the controls off. With `interactive=1`, the user has to click the iframe once first.
