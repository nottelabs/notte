---
title: "Launch presets API"
description: "Get a recommended session configuration for a site."
type: reference
reviewed: 2026-12-08
readFirst:
  - reference/api
related:
  - reference/api
  - reference/errors
---
Get a recommended session configuration for a site. For the base URL, authentication and pagination, see [Conventions and auth](/docs/reference/api). For error codes, see [Errors](/docs/reference/errors).

## Endpoints

| Method | Path | Description |
| - | - | - |
| POST | `/launch-presets/recommend` | [Recommend launch preset](#recommend-launch-preset) |

## Recommend launch preset

`POST /launch-presets/recommend`

Recommend session launch defaults for an exact hostname. Unmapped hosts receive the default preset. Does not contact the site, start a session, navigate, or grant access. During the pilot this returns 403 in production.

**Request body**

| Name | Type | Required | Description |
| - | - | - | - |
| `domain` | string | Yes | Exact hostname, without a URL scheme, port, or path. |

**Response**

| Field | Type | Description |
| - | - | - |
| `id` | string | Opaque, reusable launch preset revision ID. |

```bash tab=cURL
curl -X POST "https://api.notte.cc/launch-presets/recommend" \
  -H "Authorization: Bearer $NOTTE_API_KEY" \
  -H "Content-Type: application/json" \
  -d '{"domain": "..."}'
```

```python tab=Python
import os
import requests

url = "https://api.notte.cc/launch-presets/recommend"
headers = {
    "Authorization": f"Bearer {os.environ['NOTTE_API_KEY']}",
    "Content-Type": "application/json",
}
body = {'domain': '...'}
response = requests.post(url, headers=headers, json=body)
response.raise_for_status()
print(response.text)
```

```typescript tab=TypeScript
const url = "https://api.notte.cc/launch-presets/recommend";
const response = await fetch(url, {
  method: "POST",
  headers: {
    "Authorization": `Bearer ${process.env.NOTTE_API_KEY}`,
    "Content-Type": "application/json",
  },
  body: JSON.stringify({"domain": "..."}),
});
if (!response.ok) throw new Error(await response.text());
console.log(await response.text());
```

**Example response**

```json tab=200
{
  "id": "<string>"
}
```

```json tab=422
{
  "detail": [
    {
      "loc": [
        "body",
        "domain"
      ],
      "msg": "Invalid input",
      "type": "value_error"
    }
  ]
}
```
