---
title: Anthropic Computer Use
description: Run Claude's computer use tools on a Notte cloud browser, with screenshots, clicks and typing executed through Playwright.
type: guide
reviewed: 2026-12-08
readFirst:
  - control/cdp
related:
  - integrations
  - integrations/openai-computer-use
  - integrations/gemini-computer-use
  - control/cdp
---

[Anthropic Computer Use](https://platform.claude.com/docs/en/agents-and-tools/tool-use/computer-use-tool) lets Claude act from screenshots. The [Anthropic Computer Use example](https://github.com/nottelabs/notte/tree/main/examples/anthropic-computer-use) connects Claude's computer toolset to a Notte browser through Playwright over [CDP](/docs/control/cdp), in Python and TypeScript.

## Before you begin

You need:

- A Notte API key in `NOTTE_API_KEY`, from the [API keys page](https://console.notte.cc/apikeys).
- An Anthropic API key in `ANTHROPIC_API_KEY`, from the [Claude Console](https://platform.claude.com/settings/keys).
- For Python, Python 3.11 or later and [uv](https://docs.astral.sh/uv/). For TypeScript, Node.js 24 or later.

Clone the [Notte repository](https://github.com/nottelabs/notte) and open `examples/anthropic-computer-use`. Its README has the install commands and the complete projects.

## Run a visual browser task

Claude Haiku 5.5 reads a random code from a screenshot and submits it through a form. Run it from `examples/anthropic-computer-use`:

```bash tab=Python
uv sync --locked
uv run python python/demo.py
```

```bash tab=TypeScript
cd typescript
npm ci
npm start
```

Each attempt gets its own Notte session and closes it on success or error.

## Adapt it to your pages

The adapter supports screenshots, clicks, typing, key presses and waits inside the browser viewport. It does not expose a desktop. The SDK disables the tools the adapter does not support and runs the conversation loop.

Pass your own confirmation callback when you use the toolset on other pages. The demo allows typing only on its own test page.

## Check that it worked

The example checks the page result and returns `output`, `session_id` and the tool calls. The session shows as closed in [Sessions](https://console.notte.cc/sessions) in the Notte Console, with its recording.
