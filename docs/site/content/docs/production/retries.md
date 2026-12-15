---
title: Retries and failure recovery
description: "Decide when to wait, restart a browser or check whether a write already succeeded."
type: guide
reviewed: 2026-12-13
related:
  - reference/errors
  - reference/rate-limits
  - functions/errors
---

A timeout tells you that your worker stopped waiting. The website may already have accepted the action. Before retrying, determine whether repeating it could create a second order, payment or message.

## Choose a recovery path

| Signal | What to do |
| - | - |
| `429` with `NotteApiRateLimitExceededError` | Honor `Retry-After` when present. Otherwise use bounded exponential backoff with jitter. |
| `429` with `NotteApiMaxActiveResourcesError` | Wait for a slot or release unused resources. |
| `529` with a capacity refusal | Wait for `Retry-After` seconds. The Python and TypeScript SDKs retry capacity refusals by default. |
| `529` with `WorkerRequestTimeout` | The worker may have processed the request. Check the outcome before repeating a write. The SDKs do not automatically retry a session start in this case. |
| `402` | Check [billing and usage](/docs/platform/billing) before resuming work. |
| Session closed or timed out | Open a new session and restore the last verified state. Old element IDs are invalid. |

Read the error class from the `X-Error-Class` header. For transient reads, a reasonable starting policy is three attempts total, with a random delay of up to one second before the second attempt and two seconds before the third. Count SDK retries toward the job deadline.

## Recover an interrupted write

For an order submission, save your order reference before clicking Submit. If the connection drops, look up that reference in the order history. Return the existing order if you find it. If you cannot establish whether the order went through, pause for review. A local job ID alone cannot prevent duplicate submissions on another website.
