## Installation

Install the Python SDK with pip.

```bash
pip install notte-sdk
```

## Create a client

Set `NOTTE_API_KEY` in your environment, then create a `NotteClient`.

```python file=client.py
from notte_sdk import NotteClient

client = NotteClient()
```

Set `NotteClient(max_retries=0)` to disable automatic retries. The default is six retries for eligible transient failures. See [Retries and failure recovery](/docs/production/retries) before adding retries around a write.

## Migrating from the legacy agent APIs

The hosted agent APIs are deprecated. The SDK's `notte.Agent`, `client.Agent`, `client.agents` and `AgentFallback` interfaces were removed in 1.10.

Use [browser sessions](/docs/sessions) for scripted browser work, or the [CLI](/docs/cli) and [MCP server](/docs/mcp) to give your coding agent a browser. On local Python sessions (`notte.Session`), use [session.act()](/docs/control/ai-actions) for individual natural-language browser actions. Deploy reusable automations with [Functions](/docs/functions).

## Available Operations

- [Sessions](/docs/reference/python/session): List and manage browser sessions

- [Functions](/docs/reference/python/function): Create and manage functions for your automations

## Available Tooling for your agents

- [File Storage](/docs/reference/python/file-storage): Upload and download files to and from your agents

- [Personas](/docs/reference/python/persona): Create and manage personas

- [Vaults](/docs/reference/python/vault): Create and manage secure credential vaults for your agents

## Async client

For asyncio code, use [`AsyncNotteClient`](/docs/reference/python/async), where the methods that call the API are coroutines with the same names and arguments (a few helpers that make no request stay plain methods).
