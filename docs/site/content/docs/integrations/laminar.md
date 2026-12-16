---
title: Laminar
description: Trace Notte browser tasks in Laminar with a manual span per run.
type: guide
reviewed: 2026-12-08
readFirst:
  - control/cdp
related:
  - integrations
  - integrations/braintrust
  - integrations/traceroot
  - control/cdp
---

[Laminar](https://laminar.sh/docs/overview) records traces for AI agents. The [Laminar example](https://github.com/nottelabs/notte/tree/main/examples/laminar) traces a browser task that runs on Notte, in Python and TypeScript.

## Before you begin

You need:

- A Notte API key in `NOTTE_API_KEY`, from the [API keys page](https://console.notte.cc/apikeys).
- A Laminar project API key in `LMNR_PROJECT_API_KEY`, from your [Laminar project settings](https://laminar.sh/projects).
- For Python, Python 3.11 or later and [uv](https://docs.astral.sh/uv/). For TypeScript, Node.js 24 or later.

Clone the [Notte repository](https://github.com/nottelabs/notte).

## Trace a browser task

Run the Python version from `examples/laminar`, or the TypeScript version from `examples/laminar/typescript`:

```bash tab=Python
uv sync --locked
uv run python read_page.py
```

```bash tab=TypeScript
npm ci
npm start
```

The example visits `https://example.com`. Pass another URL as the command's argument.

## How it connects

- Each run creates one Notte session, connects Playwright over [CDP](/docs/control/cdp), and closes the browser on success or failure.
- A manual Laminar span records the hostname, the title and the Notte session ID.
- Automatic instrumentation is off, so the authenticated CDP URL stays out of traces.
- The command flushes tracing before it exits.

To trace your own tasks, see Laminar's [manual span guide](https://laminar.sh/docs/sdk/manual-spans).

## Check that it worked

The command prints the page title, the browser session ID and the trace ID. In your Laminar project, find the `notte.read_page` span. The example's README has live verification commands.
