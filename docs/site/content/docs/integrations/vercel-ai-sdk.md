---
title: Vercel AI SDK
description: Give a Vercel AI SDK agent a browser by loading the Notte MCP server's tools into generateText or streamText.
type: guide
reviewed: 2026-12-08
readFirst:
  - mcp
related:
  - mcp
  - integrations/mastra
  - control/puppeteer
  - data/fetch
---

The [Vercel AI SDK](https://ai-sdk.dev/) can load tools from an MCP server and pass them straight to `generateText` or `streamText`. Point its MCP client at the [Notte MCP server](/docs/mcp) and your TypeScript agent gets a browser.

## Before you begin

You need:

- A Notte API key in `NOTTE_API_KEY`, from the [API keys page](https://console.notte.cc/apikeys).
- An API key for the model you call. This page uses Anthropic, in `ANTHROPIC_API_KEY`.

Put both in your `.env` file:

```bash
NOTTE_API_KEY=your-notte-api-key
ANTHROPIC_API_KEY=your-anthropic-api-key
```

Install the AI SDK, its MCP client and the MCP SDK:

```bash
npm install ai @ai-sdk/mcp @ai-sdk/anthropic @modelcontextprotocol/sdk
```

## Attach the Notte MCP server

Create an MCP client for `https://api.notte.cc/mcp` with your API key as a bearer token, load its tools, and pass them to the model.

```typescript file=notte-ai-sdk.ts
import { anthropic } from "@ai-sdk/anthropic";
import { createMCPClient } from "@ai-sdk/mcp";
import { StreamableHTTPClientTransport } from "@modelcontextprotocol/sdk/client/streamableHttp.js";
import { generateText, stepCountIs } from "ai";

const mcp = await createMCPClient({
  transport: new StreamableHTTPClientTransport(new URL("https://api.notte.cc/mcp"), {
    requestInit: {
      headers: { Authorization: `Bearer ${process.env.NOTTE_API_KEY}` },
    },
  }),
});

const tools = await mcp.tools();

const result = await generateText({
  model: anthropic("claude-haiku-5-5"),
  tools,
  stopWhen: stepCountIs(6),
  prompt: "What is the main heading on https://example.com?",
});

console.log(result.text);

await mcp.close();
```

`stopWhen: stepCountIs(6)` caps the agent at six steps. Close the MCP client when you are done.

## Check that it worked

The program prints the page's main heading, `Example Domain`. The browser session the agent used shows in [Sessions](https://console.notte.cc/sessions) in the Notte Console.

## Troubleshooting

### `experimental_createMCPClient` is not exported from `ai`

You follow an older guide. The MCP client now lives in `@ai-sdk/mcp`: import `createMCPClient` from there, as above.
