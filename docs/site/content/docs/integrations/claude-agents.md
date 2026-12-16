---
title: Claude Agent SDK
description: Give a Claude Agent SDK agent a Notte cloud browser through the Notte MCP server, with your app owning the session.
type: guide
reviewed: 2026-12-08
readFirst:
  - mcp
related:
  - mcp
  - integrations/claude-code
  - integrations/claude-managed-agents
  - sessions/lifecycle
---

The [Claude Agent SDK](https://code.claude.com/docs/en/agent-sdk/overview) runs Claude as an agent in your app. Connect it to the [Notte MCP server](/docs/mcp) and Claude navigates and reads pages with Notte tools. Your app starts and stops the browser session, so it always closes, and you need no local browser.

## Before you begin

You need:

- A Notte API key in `NOTTE_API_KEY`, from the [API keys page](https://console.notte.cc/apikeys).
- An Anthropic API key in `ANTHROPIC_API_KEY`, from the [Claude Console](https://console.anthropic.com/settings/keys).
- Python 3.11 or later, or Node.js 24 or later.

Install the Notte SDK and the Claude Agent SDK. The Agent SDK includes its Claude runtime. In TypeScript, also set `"type": "module"` in `package.json`.

```bash tab=Python
pip install notte-sdk claude-agent-sdk==0.2.168
```

```bash tab=TypeScript
npm install notte-sdk @anthropic-ai/claude-agent-sdk@0.3.301
```

## Read a page

The program starts a Notte session with a three-minute limit, gives Claude three Notte tools (`browser_action`, `browser_observe` and `browser_scrape`) on that session, and asks for the page title as structured output. It turns off built-in tools and filesystem settings, and reads the whole query stream before it closes the session.

```python tab=Python file=notte_claude_agent.py
import asyncio
import os

from claude_agent_sdk import ClaudeAgentOptions, ResultMessage, query
from notte_sdk import NotteClient


async def main() -> dict[str, str]:
    with NotteClient().Session(max_duration_minutes=3) as session:
        options = ClaudeAgentOptions(
            model=os.getenv("ANTHROPIC_MODEL", "claude-haiku-5-5"),
            tools=[],
            setting_sources=[],
            strict_mcp_config=True,
            permission_mode="dontAsk",
            allowed_tools=[f"mcp__notte__{name}" for name in ("browser_action", "browser_observe", "browser_scrape")],
            mcp_servers={
                "notte": {
                    "type": "http",
                    "url": (os.environ.get("NOTTE_API_URL") or "https://api.notte.cc").rstrip("/") + "/mcp",
                    "headers": {"Authorization": "Bearer ${NOTTE_API_KEY}"},
                }
            },
            max_turns=8,
            output_format={
                "type": "json_schema",
                "schema": {
                    "type": "object",
                    "properties": {
                        "title": {
                            "type": "string",
                            "description": "The page title exactly as written, with no other text",
                        }
                    },
                    "required": ["title"],
                },
            },
        )
        title: str | None = None
        try:
            async for message in query(
                prompt=f"Use Notte tools with browser_id {session.session_id}. Visit https://example.com and read its page title.",
                options=options,
            ):
                if isinstance(message, ResultMessage) and not message.is_error:
                    if isinstance(message.structured_output, dict):
                        title = message.structured_output.get("title")
            if not isinstance(title, str):
                raise RuntimeError("The Claude agent returned no page title")
        except Exception:
            raise RuntimeError(f"Claude agent failed (session {session.session_id})") from None
        print(title)
        return {"title": title, "session_id": session.session_id}


with asyncio.Runner() as runner:
    result = runner.run(main())
```

```typescript tab=TypeScript file=notte_claude_agent.ts
import { query } from '@anthropic-ai/claude-agent-sdk';
import { NotteClient } from 'notte-sdk';

export const result = await new NotteClient().Session({ max_duration_minutes: 3 }).use(async (session) => {
  let title: unknown;
  try {
    for await (const message of query({
      prompt: `Use Notte tools with browser_id ${session.getId()!}. Visit https://example.com and read its page title.`,
      options: {
        model: process.env.ANTHROPIC_MODEL ?? 'claude-haiku-5-5',
        tools: [],
        settingSources: [],
        strictMcpConfig: true,
        permissionMode: 'dontAsk',
        allowedTools: ['browser_action', 'browser_observe', 'browser_scrape'].map(name => `mcp__notte__${name}`),
        mcpServers: {
          notte: {
            type: 'http',
            url: `${(process.env.NOTTE_API_URL || 'https://api.notte.cc').replace(/\/+$/, '')}/mcp`,
            headers: { Authorization: 'Bearer ${NOTTE_API_KEY}' },
          },
        },
        maxTurns: 8,
        outputFormat: {
          type: 'json_schema',
          schema: { type: 'object', properties: { title: { type: 'string', description: 'The page title exactly as written, with no other text' } }, required: ['title'] },
        },
      },
    })) {
      if (message.type === 'result' && message.subtype === 'success') {
        title = (message.structured_output as { title?: unknown } | undefined)?.title;
      }
    }
    if (typeof title !== 'string') throw new Error('The Claude agent returned no page title');
  } catch {
    throw new Error(`Claude agent failed (session ${session.getId()!})`);
  }
  console.log(title);
  return { title, session_id: session.getId()! };
});
```

Run it:

```bash tab=Python
python notte_claude_agent.py
```

```bash tab=TypeScript
node --experimental-strip-types notte_claude_agent.ts
```

See [Claude MCP configuration](https://code.claude.com/docs/en/agent-sdk/mcp) for the other options, and [Session lifecycle](/docs/sessions/lifecycle) for timeouts.

## Check that it worked

Both programs print `Example Domain` and close the browser, on success or failure. If the agent fails, the error message includes the session ID, so you can find the session and its recording in [Sessions](https://console.notte.cc/sessions) in the Notte Console.
