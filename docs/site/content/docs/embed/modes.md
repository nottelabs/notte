---
title: Viewer modes
description: Compare full, embed, theatre and embed-minimal layouts and control whether people can use the remote browser.
type: guide
related:
  - embed
  - embed/mobile
  - embed/personal-agents
---

Use `mode` to choose the layout and `interactive` to control input. Try the preview above with **Mobile** selected to see how much room the browser has in a narrow panel. For a phone-sized remote browser, see [Mobile viewports](/docs/embed/mobile).

## Choose a layout

| Mode | Visible by default | Steps panel |
| - | - | - |
| `full` (default) | Notte header, address bar and page | Optional |
| `embed` | Address bar and page, with a Steps toggle | Optional |
| `theatre` | Address bar and page | Unavailable |
| `embed-minimal` | Page only | Unavailable |

In `full` and `embed`, Steps starts closed. Select **Show steps** to follow the agent's actions and **Hide steps** to give the page more space. Opening the panel is a viewer control, independent of browser input.

## Interactive or view-only

Every mode supports both settings. If you omit `interactive`, the viewer allows interaction after the first click.

| Setting | What users can do | When to use it |
| - | - | - |
| `interactive=0` | Watch the stream with mouse and keyboard input disabled | An agent is working |
| `interactive=1` | Click or tap once to enable input, then use the browser | A user needs to sign in or complete a step |

In the preview, enable **Interactive**, select **Click to interact**, then **Learn more**. Turn off **Interactive** to see the same page in view-only mode.

Changing the iframe URL reconnects the viewer to the same browser. Before giving a user control, [pause your agent loop](/docs/embed/personal-agents#hand-control-to-the-user). The viewer setting alone doesn't stop the agent.

> [!NOTE]
> Anyone who has the signed URL can edit its query parameters. Only send it to someone authorized to control that session.

## Configure the iframe

Start with the signed [viewer URL](/docs/embed#get-the-viewer-url). Use the URL API to preserve its existing connection parameters.

```typescript
function viewerSource(viewerUrl: string, allowInput: boolean) {
  const url = new URL(viewerUrl);
  url.searchParams.set("mode", "theatre");
  url.searchParams.set("interactive", allowInput ? "1" : "0");
  url.searchParams.set("theme", "dark");
  return url.href;
}
```

```tsx
<iframe
  title="Agent browser"
  src={viewerSource(viewerUrl, false)}
  style={{ width: "100%", height: "70vh", border: 0 }}
/>
```

Pass `true` to `viewerSource` for an interactive browser. Use `theme=light` or `theme=dark` to set the viewer interface theme. The remote site controls its own appearance.

## Change the theme without reloading

If your app switches themes, send the new theme to the embedded viewer. Use the origin of the viewer URL as the target.

```typescript
function updateTheme(frame: HTMLIFrameElement, theme: "light" | "dark") {
  frame.contentWindow?.postMessage(
    { type: "set-theme", theme },
    new URL(frame.src).origin,
  );
}
```
