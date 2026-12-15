---
title: Google ADK
description: Give Google ADK agents a Notte browser by loading the Notte MCP server with McpToolset.
type: guide
reviewed: 2026-12-08
readFirst:
  - mcp
related:
  - mcp
  - logins/vaults
  - functions
---

[Google ADK](https://google.github.io/adk-docs/) loads external tools through `McpToolset`. Point it at the [Notte MCP server](/docs/mcp) and your agent gets browser sessions, page actions and scraping on Notte cloud browsers, with no wrapper code to maintain.

## Before you begin

You need a Notte API key in `NOTTE_API_KEY`, from the [API keys page](https://console.notte.cc/apikeys), and credentials for the model your ADK agent uses. Install ADK:

```bash
pip install google-adk
```

## Attach the Notte MCP server

Notte's MCP server speaks streamable HTTP and authenticates with a bearer token. This program builds an agent with the Notte toolset, then loads the tools to check the connection.

```python file=notte_google_adk.py
import asyncio
import os

from google.adk.agents import LlmAgent
from google.adk.tools.mcp_tool.mcp_session_manager import StreamableHTTPConnectionParams
from google.adk.tools.mcp_tool.mcp_toolset import McpToolset

toolset = McpToolset(
    connection_params=StreamableHTTPConnectionParams(
        url="https://api.notte.cc/mcp",
        headers={"Authorization": f"Bearer {os.environ['NOTTE_API_KEY']}"},
    )
)

agent = LlmAgent(
    name="notte_browser_agent",
    model="gemini-3.5-flash",
    instruction="You browse the web using the Notte tools.",
    tools=[toolset],
)


async def main():
    tools = await toolset.get_tools()
    print(f"Loaded {len(tools)} Notte tools")
    await toolset.close()


asyncio.run(main())
```

Run `agent` with ADK's runner, as for any other ADK agent.

## Check that it worked

The program prints how many Notte tools it loaded. When the agent runs, the browser sessions it starts show in [Sessions](https://console.notte.cc/sessions) in the Notte Console.
