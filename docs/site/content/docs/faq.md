---
title: FAQ
description: Short answers to common questions about Notte sessions, logins, stealth, debugging, functions and billing, each with a link to the details.
type: help
reviewed: 2026-12-07
related:
  - troubleshooting
  - reference/errors
  - sessions/lifecycle
---

For an error message, start at [Troubleshooting](/docs/troubleshooting) or [Errors](/docs/reference/errors).

## Sessions

### How long can a session run?

Your [plan](/docs/platform/limits) sets the maximum, up to 24 hours. A session ends after `max_duration_minutes` (15 by default, at most 1440), or after `idle_timeout_minutes` without any operation (3 by default, at most 30). You set both when you start the session and cannot change them later. See [Session lifecycle](/docs/sessions/lifecycle#timeouts).

### What happens to a session if my program crashes?

It keeps running, and Notte bills it, until its idle timeout closes it. Start sessions with a `with` block in Python or `use()` in TypeScript, which stop the session even when your code fails, and keep `idle_timeout_minutes` short. See [Sessions](/docs/sessions).

### Why did my session end?

Read `close_reason` in the session's status: `manual` (you stopped it), `idle_timeout`, `max_duration`, `error` or `unknown`. See [Session lifecycle](/docs/sessions/lifecycle#how-a-session-ends).

### How many sessions can I run at the same time?

Your plan sets how many sessions can be active at once. Over the limit, starting a session answers `429` with `NotteApiMaxActiveResourcesError`. Starting sessions is also rate limited per API key. See [API conventions](/docs/reference/api#rate-limits).

### Can I use Playwright or Puppeteer?

Yes. Every session has a `cdp_url`, and Playwright or Puppeteer connects to it over the Chrome DevTools Protocol. You can mix CDP control with Notte's own actions in the same session. See [CDP and Playwright](/docs/control/cdp).

## Logins and browser state

### How do I stay signed in from one session to the next?

Sign in once in a session started with a [profile](/docs/logins/profiles) and `persist: true`. Notte saves the cookies, local storage and session storage when the session ends. Start later sessions with the same profile. [Browser state](/docs/logins/browser-state) compares profiles with cookies and vaults.

### Can my agent sign in without seeing the password?

Yes. Store the login in a [vault](/docs/logins/vaults) and start the session with `vault_id`. Your code fills placeholders such as `EMAIL` and `PASSWORD`, and the vault puts the real values into the browser, outside the model's context.

## Stealth

### Does every session use a proxy?

Yes, by default. Sessions use Notte's residential proxies, exiting in the United States, and the fingerprint's timezone and locale follow the exit. Pass a country code to change the location, your own proxy, or `proxies=False`. See [Proxies](/docs/stealth/proxies).

### Does Notte solve CAPTCHAs?

Yes, by default. It solves reCAPTCHA v2, hCaptcha, Cloudflare Turnstile, press-and-hold and simple text challenges in the background. Some challenges, and custom CAPTCHA systems, cannot be solved. See [CAPTCHA solving](/docs/stealth/captcha-solving).

## Watch and debug

### Can I watch a session while it runs?

Yes. Set `open_viewer=True`, or open the session's `viewer_url`, to see the browser live. You can also embed the `viewer_url` in your own app with an iframe. See [Live view](/docs/observability/live-view).

### Is every session recorded?

Yes, unless you start it with `record_session=False`. After the session ends, `replay()` returns an MP4 and an HLS playlist. See [Recordings](/docs/observability/recordings).

## Functions

### What can I deploy as a function?

A Python file with a `run()` function. Notte hosts it, gives it an ID, and runs it when you call it over HTTP, from either SDK, or on a schedule. The TypeScript SDK can deploy and call functions, but the function code itself is Python. See [Functions](/docs/functions).

### Which time zone and cron format do schedules use?

UTC, and the six-field AWS EventBridge cron format, such as `0 9 ? * * *` for every day at 9:00. A five-field crontab expression is rejected. See [Schedules](/docs/functions/schedules).

## Billing and limits

### What does a session cost?

Notte bills browser time from the session's start until it ends. Proxy traffic adds $10 per GB on Notte's proxies, and CAPTCHA solves and AI actions add their own usage. Your plan sets the rates. See [Session lifecycle](/docs/sessions/lifecycle#what-you-pay-for) and [pricing](https://www.notte.cc/pricing).

### Am I billed for bandwidth on my own proxy?

Yes, at $0.20 per GB on the Startup plan, on top of what your provider charges. See [Proxies](/docs/stealth/proxies#proxy-billing).

### What happens when I hit a rate limit?

The API answers `429` with `NotteApiRateLimitExceededError` when you exceed a request window. Follow `Retry-After` if present, otherwise use exponential backoff. To raise your limits, [contact Notte](https://cal.com/team/notte/demo). See [API conventions](/docs/reference/api#rate-limits).

## Integrations

### Does Notte work with my agent framework?

Most likely. Anything that drives a browser over CDP, such as [Browser Use](/docs/integrations/browser-use), works with a Notte session, and frameworks like LangChain, crewAI and Mastra use Notte through its MCP server. See [Integrations](/docs/integrations).

### Where is the full API specification?

At [https://api.notte.cc/openapi.json](https://api.notte.cc/openapi.json). [API conventions](/docs/reference/api) covers authentication, pagination and errors, and [Sessions API](/docs/reference/api/sessions) documents the session endpoints.
