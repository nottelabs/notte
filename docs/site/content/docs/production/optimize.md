---
title: Optimizing speed and cost
description: "Measure browser time, proxy traffic and model usage per successful job."
type: guide
reviewed: 2026-12-13
related:
  - platform/pricing
  - resources/control-your-spend
  - stealth/proxies
---

Compare the same set of jobs before and after each change. Count failed attempts and retries in the total cost. If a batch costs $4 and produces 80 valid results, each valid result costs $0.05.

## Measure the expensive step

Record when the browser starts, when sign-in finishes, when the page is ready and when the result is saved. Compare the median and the slowest 5% of runs. Check [usage](/docs/platform/billing) over the same interval.

| If most time or cost goes to | Try |
| - | - |
| Sign-in | Load a [profile](/docs/logins/profiles) for the same account and check that it is still signed in. |
| Waiting for a page | Wait for the element or response you need. Remove fixed sleeps one at a time. |
| Model calls | Use [exact actions](/docs/control/ai-actions#run-an-exact-action) for stable controls and reserve AI steps for ambiguous ones. |
| Proxy bandwidth | Test with `proxies: false` where the site permits direct access. Compare success rates too. |
| Idle browser time | Close the browser before processing results or waiting for another job. |

## Verify the change

Run the original batch again. Check result quality as well as speed. A fast run that scraped a sign-in screen instead of an invoice should count as a failure.
