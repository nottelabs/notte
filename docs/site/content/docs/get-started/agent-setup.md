---
title: Agent setup
description: Give Claude Code, Codex or Cursor a Notte cloud browser with one prompt, or connect a chat client to the Notte MCP server.
type: get-started
reviewed: 2026-12-12
related:
  - get-started/code
  - control
  - get-started/access-tokens
---

Paste this prompt into Claude Code, Codex or Cursor. Your agent will install the Notte skill, check the CLI and open a live browser session after you sign in.

```text prompt=setup
Read https://notte.cc/skill.md and follow its setup instructions.
```

For client-specific instructions, choose [Claude Code](/docs/integrations/claude-code), [Codex](/docs/integrations/codex), [Cursor](/docs/integrations/cursor), [Windsurf](/docs/integrations/windsurf) or [Replit Agent](/docs/integrations/replit).

## Before you begin

You need:

- A Notte account. Sign up at [console.notte.cc](https://console.notte.cc).
- A coding agent that can run shell commands, such as Claude Code, Codex or Cursor.
- macOS or Linux for the CLI install script. On Windows, download the CLI from the [latest release](https://github.com/nottelabs/notte-cli/releases/latest).

## Set up your agent

The agent follows the setup steps in [skill.md](https://notte.cc/skill.md).

1. **Installs the skill.** It runs `npx skills add nottelabs/notte-skills --skill notte-browser -y -g`, so later sessions load the Notte instructions on their own. Without `npx`, the agent reads `skill.md` directly.
2. **Checks the CLI.** It runs `notte version`. If the CLI is missing it installs it with `curl -fsSL https://notte.cc/install-cli.sh | sh`, and if it is older than the skill expects it runs `notte upgrade`.
3. **Signs you in.** It runs `notte auth status`. If you are not signed in, it runs `notte login`, which prints a link and a code such as `HNVS-GHLG`. Open the link on any device, check that the page shows the same code, choose a workspace and approve. The CLI stores a new API key named after your machine.
4. **Opens a live session.** It starts a session, opens a page, reads it and takes a screenshot, then stops the session. Nothing on the page is clicked or filled.

> [!WARNING]
> Never let the agent approve a login code for you, and never forward the code to anyone else. Only you approve it.

In CI or another environment without a person to approve, set `NOTTE_API_KEY` instead. The CLI and SDKs read it. For short-lived credentials, use an [access token](/docs/get-started/access-tokens). To write the automation yourself, see [Your own code](/docs/get-started/code).

## Use the MCP server instead

Chat clients that cannot run shell commands, such as Claude Desktop or claude.ai, connect to the hosted MCP server:

```text
https://api.notte.cc/mcp
```

Clients that support OAuth ask you to sign in and choose a workspace. Others send your API key as a bearer token.

```bash tab="Claude Code"
claude mcp add --transport http notte https://api.notte.cc/mcp
```

```toml tab=Codex file=~/.codex/config.toml
[mcp_servers.notte]
url = "https://api.notte.cc/mcp"
bearer_token_env_var = "NOTTE_API_KEY"
```

```json tab=Cursor
{
  "mcpServers": {
    "notte": {
      "url": "https://api.notte.cc/mcp",
      "headers": {
        "Authorization": "Bearer ${env:NOTTE_API_KEY}"
      }
    }
  }
}
```

In Claude Code, run `/mcp` after adding the server and sign in. In Claude Desktop, open **Settings > Connectors > Add custom connector**, name it **Notte Browser MCP**, enter the URL above and sign in.

The server's main tools are `manage_browsers` (start, list, status, stop), `browser_action`, `browser_observe`, `browser_scrape` and `browser_screenshot`. It also has `manage_profiles`, `manage_files` and `manage_auth`. For function administration, use `https://api.notte.cc/mcp/full`.

## Add instructions to your project

For more consistent results, add this to your project's or your global `AGENTS.md` or `CLAUDE.md`:

```markdown
## Browser Automation

Use `notte` for web automation. Run `notte --help` for all commands.

Core workflow:
1. `notte sessions start` - Start a browser session
2. `notte page goto <url>` - Navigate to a URL
3. `notte page observe` - Get interactive elements with IDs (@B1, @B2)
4. `notte page click "@B1"` / `notte page fill "@I1" "text"` - Interact using element IDs from the latest observe output; do not guess IDs
5. `notte page scrape --instructions "..."` - Extract structured data
6. `notte sessions stop` - Clean up when done
```

## Tips for the assistant

- **Watch the session.** `notte sessions start` prints a `ViewerUrl`. Open it to watch the browser live.
- **Pick elements.** Use only element IDs that `observe` returned, such as `@B1`. If they fail, use Playwright selectors checked against the live page: `#id`, `.class`, `button:has-text('Submit')`.
- **Several matches.** Add `>> nth=0` to select the first: `button:has-text('OK') >> nth=0`.
- **Close dialogs.** `notte page press "Escape"` dismisses most modals.

## Check that it worked

Ask the agent:

```text
Use Notte to start a browser, go to https://example.com, read the page, and tell me its heading. Stop the browser when you are done, even if a step fails.
```

The agent answers with the heading, "Example Domain". While it runs, the session shows in [Sessions](https://console.notte.cc/sessions) in the Console, where you can watch it live. After the agent stops it, the session shows as closed with its recording.

From a terminal, `notte auth status` confirms the CLI is signed in, and `notte sessions list -a` lists the sessions the agent started.

## Troubleshooting

### `Session closed` in the middle of a task

A session stops after 3 minutes without activity or 15 minutes in total. Ask the agent to start sessions with `--idle-timeout-minutes 15 --max-duration-minutes 60` for long tasks. See [Session lifecycle](/docs/sessions/lifecycle#timeouts).

### The login link never completes

`notte login` waits up to 15 minutes. If the agent's shell cannot wait that long, it can run `notte login --no-browser` in the background and poll `notte auth status`. If the code expired, ask the agent to run `notte login` again.

### The MCP server works but the CLI does not, or the reverse

The MCP server and the CLI sign in separately. A working `notte login` does not connect the MCP server, and an MCP sign-in does not authenticate the CLI.
