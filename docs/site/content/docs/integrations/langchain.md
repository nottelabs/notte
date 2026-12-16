---
title: LangChain
description: Give LangChain and LangGraph agents a Notte browser by loading the Notte MCP server's tools.
type: guide
reviewed: 2026-12-08
readFirst:
  - mcp
related:
  - mcp
  - integrations/deepagents
  - data/fetch
  - logins/vaults
---

[LangChain](https://python.langchain.com/) loads MCP servers through `langchain-mcp-adapters`, which turns every tool on a server into a LangChain tool. Point it at the [Notte MCP server](/docs/mcp) and any LangChain or LangGraph agent can drive a Notte cloud browser.

## Before you begin

You need a Notte API key in `NOTTE_API_KEY`, from the [API keys page](https://console.notte.cc/apikeys), and credentials for the model your agent uses. This page uses Anthropic, in `ANTHROPIC_API_KEY`. Install the packages:

```bash
pip install langchain-mcp-adapters langgraph
```

## Attach the Notte MCP server

Connect to `https://api.notte.cc/mcp` over streamable HTTP with your key as a bearer token, load the tools, and give them to a LangGraph ReAct agent.

```python file=notte_langchain.py
import asyncio
import os

from langchain_mcp_adapters.client import MultiServerMCPClient
from langgraph.prebuilt import create_react_agent


async def main():
    client = MultiServerMCPClient(
        {
            "notte": {
                "url": "https://api.notte.cc/mcp",
                "transport": "streamable_http",
                "headers": {"Authorization": f"Bearer {os.environ['NOTTE_API_KEY']}"},
            }
        }
    )

    tools = await client.get_tools()
    print(f"Loaded {len(tools)} Notte tools")

    agent = create_react_agent("anthropic:claude-haiku-5-5", tools)
    result = await agent.ainvoke({"messages": [{"role": "user", "content": "What is the H1 on https://example.com?"}]})
    print(result["messages"][-1].content)


asyncio.run(main())
```

## Check that it worked

The program prints how many Notte tools it loaded, then the agent's answer, which names the H1 `Example Domain`. The browser session the agent used shows in [Sessions](https://console.notte.cc/sessions) in the Notte Console.
