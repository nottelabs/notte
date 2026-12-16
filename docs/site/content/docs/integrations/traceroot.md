---
title: traceroot
description: Trace browser agents that run on Notte, flag bad runs with detectors, find the root cause, and verify the fix with evals in traceroot.
type: guide
reviewed: 2026-12-08
readFirst:
  - mcp
related:
  - mcp
  - integrations/braintrust
  - integrations/laminar
  - integrations/openai-agents
---

[traceroot](https://traceroot.ai) is an open-source platform that improves AI agents with evidence from production. It works in four steps: trace your agent, detect the runs that miss the mark, investigate signals to find the fix, and verify the fix with evals. The [traceroot examples](https://github.com/nottelabs/notte/tree/main/examples/traceroot) give an agent a Notte browser through the [Notte MCP server](/docs/mcp) and ask it for the top Hacker News stories with their points. This page walks through each step on them.

## Before you begin

You need:

- A Notte API key in `NOTTE_API_KEY`, from the [API keys page](https://console.notte.cc/apikeys).
- An API key for your model provider: `OPENAI_API_KEY` or `ANTHROPIC_API_KEY`, depending on the example.
- A traceroot project and its API key in `TRACEROOT_API_KEY`, from [traceroot](https://app.traceroot.ai). If you [self-host traceroot](https://traceroot.ai/docs/developer/self-hosting), also set `TRACEROOT_HOST_URL` to your API's origin.
- For the Python examples, Python 3.11 to 3.13 and [uv](https://docs.astral.sh/uv/). For the TypeScript example, Node.js 24 or later.

Clone the [Notte repository](https://github.com/nottelabs/notte) and open `examples/traceroot`.

## Trace an agent

A trace shows each model call, tool call and response, with inputs, outputs, latency and cost. Pick the example for your framework.

### OpenAI Agents SDK

Set `NOTTE_API_KEY`, `OPENAI_API_KEY` and `TRACEROOT_API_KEY`, then run:

```bash
uv sync --locked
uv run python hn_openai.py
```

The example turns on tracing with `traceroot.initialize(integrations=[Integration.OPENAI_AGENTS])`. Keep the Agents SDK's tracing on: `RunConfig(tracing_disabled=True)` drops the agent's spans. traceroot replaces the SDK's default trace exporter, so the spans go to traceroot instead of OpenAI.

### Claude Agent SDK

Set `NOTTE_API_KEY`, `ANTHROPIC_API_KEY` and `TRACEROOT_API_KEY`, then run:

```bash
uv sync --locked
uv run python hn_claude.py
```

The example turns on tracing with `traceroot.initialize(integrations=[Integration.CLAUDE_AGENT_SDK])`, which wraps `claude_agent_sdk.query`. Call it through the module, as in `claude_agent_sdk.query(prompt=prompt, options=OPTIONS)`. A `query` imported by name before `initialize()` is not traced.

### Vercel AI SDK

Set `NOTTE_API_KEY`, `ANTHROPIC_API_KEY` and `TRACEROOT_API_KEY`, then run `npm ci` and `npm start` in `typescript`. The example turns on tracing like this:

```typescript
import { TraceRoot } from '@traceroot-ai/traceroot';
import { OpenTelemetry } from '@ai-sdk/otel';
import { registerTelemetry } from 'ai';

TraceRoot.initialize();
registerTelemetry(new OpenTelemetry({ usage: true }));
```

### What the trace shows

Each example wraps the run in a `hacker_news.top_stories` span, groups it under the Notte session ID, and prints the stories and the trace ID. Under that span, each step shows the model call with its tokens and cost, then the Notte tool the agent called, such as `browser_action`, `browser_observe` or `browser_scrape`, with what the browser returned. The Notte key travels in the MCP connection's header, which the trace does not record.

Read the trace from your terminal with the [traceroot CLI](https://traceroot.ai/docs/cli/get-started):

```bash
npx -y traceroot-cli@latest login --api-key "$TRACEROOT_API_KEY"
npx -y traceroot-cli@latest traces get <trace_id>
```

![traceroot trace of a Claude model reading Hacker News through the Notte MCP server with the Vercel AI SDK, showing four steps with model calls and browser_action, browser_observe and browser_scrape tool calls](https://mintcdn.com/notte/NzfEc8oUeh3RsFWl/images/notte-traceroot.png?fit=max&auto=format&n=NzfEc8oUeh3RsFWl&q=85&s=d73120c32322cf66440b41ba7da854a2)

### Other frameworks

The connection to Notte is the same for every framework. Turn on traceroot's integration for the one you use:

| Notte guide | traceroot integration |
| - | - |
| [LangChain](/docs/integrations/langchain) | [LangChain](https://traceroot.ai/docs/integrations/langchain) |
| [Deep Agents](/docs/integrations/deepagents) | [Deep Agents](https://traceroot.ai/docs/integrations/langchain-deepagents) |
| [crewAI](/docs/integrations/crewai) | [CrewAI](https://traceroot.ai/docs/integrations/crewai) |
| [Agno](/docs/integrations/agno) | [Agno](https://traceroot.ai/docs/integrations/agno) |
| [Google ADK](/docs/integrations/google-adk) | [Google ADK](https://traceroot.ai/docs/integrations/google-adk) |
| [Mastra](/docs/integrations/mastra) | [Mastra](https://traceroot.ai/docs/integrations/mastra) |
| [Claude Code](/docs/integrations/claude-code) | [Claude Code](https://traceroot.ai/docs/integrations/claude-code) |
| [OpenAI Computer Use](/docs/integrations/openai-computer-use) | [OpenAI](https://traceroot.ai/docs/integrations/openai) |
| [Anthropic Computer Use](/docs/integrations/claude-computer-use) | [Anthropic](https://traceroot.ai/docs/integrations/anthropic) |
| [Gemini Computer Use](/docs/integrations/gemini-computer-use) | [Gemini](https://traceroot.ai/docs/integrations/gemini) |

## Detect bad runs

[Detectors](https://traceroot.ai/docs/detectors/introduction) use LLM judges to flag runs that miss the mark. For a browser agent, a useful check is whether the answer matches what the browser returned. Create a detector from the **Hallucination** template, set sampling to 100%, and use this prompt:

```text
This trace is a browser agent that reads Hacker News through Notte browser tools
(browser_action, browser_observe, browser_scrape). Its final answer lists stories with a title and points.

A story is backed by the page if its title and points appear in the output of a Notte browser tool span in this trace.

Report identified=true if any story in the final answer is not backed by the page: no browser tool output in the
trace shows it, or its title or points differ from what the tool returned. Report identified=false if every story
matches browser tool output.
```

To see it flag a run, add a prompt regression with `--broken`:

```bash
uv run python hn_openai.py --broken
```

The instructions then tell the agent to skip scraping and answer from memory, so it returns stories that are not on Hacker News. The detector records a finding on each of those runs, and none on normal runs of the three examples.

## Find the cause

traceroot groups findings of the same problem into a [signal](https://traceroot.ai/docs/signals/introduction), and the [traceroot Agent](https://traceroot.ai/docs/ai-agent/overview) investigates it.

For the prompt regression, the root cause analysis found the cause from the trace alone: the "don't scrape it: answer from what you know" instruction, browser tools that were listed but never called, and stories taken from the model's training data. It recommended removing the instruction and requiring a `browser_scrape` or `browser_observe` call before the final answer. Connect GitHub in traceroot's settings so the agent can also read your code and point to the commit, file and line of the fix.

![traceroot signal 'States facts not established by the available evidence' with a root cause analysis quoting the agent's instruction not to scrape the page, and a chart showing 3 of 6 traces affected](https://mintcdn.com/notte/NzfEc8oUeh3RsFWl/images/notte-traceroot-rca.png?fit=max&auto=format&n=NzfEc8oUeh3RsFWl&q=85&s=0942302ca44d4bafcc2f29cf72e9f19c)

## Verify the fix

[Evals](https://traceroot.ai/docs/evals/introduction) run your agent against a dataset, so you can compare versions and catch regressions. `hn_eval.py` evaluates the OpenAI agent on three Hacker News tasks. Its scorer, `backed_by_front_page`, checks each returned story's title against the live front page from the Hacker News API and scores the share that matches. It does not compare points or ranks, which change between the agent's run and the check. The detector covers points.

```bash
uv run python hn_eval.py --broken   # with the prompt regression
uv run python hn_eval.py            # after the fix
```

## Check that it worked

Both eval runs are recorded against the same dataset, so you can compare them case by case. The version with the regression scores 0 on every case. The fixed version scores 1 on each case where every story is on the front page.

## Troubleshooting

### An eval case scores 0 after the fix

Hacker News may have rate-limited the browser. The agent then returns no stories or placeholder stories instead of an error. Open that run's trace to check what the browser returned.

### The Claude Agent SDK example sends no spans

`query` was imported by name before `traceroot.initialize()`. Call it as `claude_agent_sdk.query(...)`.

### The OpenAI Agents SDK example sends no spans

Tracing is off in the Agents SDK. Remove `RunConfig(tracing_disabled=True)`.
