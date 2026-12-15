---
title: Billing and usage
description: "Check your credit balance, trace unexpected usage and resume work after a billing interruption."
type: guide
reviewed: 2026-12-13
related:
  - cli/usage
  - resources/control-your-spend
  - functions/schedules
---

Select the workspace that ran the job, then open [Billing](https://console.notte.cc/billing). Check the billing period and remaining credits. If your plan caps individual usage categories, **Limits** also shows an **Included usage** breakdown. [Monthly plan credits](https://www.notte.cc/pricing) expire each cycle. Purchased credits carry over.

## Investigate a usage spike

Check the current balance and quotas, then list the most recent session starts made with your current credential.

```bash
notte usage
notte usage logs --endpoint /sessions/start --only-current-token --page-size 20
```

Remove `--only-current-token` to include requests visible to you from other workspace keys. Compare start times with your deployments and schedules. A burst of starts can indicate a retry loop. If starts look normal, check browser duration, proxy traffic and model calls. Request logs help identify the caller. Use the billing breakdown for amounts charged.

## Recover from a credit interruption

1. If a request returns `402`, check whether the workspace exhausted a specific allowance or ran out of credits.
2. Check the reset date and payment method. Add credits or change the plan as appropriate for the exhausted allowance.
3. Run one small job and verify its result. Check for [paused schedules](/docs/functions/schedules#scheduled-runs-stopped) and resume them explicitly. Review missed work before triggering a catch-up run.
