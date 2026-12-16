---
title: Control your spend
description: Keep usage and credits predictable with session timeouts, proxy settings, plan allowances and credit emails.
type: guide
reviewed: 2026-12-08
readFirst:
  - sessions/lifecycle
related:
  - sessions/lifecycle
  - stealth/proxies
  - functions/schedules
  - cli/usage
---

Usage is paid from dollar-based credits (see [Pricing](https://www.notte.cc/pricing)). These are the safeguards that keep spend predictable.

## Before you begin

Check your current usage on the [Billing](https://console.notte.cc/billing) page of the Notte Console, or with [`notte usage`](/docs/cli/usage).

## Keep sessions short

Sessions close on their own after an idle timeout or a maximum duration. Both are set per session.

| Setting | Default | Maximum |
| - | - | - |
| `idle_timeout_minutes` | 3 | 30 |
| `max_duration_minutes` | 15 | [Plan limit](/docs/platform/limits), up to 1440 |

The idle timeout cannot exceed the maximum duration, so raise `max_duration_minutes` first if you need a longer idle timeout. Set both to the shortest values your workflow needs. See [Session lifecycle](/docs/sessions/lifecycle#timeouts).

## Turn off proxies you don't need

Built-in proxies are on by default and are billed per GB. Set `proxies` to `false` for sessions that don't need them. See [Proxy billing](/docs/stealth/proxies#proxy-billing) for rates.

## Know your plan allowances

Some plans cap spend per source: LLM, proxy, browser sessions, function runs and agent tool calls. The **Included usage** card on the Limits page under [Billing](https://console.notte.cc/billing) shows how much of each allowance you have used and when it resets.

When an allowance is used up:

- **With a payment method on file**, further usage is billed to your card at the end of the period.
- **Without one**, new work for that source is rejected with a `402` until the period resets, you add a payment method, or you upgrade your plan.

## Watch for credit emails

Notte sends an email when:

- 80% of your plan's credits are used.
- Your credits run out. New sessions are blocked and scheduled functions are paused.

Top up from the [billing page](https://console.notte.cc/billing) to start new sessions again, then resume the paused schedules:

```python
client.functions.resume_schedules(function_id)
```

There is no workspace-level monthly spending cap that you set yourself. Limits come from your plan's allowances and your credit balance.

## Check that it worked

The **Included usage** card on the Billing Limits page shows each allowance's use, and `notte usage` shows credits, costs and quotas for the current period.

## Troubleshooting

### Requests fail with `402`

An allowance is used up and the workspace has no payment method. Wait for the period to reset, add a payment method, or upgrade your plan.

### Scheduled functions stopped running

Your credits ran out and Notte paused the schedules. Top up, then call `client.functions.resume_schedules(function_id)`. See [Schedules](/docs/functions/schedules#scheduled-runs-stopped).
