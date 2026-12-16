---
title: Replit Agent
description: Give Replit Agent Notte cloud browsers through Notte's hosted MCP server.
type: guide
reviewed: 2026-12-08
readFirst:
  - mcp
related:
  - mcp
  - integrations/claude-code
  - sessions/lifecycle
---

Replit Agent can call tools from MCP servers. Connect it to the [Notte MCP server](/docs/mcp) and it can start browsers, navigate websites and extract page content, with the browsers running on Notte.

## Before you begin

You need a Replit account and a Notte API key, from the [API keys page](https://console.notte.cc/apikeys).

## Connect Notte

Open the [Add Notte to Replit](https://replit.com/integrations?mcp=eyJkaXNwbGF5TmFtZSI6Ik5vdHRlIiwiYmFzZVVybCI6Imh0dHBzOi8vYXBpLm5vdHRlLmNjL21jcCJ9) link. It fills in the public server details and contains no credentials, so add your authentication in Replit before you save.

To set it up by hand, open [Replit Integrations](https://replit.com/integrations), select **+ Add MCP server**, and use these settings:

| Field | Value |
| - | - |
| Display name | `Notte` |
| MCP server URL | `https://api.notte.cc/mcp` |
| Advanced header name | `Authorization` |
| Advanced header value | `Bearer <your-notte-api-key>` |

Enter your key in the header field and select **Test & save**. Replit loads the server's tools after it connects. Keep the key out of project files, chat prompts and shared URLs. Replit's [MCP setup guide](https://docs.replit.com/build/connect-via-mcp) describes its connector settings.

## Use a browser

Ask Replit Agent:

```text
Use Notte to start a browser, open https://example.com, report its title, and stop that browser when finished, including on error.
```

The agent reuses the browser ID that Notte returns for the following actions. Browser sessions use Notte credits while they are active, so make sure the agent stops them. Review tool requests, and keep consequential actions under your control.

> [!NOTE]
> The [installation manifest and connection tests](https://github.com/nottelabs/notte/tree/main/examples/replit) verify the hosted MCP contract. A full run of the hosted Replit Agent has not been tested.

## Check that it worked

The agent reports the title `Example Domain`. In [Sessions](https://console.notte.cc/sessions) in the Notte Console, the browser shows as a closed session. If it is still running, ask the agent to stop it.
