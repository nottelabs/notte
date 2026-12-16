---
title: Claude Code
description: Give Claude Code a Notte browser through a project-local MCP connection or the Notte CLI.
type: guide
reviewed: 2026-12-12
related:
  - get-started/agent-setup
  - cli/skill
  - mcp
  - integrations/claude-managed-agents
---

Use Claude Code to check a deployed app in a cloud browser. You can watch the run and ask Claude to inspect the page before changing your code.

## Connect Claude Code

From your project directory, register the Notte browser server with the [Claude Code CLI](https://code.claude.com/docs/en/mcp).

```bash
claude mcp add --transport http notte https://api.notte.cc/mcp
```

Start Claude Code in that directory. Run `/mcp`, select `notte` and follow the sign-in link. Approve the workspace you want to use.

## Check that it worked

Send Claude this prompt.

```text
Use the Notte MCP tools to open https://example.com.
Report the page title and the destination of the first link.
Stop the browser when you're done.
```

The title should be “Example Domain”. Check that the session has stopped in the [Console](https://console.notte.cc/sessions).

## Use the CLI instead

If you prefer shell commands, follow [Agent setup](/docs/get-started/agent-setup). Add the [browser instructions](/docs/get-started/agent-setup#add-instructions-to-your-project) to your project's `CLAUDE.md` so Claude knows when to use Notte.

## Troubleshooting

If `notte` is missing from `/mcp`, run `claude mcp list` from the same project directory where you added it. If Claude can search documentation but cannot start a session, check that you added the browser server at `https://api.notte.cc/mcp`.
