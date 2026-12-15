---
title: "Functions API"
description: "Deploy, version, run, schedule and manage functions."
type: reference
reviewed: 2026-12-08
readFirst:
  - reference/api
related:
  - reference/api
  - functions
  - functions/run
  - reference/python/function
---
Deploy, version, run, schedule and manage functions. For the base URL, authentication and pagination, see [Conventions and auth](/docs/reference/api). For error codes, see [Errors](/docs/reference/errors).

## Endpoints

| Method | Path | Description |
| - | - | - |
| GET | `/functions/{function_id}` | [Function download url](#function-download-url) |
| POST | `/functions/{function_id}` | [Update function](#update-function) |
| PATCH | `/functions/{function_id}` | [Update function metadata](#update-function-metadata) |
| DELETE | `/functions/{function_id}` | [Delete function](#delete-function) |
| POST | `/functions/{function_id}/schedule` | [Set function schedule](#set-function-schedule) |
| DELETE | `/functions/{function_id}/schedule` | [Delete function schedule](#delete-function-schedule) |
| GET | `/functions/{function_id}/schedules` | [List function schedules](#list-function-schedules) |
| POST | `/functions/{function_id}/schedules` | [Add function schedules](#add-function-schedules) |
| POST | `/functions/{function_id}/schedules/resume` | [Resume function schedules](#resume-function-schedules) |
| PATCH | `/functions/{function_id}/schedules/{schedule_id}` | [Update function schedules](#update-function-schedules) |
| DELETE | `/functions/{function_id}/schedules/{schedule_id}` | [Remove function schedules](#remove-function-schedules) |
| POST | `/functions/{function_id}/runs/start` | [Start function run](#start-function-run) |
| POST | `/functions/{function_id}/runs/{run_id}/payloads/{field}/upload` | [Upload prepare run payload](#upload-prepare-run-payload) |
| GET | `/functions/{function_id}/runs/{run_id}/payloads/{field}` | [Download run payload](#download-run-payload) |
| GET | `/functions/{function_id}/runs/{run_id}` | [Function run get metadata](#function-run-get-metadata) |
| PATCH | `/functions/{function_id}/runs/{run_id}` | [Function run update metadata](#function-run-update-metadata) |
| DELETE | `/functions/{function_id}/runs/{run_id}` | [Stop function run](#stop-function-run) |
| GET | `/functions` | [List functions](#list-functions) |
| POST | `/functions` | [Create function](#create-function) |
| GET | `/functions/health` | [Function runtime health](#function-runtime-health) |
| POST | `/functions/{function_id}/fork` | [Fork function](#fork-function) |
| POST | `/functions/{function_id}/rollback` | [Rollback function](#rollback-function) |
| POST | `/functions/{function_id}/rollback/conditional` | [Rollback function conditional](#rollback-function-conditional) |
| GET | `/functions/{function_id}/runs` | [List function runs by function ids](#list-function-runs-by-function-ids) |

## Function download url

`GET /functions/{function_id}`

**Path parameters**

| Name | Type | Required | Description |
| - | - | - | - |
| `function_id` | string | Yes |  |

**Query parameters**

| Name | Type | Required | Description |
| - | - | - | - |
| `version` | string | No |  |
| `function_run_id` | string | No |  |
| `decryption_key` | string | No | The decryption key for the function |

**Response**

| Field | Type | Description |
| - | - | - |
| `url` | string | URL to download file from |
| `default_runtime` | string | One of `standard`, `extended`. Default `standard`. |
| `sdk_generation` | string | One of `v19`, `v110`, `node110`. Default `v19`. |
| `upload_sdk_version` | string |  |
| `function_id` | string | The ID of the function |
| `variables` | object[] | The variables to run the function with |
| `created_at` | string | The creation time of the function |
| `updated_at` | string | The last update time of the function |
| `latest_version` | string | The version of the function |
| `versions` | string[] | The versions of the function |
| `status` | string | The status of the function |
| `name` | string | The name of the function |
| `description` | string | The description of the function |
| `slug` | string | The function's short name, unique across all functions: it runs at `https://functions.notte.cc/<slug>`. Assigned at creation and renamable. Null for a function that has none. |
| `shared` | boolean | Whether the function is public and can beshared with other users Default `false`. |
| `reference_workflow_id` | string | Deprecated: use reference_function_id. Removed on 2026-12-28. |
| `deletion_protected` | boolean | Whether the function is protected from deletion. It must be turned off before a delete. Default `false`. |
| `expected_errors` | string[] | Exception class names whose runs end rejected (an expected error) instead of failed. |
| `published` | boolean | Default `false`. |
| `required_secrets` | string[] |  |
| `source` | string | Where the function was created from, stamped at creation. Read-only. |
| `self_healing` | boolean | Whether the build is finished and the function may be healed automatically. Can only be enabled on a function that has a thread for self-heal to resume. Default `false`. |
| `domain` | string | The site this function drives, used to group endpoints in the console. Null when the function never named a site. |
| `instructions` | string | Builder's operating notes: typical run duration, known failure modes, which parameters matter. |
| `response_format` | object | JSON Schema of the value run() returns, or null when the author never documented one. |
| `schedule_cron` | string | Cron expression the function runs on, or null if it is not scheduled. |
| `schedule_variables` | object | Variables passed to each scheduled run, or null if it is not scheduled. |
| `schedule_state` | string | 'enabled' while the schedule fires, 'paused' once the backend disabled it after a deterministic failure (exhausted credit, or an inactive function), null when there is no schedule. One of `enabled`, `paused`. |
| `version_origins` | object[] | Where each version in `versions` came from, in the same order. Owner reads only: null for a published function read by someone else and on a run's code fetch (`function_run_id`). |
| `workflow_id` | string | Deprecated: use function_id. Removed on 2026-12-28. |
| `reference_function_id` | string | The ID of the function this one was copied from, such as a fork's source, or null |

```bash tab=cURL
curl -X GET "https://api.notte.cc/functions/$FUNCTION_ID" \
  -H "Authorization: Bearer $NOTTE_API_KEY"
```

```python tab=Python
import os
import requests

url = f"https://api.notte.cc/functions/{os.environ['FUNCTION_ID']}"
headers = {
    "Authorization": f"Bearer {os.environ['NOTTE_API_KEY']}",
}
response = requests.get(url, headers=headers)
response.raise_for_status()
print(response.text)
```

```typescript tab=TypeScript
const url = `https://api.notte.cc/functions/${process.env.FUNCTION_ID}`;
const response = await fetch(url, {
  method: "GET",
  headers: {
    "Authorization": `Bearer ${process.env.NOTTE_API_KEY}`,
  },
});
if (!response.ok) throw new Error(await response.text());
console.log(await response.text());
```

**Example response**

```json tab=200
{
  "url": "<string>",
  "default_runtime": "standard",
  "sdk_generation": "v19",
  "upload_sdk_version": null,
  "function_id": "<string>",
  "variables": null,
  "created_at": "2026-01-01T00:00:00Z",
  "updated_at": "2026-01-01T00:00:00Z",
  "latest_version": "<string>",
  "versions": [
    "<string>"
  ],
  "status": "<string>",
  "name": null,
  "description": null,
  "slug": null,
  "shared": false,
  "reference_workflow_id": null,
  "deletion_protected": false,
  "expected_errors": [
    "<string>"
  ],
  "published": false,
  "required_secrets": [
    "<string>"
  ],
  "source": null,
  "self_healing": false,
  "domain": null,
  "instructions": null,
  "response_format": null,
  "schedule_cron": null,
  "schedule_variables": null,
  "schedule_state": null,
  "version_origins": null,
  "workflow_id": "<string>",
  "reference_function_id": null
}
```

```json tab=422
{
  "detail": [
    {
      "loc": [
        "path",
        "function_id"
      ],
      "msg": "Invalid input",
      "type": "value_error"
    }
  ]
}
```

## Update function

`POST /functions/{function_id}`

**Path parameters**

| Name | Type | Required | Description |
| - | - | - | - |
| `function_id` | string | Yes |  |

**Query parameters**

| Name | Type | Required | Description |
| - | - | - | - |
| `version` | string | No | The version of the function to upload |
| `restricted` | boolean | No | Ignored: every upload, update and rollback is checked with the strict code policy. Kept for compatibility. Default `true`. |

**Request body** (`multipart/form-data`)

| Name | Type | Required | Description |
| - | - | - | - |
| `file` | string | Yes |  |
| `response_format` | string | No | JSON Schema of run()'s return value, computed by the caller from its pydantic model |
| `sdk_generation` | string | No | The Notte SDK release the code runs with: `v19` (notte 1.9) or `v110` (notte 1.10). Python only. Without it, the uploading client's SDK version decides. `v110` code is checked for APIs notte 1.10 removed. One of `v19`, `v110`. |

**Response**

| Field | Type | Description |
| - | - | - |
| `default_runtime` | string | One of `standard`, `extended`. Default `standard`. |
| `sdk_generation` | string | One of `v19`, `v110`, `node110`. Default `v19`. |
| `upload_sdk_version` | string |  |
| `function_id` | string | The ID of the function |
| `variables` | object[] | The variables to run the function with |
| `created_at` | string | The creation time of the function |
| `updated_at` | string | The last update time of the function |
| `latest_version` | string | The version of the function |
| `versions` | string[] | The versions of the function |
| `status` | string | The status of the function |
| `name` | string | The name of the function |
| `description` | string | The description of the function |
| `slug` | string | The function's short name, unique across all functions: it runs at `https://functions.notte.cc/<slug>`. Assigned at creation and renamable. Null for a function that has none. |
| `shared` | boolean | Whether the function is public and can beshared with other users Default `false`. |
| `reference_workflow_id` | string | Deprecated: use reference_function_id. Removed on 2026-12-28. |
| `deletion_protected` | boolean | Whether the function is protected from deletion. It must be turned off before a delete. Default `false`. |
| `expected_errors` | string[] | Exception class names whose runs end rejected (an expected error) instead of failed. |
| `published` | boolean | Default `false`. |
| `required_secrets` | string[] |  |
| `source` | string | Where the function was created from, stamped at creation. Read-only. |
| `self_healing` | boolean | Whether the build is finished and the function may be healed automatically. Can only be enabled on a function that has a thread for self-heal to resume. Default `false`. |
| `domain` | string | The site this function drives, used to group endpoints in the console. Null when the function never named a site. |
| `instructions` | string | Builder's operating notes: typical run duration, known failure modes, which parameters matter. |
| `response_format` | object | JSON Schema of the value run() returns, or null when the author never documented one. |
| `schedule_cron` | string | Cron expression the function runs on, or null if it is not scheduled. |
| `schedule_variables` | object | Variables passed to each scheduled run, or null if it is not scheduled. |
| `schedule_state` | string | 'enabled' while the schedule fires, 'paused' once the backend disabled it after a deterministic failure (exhausted credit, or an inactive function), null when there is no schedule. One of `enabled`, `paused`. |
| `workflow_id` | string | Deprecated: use function_id. Removed on 2026-12-28. |
| `reference_function_id` | string | The ID of the function this one was copied from, such as a fork's source, or null |

```bash tab=cURL
curl -X POST "https://api.notte.cc/functions/$FUNCTION_ID" \
  -H "Authorization: Bearer $NOTTE_API_KEY" \
  -F "file=@./file.txt"
```

```python tab=Python
import os
import requests

url = f"https://api.notte.cc/functions/{os.environ['FUNCTION_ID']}"
headers = {
    "Authorization": f"Bearer {os.environ['NOTTE_API_KEY']}",
}
with open("./file.txt", "rb") as file:
    response = requests.post(url, headers=headers, files={"file": file})
response.raise_for_status()
print(response.text)
```

```typescript tab=TypeScript
import { readFile } from "node:fs/promises";

const form = new FormData();
form.append("file", new Blob([await readFile("./file.txt")]), "file.txt");

const url = `https://api.notte.cc/functions/${process.env.FUNCTION_ID}`;
const response = await fetch(url, {
  method: "POST",
  headers: {
    "Authorization": `Bearer ${process.env.NOTTE_API_KEY}`,
  },
  body: form,
});
if (!response.ok) throw new Error(await response.text());
console.log(await response.text());
```

**Example response**

```json tab=200
{
  "default_runtime": "standard",
  "sdk_generation": "v19",
  "upload_sdk_version": null,
  "function_id": "<string>",
  "variables": null,
  "created_at": "2026-01-01T00:00:00Z",
  "updated_at": "2026-01-01T00:00:00Z",
  "latest_version": "<string>",
  "versions": [
    "<string>"
  ],
  "status": "<string>",
  "name": null,
  "description": null,
  "slug": null,
  "shared": false,
  "reference_workflow_id": null,
  "deletion_protected": false,
  "expected_errors": [
    "<string>"
  ],
  "published": false,
  "required_secrets": [
    "<string>"
  ],
  "source": null,
  "self_healing": false,
  "domain": null,
  "instructions": null,
  "response_format": null,
  "schedule_cron": null,
  "schedule_variables": null,
  "schedule_state": null,
  "workflow_id": "<string>",
  "reference_function_id": null
}
```

```json tab=422
{
  "detail": [
    {
      "loc": [
        "body",
        "file"
      ],
      "msg": "Invalid input",
      "type": "value_error"
    }
  ]
}
```

## Update function metadata

`PATCH /functions/{function_id}`

**Path parameters**

| Name | Type | Required | Description |
| - | - | - | - |
| `function_id` | string | Yes |  |

**Request body**

| Name | Type | Required | Description |
| - | - | - | - |
| `default_runtime` | string | No | One of `standard`, `extended`. |
| `name` | string | No |  |
| `description` | string | No |  |
| `domain` | string | No |  |
| `instructions` | string | No |  |
| `self_healing` | boolean | No |  |
| `shared` | boolean | No | Enable or disable public code sharing and forking for this function. Source code, including embedded credentials, becomes public. Runs, results and stored runtime secrets remain private. This does not enable public execution. Omit or send null to leave sharing unchanged. |
| `deletion_protected` | boolean | No | Turn deletion protection on or off. While it is on, the function cannot be deleted. Any workspace member's key can turn it on; turning it off takes the key of a workspace admin or owner. Omit or send null to leave it unchanged. |
| `slug` | string | No | Rename the function's short name in `https://functions.notte.cc/<slug>`: 3 to 48 lowercase letters, digits and inner hyphens, unique across all functions (409 when another function has it). Omit or send null to leave it unchanged. |
| `response_format` | object | No | JSON Schema of run()'s return value, computed by the caller from its pydantic model |
| `expected_errors` | string[] | No | Exception class names the function raises on purpose. A failed run whose exception has one of these names in its class hierarchy ends rejected and is never self-healed. Replaces the stored list; send [] to clear it. Omit or send null to leave it unchanged. |

**Response**

| Field | Type | Description |
| - | - | - |
| `default_runtime` | string | One of `standard`, `extended`. Default `standard`. |
| `sdk_generation` | string | One of `v19`, `v110`, `node110`. Default `v19`. |
| `upload_sdk_version` | string |  |
| `function_id` | string | The ID of the function |
| `variables` | object[] | The variables to run the function with |
| `created_at` | string | The creation time of the function |
| `updated_at` | string | The last update time of the function |
| `latest_version` | string | The version of the function |
| `versions` | string[] | The versions of the function |
| `status` | string | The status of the function |
| `name` | string | The name of the function |
| `description` | string | The description of the function |
| `slug` | string | The function's short name, unique across all functions: it runs at `https://functions.notte.cc/<slug>`. Assigned at creation and renamable. Null for a function that has none. |
| `shared` | boolean | Whether the function is public and can beshared with other users Default `false`. |
| `reference_workflow_id` | string | Deprecated: use reference_function_id. Removed on 2026-12-28. |
| `deletion_protected` | boolean | Whether the function is protected from deletion. It must be turned off before a delete. Default `false`. |
| `expected_errors` | string[] | Exception class names whose runs end rejected (an expected error) instead of failed. |
| `published` | boolean | Default `false`. |
| `required_secrets` | string[] |  |
| `source` | string | Where the function was created from, stamped at creation. Read-only. |
| `self_healing` | boolean | Whether the build is finished and the function may be healed automatically. Can only be enabled on a function that has a thread for self-heal to resume. Default `false`. |
| `domain` | string | The site this function drives, used to group endpoints in the console. Null when the function never named a site. |
| `instructions` | string | Builder's operating notes: typical run duration, known failure modes, which parameters matter. |
| `response_format` | object | JSON Schema of the value run() returns, or null when the author never documented one. |
| `schedule_cron` | string | Cron expression the function runs on, or null if it is not scheduled. |
| `schedule_variables` | object | Variables passed to each scheduled run, or null if it is not scheduled. |
| `schedule_state` | string | 'enabled' while the schedule fires, 'paused' once the backend disabled it after a deterministic failure (exhausted credit, or an inactive function), null when there is no schedule. One of `enabled`, `paused`. |
| `workflow_id` | string | Deprecated: use function_id. Removed on 2026-12-28. |
| `reference_function_id` | string | The ID of the function this one was copied from, such as a fork's source, or null |

```bash tab=cURL
curl -X PATCH "https://api.notte.cc/functions/$FUNCTION_ID" \
  -H "Authorization: Bearer $NOTTE_API_KEY" \
  -H "Content-Type: application/json" \
  -d '{}'
```

```python tab=Python
import os
import requests

url = f"https://api.notte.cc/functions/{os.environ['FUNCTION_ID']}"
headers = {
    "Authorization": f"Bearer {os.environ['NOTTE_API_KEY']}",
    "Content-Type": "application/json",
}
body = {}
response = requests.patch(url, headers=headers, json=body)
response.raise_for_status()
print(response.text)
```

```typescript tab=TypeScript
const url = `https://api.notte.cc/functions/${process.env.FUNCTION_ID}`;
const response = await fetch(url, {
  method: "PATCH",
  headers: {
    "Authorization": `Bearer ${process.env.NOTTE_API_KEY}`,
    "Content-Type": "application/json",
  },
  body: JSON.stringify({}),
});
if (!response.ok) throw new Error(await response.text());
console.log(await response.text());
```

**Example response**

```json tab=200
{
  "default_runtime": "standard",
  "sdk_generation": "v19",
  "upload_sdk_version": null,
  "function_id": "<string>",
  "variables": null,
  "created_at": "2026-01-01T00:00:00Z",
  "updated_at": "2026-01-01T00:00:00Z",
  "latest_version": "<string>",
  "versions": [
    "<string>"
  ],
  "status": "<string>",
  "name": null,
  "description": null,
  "slug": null,
  "shared": false,
  "reference_workflow_id": null,
  "deletion_protected": false,
  "expected_errors": [
    "<string>"
  ],
  "published": false,
  "required_secrets": [
    "<string>"
  ],
  "source": null,
  "self_healing": false,
  "domain": null,
  "instructions": null,
  "response_format": null,
  "schedule_cron": null,
  "schedule_variables": null,
  "schedule_state": null,
  "workflow_id": "<string>",
  "reference_function_id": null
}
```

```json tab=422
{
  "detail": [
    {
      "loc": [
        "body",
        "default_runtime"
      ],
      "msg": "Invalid input",
      "type": "value_error"
    }
  ]
}
```

## Delete function

`DELETE /functions/{function_id}`

**Path parameters**

| Name | Type | Required | Description |
| - | - | - | - |
| `function_id` | string | Yes |  |

**Response**

| Field | Type | Description |
| - | - | - |
| `status` | string | The status of the deletion One of `success`, `failure`. |
| `message` | string | The message of the deletion |

```bash tab=cURL
curl -X DELETE "https://api.notte.cc/functions/$FUNCTION_ID" \
  -H "Authorization: Bearer $NOTTE_API_KEY"
```

```python tab=Python
import os
import requests

url = f"https://api.notte.cc/functions/{os.environ['FUNCTION_ID']}"
headers = {
    "Authorization": f"Bearer {os.environ['NOTTE_API_KEY']}",
}
response = requests.delete(url, headers=headers)
response.raise_for_status()
print(response.text)
```

```typescript tab=TypeScript
const url = `https://api.notte.cc/functions/${process.env.FUNCTION_ID}`;
const response = await fetch(url, {
  method: "DELETE",
  headers: {
    "Authorization": `Bearer ${process.env.NOTTE_API_KEY}`,
  },
});
if (!response.ok) throw new Error(await response.text());
console.log(await response.text());
```

**Example response**

```json tab=200
{
  "status": "success",
  "message": "<string>"
}
```

```json tab=422
{
  "detail": [
    {
      "loc": [
        "path",
        "function_id"
      ],
      "msg": "Invalid input",
      "type": "value_error"
    }
  ]
}
```

## Set function schedule

`POST /functions/{function_id}/schedule`

**Path parameters**

| Name | Type | Required | Description |
| - | - | - | - |
| `function_id` | string | Yes |  |

**Request body**

| Name | Type | Required | Description |
| - | - | - | - |
| `cron` | string | Yes | AWS EventBridge schedule expression. Six space-separated fields, minutes first: `minutes hours day-of-month month day-of-week year`. This is neither five-field Unix crontab nor the seconds-first six-field dialect used by Quartz and cron-parser. Exactly one of day-of-month and day-of-week must be `?`, the other must be a real value. Schedules fire in UTC. Example: `0 12 ? * * *` runs daily at noon UTC. `rate(...)` expressions such as `rate(1 hour)` are accepted too. |
| `variables` | object | Yes | Values passed to the function on every scheduled run. Must supply every function variable that has no default, and no names the function does not declare. |

**Response**

| Field | Type | Description |
| - | - | - |
| `status` | string |  |

```bash tab=cURL
curl -X POST "https://api.notte.cc/functions/$function_id/schedule" \
-H "Authorization: Bearer $NOTTE_API_KEY" \
-H "Content-Type: application/json" \
-d '{
"cron": "0 12 * * ? *",
"variables": {"url": "https://shop.notte.cc/"}
}'
```

```python tab=Python
import os

import requests

# Call the scheduling HTTP API directly; no Python SDK scheduling helper is required.
function_id = "<function_id>"
response = requests.post(
    f"{os.environ.get('NOTTE_API_URL', 'https://api.notte.cc')}/functions/{function_id}/schedule",
    headers={"Authorization": f"Bearer {os.environ['NOTTE_API_KEY']}"},
    json={"cron": "0 12 * * ? *", "variables": {"url": "https://shop.notte.cc/"}},
    timeout=30,
)
response.raise_for_status()
print(response.json())
```

```typescript tab=TypeScript
import { NotteClient } from "notte-sdk";

const notte = new NotteClient();
const fn = notte.NotteFunction({ function_id: "<function_id>" });
await fn.setSchedule({
  cron: "0 12 * * ? *", // Daily at noon UTC.
  variables: { url: "https://shop.notte.cc/" },
});
```

**Example response**

```json tab=200
{
  "status": "<string>"
}
```

```json tab=422
{
  "detail": [
    {
      "loc": [
        "body",
        "cron"
      ],
      "msg": "Invalid input",
      "type": "value_error"
    }
  ]
}
```

## Delete function schedule

`DELETE /functions/{function_id}/schedule`

**Path parameters**

| Name | Type | Required | Description |
| - | - | - | - |
| `function_id` | string | Yes |  |

**Response**

| Field | Type | Description |
| - | - | - |
| `status` | string |  |

```bash tab=cURL
curl -X DELETE "https://api.notte.cc/functions/$function_id/schedule" \
-H "Authorization: Bearer $NOTTE_API_KEY" \
-H "Content-Type: application/json"
```

```python tab=Python
import os

import requests

# Call the scheduling HTTP API directly; no Python SDK scheduling helper is required.
function_id = "<function_id>"
response = requests.delete(
    f"{os.environ.get('NOTTE_API_URL', 'https://api.notte.cc')}/functions/{function_id}/schedule",
    headers={"Authorization": f"Bearer {os.environ['NOTTE_API_KEY']}"},
    timeout=30,
)
response.raise_for_status()
print(response.json())
```

```typescript tab=TypeScript
import { NotteClient } from "notte-sdk";

const notte = new NotteClient();
const fn = notte.NotteFunction({ function_id: "<function_id>" });
await fn.deleteSchedule();
```

**Example response**

```json tab=200
{
  "status": "<string>"
}
```

```json tab=422
{
  "detail": [
    {
      "loc": [
        "path",
        "function_id"
      ],
      "msg": "Invalid input",
      "type": "value_error"
    }
  ]
}
```

## List function schedules

`GET /functions/{function_id}/schedules`

**Path parameters**

| Name | Type | Required | Description |
| - | - | - | - |
| `function_id` | string | Yes |  |

**Response**

| Field | Type | Description |
| - | - | - |
| `schedules` | object[] | The function's schedules, oldest first. |
| `state` | string | Applies to every schedule. Null when the function has none. One of `enabled`, `paused`. |
| `paused_reason` | string | One of `credit_exhausted`, `function_inactive`, `managed_auth_failure`. |

```bash tab=cURL
curl -X GET "https://api.notte.cc/functions/$function_id/schedules" \
-H "Authorization: Bearer $NOTTE_API_KEY"
```

```python tab=Python
import os

import requests

function_id = "<function_id>"
response = requests.get(
    f"{os.environ.get('NOTTE_API_URL', 'https://api.notte.cc')}/functions/{function_id}/schedules",
    headers={"Authorization": f"Bearer {os.environ['NOTTE_API_KEY']}"},
    timeout=30,
)
response.raise_for_status()
for schedule in response.json()["schedules"]:
    print(schedule["schedule_id"], schedule["cron"], schedule["variables"])
```

```typescript tab=TypeScript
const functionId = "<function_id>";
const response = await fetch(`https://api.notte.cc/functions/${functionId}/schedules`, {
  method: "GET",
  headers: { Authorization: `Bearer ${process.env.NOTTE_API_KEY}` },
  signal: AbortSignal.timeout(30_000),
});
if (!response.ok) throw new Error(await response.text());
console.log(await response.json());
```

**Example response**

```json tab=200
{
  "schedules": [
    {
      "schedule_id": "<string>",
      "cron": "<string>",
      "variables": null,
      "created_at": null
    }
  ],
  "state": null,
  "paused_reason": null
}
```

```json tab=422
{
  "detail": [
    {
      "loc": [
        "path",
        "function_id"
      ],
      "msg": "Invalid input",
      "type": "value_error"
    }
  ]
}
```

## Add function schedules

`POST /functions/{function_id}/schedules`

**Path parameters**

| Name | Type | Required | Description |
| - | - | - | - |
| `function_id` | string | Yes |  |

**Request body**

| Name | Type | Required | Description |
| - | - | - | - |
| `cron` | string | Yes | AWS EventBridge schedule expression. Six space-separated fields, minutes first: `minutes hours day-of-month month day-of-week year`. This is neither five-field Unix crontab nor the seconds-first six-field dialect used by Quartz and cron-parser. Exactly one of day-of-month and day-of-week must be `?`, the other must be a real value. Schedules fire in UTC. Example: `0 12 ? * * *` runs daily at noon UTC. `rate(...)` expressions such as `rate(1 hour)` are accepted too. |
| `variables` | object | Yes | Values passed to the function on every scheduled run. Must supply every function variable that has no default, and no names the function does not declare. |

**Response**

| Field | Type | Description |
| - | - | - |
| `schedule_id` | string |  |
| `cron` | string |  |
| `variables` | object |  |
| `created_at` | string |  |

```bash tab=cURL
curl -X POST "https://api.notte.cc/functions/$function_id/schedules" \
-H "Authorization: Bearer $NOTTE_API_KEY" \
-H "Content-Type: application/json" \
-d '{
"cron": "0 17 ? * MON-FRI *",
"variables": {"url": "https://shop.notte.cc/"}
}'
```

```python tab=Python
import os

import requests

# Each schedule runs the function with its own variables.
function_id = "<function_id>"
response = requests.post(
    f"{os.environ.get('NOTTE_API_URL', 'https://api.notte.cc')}/functions/{function_id}/schedules",
    headers={"Authorization": f"Bearer {os.environ['NOTTE_API_KEY']}"},
    json={"cron": "0 17 ? * MON-FRI *", "variables": {"url": "https://shop.notte.cc/"}},
    timeout=30,
)
response.raise_for_status()
print(response.json()["schedule_id"])
```

```typescript tab=TypeScript
const functionId = "<function_id>";
// Each schedule runs the function with its own variables.
const response = await fetch(`https://api.notte.cc/functions/${functionId}/schedules`, {
  method: "POST",
  headers: {
    Authorization: `Bearer ${process.env.NOTTE_API_KEY}`,
    "Content-Type": "application/json",
  },
  body: JSON.stringify({
    cron: "0 17 ? * MON-FRI *",
    variables: { url: "https://shop.notte.cc/" },
  }),
  signal: AbortSignal.timeout(30_000),
});
if (!response.ok) throw new Error(await response.text());
console.log(await response.json());
```

**Example response**

```json tab=200
{
  "schedule_id": "<string>",
  "cron": "<string>",
  "variables": null,
  "created_at": null
}
```

```json tab=422
{
  "detail": [
    {
      "loc": [
        "body",
        "cron"
      ],
      "msg": "Invalid input",
      "type": "value_error"
    }
  ]
}
```

## Resume function schedules

`POST /functions/{function_id}/schedules/resume`

**Path parameters**

| Name | Type | Required | Description |
| - | - | - | - |
| `function_id` | string | Yes |  |

**Response**

| Field | Type | Description |
| - | - | - |
| `schedules` | object[] | The function's schedules, oldest first. |
| `state` | string | Applies to every schedule. Null when the function has none. One of `enabled`, `paused`. |
| `paused_reason` | string | One of `credit_exhausted`, `function_inactive`, `managed_auth_failure`. |

```bash tab=cURL
curl -X POST "https://api.notte.cc/functions/$function_id/schedules/resume" \
-H "Authorization: Bearer $NOTTE_API_KEY"
```

```python tab=Python
import os

import requests

# Resumes every schedule of a paused function and keeps each one as it is.
function_id = "<function_id>"
response = requests.post(
    f"{os.environ.get('NOTTE_API_URL', 'https://api.notte.cc')}/functions/{function_id}/schedules/resume",
    headers={"Authorization": f"Bearer {os.environ['NOTTE_API_KEY']}"},
    timeout=30,
)
response.raise_for_status()
print(response.json()["state"])
```

```typescript tab=TypeScript
const functionId = "<function_id>";
// Resumes every schedule of a paused function and keeps each one as it is.
const response = await fetch(`https://api.notte.cc/functions/${functionId}/schedules/resume`, {
  method: "POST",
  headers: { Authorization: `Bearer ${process.env.NOTTE_API_KEY}` },
  signal: AbortSignal.timeout(30_000),
});
if (!response.ok) throw new Error(await response.text());
console.log(await response.json());
```

**Example response**

```json tab=200
{
  "schedules": [
    {
      "schedule_id": "<string>",
      "cron": "<string>",
      "variables": null,
      "created_at": null
    }
  ],
  "state": null,
  "paused_reason": null
}
```

```json tab=422
{
  "detail": [
    {
      "loc": [
        "path",
        "function_id"
      ],
      "msg": "Invalid input",
      "type": "value_error"
    }
  ]
}
```

## Update function schedules

`PATCH /functions/{function_id}/schedules/{schedule_id}`

**Path parameters**

| Name | Type | Required | Description |
| - | - | - | - |
| `function_id` | string | Yes |  |
| `schedule_id` | string | Yes |  |

**Request body**

| Name | Type | Required | Description |
| - | - | - | - |
| `cron` | string | Yes | AWS EventBridge schedule expression. Six space-separated fields, minutes first: `minutes hours day-of-month month day-of-week year`. This is neither five-field Unix crontab nor the seconds-first six-field dialect used by Quartz and cron-parser. Exactly one of day-of-month and day-of-week must be `?`, the other must be a real value. Schedules fire in UTC. Example: `0 12 ? * * *` runs daily at noon UTC. `rate(...)` expressions such as `rate(1 hour)` are accepted too. |
| `variables` | object | Yes | Values passed to the function on every scheduled run. Must supply every function variable that has no default, and no names the function does not declare. |

**Response**

| Field | Type | Description |
| - | - | - |
| `schedule_id` | string |  |
| `cron` | string |  |
| `variables` | object |  |
| `created_at` | string |  |

```bash tab=cURL
curl -X PATCH "https://api.notte.cc/functions/$function_id/schedules/$schedule_id" \
-H "Authorization: Bearer $NOTTE_API_KEY" \
-H "Content-Type: application/json" \
-d '{
"cron": "0 18 ? * MON-FRI *",
"variables": {"url": "https://shop.notte.cc/"}
}'
```

```python tab=Python
import os

import requests

function_id = "<function_id>"
schedule_id = "<schedule_id>"
response = requests.patch(
    f"{os.environ.get('NOTTE_API_URL', 'https://api.notte.cc')}/functions/{function_id}/schedules/{schedule_id}",
    headers={"Authorization": f"Bearer {os.environ['NOTTE_API_KEY']}"},
    json={"cron": "0 18 ? * MON-FRI *", "variables": {"url": "https://shop.notte.cc/"}},
    timeout=30,
)
response.raise_for_status()
print(response.json())
```

```typescript tab=TypeScript
const functionId = "<function_id>";
const scheduleId = "<schedule_id>";
const response = await fetch(`https://api.notte.cc/functions/${functionId}/schedules/${scheduleId}`, {
  method: "PATCH",
  headers: {
    Authorization: `Bearer ${process.env.NOTTE_API_KEY}`,
    "Content-Type": "application/json",
  },
  body: JSON.stringify({
    cron: "0 18 ? * MON-FRI *",
    variables: { url: "https://shop.notte.cc/" },
  }),
  signal: AbortSignal.timeout(30_000),
});
if (!response.ok) throw new Error(await response.text());
console.log(await response.json());
```

**Example response**

```json tab=200
{
  "schedule_id": "<string>",
  "cron": "<string>",
  "variables": null,
  "created_at": null
}
```

```json tab=422
{
  "detail": [
    {
      "loc": [
        "body",
        "cron"
      ],
      "msg": "Invalid input",
      "type": "value_error"
    }
  ]
}
```

## Remove function schedules

`DELETE /functions/{function_id}/schedules/{schedule_id}`

**Path parameters**

| Name | Type | Required | Description |
| - | - | - | - |
| `function_id` | string | Yes |  |
| `schedule_id` | string | Yes |  |

**Response**

| Field | Type | Description |
| - | - | - |
| `status` | string |  |

```bash tab=cURL
curl -X DELETE "https://api.notte.cc/functions/$function_id/schedules/$schedule_id" \
-H "Authorization: Bearer $NOTTE_API_KEY"
```

```python tab=Python
import os

import requests

function_id = "<function_id>"
schedule_id = "<schedule_id>"
response = requests.delete(
    f"{os.environ.get('NOTTE_API_URL', 'https://api.notte.cc')}/functions/{function_id}/schedules/{schedule_id}",
    headers={"Authorization": f"Bearer {os.environ['NOTTE_API_KEY']}"},
    timeout=30,
)
response.raise_for_status()
print(response.json())
```

```typescript tab=TypeScript
const functionId = "<function_id>";
const scheduleId = "<schedule_id>";
const response = await fetch(`https://api.notte.cc/functions/${functionId}/schedules/${scheduleId}`, {
  method: "DELETE",
  headers: { Authorization: `Bearer ${process.env.NOTTE_API_KEY}` },
  signal: AbortSignal.timeout(30_000),
});
if (!response.ok) throw new Error(await response.text());
console.log(await response.json());
```

**Example response**

```json tab=200
{
  "status": "<string>"
}
```

```json tab=422
{
  "detail": [
    {
      "loc": [
        "path",
        "function_id"
      ],
      "msg": "Invalid input",
      "type": "value_error"
    }
  ]
}
```

## Start function run

`POST /functions/{function_id}/runs/start`

Run a function with a blocking call (without run_id).

The caller may run a function they own or one that is published; either way
it executes under this key, so the caller's workspace pays and the caller's
tenant scope resolves secrets.

Pass a `callback_url` to be told when the run is over instead of waiting on
the response: once the run reaches a terminal status, its final metadata
(the same body `GET /functions/{function_id}/runs/{run_id}` returns, plus
`"event": "run.finished"`) is POSTed there.

Pass a `version` from the function's `versions` to run that saved version
instead of the latest one. Only the function's owner can choose a version
other than the latest; an unknown version is a 404.

`Authorization: Bearer <NOTTE_API_KEY>` is the only header a run needs, and
the path names the function. Such a run starts here and answers 202 with its
`function_run_id`; poll `GET /functions/{function_id}/runs/{run_id}` for its
result. A request that also repeats the key in `x-notte-api-key` and names
the function in the body is redirected (307) to the runner, which answers
with the result once the run is over.

Follow that redirect with the same request: a POST with the same JSON body
and the `x-notte-api-key` header, sent to the `Location` URL (a 307 keeps
the method and body). The runner reads the key from `x-notte-api-key`, so a
client may drop `Authorization` on the redirect to the runner's host. A
client that does not follow it, or follows it with a GET, never starts the
run: it is marked failed about 2 minutes after it was created, with
"Run was never started: the function runner was not reached".

**Path parameters**

| Name | Type | Required | Description |
| - | - | - | - |
| `function_id` | string | Yes |  |

**Headers**

| Name | Type | Required | Description |
| - | - | - | - |
| `x-notte-api-key` | string | No |  |
| `x-db-preview` | string | No |  |

**Request body**

| Name | Type | Required | Description |
| - | - | - | - |
| `workflow_id` | string | No | The ID of the function to run. Optional: the path already names it. |
| `variables` | object | No | The variables to run the function with |
| `runtime` | string | No | Override the saved function runtime; omit to inherit its default One of `standard`, `extended`. |
| `stream` | boolean | No | Whether to stream logs, or only return final response Default `true`. |
| `callback_url` | string | No | Optional https URL to POST the final status to once this reaches a terminal state, instead of polling for it. The body is the status endpoint's response plus an `event` field. |
| `version` | string | No | Run this saved version of the function instead of the latest. Only the function's owner can choose a version other than the latest. |

```bash tab=cURL
curl -X POST "https://api.notte.cc/functions/$function_id/runs/start" \
  -H "Authorization: Bearer $NOTTE_API_KEY" \
  -H "Content-Type: application/json" \
  --data '{
    "variables": {
      "url": "https://www.google.com"
    }
  }'
```

```python tab=Python
from notte_sdk import NotteClient

notte = NotteClient()
# retrieve the function
fn = notte.Function("<function_id>")
# Run the function, providing variables
response = fn.run(url="https://shop.notte.cc/")
print(f"Function completed with result: {response.result}")
```

```typescript tab=TypeScript
import { NotteClient } from "notte-sdk";

const notte = new NotteClient();
const fn = notte.NotteFunction({
  function_id: "<function_id>",
});
const result = await fn.run({ url: "https://shop.notte.cc/" });
console.log("Function run result:", result);
```

**Example response**

```text tab=200
application/json
Response schema not specified
```

```json tab=422
{
  "detail": [
    {
      "loc": [
        "body",
        "workflow_id"
      ],
      "msg": "Invalid input",
      "type": "value_error"
    }
  ]
}
```

## Upload prepare run payload

`POST /functions/{function_id}/runs/{run_id}/payloads/{field}/upload`

**Path parameters**

| Name | Type | Required | Description |
| - | - | - | - |
| `run_id` | string | Yes |  |
| `function_id` | string | Yes |  |
| `field` | string | Yes | One of `result`, `logs`, `variables`. |

**Request body**

| Name | Type | Required | Description |
| - | - | - | - |
| `size_bytes` | integer | Yes |  |
| `sha256` | string | Yes |  |

**Response**

| Field | Type | Description |
| - | - | - |
| `reference` | object |  |
| `url` | string |  |
| `headers` | object |  |

```bash tab=cURL
curl -X POST "https://api.notte.cc/functions/$FUNCTION_ID/runs/$RUN_ID/payloads/$FIELD/upload" \
  -H "Authorization: Bearer $NOTTE_API_KEY" \
  -H "Content-Type: application/json" \
  -d '{"size_bytes": 1, "sha256": "..."}'
```

```python tab=Python
import os
import requests

url = f"https://api.notte.cc/functions/{os.environ['FUNCTION_ID']}/runs/{os.environ['RUN_ID']}/payloads/{os.environ['FIELD']}/upload"
headers = {
    "Authorization": f"Bearer {os.environ['NOTTE_API_KEY']}",
    "Content-Type": "application/json",
}
body = {'size_bytes': 1, 'sha256': '...'}
response = requests.post(url, headers=headers, json=body)
response.raise_for_status()
print(response.text)
```

```typescript tab=TypeScript
const url = `https://api.notte.cc/functions/${process.env.FUNCTION_ID}/runs/${process.env.RUN_ID}/payloads/${process.env.FIELD}/upload`;
const response = await fetch(url, {
  method: "POST",
  headers: {
    "Authorization": `Bearer ${process.env.NOTTE_API_KEY}`,
    "Content-Type": "application/json",
  },
  body: JSON.stringify({"size_bytes": 1, "sha256": "..."}),
});
if (!response.ok) throw new Error(await response.text());
console.log(await response.text());
```

**Example response**

```json tab=200
{
  "reference": {
    "size_bytes": 1,
    "sha256": "AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA=",
    "upload_id": "00000000-0000-4000-8000-000000000001"
  },
  "url": "<string>",
  "headers": {}
}
```

```json tab=422
{
  "detail": [
    {
      "loc": [
        "body",
        "size_bytes"
      ],
      "msg": "Invalid input",
      "type": "value_error"
    }
  ]
}
```

## Download run payload

`GET /functions/{function_id}/runs/{run_id}/payloads/{field}`

**Path parameters**

| Name | Type | Required | Description |
| - | - | - | - |
| `run_id` | string | Yes |  |
| `function_id` | string | Yes |  |
| `field` | string | Yes | One of `result`, `logs`, `variables`. |

```bash tab=cURL
curl -X GET "https://api.notte.cc/functions/$FUNCTION_ID/runs/$RUN_ID/payloads/$FIELD" \
  -H "Authorization: Bearer $NOTTE_API_KEY"
```

```python tab=Python
import os
import requests

url = f"https://api.notte.cc/functions/{os.environ['FUNCTION_ID']}/runs/{os.environ['RUN_ID']}/payloads/{os.environ['FIELD']}"
headers = {
    "Authorization": f"Bearer {os.environ['NOTTE_API_KEY']}",
}
response = requests.get(url, headers=headers)
response.raise_for_status()
print(response.text)
```

```typescript tab=TypeScript
const url = `https://api.notte.cc/functions/${process.env.FUNCTION_ID}/runs/${process.env.RUN_ID}/payloads/${process.env.FIELD}`;
const response = await fetch(url, {
  method: "GET",
  headers: {
    "Authorization": `Bearer ${process.env.NOTTE_API_KEY}`,
  },
});
if (!response.ok) throw new Error(await response.text());
console.log(await response.text());
```

**Example response**

```text tab=200
application/json
Response schema not specified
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

## Function run get metadata

`GET /functions/{function_id}/runs/{run_id}`

**Path parameters**

| Name | Type | Required | Description |
| - | - | - | - |
| `run_id` | string | Yes |  |
| `function_id` | string | Yes |  |

**Query parameters**

| Name | Type | Required | Description |
| - | - | - | - |
| `payload_mode` | string | No | One of `inline`, `references`. Default `inline`. |

**Response**

| Field | Type | Description |
| - | - | - |
| `artifact_sdk_generation` | string | One of `v19`, `v110`, `node110`. |
| `sdk_generation` | string | One of `v19`, `v110`, `node110`. |
| `function_id` | string | The ID of the function |
| `function_run_id` | string | The ID of the function run |
| `created_at` | string |  |
| `updated_at` | string |  |
| `status` | string | One of `closed`, `active`, `failed`, `rejected`. |
| `session_id` | string | The ID of the session |
| `logs` | string[] | The logs of the function run |
| `variables` | object | The variables of the function run |
| `result` | string | The result of the function run (if any) |
| `error` | object | What a failed or rejected run's exception means; null otherwise |
| `local` | boolean | Whether the function has been run locally or on the cloud Default `false`. |
| `function_version` | string |  |
| `payloads` | object |  |
| `stopped_at` | string |  |
| `payload_urls` | object |  |
| `workflow_id` | string | Deprecated: use function_id. Removed on 2026-12-28. |
| `workflow_run_id` | string | Deprecated: use function_run_id. Removed on 2026-12-28. |

```bash tab=cURL
curl -X GET "https://api.notte.cc/functions/$FUNCTION_ID/runs/$RUN_ID" \
  -H "Authorization: Bearer $NOTTE_API_KEY"
```

```python tab=Python
import os
import requests

url = f"https://api.notte.cc/functions/{os.environ['FUNCTION_ID']}/runs/{os.environ['RUN_ID']}"
headers = {
    "Authorization": f"Bearer {os.environ['NOTTE_API_KEY']}",
}
response = requests.get(url, headers=headers)
response.raise_for_status()
print(response.text)
```

```typescript tab=TypeScript
const url = `https://api.notte.cc/functions/${process.env.FUNCTION_ID}/runs/${process.env.RUN_ID}`;
const response = await fetch(url, {
  method: "GET",
  headers: {
    "Authorization": `Bearer ${process.env.NOTTE_API_KEY}`,
  },
});
if (!response.ok) throw new Error(await response.text());
console.log(await response.text());
```

**Example response**

```json tab=200
{
  "artifact_sdk_generation": "v19",
  "sdk_generation": "v19",
  "function_id": "<string>",
  "function_run_id": "<string>",
  "created_at": "2026-01-01T00:00:00Z",
  "updated_at": "2026-01-01T00:00:00Z",
  "status": "closed",
  "session_id": null,
  "logs": [
    "<string>"
  ],
  "variables": null,
  "result": null,
  "error": null,
  "local": false,
  "function_version": null,
  "payloads": {},
  "stopped_at": null,
  "payload_urls": {},
  "workflow_id": "<string>",
  "workflow_run_id": "<string>"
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

## Function run update metadata

`PATCH /functions/{function_id}/runs/{run_id}`

**Path parameters**

| Name | Type | Required | Description |
| - | - | - | - |
| `run_id` | string | Yes |  |
| `function_id` | string | Yes |  |

**Request body**

| Name | Type | Required | Description |
| - | - | - | - |
| `session_id` | string | No | The ID of the session |
| `logs` | string[] | No | The logs of the function run |
| `variables` | object | No | The variables of the function run |
| `result` | any | No | The result of the function run |
| `status` | string | Yes | The status of the function run One of `closed`, `active`, `failed`, `rejected`. |
| `payloads` | object | No |  |
| `result_preview` | string | No |  |
| `error` | object | No | The typed error of a failed or rejected run |
| `execution_claim_id` | string | No |  |

**Response**

| Field | Type | Description |
| - | - | - |
| `function_id` | string | The ID of the function |
| `function_run_id` | string | The ID of the function run |
| `updated_at` | string |  |
| `status` | string | One of `updated`, `stopped`. Default `updated`. |
| `error` | object |  |
| `workflow_id` | string | Deprecated: use function_id. Removed on 2026-12-28. |
| `workflow_run_id` | string | Deprecated: use function_run_id. Removed on 2026-12-28. |

```bash tab=cURL
curl -X PATCH "https://api.notte.cc/functions/$FUNCTION_ID/runs/$RUN_ID" \
  -H "Authorization: Bearer $NOTTE_API_KEY" \
  -H "Content-Type: application/json" \
  -d '{"status": "closed"}'
```

```python tab=Python
import os
import requests

url = f"https://api.notte.cc/functions/{os.environ['FUNCTION_ID']}/runs/{os.environ['RUN_ID']}"
headers = {
    "Authorization": f"Bearer {os.environ['NOTTE_API_KEY']}",
    "Content-Type": "application/json",
}
body = {'status': 'closed'}
response = requests.patch(url, headers=headers, json=body)
response.raise_for_status()
print(response.text)
```

```typescript tab=TypeScript
const url = `https://api.notte.cc/functions/${process.env.FUNCTION_ID}/runs/${process.env.RUN_ID}`;
const response = await fetch(url, {
  method: "PATCH",
  headers: {
    "Authorization": `Bearer ${process.env.NOTTE_API_KEY}`,
    "Content-Type": "application/json",
  },
  body: JSON.stringify({"status": "closed"}),
});
if (!response.ok) throw new Error(await response.text());
console.log(await response.text());
```

**Example response**

```json tab=200
{
  "function_id": "<string>",
  "function_run_id": "<string>",
  "updated_at": "2026-01-01T00:00:00Z",
  "status": "updated",
  "error": null,
  "workflow_id": "<string>",
  "workflow_run_id": "<string>"
}
```

```json tab=422
{
  "detail": [
    {
      "loc": [
        "body",
        "session_id"
      ],
      "msg": "Invalid input",
      "type": "value_error"
    }
  ]
}
```

## Stop function run

`DELETE /functions/{function_id}/runs/{run_id}`

**Path parameters**

| Name | Type | Required | Description |
| - | - | - | - |
| `run_id` | string | Yes |  |
| `function_id` | string | Yes |  |

**Response**

| Field | Type | Description |
| - | - | - |
| `function_id` | string | The ID of the function |
| `function_run_id` | string | The ID of the function run |
| `updated_at` | string |  |
| `status` | string | One of `updated`, `stopped`. Default `updated`. |
| `error` | object |  |
| `workflow_id` | string | Deprecated: use function_id. Removed on 2026-12-28. |
| `workflow_run_id` | string | Deprecated: use function_run_id. Removed on 2026-12-28. |

```bash tab=cURL
curl -X DELETE "https://api.notte.cc/functions/$FUNCTION_ID/runs/$RUN_ID" \
  -H "Authorization: Bearer $NOTTE_API_KEY"
```

```python tab=Python
import os
import requests

url = f"https://api.notte.cc/functions/{os.environ['FUNCTION_ID']}/runs/{os.environ['RUN_ID']}"
headers = {
    "Authorization": f"Bearer {os.environ['NOTTE_API_KEY']}",
}
response = requests.delete(url, headers=headers)
response.raise_for_status()
print(response.text)
```

```typescript tab=TypeScript
const url = `https://api.notte.cc/functions/${process.env.FUNCTION_ID}/runs/${process.env.RUN_ID}`;
const response = await fetch(url, {
  method: "DELETE",
  headers: {
    "Authorization": `Bearer ${process.env.NOTTE_API_KEY}`,
  },
});
if (!response.ok) throw new Error(await response.text());
console.log(await response.text());
```

**Example response**

```json tab=200
{
  "function_id": "<string>",
  "function_run_id": "<string>",
  "updated_at": "2026-01-01T00:00:00Z",
  "status": "updated",
  "error": null,
  "workflow_id": "<string>",
  "workflow_run_id": "<string>"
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

## List functions

`GET /functions`

**Query parameters**

| Name | Type | Required | Description |
| - | - | - | - |
| `page` | integer | No | Page number Default `1`. |
| `page_size` | integer | No | Number of items per page Default `10`. |
| `only_active` | boolean | No | Whether to only return active sessions Default `true`. |
| `only_current_token` | boolean | No | Whether to only return sessions for the current token (apikey) Default `false`. |
| `include_system` | boolean | No | Whether to include internal system sessions Default `true`. |

**Response**

| Field | Type | Description |
| - | - | - |
| `items` | object[] |  |
| `page` | integer |  |
| `page_size` | integer |  |
| `has_next` | boolean |  |
| `has_previous` | boolean |  |

```bash tab=cURL
curl -X GET "https://api.notte.cc/functions" \
  -H "Authorization: Bearer $NOTTE_API_KEY"
```

```python tab=Python
import os
import requests

url = "https://api.notte.cc/functions"
headers = {
    "Authorization": f"Bearer {os.environ['NOTTE_API_KEY']}",
}
response = requests.get(url, headers=headers)
response.raise_for_status()
print(response.text)
```

```typescript tab=TypeScript
const url = "https://api.notte.cc/functions";
const response = await fetch(url, {
  method: "GET",
  headers: {
    "Authorization": `Bearer ${process.env.NOTTE_API_KEY}`,
  },
});
if (!response.ok) throw new Error(await response.text());
console.log(await response.text());
```

**Example response**

```json tab=200
{
  "items": [
    {
      "default_runtime": "standard",
      "sdk_generation": "v19",
      "upload_sdk_version": null,
      "function_id": "<string>",
      "variables": null,
      "created_at": "2026-01-01T00:00:00Z",
      "updated_at": "2026-01-01T00:00:00Z",
      "latest_version": "<string>",
      "versions": [
        "<string>"
      ],
      "status": "<string>",
      "name": null,
      "description": null,
      "slug": null,
      "shared": false,
      "reference_workflow_id": null,
      "deletion_protected": false,
      "expected_errors": [
        "<string>"
      ],
      "published": false,
      "required_secrets": [
        "<string>"
      ],
      "source": null,
      "self_healing": false,
      "domain": null,
      "workflow_id": "<string>",
      "reference_function_id": null
    }
  ],
  "page": 1,
  "page_size": 1,
  "has_next": true,
  "has_previous": true
}
```

```json tab=422
{
  "detail": [
    {
      "loc": [
        "query",
        "page"
      ],
      "msg": "Invalid input",
      "type": "value_error"
    }
  ]
}
```

## Create function

`POST /functions`

**Query parameters**

| Name | Type | Required | Description |
| - | - | - | - |
| `restricted` | boolean | No | Ignored: every upload, update and rollback is checked with the strict code policy. Kept for compatibility. Default `true`. |

**Request body** (`multipart/form-data`)

| Name | Type | Required | Description |
| - | - | - | - |
| `file` | string | Yes |  |
| `name` | string | No |  |
| `description` | string | No |  |
| `shared` | boolean | No | Default `false`. |
| `response_format` | string | No | JSON Schema of run()'s return value, computed by the caller from its pydantic model |
| `sdk_generation` | string | No | The Notte SDK release the code runs with: `v19` (notte 1.9) or `v110` (notte 1.10). Python only. Without it, the uploading client's SDK version decides. `v110` code is checked for APIs notte 1.10 removed. One of `v19`, `v110`. |

**Response**

| Field | Type | Description |
| - | - | - |
| `default_runtime` | string | One of `standard`, `extended`. Default `standard`. |
| `sdk_generation` | string | One of `v19`, `v110`, `node110`. Default `v19`. |
| `upload_sdk_version` | string |  |
| `function_id` | string | The ID of the function |
| `variables` | object[] | The variables to run the function with |
| `created_at` | string | The creation time of the function |
| `updated_at` | string | The last update time of the function |
| `latest_version` | string | The version of the function |
| `versions` | string[] | The versions of the function |
| `status` | string | The status of the function |
| `name` | string | The name of the function |
| `description` | string | The description of the function |
| `slug` | string | The function's short name, unique across all functions: it runs at `https://functions.notte.cc/<slug>`. Assigned at creation and renamable. Null for a function that has none. |
| `shared` | boolean | Whether the function is public and can beshared with other users Default `false`. |
| `reference_workflow_id` | string | Deprecated: use reference_function_id. Removed on 2026-12-28. |
| `deletion_protected` | boolean | Whether the function is protected from deletion. It must be turned off before a delete. Default `false`. |
| `expected_errors` | string[] | Exception class names whose runs end rejected (an expected error) instead of failed. |
| `published` | boolean | Default `false`. |
| `required_secrets` | string[] |  |
| `source` | string | Where the function was created from, stamped at creation. Read-only. |
| `self_healing` | boolean | Whether the build is finished and the function may be healed automatically. Can only be enabled on a function that has a thread for self-heal to resume. Default `false`. |
| `domain` | string | The site this function drives, used to group endpoints in the console. Null when the function never named a site. |
| `instructions` | string | Builder's operating notes: typical run duration, known failure modes, which parameters matter. |
| `response_format` | object | JSON Schema of the value run() returns, or null when the author never documented one. |
| `schedule_cron` | string | Cron expression the function runs on, or null if it is not scheduled. |
| `schedule_variables` | object | Variables passed to each scheduled run, or null if it is not scheduled. |
| `schedule_state` | string | 'enabled' while the schedule fires, 'paused' once the backend disabled it after a deterministic failure (exhausted credit, or an inactive function), null when there is no schedule. One of `enabled`, `paused`. |
| `workflow_id` | string | Deprecated: use function_id. Removed on 2026-12-28. |
| `reference_function_id` | string | The ID of the function this one was copied from, such as a fork's source, or null |

```bash tab=cURL
curl -X POST "https://api.notte.cc/functions" \
  -H "Authorization: Bearer $NOTTE_API_KEY" \
  -F "file=@./file.txt"
```

```python tab=Python
import os
import requests

url = "https://api.notte.cc/functions"
headers = {
    "Authorization": f"Bearer {os.environ['NOTTE_API_KEY']}",
}
with open("./file.txt", "rb") as file:
    response = requests.post(url, headers=headers, files={"file": file})
response.raise_for_status()
print(response.text)
```

```typescript tab=TypeScript
import { readFile } from "node:fs/promises";

const form = new FormData();
form.append("file", new Blob([await readFile("./file.txt")]), "file.txt");

const url = "https://api.notte.cc/functions";
const response = await fetch(url, {
  method: "POST",
  headers: {
    "Authorization": `Bearer ${process.env.NOTTE_API_KEY}`,
  },
  body: form,
});
if (!response.ok) throw new Error(await response.text());
console.log(await response.text());
```

**Example response**

```json tab=200
{
  "default_runtime": "standard",
  "sdk_generation": "v19",
  "upload_sdk_version": null,
  "function_id": "<string>",
  "variables": null,
  "created_at": "2026-01-01T00:00:00Z",
  "updated_at": "2026-01-01T00:00:00Z",
  "latest_version": "<string>",
  "versions": [
    "<string>"
  ],
  "status": "<string>",
  "name": null,
  "description": null,
  "slug": null,
  "shared": false,
  "reference_workflow_id": null,
  "deletion_protected": false,
  "expected_errors": [
    "<string>"
  ],
  "published": false,
  "required_secrets": [
    "<string>"
  ],
  "source": null,
  "self_healing": false,
  "domain": null,
  "instructions": null,
  "response_format": null,
  "schedule_cron": null,
  "schedule_variables": null,
  "schedule_state": null,
  "workflow_id": "<string>",
  "reference_function_id": null
}
```

```json tab=422
{
  "detail": [
    {
      "loc": [
        "body",
        "file"
      ],
      "msg": "Invalid input",
      "type": "value_error"
    }
  ]
}
```

## Function runtime health

`GET /functions/health`

**Query parameters**

| Name | Type | Required | Description |
| - | - | - | - |
| `sdk_generation` | string | No | One of `v19`, `v110`, `node110`. Default `v19`. |

**Response**

| Field | Type | Description |
| - | - | - |
| `status` | string | 'ok' when the runtime reported itself, 'degraded' when it is alive but too old to describe itself (its image predates this endpoint), 'unreachable' when it did not answer. One of `ok`, `degraded`, `unreachable`. |
| `reachable` | boolean | Whether the runtime answered an HTTP request at all. |
| `latency_ms` | number | Round trip to the runtime, null when unreachable. |
| `python_version` | string | Python the sandbox executes under, e.g. '3.12.0'. |
| `packages` | object[] | Non-stdlib imports the sandbox allows, with versions. |
| `stdlib_modules` | string[] | Standard-library modules the sandbox allows. Versionless: the Python version covers them. |
| `reserved_env_names` | string[] | `function_env` names the platform owns, rejected at write time. Served here so a client validating secret names before pushing them does not have to vendor its own copy and watch it drift. |
| `runtime_digest` | string | Digest of the reproducible contract - Python version, packages with their sources, allowed imports, reserved names - and nothing volatile, so it changes if and only if an environment built against it would now be wrong. Cache against it to detect a runner rebuild. Null unless `status` is 'ok', since a partial report is not a contract. Also returned as the response ETag. |
| `sdk_generation` | string | One of `v19`, `v110`, `node110`. Default `v19`. |
| `source_manifest` | object |  |
| `runner_policy_version` | string |  |
| `runtime_lock_digest` | string |  |
| `error` | string | Why the probe failed, when it did. |

```bash tab=cURL
curl -X GET "https://api.notte.cc/functions/health" \
  -H "Authorization: Bearer $NOTTE_API_KEY"
```

```python tab=Python
import os
import requests

url = "https://api.notte.cc/functions/health"
headers = {
    "Authorization": f"Bearer {os.environ['NOTTE_API_KEY']}",
}
response = requests.get(url, headers=headers)
response.raise_for_status()
print(response.text)
```

```typescript tab=TypeScript
const url = "https://api.notte.cc/functions/health";
const response = await fetch(url, {
  method: "GET",
  headers: {
    "Authorization": `Bearer ${process.env.NOTTE_API_KEY}`,
  },
});
if (!response.ok) throw new Error(await response.text());
console.log(await response.text());
```

**Example response**

```json tab=200
{
  "status": "ok",
  "reachable": true,
  "latency_ms": null,
  "python_version": null,
  "packages": [
    {
      "import_name": "<string>",
      "package": null,
      "version": null,
      "source": null,
      "installed": true
    }
  ],
  "stdlib_modules": [
    "<string>"
  ],
  "reserved_env_names": [
    "<string>"
  ],
  "runtime_digest": null,
  "sdk_generation": "v19",
  "source_manifest": null,
  "runner_policy_version": null,
  "runtime_lock_digest": null,
  "error": null
}
```

```json tab=422
{
  "detail": [
    {
      "loc": [
        "query",
        "sdk_generation"
      ],
      "msg": "Invalid input",
      "type": "value_error"
    }
  ]
}
```

## Fork function

`POST /functions/{function_id}/fork`

**Path parameters**

| Name | Type | Required | Description |
| - | - | - | - |
| `function_id` | string | Yes |  |

**Response**

| Field | Type | Description |
| - | - | - |
| `default_runtime` | string | One of `standard`, `extended`. Default `standard`. |
| `sdk_generation` | string | One of `v19`, `v110`, `node110`. Default `v19`. |
| `upload_sdk_version` | string |  |
| `function_id` | string | The ID of the function |
| `variables` | object[] | The variables to run the function with |
| `created_at` | string | The creation time of the function |
| `updated_at` | string | The last update time of the function |
| `latest_version` | string | The version of the function |
| `versions` | string[] | The versions of the function |
| `status` | string | The status of the function |
| `name` | string | The name of the function |
| `description` | string | The description of the function |
| `slug` | string | The function's short name, unique across all functions: it runs at `https://functions.notte.cc/<slug>`. Assigned at creation and renamable. Null for a function that has none. |
| `shared` | boolean | Whether the function is public and can beshared with other users Default `false`. |
| `reference_workflow_id` | string | Deprecated: use reference_function_id. Removed on 2026-12-28. |
| `deletion_protected` | boolean | Whether the function is protected from deletion. It must be turned off before a delete. Default `false`. |
| `expected_errors` | string[] | Exception class names whose runs end rejected (an expected error) instead of failed. |
| `published` | boolean | Default `false`. |
| `required_secrets` | string[] |  |
| `source` | string | Where the function was created from, stamped at creation. Read-only. |
| `self_healing` | boolean | Whether the build is finished and the function may be healed automatically. Can only be enabled on a function that has a thread for self-heal to resume. Default `false`. |
| `domain` | string | The site this function drives, used to group endpoints in the console. Null when the function never named a site. |
| `instructions` | string | Builder's operating notes: typical run duration, known failure modes, which parameters matter. |
| `response_format` | object | JSON Schema of the value run() returns, or null when the author never documented one. |
| `schedule_cron` | string | Cron expression the function runs on, or null if it is not scheduled. |
| `schedule_variables` | object | Variables passed to each scheduled run, or null if it is not scheduled. |
| `schedule_state` | string | 'enabled' while the schedule fires, 'paused' once the backend disabled it after a deterministic failure (exhausted credit, or an inactive function), null when there is no schedule. One of `enabled`, `paused`. |
| `workflow_id` | string | Deprecated: use function_id. Removed on 2026-12-28. |
| `reference_function_id` | string | The ID of the function this one was copied from, such as a fork's source, or null |

```bash tab=cURL
curl -X POST "https://api.notte.cc/functions/$function_id/fork" \
-H "Authorization: Bearer $NOTTE_API_KEY" \
-H "Content-Type: application/json"
```

```python tab=Python
from notte_sdk import NotteClient

notte = NotteClient()
fn = notte.Function("<public_function_id>")
# creates a private copy of the function (only works for public functions)
fn = fn.fork()
```

```typescript tab=TypeScript
import { NotteClient } from "notte-sdk";

const notte = new NotteClient();
const copy = await notte.functions.fork("<public_function_id>");
```

**Example response**

```json tab=200
{
  "default_runtime": "standard",
  "sdk_generation": "v19",
  "upload_sdk_version": null,
  "function_id": "<string>",
  "variables": null,
  "created_at": "2026-01-01T00:00:00Z",
  "updated_at": "2026-01-01T00:00:00Z",
  "latest_version": "<string>",
  "versions": [
    "<string>"
  ],
  "status": "<string>",
  "name": null,
  "description": null,
  "slug": null,
  "shared": false,
  "reference_workflow_id": null,
  "deletion_protected": false,
  "expected_errors": [
    "<string>"
  ],
  "published": false,
  "required_secrets": [
    "<string>"
  ],
  "source": null,
  "self_healing": false,
  "domain": null,
  "instructions": null,
  "response_format": null,
  "schedule_cron": null,
  "schedule_variables": null,
  "schedule_state": null,
  "workflow_id": "<string>",
  "reference_function_id": null
}
```

```json tab=422
{
  "detail": [
    {
      "loc": [
        "path",
        "function_id"
      ],
      "msg": "Invalid input",
      "type": "value_error"
    }
  ]
}
```

## Rollback function

`POST /functions/{function_id}/rollback`

**Path parameters**

| Name | Type | Required | Description |
| - | - | - | - |
| `function_id` | string | Yes |  |

**Query parameters**

| Name | Type | Required | Description |
| - | - | - | - |
| `restricted` | boolean | No | Ignored: every upload, update and rollback is checked with the strict code policy. Kept for compatibility. Default `true`. |

**Request body**

| Name | Type | Required | Description |
| - | - | - | - |
| `version` | string | Yes | A version from the function's `versions` history to restore |

**Response**

| Field | Type | Description |
| - | - | - |
| `default_runtime` | string | One of `standard`, `extended`. Default `standard`. |
| `sdk_generation` | string | One of `v19`, `v110`, `node110`. Default `v19`. |
| `upload_sdk_version` | string |  |
| `function_id` | string | The ID of the function |
| `variables` | object[] | The variables to run the function with |
| `created_at` | string | The creation time of the function |
| `updated_at` | string | The last update time of the function |
| `latest_version` | string | The version of the function |
| `versions` | string[] | The versions of the function |
| `status` | string | The status of the function |
| `name` | string | The name of the function |
| `description` | string | The description of the function |
| `slug` | string | The function's short name, unique across all functions: it runs at `https://functions.notte.cc/<slug>`. Assigned at creation and renamable. Null for a function that has none. |
| `shared` | boolean | Whether the function is public and can beshared with other users Default `false`. |
| `reference_workflow_id` | string | Deprecated: use reference_function_id. Removed on 2026-12-28. |
| `deletion_protected` | boolean | Whether the function is protected from deletion. It must be turned off before a delete. Default `false`. |
| `expected_errors` | string[] | Exception class names whose runs end rejected (an expected error) instead of failed. |
| `published` | boolean | Default `false`. |
| `required_secrets` | string[] |  |
| `source` | string | Where the function was created from, stamped at creation. Read-only. |
| `self_healing` | boolean | Whether the build is finished and the function may be healed automatically. Can only be enabled on a function that has a thread for self-heal to resume. Default `false`. |
| `domain` | string | The site this function drives, used to group endpoints in the console. Null when the function never named a site. |
| `instructions` | string | Builder's operating notes: typical run duration, known failure modes, which parameters matter. |
| `response_format` | object | JSON Schema of the value run() returns, or null when the author never documented one. |
| `schedule_cron` | string | Cron expression the function runs on, or null if it is not scheduled. |
| `schedule_variables` | object | Variables passed to each scheduled run, or null if it is not scheduled. |
| `schedule_state` | string | 'enabled' while the schedule fires, 'paused' once the backend disabled it after a deterministic failure (exhausted credit, or an inactive function), null when there is no schedule. One of `enabled`, `paused`. |
| `workflow_id` | string | Deprecated: use function_id. Removed on 2026-12-28. |
| `reference_function_id` | string | The ID of the function this one was copied from, such as a fork's source, or null |

```bash tab=cURL
curl -X POST "https://api.notte.cc/functions/$FUNCTION_ID/rollback" \
  -H "Authorization: Bearer $NOTTE_API_KEY" \
  -H "Content-Type: application/json" \
  -d '{"version": "..."}'
```

```python tab=Python
import os
import requests

url = f"https://api.notte.cc/functions/{os.environ['FUNCTION_ID']}/rollback"
headers = {
    "Authorization": f"Bearer {os.environ['NOTTE_API_KEY']}",
    "Content-Type": "application/json",
}
body = {'version': '...'}
response = requests.post(url, headers=headers, json=body)
response.raise_for_status()
print(response.text)
```

```typescript tab=TypeScript
const url = `https://api.notte.cc/functions/${process.env.FUNCTION_ID}/rollback`;
const response = await fetch(url, {
  method: "POST",
  headers: {
    "Authorization": `Bearer ${process.env.NOTTE_API_KEY}`,
    "Content-Type": "application/json",
  },
  body: JSON.stringify({"version": "..."}),
});
if (!response.ok) throw new Error(await response.text());
console.log(await response.text());
```

**Example response**

```json tab=200
{
  "default_runtime": "standard",
  "sdk_generation": "v19",
  "upload_sdk_version": null,
  "function_id": "<string>",
  "variables": null,
  "created_at": "2026-01-01T00:00:00Z",
  "updated_at": "2026-01-01T00:00:00Z",
  "latest_version": "<string>",
  "versions": [
    "<string>"
  ],
  "status": "<string>",
  "name": null,
  "description": null,
  "slug": null,
  "shared": false,
  "reference_workflow_id": null,
  "deletion_protected": false,
  "expected_errors": [
    "<string>"
  ],
  "published": false,
  "required_secrets": [
    "<string>"
  ],
  "source": null,
  "self_healing": false,
  "domain": null,
  "instructions": null,
  "response_format": null,
  "schedule_cron": null,
  "schedule_variables": null,
  "schedule_state": null,
  "workflow_id": "<string>",
  "reference_function_id": null
}
```

```json tab=422
{
  "detail": [
    {
      "loc": [
        "body",
        "version"
      ],
      "msg": "Invalid input",
      "type": "value_error"
    }
  ]
}
```

## Rollback function conditional

`POST /functions/{function_id}/rollback/conditional`

**Path parameters**

| Name | Type | Required | Description |
| - | - | - | - |
| `function_id` | string | Yes |  |

**Query parameters**

| Name | Type | Required | Description |
| - | - | - | - |
| `restricted` | boolean | No | Ignored: every upload, update and rollback is checked with the strict code policy. Kept for compatibility. Default `true`. |

**Request body**

| Name | Type | Required | Description |
| - | - | - | - |
| `version` | string | Yes | A version from the function's `versions` history to restore |
| `expected_current_version` | string | Yes | Restore only if the function still serves this version at the final atomic update |

**Response**

| Field | Type | Description |
| - | - | - |
| `default_runtime` | string | One of `standard`, `extended`. Default `standard`. |
| `sdk_generation` | string | One of `v19`, `v110`, `node110`. Default `v19`. |
| `upload_sdk_version` | string |  |
| `function_id` | string | The ID of the function |
| `variables` | object[] | The variables to run the function with |
| `created_at` | string | The creation time of the function |
| `updated_at` | string | The last update time of the function |
| `latest_version` | string | The version of the function |
| `versions` | string[] | The versions of the function |
| `status` | string | The status of the function |
| `name` | string | The name of the function |
| `description` | string | The description of the function |
| `slug` | string | The function's short name, unique across all functions: it runs at `https://functions.notte.cc/<slug>`. Assigned at creation and renamable. Null for a function that has none. |
| `shared` | boolean | Whether the function is public and can beshared with other users Default `false`. |
| `reference_workflow_id` | string | Deprecated: use reference_function_id. Removed on 2026-12-28. |
| `deletion_protected` | boolean | Whether the function is protected from deletion. It must be turned off before a delete. Default `false`. |
| `expected_errors` | string[] | Exception class names whose runs end rejected (an expected error) instead of failed. |
| `published` | boolean | Default `false`. |
| `required_secrets` | string[] |  |
| `source` | string | Where the function was created from, stamped at creation. Read-only. |
| `self_healing` | boolean | Whether the build is finished and the function may be healed automatically. Can only be enabled on a function that has a thread for self-heal to resume. Default `false`. |
| `domain` | string | The site this function drives, used to group endpoints in the console. Null when the function never named a site. |
| `instructions` | string | Builder's operating notes: typical run duration, known failure modes, which parameters matter. |
| `response_format` | object | JSON Schema of the value run() returns, or null when the author never documented one. |
| `schedule_cron` | string | Cron expression the function runs on, or null if it is not scheduled. |
| `schedule_variables` | object | Variables passed to each scheduled run, or null if it is not scheduled. |
| `schedule_state` | string | 'enabled' while the schedule fires, 'paused' once the backend disabled it after a deterministic failure (exhausted credit, or an inactive function), null when there is no schedule. One of `enabled`, `paused`. |
| `workflow_id` | string | Deprecated: use function_id. Removed on 2026-12-28. |
| `reference_function_id` | string | The ID of the function this one was copied from, such as a fork's source, or null |

```bash tab=cURL
curl -X POST "https://api.notte.cc/functions/$FUNCTION_ID/rollback/conditional" \
  -H "Authorization: Bearer $NOTTE_API_KEY" \
  -H "Content-Type: application/json" \
  -d '{"version": "...", "expected_current_version": "..."}'
```

```python tab=Python
import os
import requests

url = f"https://api.notte.cc/functions/{os.environ['FUNCTION_ID']}/rollback/conditional"
headers = {
    "Authorization": f"Bearer {os.environ['NOTTE_API_KEY']}",
    "Content-Type": "application/json",
}
body = {'version': '...', 'expected_current_version': '...'}
response = requests.post(url, headers=headers, json=body)
response.raise_for_status()
print(response.text)
```

```typescript tab=TypeScript
const url = `https://api.notte.cc/functions/${process.env.FUNCTION_ID}/rollback/conditional`;
const response = await fetch(url, {
  method: "POST",
  headers: {
    "Authorization": `Bearer ${process.env.NOTTE_API_KEY}`,
    "Content-Type": "application/json",
  },
  body: JSON.stringify({"version": "...", "expected_current_version": "..."}),
});
if (!response.ok) throw new Error(await response.text());
console.log(await response.text());
```

**Example response**

```json tab=200
{
  "default_runtime": "standard",
  "sdk_generation": "v19",
  "upload_sdk_version": null,
  "function_id": "<string>",
  "variables": null,
  "created_at": "2026-01-01T00:00:00Z",
  "updated_at": "2026-01-01T00:00:00Z",
  "latest_version": "<string>",
  "versions": [
    "<string>"
  ],
  "status": "<string>",
  "name": null,
  "description": null,
  "slug": null,
  "shared": false,
  "reference_workflow_id": null,
  "deletion_protected": false,
  "expected_errors": [
    "<string>"
  ],
  "published": false,
  "required_secrets": [
    "<string>"
  ],
  "source": null,
  "self_healing": false,
  "domain": null,
  "instructions": null,
  "response_format": null,
  "schedule_cron": null,
  "schedule_variables": null,
  "schedule_state": null,
  "workflow_id": "<string>",
  "reference_function_id": null
}
```

```json tab=422
{
  "detail": [
    {
      "loc": [
        "body",
        "version"
      ],
      "msg": "Invalid input",
      "type": "value_error"
    }
  ]
}
```

## List function runs by function ids

`GET /functions/{function_id}/runs`

**Path parameters**

| Name | Type | Required | Description |
| - | - | - | - |
| `function_id` | string | Yes |  |

**Query parameters**

| Name | Type | Required | Description |
| - | - | - | - |
| `page` | integer | No | Page number Default `1`. |
| `page_size` | integer | No | Number of items per page Default `10`. |
| `only_active` | boolean | No | Whether to only return active function runs Default `false`. |
| `only_current_token` | boolean | No | Whether to only return function runs for the current token (apikey) Default `false`. |
| `include_system` | boolean | No | Whether to include internal system function runs Default `true`. |
| `source` | string | No | Only return runs of functions created from this source One of `console`, `anything`, `cli`, `node-sdk`, `python-sdk`, `rest-api`. |

**Response**

| Field | Type | Description |
| - | - | - |
| `items` | object[] |  |
| `page` | integer |  |
| `page_size` | integer |  |
| `has_next` | boolean |  |
| `has_previous` | boolean |  |

```bash tab=cURL
curl -X GET "https://api.notte.cc/functions/$FUNCTION_ID/runs" \
  -H "Authorization: Bearer $NOTTE_API_KEY"
```

```python tab=Python
import os
import requests

url = f"https://api.notte.cc/functions/{os.environ['FUNCTION_ID']}/runs"
headers = {
    "Authorization": f"Bearer {os.environ['NOTTE_API_KEY']}",
}
response = requests.get(url, headers=headers)
response.raise_for_status()
print(response.text)
```

```typescript tab=TypeScript
const url = `https://api.notte.cc/functions/${process.env.FUNCTION_ID}/runs`;
const response = await fetch(url, {
  method: "GET",
  headers: {
    "Authorization": `Bearer ${process.env.NOTTE_API_KEY}`,
  },
});
if (!response.ok) throw new Error(await response.text());
console.log(await response.text());
```

**Example response**

```json tab=200
{
  "items": [
    {
      "function_id": "<string>",
      "function_run_id": "<string>",
      "created_at": "2026-01-01T00:00:00Z",
      "updated_at": "2026-01-01T00:00:00Z",
      "status": "closed",
      "session_id": null,
      "local": false,
      "workflow_id": "<string>",
      "workflow_run_id": "<string>"
    }
  ],
  "page": 1,
  "page_size": 1,
  "has_next": true,
  "has_previous": true
}
```

```json tab=422
{
  "detail": [
    {
      "loc": [
        "path",
        "function_id"
      ],
      "msg": "Invalid input",
      "type": "value_error"
    }
  ]
}
```
