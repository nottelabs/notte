---
title: Mastra
description: Give Mastra agents a browser by connecting MCPClient to the Notte MCP server.
type: guide
reviewed: 2026-12-08
readFirst:
  - mcp
related:
  - mcp
  - integrations/vercel-ai-sdk
  - functions
---

[Mastra](https://mastra.ai/) connects agents to MCP servers through `MCPClient`. Point it at the [Notte MCP server](/docs/mcp) and every agent in your Mastra app can drive a browser.

## Before you begin

You need:

- A Notte API key in `NOTTE_API_KEY`, from the [API keys page](https://console.notte.cc/apikeys).
- An API key for the model you call. This page uses Anthropic, in `ANTHROPIC_API_KEY`.

Put both in your `.env` file:

```bash
NOTTE_API_KEY=your-notte-api-key
ANTHROPIC_API_KEY=your-anthropic-api-key
```

Install Mastra, its MCP package and the Anthropic provider:

```bash
npm install @mastra/core @mastra/mcp @ai-sdk/anthropic
```

## Attach the Notte MCP server

Add Notte as a server in `MCPClient`, with your API key as a bearer token, and give its tools to an agent.

```typescript file=notte-mastra.ts
import { anthropic } from "@ai-sdk/anthropic";
import { Agent } from "@mastra/core/agent";
import { MCPClient } from "@mastra/mcp";

const mcp = new MCPClient({
  servers: {
    notte: {
      url: new URL("https://api.notte.cc/mcp"),
      requestInit: {
        headers: { Authorization: `Bearer ${process.env.NOTTE_API_KEY}` },
      },
    },
  },
});

const agent = new Agent({
  name: "notte-browser-agent",
  instructions: "You browse the web using the Notte tools.",
  model: anthropic("claude-haiku-5-5"),
  tools: await mcp.listTools(),
});

const result = await agent.generate(
  "What is the main heading on https://example.com?",
  { maxSteps: 6 },
);

console.log(result.text);

await mcp.disconnect();
```

`listTools()` returns every Notte tool, namespaced as `notte_*`, ready for an agent's `tools`. To attach the server per request instead of when you build the agent, use `listToolsets()`.

## Check that it worked

The program prints the page's main heading, `Example Domain`. The browser session the agent used shows in [Sessions](https://console.notte.cc/sessions) in the Notte Console.
