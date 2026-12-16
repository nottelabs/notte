---
title: Observe migration
description: Replace observe() deep perception and instructions, which the API rejects from December 1, 2026.
type: guide
reviewed: 2026-12-08
readFirst:
  - control/ai-actions
related:
  - control/ai-actions
  - reference/python/session
  - reference/typescript/session
---

Since December 1, 2026, the API has rejected `observe()` calls with `perception_type="deep"` or `instructions`. Use fast observation to inspect the page and `act()` to run a step.

## Before you begin

Find the calls to change. Search your code for `perception_type` and for `observe(` calls that pass `instructions`. Check [older request logs](#find-the-remaining-calls) for calls from other clients.

## Replace deep perception with fast perception

Remove `perception_type="deep"` from `observe()` calls and from the session options, or set it to `"fast"`, the default.

```python tab=Python
# Before: session.observe(perception_type="deep")
obs = session.observe()
```

```typescript tab=TypeScript
// Before: await session.observe({ perception_type: "deep" });
const obs = await session.observe();
```

Fast perception lists the page's actions with their IDs and selectors. It does not add the page description, action descriptions and categories that an LLM wrote for deep perception.

## Replace observe instructions with `act()`

In Python, use [`session.act(instruction)`](/docs/control/ai-actions). It observes the page, picks the action that carries out the instruction and runs it, so `observe(instructions=...)` followed by `execute(...)` becomes one call. `act()` runs on cloud sessions (`client.Session`) and on local sessions of the Python SDK (`notte.Session`, with `pip install "notte[llm]"`). To answer typed questions about the page, use `session.choose()` and `session.check()`.

In TypeScript, use [client.sessions.act](/docs/reference/typescript/resources#act) with the session ID. Both examples assume you have an active session on a page with a sign-in button.

```python tab=Python
result = session.act("Click the sign-in button")
print(result.status)
```

```typescript tab=TypeScript
const result = await client.sessions.act(session.getId()!, {
  instruction: "Click the sign-in button",
});
console.log(result.status);
```

In Python without `act()`, choose among `observation.space.actions` and pass the chosen action to `session.execute(action)`.

## Find the remaining calls

Before removal, responses to requests using either option included these headers. Search historical logs for them.

| Header | Value |
| - | - |
| `Deprecation` | `@1792454400` (October 20, 2026) |
| `Sunset` | `Tue, 01 Dec 2026 00:00:00 GMT` |
| `Link` | `<https://docs.notte.cc/features/sessions/observe-migration>; rel="deprecation"` |

## Check that it worked

Run the updated call. Check that `observe()` returns the page and that `act()` returns a status for the requested step.

## Troubleshooting

### Observe requests fail after December 1, 2026

The request still sets `perception_type="deep"` or `instructions`. Remove them as shown above.

### The page description is missing

Fast perception does not write a page description or action descriptions. Use `act()`, `choose()` or `check()` for questions about the page, or pass the observed actions to your own LLM.
