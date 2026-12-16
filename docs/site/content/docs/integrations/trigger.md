---
title: Trigger.dev
description: Run durable, retried browser tasks with Trigger.dev on Notte cloud browsers.
type: guide
reviewed: 2026-12-08
readFirst:
  - control/cdp
related:
  - integrations
  - integrations/temporal
  - functions/schedules
  - sessions/lifecycle
---

[Trigger.dev](https://trigger.dev/) schedules and retries background tasks. The `examples/trigger` project in the [Notte repository](https://github.com/nottelabs/notte) defines a task that connects Playwright to a Notte cloud browser and returns the page title. The browser runs in Notte, so you need no local browser. It is TypeScript only.

## Before you begin

You need:

- Node.js 24 or later.
- A Notte API key in `NOTTE_API_KEY`, from the [API keys page](https://console.notte.cc/apikeys).
- A [Trigger.dev project](https://cloud.trigger.dev), with its ref in `TRIGGER_PROJECT_REF` and its development secret key in `TRIGGER_SECRET_KEY`.

## Start the dev server

Clone the Notte repository and start the example from `examples/trigger`:

```bash
git clone https://github.com/nottelabs/notte.git
cd notte/examples/trigger
npm ci
export NOTTE_API_KEY=...
export TRIGGER_PROJECT_REF=...
export TRIGGER_SECRET_KEY=...
npm run dev
```

The Trigger.dev CLI asks you to log in. For non-interactive use, set `TRIGGER_ACCESS_TOKEN` from your [personal access tokens](https://cloud.trigger.dev/account/tokens).

## Run a browser task

In your project's development dashboard, test the `notte-read-page` task with this payload:

```json
{"url": "https://example.com"}
```

Each attempt creates its own Notte session and closes it when the handler returns or throws. The example allows up to three attempts and only reads pages.

> [!WARNING]
> Automatic retries run your task again from the start. Keep actions with external side effects, such as submitting a form, out of retried tasks unless they are idempotent.

## Deploy

Follow [Trigger.dev's deployment guide](https://trigger.dev/docs/deploy) and set `NOTTE_API_KEY` in the target environment.

## Check that it worked

The run's output contains `title: "Example Domain"` and the `session_id` of the stopped session. That session shows as closed in [Sessions](https://console.notte.cc/sessions) in the Notte Console.
