---
title: Docker Sandboxes
description: Give coding agents running in local Docker Sandboxes Notte browser tools through the sbx MCP gateway.
type: guide
reviewed: 2026-12-08
readFirst:
  - mcp
related:
  - mcp
  - integrations/claude-code
  - sessions/lifecycle
---

[Docker Sandboxes](https://docs.docker.com/ai/sandboxes/install/) run coding agents such as Claude Code, Codex and Gemini in local sandboxes. The [`examples/docker-sandboxes`](https://github.com/nottelabs/notte/tree/main/examples/docker-sandboxes) example registers the [Notte MCP server](/docs/mcp) with the sandbox's native `sbx` MCP gateway, so the agent gets Notte's browser tools and the browsers run on Notte.

## Before you begin

You need:

- [Docker Sandboxes](https://docs.docker.com/ai/sandboxes/install/) 0.48 or later, signed in with `sbx login`, and a coding agent configured.
- A Notte API key, from the [API keys page](https://console.notte.cc/apikeys).
- A clone of the [Notte repository](https://github.com/nottelabs/notte).

## Start an agent with Notte

From your workspace, run the example's `setup.sh` with an agent and a new sandbox name:

```bash
sh /path/to/notte/examples/docker-sandboxes/setup.sh claude notte-browser
```

The script registers `https://api.notte.cc/mcp`, asks for your Notte key through Docker's host credential store, and starts the agent with Notte loaded. Use `codex` or `gemini` in place of `claude` for those agents.

## Use a browser

Ask the agent to start a Notte browser, navigate to a page, observe it, and stop the browser when it is done or after an error. When you are finished, stop the local sandbox:

```bash
sbx stop notte-browser
```

Stopping the sandbox does not stop a Notte browser it left running.

> [!NOTE]
> The example's MCP tests verify browser actions and cleanup. A full coding-agent run inside a native sandbox has not been validated. This setup targets local Sandboxes. Docker's [MCP gateway documentation](https://docs.docker.com/ai/sandboxes/mcp-gateway/) describes other gateway modes.

## Check that it worked

The agent reports what it saw on the page. In [Sessions](https://console.notte.cc/sessions) in the Notte Console, the browser shows as a closed session. If it is still running, ask the agent to stop it.
