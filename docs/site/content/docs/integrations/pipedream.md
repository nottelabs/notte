---
title: Pipedream
description: Combine Notte browser tools with Pipedream connected-app tools in one app, over MCP.
type: guide
reviewed: 2026-12-08
readFirst:
  - mcp
related:
  - integrations
  - mcp
  - sessions/lifecycle
---

[Pipedream Connect](https://pipedream.com/docs/connect/mcp/developers) gives your app MCP tools for thousands of connected apps. The [Pipedream example](https://github.com/nottelabs/notte/tree/main/examples/pipedream) uses native MCP clients to connect the [Notte MCP server](/docs/mcp) and Pipedream in one application, in Python and TypeScript. It reads a page and discovers app tools. No model picks actions: you approve the one optional tool call yourself.

## Before you begin

You need:

- Python 3.11 or later with [uv](https://docs.astral.sh/uv/), or Node.js 24.8 or later.
- A Notte API key, from the [API keys page](https://console.notte.cc/apikeys).
- Your own Pipedream [project](https://pipedream.com/projects) and [OAuth client](https://pipedream.com/settings/api).

Set these environment variables:

| Variable | Value |
| - | - |
| `NOTTE_API_KEY` | Your Notte API key |
| `PIPEDREAM_CLIENT_ID` | Your Pipedream OAuth client ID |
| `PIPEDREAM_CLIENT_SECRET` | Your Pipedream OAuth client secret |
| `PIPEDREAM_PROJECT_ID` | Your Pipedream project ID |
| `PIPEDREAM_EXTERNAL_USER_ID` | The ID of your app's user in Pipedream |
| `PIPEDREAM_APP` | Optional. The app to list tools for. Defaults to `github` |

Keep these credentials on the server, and derive the external user ID from your app's authenticated user. Pipedream manages the app connections. Your Notte key only authenticates browser requests.

## Run the demo

Clone the [Notte repository](https://github.com/nottelabs/notte) and run the demo from `examples/pipedream`:

```bash tab=Python
uv sync --locked
uv run --locked python demo.py
```

```bash tab=TypeScript
npm ci
npm start
```

The demo reads `example.com` and lists the selected app's tools. Pipedream requests use its development environment. The example's browser has a three-minute lifetime and closes on success, failure or cancellation. It does not add a Notte OAuth UI.

## List the app's tools

Unset `PIPEDREAM_ACTION_FILE`, then run discovery mode. The JSON output then includes the tool names and input schemas from every discovery page.

```bash tab=Python
uv run --locked python demo.py --discover
```

```bash tab=TypeScript
npm start -- --discover
```

Discovery mode rejects an action file and never executes a tool call. Treat the app metadata as private.

## Call one tool

Discovery does not mean an advertised action is read-only. To call one tool:

1. Pick its name and input schema from the `--discover` output.
2. Get the approval it needs and complete its connection flow. Pipedream can return a hosted Connect Link when an action needs authorization. Discovery alone does not start OAuth.
3. Write a JSON object with `name` and `arguments` to a private file outside your checkout.
4. Set `PIPEDREAM_ACTION_FILE` to that file's path and run the demo again.

The example checks that the tool name was offered, rejects MCP errors, and discards the provider's output.

## Check that it worked

The demo returns a tool count, the ID of the stopped browser and, when you called a tool, a completion flag. The flag confirms a successful MCP response, not that the vendor applied the change. Check that in the connected app.
