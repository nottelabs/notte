---
title: IBM watsonx.ai
description: Capture a screenshot in a Notte browser and have a watsonx.ai vision model describe it.
type: guide
reviewed: 2026-12-08
readFirst:
  - sessions/lifecycle
related:
  - integrations
  - sessions/lifecycle
---

[watsonx.ai](https://www.ibm.com/products/watsonx-ai) is IBM's AI platform. The [watsonx example](https://github.com/nottelabs/notte/tree/main/examples/watsonx) captures a screenshot of `example.com` in a Notte browser, exchanges an IBM Cloud API key for an IAM token, and asks a watsonx.ai vision model for a short description through its REST API. It comes in Python and TypeScript.

## Before you begin

You need:

- A Notte API key, from the [API keys page](https://console.notte.cc/apikeys).
- An IBM Cloud API key, your watsonx.ai project ID, and a vision model available in that project. IBM's [API reference](https://cloud.ibm.com/docs/apis/watsonx-ai) covers authentication and regional endpoints.
- For Python, Python 3.11 or later and [uv](https://docs.astral.sh/uv/). For TypeScript, Node.js 24 or later.

Set these environment variables:

| Variable | Value |
| - | - |
| `NOTTE_API_KEY` | Your Notte API key |
| `WATSONX_API_KEY` | Your IBM Cloud API key |
| `WATSONX_PROJECT_ID` | Your watsonx.ai project ID |
| `WATSONX_MODEL_ID` | A vision model in that project |
| `WATSONX_URL` | Optional. Set it when your project is in a region other than US South |

> [!WARNING]
> The screenshot is sent to IBM. Only capture pages you intend to share with IBM.

## Describe a screenshot

Clone the [Notte repository](https://github.com/nottelabs/notte). Run the Python version from `examples/watsonx`, or the TypeScript version from `examples/watsonx/typescript`:

```bash tab=Python
uv sync --locked
uv run --locked python python/demo.py
```

```bash tab=TypeScript
npm ci
npm start
```

The browser closes on success or failure.

## Check that it worked

The result includes the model's description and the session ID. The [example README](https://github.com/nottelabs/notte/tree/main/examples/watsonx) has verification commands.

> [!NOTE]
> The Notte capture and cleanup are tested with mocked IBM responses. Live IBM authentication and model inference are not tested yet.
