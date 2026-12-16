---
title: Mobile viewports
description: Use a custom phone-sized viewport for responsive layouts, start an Android session for touch input, or fit a browser into a mobile app.
type: guide
related:
  - embed/viewports
  - embed/modes
  - embed/personal-agents
---

A phone can display a desktop browser, and a desktop can display an Android browser. Choose what the website should see when you start the session, then size the iframe for the person using your app.

## Test a specific screen size

For a responsive layout at exactly 390 × 844 CSS pixels, set both viewport dimensions. The browser keeps its desktop user agent and input behavior. The minimum width is 320 pixels and the minimum height is 500 pixels.

```python tab=Python
from notte_sdk import NotteClient

session = NotteClient().Session(viewport_width=390, viewport_height=844)
session.start()
viewer_url = session.status().viewer_url
```

```typescript tab=TypeScript
import { NotteClient } from "notte-sdk";

const session = new NotteClient().Session({
  viewport_width: 390,
  viewport_height: 844,
});
await session.start();
const viewerUrl = (await session.status()).viewer_url;
```

## Start an Android session

Choose Android when the site depends on touch input or serves a different experience to mobile browsers. The device supplies the viewport and the Android user agent. Omit `viewport_width`, `viewport_height` and `aspect_ratio`.

```python tab=Python
from notte_sdk import NotteClient

session = NotteClient().Session(os="android")
session.start()
status = session.status()
print(status.viewport_width, status.viewport_height)
viewer_url = status.viewer_url
```

```typescript tab=TypeScript
import { NotteClient } from "notte-sdk";

const session = new NotteClient().Session({ os: "android" });
await session.start();
const status = await session.status();
console.log(status.viewport_width, status.viewport_height);
const viewerUrl = status.viewer_url;
```

## Fit the viewer on a phone

For the 390 × 844 example, set `mode=embed-minimal` on the [viewer URL](/docs/embed/modes#configure-the-iframe) and use the same ratio for the iframe. The example reserves 64 pixels for the app header and keeps the frame within the available height.

```css
.mobile-browser {
  display: block;
  width: min(100%, calc((100dvh - 64px) * 390 / 844));
  aspect-ratio: 390 / 844;
  margin-inline: auto;
  border: 0;
}
```

For Android, use the dimensions returned by the session when available. If you need a visible address bar during sign-in, choose `theatre` and give the viewer the full available height.

## Let the user take over

While the agent is working, set `interactive=0`. For a [handoff](/docs/embed/personal-agents#hand-control-to-the-user), pause the agent, set `interactive=1`, and ask the user to tap the viewer once to enable input. An Android session still needs an interactive viewer for a person to control it.

When the task ends, [stop the session](/docs/embed#stop-the-session) on your server.
