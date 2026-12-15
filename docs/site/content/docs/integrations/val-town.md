---
title: Val Town
description: Run a Notte browser task from a Val Town HTTP trigger, with no browser binary in Val Town.
type: guide
reviewed: 2026-12-08
readFirst:
  - sessions/lifecycle
related:
  - integrations
  - reference/api/sessions
  - reference/api/page
---

[Val Town](https://docs.val.town/vals/http) runs TypeScript HTTP handlers on Deno. The [Val Town example](https://github.com/nottelabs/notte/tree/main/examples/valtown) opens a Notte browser, reads a page title, and closes the session before it returns JSON. The handler uses Deno's built-in `fetch` with Notte's session and page APIs, so Val Town needs no browser binary or filesystem access.

## Before you begin

You need:

- A [Val Town](https://www.val.town/) account.
- A Notte API key, from the [API keys page](https://console.notte.cc/apikeys).

## Create the val

1. Create a val at [val.town/new](https://www.val.town/new).
2. Copy the example's `main.ts` into a file and add an HTTP trigger.
3. In the val's **Environment Variables** sidebar, set `NOTTE_API_KEY` to your Notte API key, and `NOTTE_VALTOWN_TOKEN` to a private invocation token you choose.

See Val Town's [environment variables guide](https://docs.val.town/reference/environment-variables) to manage these keys.

## Call the trigger

Send a POST request to the trigger URL with your invocation token:

```bash
curl -X POST "$VAL_TRIGGER_URL" \
  -H "Authorization: Bearer $NOTTE_VALTOWN_TOKEN"
```

Requests without the token cannot create browser sessions. The sample visits `https://example.com`. Edit its task to browse another page. Cleanup runs on success and on failure.

## Check that it worked

The response contains `title` and the `session_id` of the closed browser. The example's README has offline and live verification commands.
