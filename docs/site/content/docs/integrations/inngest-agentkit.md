---
title: Inngest AgentKit
description: Give an Inngest AgentKit agent a browser tool that runs on a Notte cloud browser.
type: guide
reviewed: 2026-12-08
readFirst:
  - control/cdp
related:
  - integrations
  - control/cdp
  - sessions/lifecycle
---

[Inngest AgentKit](https://agentkit.inngest.com/) is a TypeScript framework for building agents with tools. The `examples/inngest` project in the [Notte repository](https://github.com/nottelabs/notte) gives a Claude agent a `page_title` tool that reads a page title through Playwright on a Notte browser. Each tool call gets its own cloud session, so you need no local browser.

## Before you begin

You need:

- Node.js 24 or later.
- A Notte API key in `NOTTE_API_KEY`, from the [API keys page](https://console.notte.cc/apikeys).
- An Anthropic API key in `ANTHROPIC_API_KEY`, from the [Claude Console](https://platform.claude.com/settings/keys).

## Run the example

Clone the Notte repository, install the example's dependencies, and start it:

```bash
git clone https://github.com/nottelabs/notte.git
cd notte/examples/inngest
npm ci
export NOTTE_API_KEY=...
export ANTHROPIC_API_KEY=...
npm start
```

The agent calls `page_title` for `https://example.com`. Each tool call starts its own Notte session and stops it on success or failure.

## Add your own browser actions

The tool handler is where the session runs. Extend it with the browser actions your agent needs, and keep the start and stop of the session inside the handler so every call cleans up after itself.

This example runs AgentKit directly. For durable execution and tracing, follow [AgentKit's Inngest setup](https://agentkit.inngest.com/getting-started/quick-start).

## Check that it worked

The tool result contains `title: "Example Domain"` and the `session_id` of the stopped session. That session shows as closed in [Sessions](https://console.notte.cc/sessions) in the Notte Console.
