---
title: Prime Intellect
description: Build Prime Intellect Verifiers browser tasksets where each rollout gets its own Notte session.
type: guide
reviewed: 2026-12-08
readFirst:
  - control/cdp
related:
  - integrations
  - control/cdp
  - sessions/lifecycle
---

[Prime Intellect Verifiers](https://docs.primeintellect.ai/verifiers/v1/overview) provides tasksets, tools and rewards to evaluate and train agents. The [Prime Intellect example](https://github.com/nottelabs/notte/tree/main/examples/prime-intellect) gives each rollout its own Notte browser and exposes a page-title tool through Verifiers' native MCP interface. It is Python only.

## Before you begin

You need:

- Python 3.11 or later.
- A Notte API key in `NOTTE_API_KEY`, from the [API keys page](https://console.notte.cc/apikeys).
- A configured [Prime Intellect inference endpoint](https://docs.primeintellect.ai/inference/overview).

## Run the example

Clone the [Notte repository](https://github.com/nottelabs/notte), open `examples/prime-intellect`, and follow its README to install and run the taskset.

The example uses the Verifiers 0.4 taskset API.

## How the browser connects

- The task opens a Notte session with a three-minute limit during setup. The environment closes it in `finally`, also when the model provider fails.
- The tool drives the browser with Playwright over the session's [CDP connection](/docs/control/cdp).
- Verifiers passes the connection through its authenticated private state channel. The model gets a navigation tool, never the session endpoint.
- The reward checks the title and URL that the browser observed.

## Check that it worked

The example's tests cover native MCP, the reward, a real browser and cleanup after failures. Run them as the README describes. Each rollout's session shows as closed in [Sessions](https://console.notte.cc/sessions) in the Notte Console.

> [!NOTE]
> Paid model rollouts and hosted Prime training are not tested yet.
