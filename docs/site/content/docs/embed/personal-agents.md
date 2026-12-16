---
title: Personal agents
description: Put a live browser beside a conversation, let the user take over for a sign-in, then resume the agent in the same session.
type: guide
related:
  - embed
  - embed/modes
  - logins/profiles
  - sessions/lifecycle
---

Imagine a personal assistant looking for an invoice. The user watches the assistant open the billing portal, signs in directly on the site, then hands the browser back. The assistant continues in the same tab and downloads the invoice.

## Keep one session for the task

Start the browser on your server. Store its ID with the authenticated user and task. Give the agent access to that session and send its [viewer URL](/docs/embed#get-the-viewer-url) to the user's app. Opening the chat panel again should reconnect to the existing active session.

## Hand control to the user

| State | Agent | Viewer |
| - | - | - |
| Working | Runs browser actions | `interactive=0` |
| Waiting for sign-in | Finishes the current action and stops issuing commands | `interactive=1` |
| Resuming | Checks the current page before continuing | `interactive=0` |

1. When the portal asks for sign-in, pause your agent loop. Leave the browser session running.
2. Offer **Take over**. Use [theatre mode](/docs/embed/modes) so the user can check the domain before entering credentials.
3. Let the user sign in inside the browser. Keep passwords and one-time codes out of chat.
4. When the user clicks **Resume agent**, disable viewer input and ask the server to resume the same task. Read the current page again. If the portal still asks for sign-in, return control to the user.

Changing `interactive` only changes viewer input. Your application coordinates the agent loop and prevents two actions from running at once.

## Track the connection

The viewer sends connection events to the parent window. Check both the sender and its origin. Use the events to show connection status, and keep **Resume agent** as a separate user action.

```typescript
function watchViewer(frame: HTMLIFrameElement, setConnected: (live: boolean) => void) {
  const origin = new URL(frame.src).origin;
  function onMessage(event: MessageEvent) {
    if (event.source !== frame.contentWindow || event.origin !== origin) return;
    if (event.data?.type === "notte-viewer-connected") setConnected(true);
    if (event.data?.type === "notte-viewer-disconnected") setConnected(false);
  }
  window.addEventListener("message", onMessage);
  return () => window.removeEventListener("message", onMessage);
}
```

Register the listener when mounting the iframe and call the returned cleanup function when removing it. The viewer uses the iframe's referrer to identify the parent origin, so a `no-referrer` policy prevents these notifications.

## Finish or reconnect

Allow enough [idle time](/docs/sessions/lifecycle#timeouts) for the user to sign in. If the viewer disconnects, check the session status before starting another browser. Stop the session when the task finishes or the user cancels it.

To reuse a login on a later task, give each user their own [browser profile](/docs/logins/profiles) and persist it when the session ends.
