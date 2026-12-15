---
title: "Managed checkout API"
description: "Start and read managed checkout runs."
type: reference
reviewed: 2026-12-08
readFirst:
  - reference/api
related:
  - reference/api
  - reference/errors
---
Start and read managed checkout runs. For the base URL, authentication and pagination, see [Conventions and auth](/docs/reference/api). For error codes, see [Errors](/docs/reference/errors).

## Endpoints

| Method | Path | Description |
| - | - | - |
| POST | `/managed-checkout/runs` | [Start managed checkout run](#start-managed-checkout-run) |
| GET | `/managed-checkout/runs/{run_id}` | [Read managed checkout run](#read-managed-checkout-run) |

## Start managed checkout run

`POST /managed-checkout/runs`

Start a guest checkout on one of Notte's merchant functions, up to the store's payment choice. Nothing is paid
and no order is placed.

Answers 202 with the run's id at once; read the run with `GET /managed-checkout/runs/{run_id}`. Notte starts the
run's browser session under your key with the store's own session settings, runs the store's checkout function
on it and stops it afterwards. The session and the run are your workspace's: they are billed to it and count
against its limits.

An unknown `store` is a 404.

**Request body**

| Name | Type | Required | Description |
| - | - | - | - |
| `store` | string | Yes | Required. The store, as its checkout function names it: "zara-uk", "gymshark-us". |
| `product_url` | string | No | Optional. An http(s) product page of the store. Without it the run buys the store's default product. |
| `buyer` | object | No | Optional. The buyer typed into the checkout. Without it a synthetic buyer of the store's country. |

**Response**

| Field | Type | Description |
| - | - | - |
| `run_id` | string | The run's id: a function run of the store's checkout function. |
| `store` | string |  |
| `status` | string | `running`, then `completed` (see `result`) or `failed` (see `error`). One of `running`, `completed`, `failed`. |
| `session_id` | string | The browser session the run used, once started. |
| `result` | object | For a completed run: the checkout outcome. |
| `error` | string | For a failed run: why it failed. |
| `created_at` | string |  |
| `updated_at` | string |  |

```bash tab=cURL
curl -X POST "https://api.notte.cc/managed-checkout/runs" \
  -H "Authorization: Bearer $NOTTE_API_KEY" \
  -H "Content-Type: application/json" \
  --data '{
    "store": "gymshark-us"
  }'
```

```python tab=Python
import os

import httpx

response = httpx.post(
    "https://api.notte.cc/managed-checkout/runs",
    headers={"Authorization": f"Bearer {os.environ['NOTTE_API_KEY']}"},
    # `product_url` (a product page of the store) and `buyer` are optional.
    json={"store": "gymshark-us"},
).raise_for_status()
run_id = response.json()["run_id"]
print(run_id)
```

```typescript tab=TypeScript
const response = await fetch("https://api.notte.cc/managed-checkout/runs", {
  method: "POST",
  headers: {
    Authorization: `Bearer ${process.env.NOTTE_API_KEY}`,
    "Content-Type": "application/json",
  },
  // `product_url` (a product page of the store) and `buyer` are optional.
  body: JSON.stringify({ store: "gymshark-us" }),
});
const { run_id } = await response.json();
console.log(run_id);
```

**Example response**

```json tab=202
{
  "run_id": "<string>",
  "store": "<string>",
  "status": "running",
  "session_id": null,
  "result": null,
  "error": null,
  "created_at": "2026-01-01T00:00:00Z",
  "updated_at": null
}
```

```json tab=422
{
  "detail": [
    {
      "loc": [
        "body",
        "store"
      ],
      "msg": "Invalid input",
      "type": "value_error"
    }
  ]
}
```

## Read managed checkout run

`GET /managed-checkout/runs/{run_id}`

Read a managed checkout run of your workspace: its status, and the checkout outcome once it completed.

**Path parameters**

| Name | Type | Required | Description |
| - | - | - | - |
| `run_id` | string | Yes |  |

**Response**

| Field | Type | Description |
| - | - | - |
| `run_id` | string | The run's id: a function run of the store's checkout function. |
| `store` | string |  |
| `status` | string | `running`, then `completed` (see `result`) or `failed` (see `error`). One of `running`, `completed`, `failed`. |
| `session_id` | string | The browser session the run used, once started. |
| `result` | object | For a completed run: the checkout outcome. |
| `error` | string | For a failed run: why it failed. |
| `created_at` | string |  |
| `updated_at` | string |  |

```bash tab=cURL
curl "https://api.notte.cc/managed-checkout/runs/$run_id" \
  -H "Authorization: Bearer $NOTTE_API_KEY"
```

```python tab=Python
import os
import time

import httpx

run_id = "<run_id>"
while True:
    response = httpx.get(
        f"https://api.notte.cc/managed-checkout/runs/{run_id}",
        headers={"Authorization": f"Bearer {os.environ['NOTTE_API_KEY']}"},
    ).raise_for_status()
    run = response.json()
    if run["status"] != "running":
        break
    time.sleep(5)
# `completed`: the checkout outcome in run["result"]; `failed`: why in run["error"].
print(run["status"], run["result"] or run["error"])
```

```typescript tab=TypeScript
const runId = "<run_id>";
let run;
do {
  const response = await fetch(`https://api.notte.cc/managed-checkout/runs/${runId}`, {
    headers: { Authorization: `Bearer ${process.env.NOTTE_API_KEY}` },
  });
  run = await response.json();
  if (run.status === "running") await new Promise((resolve) => setTimeout(resolve, 5000));
} while (run.status === "running");
// `completed`: the checkout outcome in run.result; `failed`: why in run.error.
console.log(run.status, run.result ?? run.error);
```

**Example response**

```json tab=200
{
  "run_id": "<string>",
  "store": "<string>",
  "status": "running",
  "session_id": null,
  "result": null,
  "error": null,
  "created_at": "2026-01-01T00:00:00Z",
  "updated_at": null
}
```

```json tab=422
{
  "detail": [
    {
      "loc": [
        "path",
        "run_id"
      ],
      "msg": "Invalid input",
      "type": "value_error"
    }
  ]
}
```
