---
title: Codex
description: Connect Codex to the Notte browser MCP server and verify a deployed page from a coding session.
type: guide
reviewed: 2026-12-12
related:
  - mcp
  - get-started/agent-setup
  - observability/live-view
---

Give Codex a cloud browser to check your changes against a deployed preview. The [Codex CLI](https://developers.openai.com/codex/mcp/) can register Notte and handle sign-in without putting an API key in your repository.

## Add Notte to Codex

Run this once in your terminal.

```bash
codex mcp add notte --url https://api.notte.cc/mcp
```

Complete the browser sign-in if prompted. If you still need to authenticate, run `codex mcp login notte`. Confirm the server appears in `codex mcp list`, then start a new Codex session.

## Check that it worked

Open `/mcp` in Codex to check the available tools. Then send this prompt.

```text
Use Notte to open https://example.com and take a screenshot.
Tell me the heading, then stop the session.
```

Expect “Example Domain” and a completed run in the [Console](https://console.notte.cc/sessions). Replace the URL with your preview URL to test a change.

## Troubleshooting

If the server is listed but tools fail to load, check the authentication status and sign in again. For unattended runs, see the [Codex configuration using an environment variable](/docs/mcp#connect-with-an-api-key).

For shell-based workflows, install the [Notte skill](/docs/cli/skill) and add [browser instructions](/docs/get-started/agent-setup#add-instructions-to-your-project) to `AGENTS.md`.
