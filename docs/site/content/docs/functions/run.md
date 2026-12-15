---
title: Call a function
description: Run a deployed function from Python, TypeScript, cURL or a webhook, stream its logs, and read its result.
type: guide
reviewed: 2026-12-08
readFirst:
  - functions/deploy
related:
  - functions/manage
  - functions/schedules
  - observability/recordings
  - reference/api/functions
---

Each run executes on Notte's infrastructure, opens the browser sessions your code starts, and returns what `run()` returns. You can call a function from the SDKs, over HTTP, or as a webhook target. To run it on a timer instead, see [Schedules](/docs/functions/schedules).

## Before you begin

Deploy the function first and keep its ID. See [Deploy a function](/docs/functions/deploy). Then set it in your shell:

```bash
export NOTTE_FUNCTION_ID=your_function_id
```

## Run it

Run the function with its variables. The call waits for the run to finish and returns its result.

```python tab=Python file=invoke.py
import os

from notte_sdk import NotteClient

client = NotteClient()
function = client.Function(function_id=os.environ["NOTTE_FUNCTION_ID"])

result = function.run(url="https://example.com")

print(result.status)  # "closed" on success
print(result.result)  # what run() returned
print(result.function_id, result.function_run_id, result.session_id)
```

```typescript tab=TypeScript file=invoke.ts
import { NotteClient } from "notte-sdk";

const client = new NotteClient();
const fn = client.NotteFunction({ function_id: process.env.NOTTE_FUNCTION_ID! });

const result = await fn.run({ url: "https://example.com" });

console.log(result.status); // "closed" on success
console.log(result.result); // what run() returned
console.log(result.function_id, result.function_run_id, result.session_id);
```

```bash tab=cURL
curl -L -X POST "https://api.notte.cc/functions/$NOTTE_FUNCTION_ID/runs/start" \
  -H "Authorization: Bearer $NOTTE_API_KEY" \
  -H "x-notte-api-key: $NOTTE_API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
    "function_id": "'"$NOTTE_FUNCTION_ID"'",
    "variables": {"url": "https://example.com"},
    "stream": false
  }'
```

`status` is `closed` on success, `failed` when the run raised, and `rejected` when it raised an [expected error](/docs/functions/errors). On failure, `result` holds the error message.

### Run options

| Python | TypeScript | Default | Effect |
| - | - | - | - |
| `stream` | `stream` | `True` | Print live logs while the run executes |
| `timeout` | `timeoutMs` | `300` seconds (Python) | Python: stop waiting after this many seconds with no data from the server. TypeScript: stop waiting after this many milliseconds in total and throw `NotteTimeoutError` |
| `raise_on_failure` | `raiseOnFailure` | `True` | Raise when the run fails or is rejected |
| `version` | `version` | latest | Run a saved version. See [Run a specific version](/docs/functions/manage#run-a-specific-version) |
| `function_run_id` | `functionRunId` | new run | Execute a run you created ahead of time |

In Python, pass the options as keyword arguments next to the variables. In TypeScript, pass them as the second argument: `fn.run({ url }, { stream: false, timeoutMs: 60_000 })`.

## Call it over HTTP

Send `POST https://api.notte.cc/functions/{function_id}/runs/start` with your API key twice, as `Authorization: Bearer` and as `x-notte-api-key`. The SDKs do this for you.

The API can answer with a `307` redirect to the runner that executes your function. Your client must follow it with the same `POST`, JSON body (including `function_id`) and `x-notte-api-key` header: the SDKs and `fetch` do this on their own, `curl` needs `-L`. If the redirect is not followed, the run never starts, and about 2 minutes later it fails with `Run was never started: the function runner was not reached`.

Set `"stream": false` to get one JSON response:

```json
{
  "function_id": "function_abc123",
  "function_run_id": "run_xyz789",
  "session_id": "session_456",
  "result": {"data": ["result1", "result2"], "count": 2},
  "status": "closed"
}
```

> [!NOTE]
> Run responses also include `workflow_id` and `workflow_run_id`, legacy copies of `function_id` and `function_run_id`. They will be removed from API responses on December 28, 2026. Use `function_id` and `function_run_id`.

From JavaScript without the SDK, use `fetch`:

```typescript file=fetch_run.ts
const response = await fetch(
  `https://api.notte.cc/functions/${process.env.NOTTE_FUNCTION_ID}/runs/start`,
  {
    method: "POST",
    headers: {
      Authorization: `Bearer ${process.env.NOTTE_API_KEY}`,
      "x-notte-api-key": process.env.NOTTE_API_KEY!,
      "Content-Type": "application/json",
    },
    body: JSON.stringify({
      function_id: process.env.NOTTE_FUNCTION_ID,
      variables: { url: "https://example.com" },
      stream: false,
    }),
  },
);

if (!response.ok) throw new Error(`Error ${response.status}: ${await response.text()}`);
console.log(await response.json());
```

To get the exact cURL command for a function and its variables, call `function.get_curl(url="https://example.com")` in Python. It prints a ready-to-run `curl` with both headers and the `variables` body.

## Stream logs

With `stream=True`, the Python SDK prints logs while it waits for the result. `stream=False` still waits for the result, but prints nothing. In TypeScript, pass `{ stream: true }`.

Over HTTP, set `"stream": true` and the response is a stream of server-sent events:

```bash
curl -L -X POST "https://api.notte.cc/functions/$NOTTE_FUNCTION_ID/runs/start" \
  -H "Authorization: Bearer $NOTTE_API_KEY" \
  -H "x-notte-api-key: $NOTTE_API_KEY" \
  -H "Content-Type: application/json" \
  -d '{"function_id": "'"$NOTTE_FUNCTION_ID"'", "variables": {"url": "https://example.com"}, "stream": true}' \
  --no-buffer
```

```text
data: {"type": "log", "message": "Starting function..."}
data: {"type": "session_start", "message": "session_456"}
data: {"type": "log", "message": "Navigation complete"}
data: {"type": "result", "message": "{\"function_id\": \"...\", ...}"}
```

## Use it as a webhook

Any service that can send a `POST` with custom headers can trigger a function. Write `run()` to take the event's fields:

```python file=webhook_function.py
def run(event_type: str, data: dict):
    """Handle webhook events."""
    if event_type == "order.created":
        ...  # process the new order
    elif event_type == "user.signup":
        ...  # welcome the new user
    return {"status": "processed", "event": event_type}
```

Then configure the webhook in the external service:

```text
URL:     https://api.notte.cc/functions/<function_id>/runs/start
Method:  POST
Headers: Authorization: Bearer <your API key>
         x-notte-api-key: <your API key>
Body:    {"function_id": "<function_id>", "variables": {"event_type": "order.created", "data": {...}}}
```

If the API answers with a `307`, the service must follow it with the same body and `x-notte-api-key` header, as described in [Call it over HTTP](#call-it-over-http). If it cannot, leave out the `x-notte-api-key` header: the API then starts the run itself and answers `202` with the run's ID right away, without the result.

## Get a run ID before the run starts

`function.create_run()` (Python) or `fn.createRun()` (TypeScript) creates the run record only. Pass its ID to `run()` to execute it. Without an ID, `run()` creates a new run. A run keeps the version it was created with, so pass `version` to `create_run()` if you need one.

```python tab=Python file=create_run.py
import os

from notte_sdk import NotteClient

client = NotteClient()
function = client.Function(os.environ["NOTTE_FUNCTION_ID"])

created = function.create_run()
run_id = created.function_run_id
print(f"Run created: {run_id}")

result = function.run(function_run_id=run_id, url="https://example.com")
print(result.result)

run = function.get_run(run_id)
print(run.status)
```

```typescript tab=TypeScript file=create_run.ts
import { NotteClient } from "notte-sdk";

const client = new NotteClient();
const fn = client.NotteFunction({ function_id: process.env.NOTTE_FUNCTION_ID! });

const created = await fn.createRun();
console.log(`Run created: ${created.function_run_id}`);

const result = await fn.run(
  { url: "https://example.com" },
  { functionRunId: created.function_run_id },
);
console.log(result.result);

const run = await fn.getRun(created.function_run_id);
console.log(run.status);
```

## Check a run and stop it

`function.get_run(run_id)` (Python) or `fn.getRun(runId)` (TypeScript) returns the run's current `status` (`active`, `closed`, `failed` or `rejected`) and `result` without waiting for it to finish. `fn.retrieve(runId)` is an older alias of `getRun()`. Stop a run with `function.stop_run(run_id)` in Python. To poll a run while it executes, see [Watch a long run](/docs/functions/manage#watch-a-long-run).

## Run without blocking your event loop

`function.run()` in Python is synchronous and waits until the run ends, with or without streaming. In async code, run it in a thread with `asyncio.to_thread()`:

```python file=run_in_thread.py
import asyncio
import os

from notte_sdk import NotteClient


async def main():
    function = NotteClient().Function(os.environ["NOTTE_FUNCTION_ID"])
    created = await asyncio.to_thread(function.create_run)
    pending = asyncio.create_task(
        asyncio.to_thread(
            function.run,
            function_run_id=created.function_run_id,
            url="https://example.com",
        )
    )

    # Other async work can run here
    print(f"Run ID: {created.function_run_id}")
    result = await pending
    print(result.result)


asyncio.run(main())
```

This runs the SDK call in a local thread, not as a detached job on Notte's side, so keep your program running until the task finishes. To await runs without a thread, use the [async Python client](/docs/reference/python/async). To read a run's status from async code, use `await asyncio.to_thread(function.get_run, run_id)`.

## Run many inputs

Run the same function on several inputs in parallel. Each run opens its own sessions, which count toward your concurrent session limit.

```python tab=Python file=batch.py
import os
from concurrent.futures import ThreadPoolExecutor

from notte_sdk import NotteClient

client = NotteClient()
function = client.Function(function_id=os.environ["NOTTE_FUNCTION_ID"])

urls = ["https://example.com", "https://example.org", "https://example.net"]

with ThreadPoolExecutor(max_workers=3) as executor:
    results = list(executor.map(lambda url: function.run(url=url), urls))

for result in results:
    print(result.result)
```

```typescript tab=TypeScript file=batch.ts
import { NotteClient } from "notte-sdk";

const client = new NotteClient();
const fn = client.NotteFunction({ function_id: process.env.NOTTE_FUNCTION_ID! });

const urls = ["https://example.com", "https://example.org", "https://example.net"];

const results = await Promise.all(urls.map((url) => fn.run({ url })));
for (const result of results) console.log(result.result);
```

For sequential runs, call `run()` in a plain loop.

## Read large run outputs

Upgrade your SDK to handle run results, logs and variables larger than 1 MiB. The Python and TypeScript SDKs upload each such field to private storage and save a small reference with `functions.run_update_metadata()` (Python) or `fn.updateRun(runId, fields)` (TypeScript). `functions.run_get_metadata()` and `fn.getRun()` download and verify the full value for you. Each stored field can be up to 256 MiB. Small fields still update inline, and an inline run update above 8 MiB is rejected. An older client that reads a run with externally stored fields gets an explicit error, not a partial result.

Over HTTP, read a run with `?payload_mode=references`. The response has `payloads` descriptors and short-lived `payload_urls` for the external fields. Download those URLs without your API authorization header, check each field's `size_bytes` and base64 SHA-256 checksum, and decode its JSON value.

## Rate limits

Runs of your own functions have no separate run limit. The sessions a run opens count toward your plan's concurrent session limit, like any other session. See [Rate limits](/docs/reference/rate-limits).

Running a function that someone else published is limited per caller and function to 10 runs per minute and 100 runs per hour. Retry a `429` with backoff:

```python file=retry_429.py
import os
import time

from notte_sdk import NotteClient
from notte_sdk.errors import NotteAPIError

client = NotteClient()
function = client.Function(function_id=os.environ["NOTTE_FUNCTION_ID"])


def run_with_retry(**variables):
    for attempt in range(3):
        try:
            return function.run(**variables)
        except NotteAPIError as e:
            if e.status_code != 429:
                raise
            time.sleep(2**attempt)  # exponential backoff
    raise RuntimeError("Max retries exceeded")


print(run_with_retry(url="https://example.com").result)
```

## Check that it worked

`result.status` is `closed` and `result.result` holds what `run()` returned. In the [Notte Console](https://console.notte.cc), the function's run history lists every run with its logs and the [recording](/docs/observability/recordings) of each session it opened.

## Troubleshooting

### `FailedToRunCloudFunctionError`

The run failed and the SDK raised because `raise_on_failure` is on. Pass `raise_on_failure=False` (Python) or `{ raiseOnFailure: false }` (TypeScript) to get the run back, then read `result.result` for the error. A rejected run raises `FunctionRunRejectedError`, a subclass. See [Expected failures](/docs/functions/errors).

### `401` or `403` when calling `runs/start` over HTTP

A `401` means the API key is missing or invalid: send it as both `Authorization: Bearer` and `x-notte-api-key`. A `403` means the route refused your credential, for example a restricted [access token](/docs/get-started/access-tokens), which works only on session and page routes. Use an API key or a full token.

### `429` when calling someone else's function

You passed 10 runs per minute or 100 runs per hour for that function. Back off and retry, or fork the function into your workspace. See [Fork a function](/docs/functions/manage#fork-a-function).

### `404` when passing `version`

The version is not in the function's `versions`, or you are not the function's owner. Only the owner can run a version other than the latest.

### The TypeScript call throws `NotteTimeoutError`

`timeoutMs` is a total limit. Raise it for long runs, for example `{ timeoutMs: 600_000 }` for 10 minutes. In Python, `timeout` counts only quiet time, so raise it when steps run for a long time without logging.
