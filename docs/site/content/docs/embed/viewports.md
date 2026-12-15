---
title: Viewports and sizing
description: Choose the remote browser size and fit the live stream into a responsive panel, desktop window or phone.
type: guide
related:
  - embed/modes
  - sessions/configuration
  - embed/mobile
---

The **viewport** controls how the remote website lays out its content. The **iframe** controls how much space the viewer gets in your app. Shrinking the iframe scales down the stream. The site still sees the original viewport.

## Choose a starting size

| In your app | Session viewport | Example frame |
| - | - | - |
| Dashboard | 1440 × 900 | 960 × 600 |
| Wide workspace | 1600 × 900 | 1280 × 720 |
| Side panel | 800 × 1000 | 480 × 600 |
| [Phone layout](/docs/embed/mobile) | 390 × 844 | 390 × 844 |

These examples use `embed-minimal`. Other [viewer modes](/docs/embed/modes) reserve space for the address bar and, if opened, the Steps panel. For a narrow chat panel, a smaller viewport keeps text readable. If the site needs a wide desktop layout, offer an expanded view.

## Set the browser size

Choose both dimensions when you create the session. This example targets a 4:5 side panel.

```python tab=Python
from notte_sdk import NotteClient

session = NotteClient().Session(viewport_width=800, viewport_height=1000)
```

```typescript tab=TypeScript
import { NotteClient } from "notte-sdk";

const session = new NotteClient().Session({
  viewport_width: 800,
  viewport_height: 1000,
});
```

Alternatively, set `aspect_ratio` to `"16:9"` or `"5:4"` and let Notte choose the dimensions. Omit explicit width and height when using this option.

## Fit the iframe

Use the same ratio for the frame and let CSS calculate its height. Apply this class to the [Next.js iframe](/docs/embed#embed-it-in-a-nextjs-app) in place of its inline style.

```css
.agent-browser {
  display: block;
  width: 100%;
  aspect-ratio: 4 / 5;
  border: 0;
}
```

At 480 pixels wide the frame is 600 pixels tall. At 320 pixels it is 400 pixels tall. If you see empty bars, check for a fixed height on the iframe and compare its ratio with the actual session dimensions.

## Use a mobile browser

Use a custom width and height to test a responsive layout at a specific size, or choose Android for touch input and a mobile user agent. [Mobile viewports](/docs/embed/mobile) covers both options and how to size an iframe on a phone.
