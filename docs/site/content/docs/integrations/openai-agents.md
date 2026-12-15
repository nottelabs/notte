---
title: OpenAI Agents SDK
description: Give OpenAI Agents SDK agents a Notte browser through the Notte MCP server, in Python or TypeScript.
type: guide
reviewed: 2026-12-08
readFirst:
  - mcp
related:
  - mcp
  - sessions/lifecycle
  - integrations/openai-computer-use
---

The [OpenAI Agents SDK](https://developers.openai.com/api/docs/guides/agents/sdk) connects agents to MCP servers. Connect it to the [Notte MCP server](/docs/mcp) and your agent reads and acts on pages in a Notte cloud browser. In this example your code owns the browser session: it starts one, tells the agent its ID, and stops it when the run finishes or fails.

## Before you begin

You need:

- A Notte API key in `NOTTE_API_KEY`, from the [API keys page](https://console.notte.cc/apikeys).
- An [OpenAI API key](https://platform.openai.com/api-keys) in `OPENAI_API_KEY`.
- Python 3.11 or later, or Node.js 24 or later.

Install the SDKs at these versions:

```bash tab=Python
pip install notte-sdk openai-agents==0.24.0
```

```bash tab=TypeScript
npm install notte-sdk @openai/agents@0.20.0 openai@7.34.0 zod
```

## Run an agent

The program starts a Notte session with a 3-minute limit, connects to the MCP server with only the `browser_action`, `browser_observe` and `browser_scrape` tools, and asks the agent for the page title as structured output. `browser_action` can also click elements and fill forms. Set `OPENAI_MODEL` to change the model from `gpt-4.1-mini`. OpenAI tracing is off in this example.

Save the Python version as `notte_openai_agents.py` and run `python notte_openai_agents.py`. Save the TypeScript version as `notte_openai_agents.ts`, in a project with `"type": "module"`, and run `node --experimental-strip-types notte_openai_agents.ts`.

```python tab=Python file=notte_openai_agents.py
import asyncio
import os

from agents import Agent, OpenAIResponsesModel, RunConfig, Runner
from agents.mcp import MCPServerStreamableHttp, create_static_tool_filter
from notte_sdk import NotteClient
from openai import AsyncOpenAI
from pydantic import BaseModel


class PageTitle(BaseModel):
    title: str


async def main() -> dict[str, str]:
    with NotteClient().Session(max_duration_minutes=3) as session:
        try:
            async with (
                AsyncOpenAI(timeout=120) as model_client,
                MCPServerStreamableHttp(
                    name="Notte",
                    params={
                        "url": (os.environ.get("NOTTE_API_URL") or "https://api.notte.cc").rstrip("/") + "/mcp",
                        "headers": {"Authorization": f"Bearer {os.environ['NOTTE_API_KEY']}"},
                    },
                    client_session_timeout_seconds=120,
                    tool_filter=create_static_tool_filter(
                        allowed_tool_names=["browser_action", "browser_observe", "browser_scrape"]
                    ),
                ) as server,
            ):
                agent = Agent(
                    name="Browser reader",
                    model=OpenAIResponsesModel(
                        model=os.getenv("OPENAI_MODEL", "gpt-4.1-mini"), openai_client=model_client
                    ),
                    instructions=f"Use only browser_id {session.session_id}. Read the page with Notte tools.",
                    mcp_servers=[server],
                    output_type=PageTitle,
                )
                run = await Runner.run(
                    agent,
                    "Visit https://example.com and return its page title.",
                    max_turns=8,
                    run_config=RunConfig(tracing_disabled=True),
                )
                title = run.final_output_as(PageTitle).title
                print(title)
                return {"title": title, "session_id": session.session_id}
        except Exception:
            raise RuntimeError(f"OpenAI agent failed (session {session.session_id})") from None


with asyncio.Runner() as runner:
    result = runner.run(main())
```

```typescript tab=TypeScript file=notte_openai_agents.ts
import { Agent, MCPServerStreamableHttp, createMCPToolStaticFilter, OpenAIResponsesModel, Runner } from '@openai/agents';
import { NotteClient } from 'notte-sdk';
import OpenAI from 'openai';
import { z } from 'zod';

export const result = await new NotteClient().Session({ max_duration_minutes: 3 }).use(async (session) => {
  const server = new MCPServerStreamableHttp({
    name: 'Notte',
    url: `${(process.env.NOTTE_API_URL || 'https://api.notte.cc').replace(/\/+$/, '')}/mcp`,
    requestInit: { headers: { Authorization: `Bearer ${process.env.NOTTE_API_KEY!}` } },
    clientSessionTimeoutSeconds: 120,
    toolFilter: createMCPToolStaticFilter({
      allowed: ['browser_action', 'browser_observe', 'browser_scrape'],
    }),
  });
  let operationFailed = false;
  try {
    await server.connect();
    const agent = new Agent({
      name: 'Browser reader',
      model: new OpenAIResponsesModel(new OpenAI({ timeout: 120_000 }), process.env.OPENAI_MODEL ?? 'gpt-4.1-mini'),
      instructions: `Use only browser_id ${session.getId()!}. Read the page with Notte tools.`,
      mcpServers: [server],
      outputType: z.object({ title: z.string() }),
    });
    const answer = await new Runner({ tracingDisabled: true }).run(agent, 'Visit https://example.com and return its page title.', {
      maxTurns: 8,
    });
    if (!answer.finalOutput) throw new Error('The agent returned no title');
    console.log(answer.finalOutput.title);
    return { title: answer.finalOutput.title, session_id: session.getId()! };
  } catch {
    operationFailed = true;
    throw new Error(`OpenAI agent failed (session ${session.getId()!})`);
  } finally {
    try {
      await server.close();
    } catch {
      if (!operationFailed) throw new Error(`OpenAI MCP cleanup failed (session ${session.getId()!})`);
    }
  }
});
```

Closing the MCP connection does not stop the browser. The outer Notte session scope stops it. For browsers that outlive one run, see [Session lifecycle](/docs/sessions/lifecycle).

## Check that it worked

Both programs print `Example Domain`. In [Sessions](https://console.notte.cc/sessions) in the Notte Console, the run shows as a closed session. If the agent fails, the error message includes the session ID, so you can find its recording.
