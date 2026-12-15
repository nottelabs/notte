---
title: Cloudflare Web Bot Auth
description: Sign every request of a session as Notte, a verified bot, so Cloudflare-protected sites let it through without bot challenges.
type: guide
reviewed: 2026-12-08
related:
  - stealth
  - stealth/proxies
  - stealth/captcha-solving
  - sessions/configuration
---

Many sites use Cloudflare's [Web Bot Auth](https://webbotauth.io) to tell trusted automated services from unwanted bots. Notte is registered as a verified bot in Cloudflare's registry. With `web_bot_auth=True`, a session proves that identity on every request, and sites that trust verified bots let it through. This proves who you are, while [stealth](/docs/stealth) hides it and [proxies](/docs/stealth/proxies) change your IP. You can combine all three.

Web Bot Auth uses [HTTP Message Signatures (RFC 9421)](https://datatracker.ietf.org/doc/html/rfc9421):

1. You start a session with `web_bot_auth=True`.
2. Notte signs every HTTP request that leaves the browser with its registered key.
3. Cloudflare checks the signature against its verified bots list and recognizes Notte.
4. The request passes without a bot challenge.

Use it to scrape Cloudflare-protected sites that recognize verified bots, to keep agents from getting stuck on Cloudflare interstitial pages, and to collect data from protected endpoints without a person stepping in.

## Before you begin

Put your API key in `NOTTE_API_KEY`, and install the Python SDK:

```bash
pip install notte-sdk
```

## Sign a session's requests

Pass `web_bot_auth=True` when you start the session. There is nothing else to set up.

```python file=web_bot_auth.py
from notte_sdk import NotteClient

client = NotteClient()

with client.Session(web_bot_auth=True) as session:
    page = session.page
    page.goto("https://example.com")
    # Every request is signed
```

It works with the other session options. This example adds residential proxies and the live viewer:

```python file=web_bot_auth_full.py
from notte_sdk import NotteClient

client = NotteClient()

with client.Session(
    web_bot_auth=True,
    proxies=True,
    open_viewer=True,
) as session:
    page = session.page

    # Open a Cloudflare-protected site
    page.goto("https://example.com")

    # Use the page as usual
    page.click("a[href='/dashboard']")
    page.wait_for_load_state("networkidle")

    print("Successfully accessed protected content!")
```

## Check that it worked

[webbotauth.io/test](https://webbotauth.io/test) shows whether incoming requests carry valid signatures. Open it in a session with Web Bot Auth and look at the result.

```python file=verify_web_bot_auth.py
from notte_sdk import NotteClient

client = NotteClient()

with client.Session(web_bot_auth=True, open_viewer=True) as session:
    page = session.page
    page.goto("https://webbotauth.io/test")
    page.screenshot(path="web_bot_auth_test.png")
    print("Check the screenshot to verify authentication status")
```

## Troubleshooting

### The site still shows a bot challenge

Web Bot Auth only helps on sites in Cloudflare's verified bots program, and the site must trust Notte as a verified bot. It does not replace other anti-detection on sites that do not use it. Keep [stealth](/docs/stealth), [proxies](/docs/stealth/proxies) and [CAPTCHA solving](/docs/stealth/captcha-solving) on.

### The site sees the session as Notte

That is how Web Bot Auth works: every signed request identifies Notte. Leave `web_bot_auth` off when the site should not know the traffic comes from Notte.

## Learn more

- [Cloudflare blog: verified bots with cryptography](https://blog.cloudflare.com/verified-bots-with-cryptography/)
- [HTTP Message Signatures, RFC 9421](https://datatracker.ietf.org/doc/html/rfc9421)
- [Web Bot Auth IETF draft](https://datatracker.ietf.org/doc/html/draft-meunier-web-bot-auth-architecture)
- [WebBotAuth.io](https://webbotauth.io)
