---
title: Vercel Eve
description: Give a Vercel Eve agent a read_page tool that runs on its own Notte cloud browser.
type: guide
reviewed: 2026-12-08
readFirst:
  - control/cdp
related:
  - integrations
  - integrations/vercel-ai-sdk
  - control/cdp
---

[Vercel Eve](https://eve.dev/docs/tools) discovers the tools you write in your app's `agent/tools` directory. The [Eve example](https://github.com/nottelabs/notte/tree/main/examples/eve) registers a `read_page` tool that reads a page title through Playwright on a Notte browser. It is TypeScript only.

## Before you begin

You need:

- Node.js 24 or later.
- A Notte API key in `NOTTE_API_KEY`, from the [API keys page](https://console.notte.cc/apikeys).
- A model provider configured for Eve.

## Run the example

Clone the [Notte repository](https://github.com/nottelabs/notte) and follow `examples/eve/README.md` to run the example, or copy its tool into your own app's `agent/tools` directory.

## How the browser connects

- Each tool call creates a Notte session with a three-minute limit.
- The tool connects over [CDP](/docs/control/cdp), reads the page, and stops its session in `finally`, also after a navigation error.
- The CDP credentials stay in the app runtime. The model gets only the page title and the session ID.

## Check that it worked

The tool returns the page title and a `session_id`. That session shows as closed in [Sessions](https://console.notte.cc/sessions) in the Notte Console.

> [!NOTE]
> Eve compilation, real navigation, cancellation and cleanup are tested. Paid model turns and hosted deployment are not tested yet.
