---
title: Ad blocking
description: Keep the built-in ad and tracker blocking on for faster, cleaner pages, or turn it off when a site breaks without its scripts.
type: guide
reviewed: 2026-12-08
related:
  - sessions/configuration
  - stealth/proxies
  - stealth
---

Every Notte-hosted session blocks ads and trackers by default, with Basic filtering. Pages load faster, use less proxy bandwidth, are easier to extract from, and hit fewer ad-related JavaScript errors. The `block_ads` session option controls it and defaults to `true`. It does not apply to browsers you connect over CDP from [another provider](/docs/control/external-providers).

## Before you begin

Put your API key in `NOTTE_API_KEY`, and install the SDK:

```bash tab=Python
pip install notte-sdk
```

```bash tab=TypeScript
npm install notte-sdk
```

## Turn ad blocking off

Set `block_ads` to `false` when a site breaks without its ad or tracking scripts.

```python tab=Python file=ad_blocking.py
from notte_sdk import NotteClient

client = NotteClient()

# Ad blocking is on by default
with client.Session() as default_session:
    default_session.execute(type="goto", url="https://example.com")

# Turn it off when a site needs its ads or trackers to load
with client.Session(block_ads=False) as session:
    session.execute(type="goto", url="https://example.com")
```

```typescript tab=TypeScript file=ad_blocking.ts
import { NotteClient } from "notte-sdk";

const client = new NotteClient();

// Ad blocking is on by default
await client.Session().use(async (s) => {
  await s.execute({ type: "goto", url: "https://example.com" });
});

// Turn it off when a site needs its ads or trackers to load
await client.Session({ block_ads: false }).use(async (s) => {
  await s.execute({ type: "goto", url: "https://example.com" });
});
```

```bash tab=cURL
curl -X POST https://api.notte.cc/sessions/start \
  -H "Authorization: Bearer $NOTTE_API_KEY" \
  -H "Content-Type: application/json" \
  -d '{"block_ads": false}'
```

## Check that it worked

Open the same ad-heavy page in a session with and without `block_ads`, and compare them in the [live view](/docs/observability/live-view). With blocking on, ad slots are empty or missing.

## Troubleshooting

### A page is broken or a button does nothing

The site depends on a script that ad blocking removed. Start the session with `block_ads=False`.
