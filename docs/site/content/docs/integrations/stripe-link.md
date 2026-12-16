---
title: Stripe Link
description: Fill an approved Link payment credential into a Notte browser over CDP, without exposing it to the agent.
type: guide
reviewed: 2026-12-08
readFirst:
  - control/cdp
related:
  - integrations
  - integrations/agentcard
  - control/cdp
---

[Link's SDKs](https://github.com/stripe/link-cli#sdks) retrieve a payment credential the user approved. The [Stripe Link example](https://github.com/nottelabs/notte/tree/main/examples/stripe-link) fills that credential into browser fields through the Notte session's [CDP connection](/docs/control/cdp), so the card never enters an agent prompt or a log. It comes in Python and TypeScript.

The example fills an in-memory test form and checks its values. It accepts only Link's published test card, never submits a payment, and closes the browser on success or error.

## Before you begin

You need:

- A Notte API key in `NOTTE_API_KEY`, from the [API keys page](https://console.notte.cc/apikeys).
- Your app's Link access token in `LINK_ACCESS_TOKEN`.
- The ID of an approved test-mode card request in `LINK_SPEND_REQUEST_ID`. Create one with `spend-request create --test` in the Link CLI, following the [wallet setup and approval steps](https://github.com/stripe/link-cli#quickstart).
- For Python, Python 3.11 or later and [uv](https://docs.astral.sh/uv/). For TypeScript, Node.js 24 or later.

You do not need a Stripe secret key.

## Fill a test form

Clone the [Notte repository](https://github.com/nottelabs/notte). Run the Python version from `examples/stripe-link`, or the TypeScript version from `examples/stripe-link/typescript`:

```bash tab=Python
uv sync --locked
uv run python python/demo.py
```

```bash tab=TypeScript
npm ci
npm start
```

The code is in [`python/demo.py`](https://github.com/nottelabs/notte/blob/main/examples/stripe-link/python/demo.py) and [`typescript/src/demo.ts`](https://github.com/nottelabs/notte/blob/main/examples/stripe-link/typescript/src/demo.ts).

## Use it for a real checkout

Request approval for the merchant and the final total, submit once, and check the merchant's order confirmation. Approval alone does not confirm a purchase.

## Check that it worked

The demo checks the values in the test form and reports the result. The [example README](https://github.com/nottelabs/notte/tree/main/examples/stripe-link#readme) has the validation details.
