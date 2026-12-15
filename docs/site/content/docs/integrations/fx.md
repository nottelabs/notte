---
title: fx
description: Embed the fx agent engine and give it a read_page tool that runs on its own Notte cloud browser.
type: guide
reviewed: 2026-12-08
readFirst:
  - control/cdp
related:
  - integrations
  - control/cdp
  - sessions/lifecycle
---

[fx](https://fx.sh/docs/lib) is Vercel Labs' coding agent. The [fx example](https://github.com/nottelabs/notte/tree/main/examples/fx) embeds its native Zig engine through `libfx` and gives it one `read_page` tool backed by a Notte browser. It is TypeScript only.

## Before you begin

You need:

- Node.js 24 or later.
- A Notte API key in `NOTTE_API_KEY`, from the [API keys page](https://console.notte.cc/apikeys).
- A configured model provider.

## Run the example

Clone the [Notte repository](https://github.com/nottelabs/notte) and follow `examples/fx/README.md`. It covers both the embedded engine and an MCP setup for the fx CLI.

## How the browser connects

- Each embedded request gets its own Notte session with a three-minute limit.
- The engine calls a Playwright tool over [CDP](/docs/control/cdp). The model gets page titles, never the CDP credentials.
- The connection, the engine and the browser close in `finally`, also after a provider error.

## Check that it worked

The tool returns the page title. The session shows as closed in [Sessions](https://console.notte.cc/sessions) in the Notte Console.

> [!NOTE]
> Tool calls, real browser results, redacted navigation errors and cleanup after a provider `401` are tested with a scripted model. Paid model turns, the fx CLI with an account, and hosted deployment are not tested yet.
