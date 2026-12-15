---
title: Agno
description: Give Agno agents a Notte browser by connecting the MCPTools toolkit to the Notte MCP server.
type: guide
reviewed: 2026-12-08
readFirst:
  - mcp
related:
  - mcp
  - data/fetch
  - functions
---

[Agno](https://docs.agno.com/) ships an `MCPTools` toolkit that connects an agent to any MCP server. Point it at the [Notte MCP server](/docs/mcp) to give your agent browser sessions, page actions and scraping, on Notte cloud browsers.

## Before you begin

You need a Notte API key in `NOTTE_API_KEY`, from the [API keys page](https://console.notte.cc/apikeys), and credentials for the model your agent uses. This page uses Anthropic, in `ANTHROPIC_API_KEY`. Install the packages:

```bash
pip install agno mcp
```

## Attach the Notte MCP server

Connect to `https://api.notte.cc/mcp` over streamable HTTP. Notte authenticates with a bearer token, which you pass through `header_provider`.

```python file=notte_agno.py
import asyncio
import os

from agno.agent import Agent
from agno.models.anthropic import Claude
from agno.tools.mcp import MCPTools


async def main():
    # Notte authenticates with a bearer token, so use header_provider
    async with MCPTools(
        url="https://api.notte.cc/mcp",
        transport="streamable-http",
        header_provider=lambda: {"Authorization": f"Bearer {os.environ['NOTTE_API_KEY']}"},
    ) as notte_tools:
        print(f"Loaded {len(notte_tools.functions)} Notte tools")

        agent = Agent(model=Claude(id="claude-haiku-5-5"), tools=[notte_tools])
        await agent.aprint_response("What is the H1 on https://example.com?")


asyncio.run(main())
```

## Check that it worked

The program prints how many Notte tools it loaded, then the agent's answer, which names the H1 `Example Domain`. The browser session the agent used shows in [Sessions](https://console.notte.cc/sessions) in the Notte Console.

## Troubleshooting

### `MCPTools` rejects the `headers` argument

`MCPTools` does not take a bare `headers` argument. Pass the bearer token through `header_provider`, which `MCPTools` forwards to the HTTP transport.
