---
title: Cursor
description: Configure the Notte MCP server in Cursor and use Agent to test a deployed preview.
type: guide
reviewed: 2026-12-12
related:
  - mcp
  - get-started/agent-setup
  - observability/recordings
---

Connect Notte to [Cursor Agent](https://cursor.com/guides/coding-agent-mcp) so you can check a deployed page from the editor and use the result to guide your next edit.

## Configure the workspace

Create `.cursor/mcp.json` in your project. If the file already exists, add the `notte` entry inside its existing `mcpServers` object. For all projects, use `~/.cursor/mcp.json` instead.

```json file=.cursor/mcp.json
{
  "mcpServers": {
    "notte": {
      "url": "https://api.notte.cc/mcp"
    }
  }
}
```

Open Cursor's MCP settings, enable the Notte server and complete the sign-in prompt. If you use an API key, follow the [Cursor environment variable example](/docs/mcp#connect-with-an-api-key).

## Check that it worked

In Agent mode, send this request and approve the tool calls.

```text
Open https://example.com with Notte. Check that the heading is visible
and the page has a link. Report the result and close the session.
```

You should see “Example Domain” and a link in the report. For your own app, provide a preview URL the cloud browser can reach.

## Troubleshooting

If the server is absent, check that Cursor has the project root open and that the JSON is valid. If your preview works locally but fails in Notte, use a deployed URL or a [tunnel](/docs/cli/tunnel).
