---
title: Tzafon Lightcone
description: Run a Northstar computer use loop through Lightcone on a Notte cloud browser.
type: guide
reviewed: 2026-12-08
readFirst:
  - control/cdp
related:
  - integrations
  - integrations/claude-computer-use
  - control/cdp
---

[Lightcone](https://docs.lightcone.ai/) sends screenshots to Tzafon's Northstar model and returns its actions. The [Tzafon example](https://github.com/nottelabs/notte/tree/main/examples/tzafon) performs those actions in a Notte browser, in Python and TypeScript. It copies a visible random code into a local form, then checks that the form accepted it.

## Before you begin

You need:

- A Notte API key in `NOTTE_API_KEY`, from the [API keys page](https://console.notte.cc/apikeys).
- A Tzafon API key in `TZAFON_API_KEY`, from your [Lightcone dashboard](https://lightcone.ai/dashboard).
- For Python, Python 3.11 or later and [uv](https://docs.astral.sh/uv/). For TypeScript, Node.js 24 or later.

Clone the [Notte repository](https://github.com/nottelabs/notte).

## Run the example

Run the Python version from `examples/tzafon`, or the TypeScript version from `examples/tzafon/typescript`:

```bash tab=Python
uv sync --locked
uv run --locked python python/demo.py
```

```bash tab=TypeScript
npm ci
npm start
```

The browser closes on success or failure. The form example supports clicking, typing, Enter and Tab, waiting and screenshots. The [README](https://github.com/nottelabs/notte/tree/main/examples/tzafon) lists the supported actions and verification commands.

## Check that it worked

The result includes `output: "Accepted"`, the names of the actions performed and the session ID.
