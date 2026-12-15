---
title: OpenClaw
description: Run OpenClaw's browser tool on Notte cloud browsers by adding a remote CDP profile.
type: guide
reviewed: 2026-12-08
readFirst:
  - control/cdp
related:
  - integrations
  - integrations/hermes
  - control/cdp
  - observability/live-view
---

[OpenClaw](https://openclaw.ai) is an open-source personal AI assistant you run on your own devices. Its browser tool can drive any Chrome DevTools Protocol (CDP) endpoint. Point it at Notte and every browser task OpenClaw runs executes on a Notte cloud browser, with [proxies](/docs/stealth/proxies), [CAPTCHA solving](/docs/stealth/captcha-solving) and no local Chrome to install or maintain. Each connection gets its own isolated browser, so several OpenClaw instances can run in parallel.

## Before you begin

You need:

- A Notte API key, from the [API keys page](https://console.notte.cc/apikeys).
- OpenClaw, installed with its [installation guide](https://docs.openclaw.ai).

## Connect OpenClaw to Notte

OpenClaw's browser tool supports remote CDP profiles. Add a `notte` profile to `~/.openclaw/openclaw.json`, and replace `<NOTTE_API_KEY>` with your key:

```json file=openclaw.json
{
  "browser": {
    "enabled": true,
    "defaultProfile": "notte",
    "remoteCdpTimeoutMs": 3000,
    "remoteCdpHandshakeTimeoutMs": 5000,
    "profiles": {
      "notte": {
        "cdpUrl": "wss://api.notte.cc/sessions/connect?token=<NOTTE_API_KEY>",
        "color": "#7C3AED"
      }
    }
  }
}
```

The `wss://api.notte.cc/sessions/connect` endpoint creates a new browser session when OpenClaw connects and stops it when the connection closes. You do not start or stop sessions yourself.

## Run a browser task

Start the profile and drive it from the OpenClaw CLI:

```bash
# Start the Notte-backed browser profile
openclaw browser --browser-profile notte start

# Open a page
openclaw browser --browser-profile notte open https://example.com

# Take a screenshot
openclaw browser --browser-profile notte screenshot
```

Once the profile runs, OpenClaw's agent uses it for any task that needs a browser.

## Check that it worked

The screenshot shows `example.com`. While the profile runs, the session shows as active in [Sessions](https://console.notte.cc/sessions) in the Notte Console, where you can watch it in the [live view](/docs/observability/live-view).
