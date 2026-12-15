---
title: OpenAI Computer Use
description: Run OpenAI's computer tool on a Notte cloud browser, with its screenshot and input actions executed through Playwright.
type: guide
reviewed: 2026-12-08
readFirst:
  - control/cdp
related:
  - integrations
  - integrations/claude-computer-use
  - integrations/gemini-computer-use
  - control/cdp
---

[OpenAI Computer Use](https://developers.openai.com/api/docs/guides/tools-computer-use) looks at screenshots and returns browser actions. The [OpenAI Computer Use example](https://github.com/nottelabs/notte/tree/main/examples/openai-computer-use) connects the Responses API `computer` tool to a Notte browser through Playwright over [CDP](/docs/control/cdp), in Python and TypeScript.

## Before you begin

You need:

- A Notte API key in `NOTTE_API_KEY`, from the [API keys page](https://console.notte.cc/apikeys).
- An OpenAI API key in `OPENAI_API_KEY`, from [OpenAI](https://platform.openai.com/api-keys). Real model requests cost OpenAI API credits.
- For Python, Python 3.11 or later and [uv](https://docs.astral.sh/uv/). For TypeScript, Node.js 24 or later.

Clone the [Notte repository](https://github.com/nottelabs/notte) and open `examples/openai-computer-use`. Its README has the complete projects.

## Run a visual browser task

The example uses `gpt-6.1-sol` to read a random code from a screenshot and submit it through a form. Run it from `examples/openai-computer-use`:

```bash tab=Python
uv sync --locked
uv run python python/demo.py
```

```bash tab=TypeScript
cd typescript
npm ci
npm start
```

Each run gets its own Notte session and closes it on success or error. Runs have limits on turns, actions and time.

## Adapt it to your pages

The adapter in the example executes ordered batches of actions and returns a screenshot at the original viewport resolution. It supports mouse moves, clicks, scrolling, dragging, typing, key presses, waits and screenshots, all inside the browser.

Pass a permission callback when you use the adapter on other pages. The demo approves actions only on its own test page. Pending API safety checks stop the run for human review.

> [!WARNING]
> Page content is untrusted input to the model. Keep consequential actions, such as purchases or messages, under your user's control.

## Check that it worked

The example checks the real page result and returns `output`, `session_id` and the list of actions it executed. The session shows as closed in [Sessions](https://console.notte.cc/sessions) in the Notte Console, with its recording.
