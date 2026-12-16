---
title: Running sessions at scale
description: "Size a worker pool and keep session starts within your workspace limits."
type: guide
reviewed: 2026-12-13
related:
  - platform/limits
  - production/retries
  - sessions/lifecycle
---

Queue work before you open a browser. A job waiting in a queue uses no browser time. A job waiting inside an active session can hit its idle timeout.

## Estimate concurrency

Multiply the number of jobs arriving per second by the average seconds each job holds a browser. If each job opens one browser, 12 jobs per minute at 20 seconds each need **four active browsers on average**. Bursts and slow pages can push the peak higher.

Check [Limits and quotas](/docs/platform/limits) before picking a worker count. Reserve capacity for interactive sessions and other services using the same workspace.

For shared workspaces, [limit sessions per customer](/docs/sessions/tags#limit-browsers-per-customer) so one tenant cannot occupy every worker.

## Bound the worker pool

1. Claim one job and acquire a browser slot. Share the slot count across replicas. Four processes with five local slots each can start 20 browsers.
2. Start the session and save its ID with the job. Count each additional session a Function opens against your browser budget.
3. Close the browser in a Python context manager or a TypeScript `finally` block. Release the slot after cleanup.
4. If cleanup fails, reconcile the session status before reusing the slot. Keep a maximum duration as a fallback for crashed workers.

## Find the bottleneck

Track queue age, active sessions and starts per minute. A growing queue with all slots busy suggests a concurrency bottleneck. If slots are free but starts return `429`, check `X-Error-Class`. For a [rate limit](/docs/reference/rate-limits), use `Retry-After` when present to pace starts. Adding workers can make that case worse.
