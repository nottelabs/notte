---
title: Stealth
description: See which anti-detection features every session gets, pick a proxy country, turn on Advanced Stealth, and test a session against bot detectors.
type: guide
reviewed: 2026-12-08
readFirst:
  - sessions/configuration
related:
  - stealth/proxies
  - stealth/captcha-solving
  - stealth/cloudflare-web-bot-auth
  - logins/profiles
---

Every Notte session is set up to avoid anti-bot systems, with no code on your side. This page lists what is on by default, the few options that change it, and what stealth cannot do. To prove who you are instead of hiding it, see [Cloudflare Web Bot Auth](/docs/stealth/cloudflare-web-bot-auth).

Every session gets:

- **A coherent browser fingerprint.** A realistic, recent Chrome desktop fingerprint (user agent, platform, screen and graphics hardware) that stays consistent with itself.
- **Location matching.** Timezone, locale and geolocation follow the session's proxy exit IP.
- **Residential proxies**, on by default (`proxies=True`). See [Proxies](/docs/stealth/proxies).
- **CAPTCHA solving**, on by default (`solve_captchas=True`). See [CAPTCHA solving](/docs/stealth/captcha-solving).
- **Ad and tracker blocking**, on by default (`block_ads=True`). See [Ad blocking](/docs/stealth/ad-blocking).

## Before you begin

Put your API key in `NOTTE_API_KEY`, and install the SDK:

```bash tab=Python
pip install notte-sdk
```

```bash tab=TypeScript
npm install notte-sdk
```

## Start a stealth session

Stealth is on by default, so a plain session already has it.

```python tab=Python file=session.py
from notte_sdk import NotteClient

client = NotteClient()

# The session stops when the context manager exits
with client.Session(idle_timeout_minutes=2) as session:
    print(session.status())
```

```typescript tab=TypeScript file=session.ts
import { NotteClient } from "notte-sdk";

const client = new NotteClient();

// The session stops when the callback exits
await client.Session({ idle_timeout_minutes: 2 }).use(async (session) => {
  console.log(await session.status());
});
```

## Pick the proxy country

Residential proxies exit in the US by default. Pick the country that matches your target site. The fingerprint's timezone and locale follow it.

```python tab=Python file=country_proxy.py
from notte_sdk import NotteClient
from notte_sdk.types import NotteProxy, ProxySettings

client = NotteClient()

# Shorthand: a country code
with client.Session(proxies="fr") as session:
    session.execute(type="goto", url="https://example.com")

# Same thing, explicit form
proxies: list[ProxySettings] = [NotteProxy.from_country("fr")]
with client.Session(proxies=proxies) as session:
    session.execute(type="goto", url="https://example.com")
```

```typescript tab=TypeScript file=country_proxy.ts
import { NotteClient, type NotteProxy } from "notte-sdk";

const client = new NotteClient();

// Route the session through a French residential proxy
const proxies: NotteProxy[] = [{ type: "notte", country: "fr" }];
await client.Session({ proxies }).use(async (session) => {
  await session.execute({ type: "goto", url: "https://example.com" });
});
```

To use a different exit IP per session, start each session with its own country, for example `proxies="us"` for one and `proxies="gb"` for the next.

### Compare locations across sessions

To check localized content, open a separate session for each country. Finish the first run before starting the next. Selecting a country does not guarantee a different IP address on every run.

```python tab=Python
from notte_sdk import NotteClient

client = NotteClient()
for country in ("fr", "us"):
    with client.Session(proxies=country) as session:
        session.execute(type="goto", url="https://example.com")
        print(country, session.session_id)
```

```typescript tab=TypeScript
import { NotteClient } from "notte-sdk";

const client = new NotteClient();
for (const country of ["fr", "us"] as const) {
  await client.Session({ proxies: [{ type: "notte", country }] }).use(async (session) => {
    await session.execute({ type: "goto", url: "https://example.com" });
    console.log(country, session.getId());
  });
}
```

## Turn on Advanced Stealth

For sites with sophisticated bot detection, `advanced_stealth=True` runs the session in Notte's highest-fidelity browser environment. It is only available to approved workspaces. Email [hello@notte.cc](mailto:hello@notte.cc) to enable it.

```python file=advanced_stealth.py
from notte_sdk import NotteClient

client = NotteClient()

# Advanced Stealth requires approval for your workspace
with client.Session(advanced_stealth=True, open_viewer=True) as session:
    page = session.page
    page.goto("https://example.com")
```

## Match the viewport to real devices

Use a common screen resolution, such as 1920×1080 for a desktop or 1366×768 for a laptop.

```python tab=Python file=match_viewport.py
from notte_sdk import NotteClient

client = NotteClient()

# Desktop
with client.Session(proxies=True, viewport_width=1920, viewport_height=1080) as desktop:
    pass

# Laptop
with client.Session(viewport_width=1366, viewport_height=768) as laptop:
    pass
```

```typescript tab=TypeScript file=match_viewport.ts
import { NotteClient } from "notte-sdk";

const client = new NotteClient();

// Desktop
await client.Session({ proxies: true, viewport_width: 1920, viewport_height: 1080 }).use(async () => {});

// Laptop
await client.Session({ viewport_width: 1366, viewport_height: 768 }).use(async () => {});
```

Keep the generated user agent unless the target requires a specific one. A custom `user_agent` replaces one part of Notte's fingerprint and can make it disagree with the browser version, platform or other properties. Test the complete fingerprint before you use an override in production.

## Act like a person

Instant, back-to-back actions look automated. Add short, random delays between actions.

```python file=realistic_behavior.py
import random
import time

from notte_sdk import NotteClient

client = NotteClient()

with client.Session() as session:
    page = session.page
    page.goto("https://example.com")

    page.click("button")
    time.sleep(random.uniform(0.5, 1.5))
    page.fill("input", "text")
```

## Check that it worked

Open a detection test page in a fresh session, such as [bot.sannysoft.com](https://bot.sannysoft.com/), [areyouheadless](https://arh.antoinevastel.com/bots/areyouheadless) or the [Fingerprint demo](https://fingerprint.com/demo/). Inspect the fingerprint in the [live view](/docs/observability/live-view), and keep a screenshot or [recording](/docs/observability/recordings) of the result. A good result on a detector does not guarantee access to your target site.

## Troubleshooting

### The site still blocks the session

Stealth helps avoid detection, but it cannot get past login rate limits, behavioral analysis, IP-based blocks or every CAPTCHA. Space out login attempts, add delays between actions, try another proxy country, and keep CAPTCHA solving on. For sites in Cloudflare's verified bots program, use [Web Bot Auth](/docs/stealth/cloudflare-web-bot-auth).

### The fingerprint looks inconsistent

You set a custom `user_agent`. Remove it and keep Notte's generated one.
