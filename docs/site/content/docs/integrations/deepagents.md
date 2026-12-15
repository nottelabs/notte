---
title: Deep Agents
description: Give LangChain Deep Agents a Notte cloud browser through the MCP adapter, in Python or TypeScript.
type: guide
reviewed: 2026-12-08
readFirst:
  - mcp
related:
  - integrations/langchain
  - mcp
  - sessions/lifecycle
---

[Deep Agents](https://docs.langchain.com/oss/python/deepagents/quickstart) combines LangChain models, tools and task delegation. The runnable [Python and TypeScript examples](https://github.com/nottelabs/notte/tree/main/examples/deepagents) connect its MCP adapter to the [Notte MCP server](/docs/mcp), so the agent browses on a Notte cloud browser. You need no local browser.

## Before you begin

You need:

- A Notte API key in `NOTTE_API_KEY`, from the [API keys page](https://console.notte.cc/apikeys).
- An [Anthropic API key](https://platform.claude.com/settings/keys) with model credits, in `ANTHROPIC_API_KEY`.
- Python 3.11 or later with uv, or Node.js 24 or later.
- A clone of the [Notte repository](https://github.com/nottelabs/notte).

## Run the example

In Python, open `examples/deepagents`. In TypeScript, open `examples/deepagents/typescript`. Then install and run:

```bash tab=Python
uv sync --frozen
uv run python agent.py
```

```bash tab=TypeScript
npm ci
npm start
```

The agent visits `https://example.com` and reports its title. Pass a task as the command's argument to browse another page. Set `DEEPAGENTS_MODEL` to use another Anthropic model.

## How it connects

The agent gets Notte's `browser_action`, `browser_observe` and `browser_scrape` tools over authenticated MCP. Each run creates one browser session, uses its ID in every browser call, and closes the session on success or failure.

To customize the adapter, see LangChain's [Python MCP](https://docs.langchain.com/oss/python/langchain/mcp) and [TypeScript MCP](https://docs.langchain.com/oss/javascript/langchain/mcp) guides.

## Check that it worked

The agent reports the title of `https://example.com`. The example's README has live verification commands, and the run shows as a closed session in [Sessions](https://console.notte.cc/sessions) in the Notte Console.
