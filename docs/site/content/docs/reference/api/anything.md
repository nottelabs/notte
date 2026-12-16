---
title: "Anything API"
description: "Start an Anything API run."
type: reference
reviewed: 2026-12-08
readFirst:
  - reference/api
related:
  - reference/api
  - reference/errors
---
[Anything API documentation](https://anything.notte.cc/docs)

Start an Anything API run. For the base URL, authentication and pagination, see [Conventions and auth](/docs/reference/api). For error codes, see [Errors](/docs/reference/errors).

## Endpoints

| Method | Path | Description |
| - | - | - |
| POST | `/anything/start` | [Start anything](#start-anything) |

## Start anything

`POST /anything/start`

Anything proxy: starts an Anything turn and streams anything-api's answer (an AI SDK UI message stream over server-sent events) byte for byte, without translation. The stream is not bounded by the 60 s request timeout; it ends when anything-api ends it, and an upstream failure after the headers ends the body where it stopped.

**Request body**

| Name | Type | Required | Description |
| - | - | - | - |
| `task` | string | Yes |  |

```bash tab=cURL
curl -X POST "https://api.notte.cc/anything/start" \
  -H "Authorization: Bearer $NOTTE_API_KEY" \
  -H "Content-Type: application/json" \
  -d '{"task": "..."}'
```

```python tab=Python
import os
import requests

url = "https://api.notte.cc/anything/start"
headers = {
    "Authorization": f"Bearer {os.environ['NOTTE_API_KEY']}",
    "Content-Type": "application/json",
}
body = {'task': '...'}
response = requests.post(url, headers=headers, json=body, stream=True)
response.raise_for_status()
for line in response.iter_lines():
    print(line.decode())
```

```typescript tab=TypeScript
const url = "https://api.notte.cc/anything/start";
const response = await fetch(url, {
  method: "POST",
  headers: {
    "Authorization": `Bearer ${process.env.NOTTE_API_KEY}`,
    "Content-Type": "application/json",
  },
  body: JSON.stringify({"task": "..."}),
});
if (!response.ok) throw new Error(await response.text());
const reader = response.body!.pipeThrough(new TextDecoderStream()).getReader();
while (true) {
  const { done, value } = await reader.read();
  if (done) break;
  console.log(value);
}
```

**Example response**

```text tab=200
text/event-stream
Server-sent events
```

```json tab=422
{
  "detail": [
    {
      "loc": [
        "body",
        "task"
      ],
      "msg": "Invalid input",
      "type": "value_error"
    }
  ]
}
```
