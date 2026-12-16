---
title: OpenAGI Lux
description: Connect OpenAGI's Lux agent to a Notte cloud browser through the SDK's screenshot and action handler interfaces.
type: guide
reviewed: 2026-12-08
readFirst:
  - control/cdp
related:
  - integrations
  - integrations/claude-computer-use
  - control/cdp
---

[OpenAGI Lux](https://github.com/agiopen-org/oagi-python) is a computer use agent. The [OpenAGI example](https://github.com/nottelabs/notte/tree/main/examples/openagi) plugs a Notte browser into the SDK's screenshot and action handler interfaces: the `AsyncDefaultAgent` gets screenshots from Notte and sends its actions to a Playwright handler. You need no local browser or desktop automation package. It is Python only.

## Before you begin

You need:

- Python 3.11 or later and [uv](https://docs.astral.sh/uv/).
- A Notte API key in `NOTTE_API_KEY`, from the [API keys page](https://console.notte.cc/apikeys).
- An OpenAGI API key in `OAGI_API_KEY`, from the [OpenAGI developer portal](https://developer.agiopen.org/api-keys).

## Run the example

Clone the [Notte repository](https://github.com/nottelabs/notte), then run the demo from `examples/openagi`:

```bash
uv sync --locked
export NOTTE_API_KEY=...
export OAGI_API_KEY=...
uv run --locked python demo.py
```

The demo uses an isolated form, limits execution, checks the submitted code, and closes the session on success or error.

## Use it on your application

Replace the fixture in `demo.py` with an app the cloud browser can reach. Adapt the confirmation callback to review the actions your task needs.

The handler supports normalized coordinates, clicks, typing, hotkeys, scrolling and dragging. Lux failure actions and human-review actions stop the run. See the [OpenAGI SDK](https://github.com/agiopen-org/oagi-python) for model and API settings.

> [!WARNING]
> Page content is untrusted input to the model. Keep consequential actions under your control.

## Check that it worked

The demo checks that the form received the right code and prints the result. The session shows as closed in [Sessions](https://console.notte.cc/sessions) in the Notte Console.
