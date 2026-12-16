---
title: Agentcard
description: Attach Agentcard's Vault SDK to a Notte browser so an agent can pay at checkout after the user approves.
type: guide
reviewed: 2026-12-08
readFirst:
  - control/cdp
related:
  - integrations
  - integrations/stripe-link
  - sessions/lifecycle
---

[Agentcard](https://docs.agentcard.com/vault/quickstart) lets an agent pay with a card the user approves. The TypeScript helper in [`examples/agentcard`](https://github.com/nottelabs/notte/tree/main/examples/agentcard) attaches Agentcard's Vault SDK to the dedicated context of a new Notte session, so the SDK can pause the card request until the user approves it.

## Before you begin

You need:

- Node.js 24 or later.
- A Notte API key in `NOTTE_API_KEY`, from the [API keys page](https://console.notte.cc/apikeys).
- Sandbox credentials from the [Agentcard dashboard](https://app.agentcard.sh). Follow the [Vault quickstart](https://docs.agentcard.com/vault/quickstart) to link a test card and get its user ID.

Clone the [Notte repository](https://github.com/nottelabs/notte), open `examples/agentcard`, and run `npm ci`.

## Run a checkout

Create an `Agentcard` client from `@agent-cards/sdk` and pass it to `runCheckout` with the merchant, amount, currency and user ID. Your app supplies three callbacks:

| Callback | What it does |
| - | - |
| `purchase` | Drives the merchant checkout. It submits the payment and returns. |
| `onApprovalUrl` | Delivers the approval link to the user privately. |
| `readMerchantOrder` | Checks the merchant's order result. |

The helper blocks service workers and attaches the SDK before any checkout action runs. After `purchase` returns, it waits for the user to approve, decline, or let the approval expire, then calls `readMerchantOrder`.

The wait lasts up to 16 minutes, since Agentcard expires approvals after 15. It always ends 2 minutes before the 30-minute Notte session does. One `runCheckout` call can take about half an hour.

> [!WARNING]
> Keep approval links and payment details out of ordinary logs. Approval alone does not confirm an order: only the merchant's order result does.

## Check that it worked

`runCheckout` returns a status, the confirmed order ID when there is one, and the browser session ID. A full sandbox purchase on Agentcard's demo store has passed: the card request paused, the user approved with a passkey, and the merchant confirmed the order. Validate your own merchant checkout in the Agentcard sandbox before production.

## Troubleshooting

### The result has `cleanup_errors`

The helper tries to close its page, browser connection and session. If cleanup fails after it read the order, it keeps the checkout result and adds a sanitized `cleanup_errors` list. Use the session ID to inspect and stop the session. Do not repeat the purchase.

### The outcome is unknown or needs user action

Follow up with the merchant before you try again. See [Agentcard's completion guide](https://docs.agentcard.com/vault/completing-a-purchase).
