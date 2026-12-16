---
title: Pricing
description: "Estimate a workload from browser hours, Function runtime, bandwidth and model calls."
type: guide
reviewed: 2026-12-13
related:
  - platform/billing
  - platform/limits
  - production/optimize
---

Your plan determines how much credit you have and how much work can run at once. Usage consumes those credits. Check the [current price list](https://www.notte.cc/pricing) for rates and plan allowances.

## Estimate a batch

Suppose you run 600 invoice checks per month. Each takes 30 seconds in a browser and transfers 2 MB through a residential proxy.

| Resource | Calculation | Monthly usage |
| - | - | - |
| Browser | 600 × 30 seconds | 5 hours |
| Residential proxy | 600 × 2 MB | 1.2 GB |
| Function, if hosted for 40 seconds per run | 600 × 40 seconds | 6 hours 40 minutes |

At the [published rates](https://www.notte.cc/pricing) of $0.01 per browser hour, $10 per residential proxy GB and $0.05 per Function hour, that comes to **about $12.38** for these three usage items. This example assumes the listed rates and excludes other fees, model calls and retries. Check your workspace’s rates and billing increments before budgeting. The proxy accounts for $12 of that estimate.

## Check the estimate

Run a small representative sample and compare [actual usage](/docs/platform/billing) with your estimate. Include sign-in, retries and failed runs. If you bring your own proxy, use the separate bandwidth rate and account for your proxy provider’s charges. If your script runs on your own server, leave out Notte Function runtime.
