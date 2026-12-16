---
title: Cookies
description: Save a session's cookies to a file, load them into later sessions, and import cookies from your own browser to skip logins.
type: guide
reviewed: 2026-12-08
readFirst:
  - logins/browser-state
related:
  - logins/profiles
  - logins/vaults
  - sessions/configuration
  - sessions/lifecycle
---

Cookies carry most logins. Save them from one session and load them into the next, and the next session starts signed in. You keep the cookie file yourself; to have Notte keep cookies and web storage for you, use a [profile](/docs/logins/profiles). [Browser state](/docs/logins/browser-state) compares cookies with profiles, vaults, personas and Managed Auth.

## Before you begin

Put your API key in `NOTTE_API_KEY`, and install the SDK:

```bash tab=Python
pip install notte-sdk
```

```bash tab=TypeScript
npm install notte-sdk
```

## Persist cookies with a cookie file

Pass `cookie_file` when you start the session. The SDK loads the cookies from the file when the session starts and saves them back when it ends.

```python tab=Python file=cookie_file.py
from notte_sdk import NotteClient

client = NotteClient()

# Cookies are loaded at start and saved when the session ends
with client.Session(cookie_file="cookies.json") as session:
    page = session.page
    page.goto("https://example.com/login")

    # Log in once; the cookies are captured
    page.fill('input[name="email"]', "user@example.com")
    page.fill('input[name="password"]', "password")
    page.click('button[type="submit"]')

# The next session starts signed in
with client.Session(cookie_file="cookies.json") as session:
    page = session.page
    page.goto("https://example.com/dashboard")
```

```typescript tab=TypeScript file=cookie-file.mts
import { NotteClient } from "notte-sdk";

const client = new NotteClient();

// Cookies are loaded at start and saved when the session ends
await client.Session({ cookie_file: "cookies.json" }).use(async (session) => {
  const page = await session.page();
  await page.goto("https://example.com");
});
```

## Save and load cookies yourself

For more control, read the cookies with `get_cookies()` and write them into a new session with `set_cookies()`.

```python tab=Python file=manual_cookies.py
import json

from notte_sdk import NotteClient

client = NotteClient()

# Save cookies from a session
with client.Session() as session:
    session.execute(type="goto", url="https://example.com")
    # ... log in ...
    with open("cookies.json", "w") as f:
        json.dump(session.get_cookies(), f)

# Load them into a new session
with client.Session() as session:
    with open("cookies.json") as f:
        session.set_cookies(cookies=json.load(f))
    session.execute(type="goto", url="https://example.com/dashboard")
```

```typescript tab=TypeScript file=manual-cookies.mts
import { readFileSync, writeFileSync } from "node:fs";
import { NotteClient } from "notte-sdk";

const client = new NotteClient();

// Save cookies from a session
await client.Session().use(async (session) => {
  await session.execute({ type: "goto", url: "https://example.com" });
  // ... log in ...
  writeFileSync("cookies.json", JSON.stringify(await session.getCookies()));
});

// Load them into a new session
await client.Session().use(async (session) => {
  await session.setCookies(JSON.parse(readFileSync("cookies.json", "utf-8")));
  await session.execute({ type: "goto", url: "https://example.com/dashboard" });
});
```

```bash tab=cURL
# Read the cookies of a running session
curl "https://api.notte.cc/sessions/$SESSION_ID/cookies" \
  -H "Authorization: Bearer $NOTTE_API_KEY"

# Write cookies into a running session
curl -X POST "https://api.notte.cc/sessions/$SESSION_ID/cookies" \
  -H "Authorization: Bearer $NOTTE_API_KEY" \
  -H "Content-Type: application/json" \
  -d '{"cookies": [{"name": "name", "value": "value", "domain": ".google.com", "path": "/",
       "httpOnly": false, "sameSite": "Lax", "secure": true, "expires": -1}]}'
```

## Upload cookies you already have

Pass a list of cookies to `set_cookies()`, then open the site. This example signs in to GitHub with a cookie and checks the result. You can also pass `cookie_file="path/to/cookies.json"` instead.

```python file=upload_cookies.py
from typing import Any

from notte_sdk import NotteClient

cookies: list[dict[str, Any]] = [
    {
        "name": "sb-db-auth-token",
        "value": "base64-cookie-value",
        "domain": "github.com",
        "path": "/",
        "expires": 9778363203.913704,
        "httpOnly": False,
        "secure": False,
        "sameSite": "Lax",
    }
]

client = NotteClient()
with client.Session() as session:
    session.set_cookies(cookies=cookies)

    session.execute(type="goto", url="https://github.com/nottelabs/notte")
    repo_info = session.scrape(instructions="extract the repo info and whether the user is logged in")

    # read the cookies back from the session
    cookies_resp = session.get_cookies()
```

A cookie file is a JSON array of cookie objects:

```json
[
  {
    "name": "session_id",
    "value": "abc123",
    "domain": ".example.com",
    "path": "/",
    "expires": 1735689600,
    "httpOnly": true,
    "secure": true
  }
]
```

## Export cookies from your own browser

Sign in once in a local browser and save its cookies to a file. This script uses `patchright`, a drop-in replacement for Playwright, opens GitHub's login page and waits for you to sign in.

```python file=extract_cookies_local.py
import json
from pathlib import Path

from patchright.sync_api import sync_playwright

cookie_path = Path("github_cookies.json")

with sync_playwright() as playwright:
    browser = playwright.chromium.launch(headless=False)
    context = browser.new_context()
    page = context.new_page()
    page.goto("https://github.com/login")

    print("Please log into GitHub in the browser window...")
    input("Press Enter after you've logged in...")

    cookies = context.cookies(urls=["https://github.com"])
    if cookies:
        cookie_path.write_text(json.dumps(cookies, indent=4))
        print(f"Cookies saved to {cookie_path}")
    else:
        print("No cookies found to save.")
```

To export cookies from a Notte session instead, open the page and call `get_cookies()`:

```python file=extract_cookies_notte.py
import json

from notte_sdk import NotteClient

client = NotteClient()
with client.Session() as session:
    session.observe(url="https://google.com/travel/flights")
    with open("cookies.json", "w") as f:
        json.dump(session.get_cookies(), f)
```

## Keep cookie files safe

A cookie file holds live logins.

- Store cookie files outside version control, and add them to `.gitignore`.
- Rotate cookies regularly for sensitive services, and use separate files per environment.
- Watch cookie expiry dates, refresh cookies automatically in long-running systems, and keep a backup of a valid set.

## Check that it worked

Open a page that shows whether you are signed in, as the GitHub example does with `scrape()`, or read `get_cookies()` and check that your cookies are listed for the site's domain.

## Troubleshooting

### The session is not signed in

The cookies have expired. Export a fresh set from a signed-in browser.

### The cookies do not load

The file is not a valid JSON array of cookie objects. Check its format against the example in [Upload cookies you already have](#upload-cookies-you-already-have).

### Only part of the site is signed in

Some required cookies are missing. Export every cookie for the site, not only the session cookie. If the site also keeps its login in local storage, use a [profile](/docs/logins/profiles).

### The site ignores the cookies

The cookie domains do not match the site. Check that each cookie's `domain` matches the host you open, for example `.example.com` for `www.example.com`.
