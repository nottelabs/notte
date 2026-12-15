---
title: Schedules
description: Run a function on cron schedules, each with its own variables, and resume schedules Notte paused.
type: guide
reviewed: 2026-12-08
readFirst:
  - functions/deploy
related:
  - functions/run
  - functions/manage
  - functions/errors
---

A schedule runs a function on its own, for example to collect data every morning or check a page every hour, without a server of yours. Each scheduled run executes the function's latest version with the variables saved on the schedule.

A function can have up to 10 schedules, each with its own cron expression and variables. Manage them in the function's **Schedule** tab in the [Notte Console](https://console.notte.cc), with the Python SDK (`client.functions`), or over HTTP at `/functions/{function_id}/schedules`.

## Before you begin

Deploy the function first and keep its ID. See [Deploy a function](/docs/functions/deploy).

```bash
export NOTTE_FUNCTION_ID=your_function_id
```

## Write a cron expression

Schedules use the AWS EventBridge cron format: **six** space-separated fields, minutes first. This is not the five-field Unix crontab format.

```text
minutes hours day-of-month month day-of-week year
```

- Exactly one of day-of-month and day-of-week must be `?`. The other must be a real value.
- Schedules fire in UTC.
- `rate(...)` expressions such as `rate(1 hour)` also work.

| Schedule | Expression |
| - | - |
| Every day at 9:00 UTC | `0 9 ? * * *` |
| Every hour | `0 * ? * * *` |
| Every 15 minutes | `0/15 * ? * * *` |
| Every Monday at 8:00 UTC | `0 8 ? * MON *` |
| Weekdays at 18:00 UTC | `0 18 ? * MON-FRI *` |
| First day of the month at midnight UTC | `0 0 1 * ? *` |
| Every hour (rate) | `rate(1 hour)` |

A five-field expression such as `0 9 * * *` is rejected.

## Set the variables

Every run of a schedule receives that schedule's `variables`. They must supply every `run()` parameter that has no default, and must not include names that `run()` does not declare. A function without parameters can use an empty object.

## Add a schedule

The Python example adds a schedule next to any existing ones, changes it in place, lists all of the function's schedules, and then removes only the one it added. The TypeScript SDK has only `setSchedule()` and `deleteSchedule()`, which treat the function's schedules as one: `setSchedule()` replaces all of them with one schedule, and `deleteSchedule()` removes all of them.

```python tab=Python file=manage_schedule.py
import os

from notte_sdk import NotteClient

client = NotteClient()
function_id = os.environ["NOTTE_FUNCTION_ID"]

# Add a schedule. Times are UTC.
schedule = client.functions.add_schedule(
    function_id,
    cron="0 9 ? * * *",
    variables={"url": "https://example.com"},
)
try:
    # Change it in place: same schedule ID, new expression
    client.functions.update_schedule(
        function_id,
        schedule.schedule_id,
        cron="0 18 ? * MON-FRI *",
        variables={"url": "https://example.com"},
    )

    # List every schedule of the function and their shared state
    listed = client.functions.list_schedules(function_id)
    for item in listed.schedules:
        print(item.schedule_id, item.cron)
    print(listed.state)  # "enabled"
finally:
    # Remove this schedule. The function's other schedules keep running.
    client.functions.remove_schedule(function_id, schedule.schedule_id)
```

```typescript tab=TypeScript file=manage_schedule.ts
import { NotteClient } from "notte-sdk";

const client = new NotteClient();
const fn = client.NotteFunction({ function_id: process.env.NOTTE_FUNCTION_ID! });

try {
  // Replace all of the function's schedules with this one. Times are UTC.
  await fn.setSchedule({
    cron: "0 9 ? * * *",
    variables: { url: "https://example.com" },
  });

  // Read the schedule from the function metadata
  const metadata = await fn.get();
  console.log(metadata.schedule_cron, metadata.schedule_state);
} finally {
  // Delete every schedule of the function
  await fn.deleteSchedule();
}
```

Both examples clean up in `finally`, including when a request fails. Drop that block to keep the schedule.

| Python SDK | HTTP | Effect |
| - | - | - |
| `add_schedule(function_id, cron=..., variables=...)` | `POST /functions/{function_id}/schedules` | Adds a schedule (at most 10 per function) |
| `update_schedule(function_id, schedule_id, cron=..., variables=...)` | `PATCH /functions/{function_id}/schedules/{schedule_id}` | Changes one schedule and keeps its ID |
| `remove_schedule(function_id, schedule_id)` | `DELETE /functions/{function_id}/schedules/{schedule_id}` | Removes one schedule |
| `list_schedules(function_id)` | `GET /functions/{function_id}/schedules` | Lists the schedules, oldest first, with their shared state |
| `set_schedule(function_id, cron=..., variables=...)` | `POST /functions/{function_id}/schedule` | Replaces all schedules with one |
| `delete_schedule(function_id)` | `DELETE /functions/{function_id}/schedule` | Removes all schedules |
| `resume_schedules(function_id)` | `POST /functions/{function_id}/schedules/resume` | Resumes paused schedules |

## Read a function's schedules

`list_schedules()` returns:

- `schedules`: each schedule's `schedule_id`, `cron`, `variables` and `created_at`, oldest first.
- `state`: `enabled`, `paused`, or `null` when the function has no schedule. It applies to all of the function's schedules.
- `paused_reason`: why the schedules are paused, or `null`.

The function's metadata (`GET /functions/{function_id}`, or `fn.get()` in TypeScript) also has `schedule_cron`, `schedule_variables` and `schedule_state`. `schedule_cron` and `schedule_variables` describe only the oldest schedule. Use `list_schedules()` to see all of them.

## Resume paused schedules

Notte pauses a function's schedules when their runs cannot succeed without you. Paused schedules keep their expressions and variables but stop firing, and `state` becomes `paused`. `paused_reason` says why:

- `credit_exhausted`: your workspace ran out of credit.
- `function_inactive`: the function is no longer active.
- `managed_auth_failure`: a [Managed auth](/docs/logins/managed-auth) login the function depends on failed.

Fix the cause, then call `client.functions.resume_schedules(function_id)`. Every schedule is enabled again as it was. `set_schedule()` or `setSchedule()` also resumes, but replaces all schedules with one.

## Remove schedules

Removing a schedule stops its future runs. The function's other schedules keep running. `delete_schedule()` or `deleteSchedule()` removes all of them. The function itself does not change, and you can still call it by hand.

Keep scheduled runs cheap and safe:

- Match the frequency to how often the data changes. Every run uses browser time and credits.
- Make runs idempotent, so a repeated or overlapping run does no harm.
- Return structured results and raise on failure, so failed scheduled runs show as `failed` in the run history.

## Check that it worked

`list_schedules()` shows your schedule with `state` set to `enabled`. Scheduled runs appear in the function's run history like any other run, in the [Notte Console](https://console.notte.cc) and through `list_runs()`. See [View run history](/docs/functions/manage#view-run-history).

## Troubleshooting

### The cron expression is rejected

You used the five-field crontab format, or set both day-of-month and day-of-week. Use six fields with `?` in exactly one of them, for example `0 9 ? * * *`.

### Adding a schedule fails

The function already has 10 schedules, or the `variables` miss a required `run()` parameter or include one `run()` does not declare. Remove a schedule, or fix the variables.

### Scheduled runs stopped

Notte paused the schedules. `list_schedules()` shows `state` as `paused` and a `paused_reason`. Fix the cause, then call `client.functions.resume_schedules(function_id)`.

### A schedule runs at the wrong hour

Schedules fire in UTC. Convert your local time to UTC in the expression.
