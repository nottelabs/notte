---
title: Gemini Computer Use
description: Run Gemini's computer use tool on a Notte cloud browser, with its actions executed through Playwright.
type: guide
reviewed: 2026-12-08
readFirst:
  - control/cdp
related:
  - integrations
  - integrations/openai-computer-use
  - integrations/claude-computer-use
  - control/cdp
---

[Gemini Computer Use](https://ai.google.dev/gemini-api/docs/computer-use) chooses browser actions from screenshots. Notte supplies the cloud browser, and the [Gemini Computer Use example](https://github.com/nottelabs/notte/tree/main/examples/gemini-computer-use) executes Gemini's actions through Playwright over [CDP](/docs/control/cdp), in Python and TypeScript. You need no local browser.

## Before you begin

You need:

- A Notte API key in `NOTTE_API_KEY`, from the [API keys page](https://console.notte.cc/apikeys).
- A Gemini API key in `GEMINI_API_KEY`, from [AI Studio](https://aistudio.google.com/api-keys). Gemini computer use needs a paid project, so set up [billing](https://aistudio.google.com/billing) if you have not.
- For Python, Python 3.11 or later. For TypeScript, Node.js 24 or later.

Clone the [Notte repository](https://github.com/nottelabs/notte) and open `examples/gemini-computer-use`. Its README has the install commands and the code for both languages.

## Run a browser task

The default task opens `https://example.com` and reads its title. Pass your own task as a command-line argument.

```bash tab=Python
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python agent.py
```

```bash tab=TypeScript
npm ci
npm start
```

Each attempt gets its own browser session and closes it on completion or error. The loop is limited to twelve turns. It stops when Gemini asks for confirmation or an action is blocked, so add your app's approval flow before you run tasks that need confirmation.

## Check that it worked

Both examples return `answer`, `title`, `session_id` and the number of browser actions performed. For the default task, `title` is `Example Domain`. The README lists more verification commands.
