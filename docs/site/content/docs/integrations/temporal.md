---
title: Temporal
description: Run Notte browser tasks as Temporal Activities, with retries and a session per attempt.
type: guide
reviewed: 2026-12-08
readFirst:
  - control/cdp
related:
  - integrations
  - integrations/trigger
  - sessions/lifecycle
---

[Temporal](https://docs.temporal.io/activities) runs durable workflows. The `examples/temporal` project in the [Notte repository](https://github.com/nottelabs/notte) runs a Notte browser task as a Temporal Activity: it reads a page title through Playwright and returns the result to a Workflow. You need no local browser. It is TypeScript only.

## Before you begin

You need:

- Node.js 24 or later.
- A Notte API key in `NOTTE_API_KEY`, from the [API keys page](https://console.notte.cc/apikeys).
- The [Temporal CLI](https://docs.temporal.io/cli).

Clone the Notte repository and open `examples/temporal`.

## Run the workflow

Use three terminals in `examples/temporal`.

1. Start a local Temporal server:

   ```bash
   temporal server start-dev
   ```

2. Build the project and start the worker:

   ```bash
   npm ci
   npm run build
   export NOTTE_API_KEY=...
   npm run worker
   ```

3. Start the workflow:

   ```bash
   npm start
   ```

## Retries and browser ownership

Browser calls run inside the Activity, outside deterministic Workflow code. Each attempt creates a new Notte session and closes it on success or failure. A three-minute session limit ends the browser if the worker process dies before cleanup.

The Workflow allows up to three Activity attempts. Keep actions with external side effects out of retried Activities unless they are idempotent.

## Check that it worked

The result printed by `npm start` contains `title: "Example Domain"` and the `session_id` of the stopped session.
