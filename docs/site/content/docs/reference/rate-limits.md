---
title: Rate limits
description: Which API endpoints are rate limited, what a 429 looks like, and how to retry.
type: reference
reviewed: 2026-12-08
readFirst:
  - reference/api
related:
  - reference/errors
  - reference/api
  - sessions/lifecycle
---

The API rate limits a few endpoints. Limits are counted per API key, with a separate budget for each endpoint, and each endpoint has a per-minute, per-hour and per-day window. The window sizes depend on your plan.

## Limited endpoints

| Endpoint | Description |
| - | - |
| `POST /sessions/start` | Start a browser session |
| `POST /prompts/improve`, `POST /prompts/nudge` | Prompt helpers |

Running a function that someone else published is limited separately: 10 runs per minute and 100 runs per hour per caller. See [Call a function](/docs/functions/run).

## Rate limit exceeded

When a window is used up, the API returns `429` with the header `X-Error-Class: NotteApiRateLimitExceededError`:

```json
{
  "detail": "Rate limit exceeded: 50 per 1 minute",
  "session_id": null,
  "status": 429,
  "error": "Rate limit exceeded: 50 per 1 minute",
  "message": "Rate limit exceeded: 50 per 1 minute"
}
```

## Too many active resources

The API also returns `429` when you already have your plan's maximum number of active sessions, vaults or personas. That response has `X-Error-Class: NotteApiMaxActiveResourcesError` and a message such as `Max active sessions limit exceeded (limit: 5, current: 5)`. Stop some of those resources, or upgrade your plan.

## Retry

Session start rate limits can return `X-RateLimit-Limit`, `X-RateLimit-Remaining`, `X-RateLimit-Reset` and `Retry-After`. Wait for the number of seconds in `Retry-After` when present. Otherwise use bounded exponential backoff with jitter. For capacity refusals and worker timeouts, see [failure recovery](/docs/production/retries).

## Higher limits

To raise your limits, [contact Notte](https://cal.com/team/notte/demo) about enterprise plans.
