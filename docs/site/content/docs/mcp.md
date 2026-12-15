---
title: MCP server
description: Connect Claude Code, Codex, Cursor, Claude Desktop or any MCP client to Notte's hosted browser MCP server or its docs MCP server.
type: guide
reviewed: 2026-12-13
readFirst:
  - get-started/agent-setup
related:
  - get-started/agent-setup
  - logins/profiles
  - cli
  - sessions/lifecycle
---

Give your assistant a cloud browser to navigate websites, extract data and reuse saved logins. Choose your client below, or use the [CLI](/docs/cli) for scripts and terminal workflows.

## Connect your client

```bash tab="Claude Code" note="Run this in your terminal. Then open /mcp in Claude Code and sign in to Notte."
claude mcp add --transport http notte https://api.notte.cc/mcp
```

```bash tab=Codex note="Run this in your terminal. Complete sign-in, then start a new Codex session."
codex mcp add notte --url https://api.notte.cc/mcp
```

```json tab=Cursor note="Merge this into .cursor/mcp.json, then enable Notte in MCP settings and sign in."
{
  "mcpServers": {
    "notte": { "url": "https://api.notte.cc/mcp" }
  }
}
```

```text tab="Claude Desktop" note="In Settings → Connectors, add a custom connector named Notte Browser MCP. Paste this URL and sign in. The same steps work on claude.ai."
https://api.notte.cc/mcp
```

```text tab=Others note="Add this remote HTTP server in your client’s MCP settings. Use OAuth if available."
https://api.notte.cc/mcp
```

Choose the workspace you want to use during sign-in. For unattended clients, see [Connect with an API key](#connect-with-an-api-key).

## Check that it worked

Send this prompt to your assistant.

```text prompt=task
Use Notte to open https://example.com in a new browser.
Read the main heading and return it as JSON with a heading field.
Stop the browser when you finish, even if a step fails.
```

Expect `{"heading": "Example Domain"}`. Check [Sessions](https://console.notte.cc/sessions) to confirm the browser closed. Active sessions use credits.

## Connect with an API key

Create a key in the [Console](https://console.notte.cc/apikeys). Set `NOTTE_API_KEY` in the environment that launches your client. Choose this method **instead of** registering a second copy of the same server.

```bash tab="Claude Code"
claude mcp add --transport http notte https://api.notte.cc/mcp \
  --header "Authorization: Bearer $NOTTE_API_KEY"
```

```toml tab=Codex file=~/.codex/config.toml
# Or your project's .codex/config.toml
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

```json tab=Others
{
  "mcpServers": {
    "notte": {
      "url": "https://api.notte.cc/mcp",
      "headers": {
        "Authorization": "Bearer <your-notte-api-key>"
      }
    }
  }
}
```

## Use the browser tools

See [MCP tools](/docs/reference/mcp-tools) for arguments, results and examples. Start with `manage_browsers(start)` and navigate with `browser_action(goto)`. Call `browser_observe` after each page change to get fresh element IDs. Finish with `manage_browsers(stop)`.

The three page-reading tools are read-only. The management tools group inspection with state-changing actions and are marked as write tools, so your client may ask for confirmation even for their `list` or `get` actions.

| Tool | Permission hint | Actions or purpose |
| - | - | - |
| [`manage_browsers`](/docs/reference/mcp-tools#manage_browsers) | Write | `start`, `list`, `status`, `stop`, `save_profile` |
| [`browser_observe`](/docs/reference/mcp-tools#browser_observe) | Read | Read page state, tabs and available element IDs |
| [`browser_scrape`](/docs/reference/mcp-tools#browser_scrape) | Read | Extract page Markdown or structured data |
| [`browser_screenshot`](/docs/reference/mcp-tools#browser_screenshot) | Read | Capture the current viewport |
| [`browser_action`](/docs/reference/mcp-tools#browser_action) | Write | Navigate, click, fill forms and interact with pages |
| [`manage_files`](/docs/reference/mcp-tools#manage_files) | Write | `upload`, `list_uploads`, `get_upload`, `list_downloads`, `get_download` |
| [`manage_profiles`](/docs/reference/mcp-tools#manage_profiles) | Write | `create`, `list`, `get`, `duplicate`, `delete` |
| [`manage_auth`](/docs/reference/mcp-tools#manage_auth) | Write | `list`, `get`, `check`, `reauthenticate`, `operation` |
| [`request_website_access`](/docs/reference/mcp-tools#request_website_access) | Write | Ask for approval to visit a site |

## Save a login

Create a profile with `manage_profiles`, then start a browser with both `profile_id` and `persist_profile=true`. Stop the browser to save its state. Before you reuse the profile, check `persisted_domains` with `manage_profiles(action="get")`. See [Profiles](/docs/logins/profiles).

## Use the other Notte MCP endpoints

| Endpoint | What it exposes |
| - | - |
| `https://api.notte.cc/mcp` | Browser tools (this page) |
| `https://api.notte.cc/mcp/full` | The broader developer API, including function administration. Same OAuth sign-in or API key. The `/mcp` browser connector does not expose these tools |
| `https://anything.notte.cc/mcp` | [Anything API](https://anything.notte.cc): find, run and build reusable APIs |
| `https://docs.notte.cc/mcp` | Current Notte documentation for your coding agent. No API key needed |

## Add the docs MCP server

The docs server gives your coding agent current Notte documentation while it helps you build. In Claude Code, check the connection with `claude mcp list`.

```bash tab="Claude Code"
claude mcp add --transport http notte-docs https://docs.notte.cc/mcp
```

```toml tab=Codex file=~/.codex/config.toml
[mcp_servers.notte_docs]
url = "https://docs.notte.cc/mcp"
```

```json tab=Cursor
{
  "mcpServers": {
    "notte-docs": {
      "url": "https://docs.notte.cc/mcp"
    }
  }
}
```

```json tab="Claude Desktop"
{
  "mcpServers": {
    "notte-docs": {
      "command": "npx",
      "args": [
        "mcp-remote",
        "https://docs.notte.cc/mcp"
      ]
    }
  }
}
```

```json tab=Others
{
  "mcpServers": {
    "notte-docs": {
      "url": "https://docs.notte.cc/mcp"
    }
  }
}
```

## Troubleshooting

### The client asks for confirmation on every `list` call

The management tools (`manage_browsers`, `manage_files`, `manage_profiles`, `manage_auth`) are marked as write tools because they also change state. Approve them, or allow the tool in your client's settings.

### Function tools are missing

The browser connector at `/mcp` does not expose function administration. Connect `https://api.notte.cc/mcp/full` instead.

### A saved login is not restored

The browser was started without `persist_profile=true`, or it was not stopped, so its state was never saved. Start it with both `profile_id` and `persist_profile=true`, stop it, then check `persisted_domains` with `manage_profiles(action="get")`.
