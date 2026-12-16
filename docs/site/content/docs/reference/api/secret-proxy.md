---
title: "Secret proxy API"
description: "Read the host presets of the secret proxy."
type: reference
reviewed: 2026-12-08
readFirst:
  - reference/api
related:
  - reference/api
  - secret-proxies
  - reference/errors
---
Read the host presets of the secret proxy. For the base URL, authentication and pagination, see [Conventions and auth](/docs/reference/api). For error codes, see [Errors](/docs/reference/errors).

## Endpoints

| Method | Path | Description |
| - | - | - |
| GET | `/secret-proxy/host-presets` | [List secret proxy host presets](#list-secret-proxy-host-presets) |

## List secret proxy host presets

`GET /secret-proxy/host-presets`

The host presets with their current hosts, so the secret proxy can decrypt exactly the same hosts.

**Response**

| Field | Type | Description |
| - | - | - |
| `presets` | object[] |  |

```bash tab=cURL
curl -X GET "https://api.notte.cc/secret-proxy/host-presets" \
-H "Authorization: Bearer $NOTTE_API_KEY"
```

```python tab=Python
import os
import requests

url = "https://api.notte.cc/secret-proxy/host-presets"
headers = {
    "Authorization": f"Bearer {os.environ['NOTTE_API_KEY']}",
}
response = requests.get(url, headers=headers)
response.raise_for_status()
print(response.text)
```

```typescript tab=TypeScript
const url = "https://api.notte.cc/secret-proxy/host-presets";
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
  "presets": [
    {
      "name": "<string>",
      "token": "<string>",
      "version": "<string>",
      "description": "<string>",
      "hosts": [
        "<string>"
      ],
      "entries": [
        {
          "host": "<string>",
          "provider": "<string>",
          "evidence": "observed",
          "source": "<string>"
        }
      ]
    }
  ]
}
```

```json tab=422
{
  "detail": [
    {
      "loc": [
        "header",
        "x-notte-request-origin"
      ],
      "msg": "Invalid input",
      "type": "value_error"
    }
  ]
}
```
