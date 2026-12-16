---
title: "Session sharing API"
description: "View shared sessions."
type: reference
reviewed: 2026-12-08
readFirst:
  - reference/api
related:
  - reference/api
  - reference/errors
---
View shared sessions. For the base URL, authentication and pagination, see [Conventions and auth](/docs/reference/api). For error codes, see [Errors](/docs/reference/errors).

## Endpoints

| Method | Path | Description |
| - | - | - |
| GET | `/session-shares/view` | [Shared session](#shared-session) |

## Shared session

`GET /session-shares/view`

**Headers**

| Name | Type | Required | Description |
| - | - | - | - |
| `authorization` | string | Yes |  |

**Response**: object

```bash tab=cURL
curl -X GET "https://api.notte.cc/session-shares/view" \
  -H "authorization: $AUTHORIZATION"
```

```python tab=Python
import os
import requests

url = "https://api.notte.cc/session-shares/view"
headers = {
    "authorization": f"{os.environ['AUTHORIZATION']}",
}
response = requests.get(url, headers=headers)
response.raise_for_status()
print(response.text)
```

```typescript tab=TypeScript
const url = "https://api.notte.cc/session-shares/view";
const response = await fetch(url, {
  method: "GET",
  headers: {
    "authorization": `${process.env.AUTHORIZATION}`,
  },
});
if (!response.ok) throw new Error(await response.text());
console.log(await response.text());
```

**Example response**

```json tab=200
{}
```

```json tab=422
{
  "detail": [
    {
      "loc": [
        "header",
        "authorization"
      ],
      "msg": "Invalid input",
      "type": "value_error"
    }
  ]
}
```
