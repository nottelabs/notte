---
title: crewAI
description: Give crewAI agents a Notte browser by loading the Notte MCP server's tools with MCPServerAdapter.
type: guide
reviewed: 2026-12-08
readFirst:
  - mcp
related:
  - mcp
  - data/fetch
  - logins/personas
---

[crewAI](https://docs.crewai.com/) gives every agent in a crew a set of tools. `MCPServerAdapter` turns an MCP server into those tools, so pointing it at the [Notte MCP server](/docs/mcp) hands your crew a real browser that runs on Notte.

## Before you begin

You need a Notte API key in `NOTTE_API_KEY`, from the [API keys page](https://console.notte.cc/apikeys), and credentials for the model your crew uses. Install crewAI's tools with MCP support:

```bash
pip install "crewai-tools[mcp]"
```

## Attach the Notte MCP server

Connect to `https://api.notte.cc/mcp` over streamable HTTP with your key as a bearer token, and give the tools to an agent.

```python file=notte_crewai.py
import os

from crewai import Agent
from crewai_tools import MCPServerAdapter

server_params = {
    "url": "https://api.notte.cc/mcp",
    "transport": "streamable-http",
    "headers": {"Authorization": f"Bearer {os.environ['NOTTE_API_KEY']}"},
}

with MCPServerAdapter(server_params) as tools:
    print(f"Loaded {len(tools)} Notte tools")

    researcher = Agent(
        role="Web researcher",
        goal="Answer questions using a real browser",
        backstory="You use Notte cloud browsers to read the live web.",
        tools=tools,
    )
```

`MCPServerAdapter` is a context manager. Build and run your crew inside the `with` block, so the tools stay connected for the whole run.

## Check that it worked

The program prints how many Notte tools it loaded. When your crew runs, the browser sessions it starts show in [Sessions](https://console.notte.cc/sessions) in the Notte Console.
