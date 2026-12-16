---
title: Payment
description: Connect a Link wallet and request a temporary card that a browser session can pay with, from the Notte CLI.
type: reference
reviewed: 2026-12-08
readFirst:
  - cli/sessions
related:
  - integrations/stripe-link
  - reference/api/payments
  - cli/page
---

Request a temporary card for a browser session from a connected Link wallet. The card is installed in the session's vault, so the session can fill it with `notte page fill "input[autocomplete=cc-number]" --vault-field card_number`. See [Stripe Link](/docs/integrations/stripe-link).
