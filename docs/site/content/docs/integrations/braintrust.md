---
title: Braintrust
description: Trace Notte browser tasks in Braintrust and find each run by its session ID.
type: guide
reviewed: 2026-12-08
readFirst:
  - sessions/lifecycle
related:
  - integrations
  - integrations/laminar
  - integrations/traceroot
  - observability/recordings
---

[Braintrust](https://www.braintrust.dev/docs/instrument/trace-application-logic) records traces of your app's logic. The [Braintrust example](https://github.com/nottelabs/notte/tree/main/examples/braintrust) traces a Notte browser task in Python and TypeScript. Each trace has its timing, the Notte session ID when there is one, and the page title on success or the error details on failure.

## Before you begin

You need:

- A Notte API key in `NOTTE_API_KEY`, from the [API keys page](https://console.notte.cc/apikeys).
- A Braintrust API key in `BRAINTRUST_API_KEY`, from [Braintrust API keys](https://www.braintrust.dev/app/~/configuration/org/api-keys).
- Optionally, a project name in `BRAINTRUST_PROJECT`. It defaults to `notte-integration-tests`, and Braintrust creates the project if it does not exist.
- For Python, Python 3.11 or later and [uv](https://docs.astral.sh/uv/). For TypeScript, Node.js 24 or later.

Clone the [Notte repository](https://github.com/nottelabs/notte) and open `examples/braintrust`. Its README has the install commands and the complete projects.

## Trace a browser task

The example opens a page, reads its title, and flushes the trace before it exits. Run it from `examples/braintrust`:

```bash tab=Python
uv sync --locked
uv run python python/demo.py
```

```bash tab=TypeScript
cd typescript
npm ci
npm start
```

Each attempt gets its own browser and closes it on success or error. To see model calls next to the browser work, keep your model provider's instrumentation inside the browser span.

## Check that it worked

The example returns a `trace_url`. Open it to see the result, or filter your project's logs by `metadata.session_id`.
