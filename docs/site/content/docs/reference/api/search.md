---
title: "Search API"
description: "Search the web."
type: reference
reviewed: 2026-12-08
readFirst:
  - reference/api
related:
  - reference/api
  - data/search
  - reference/errors
---
Search the web. For the base URL, authentication and pagination, see [Conventions and auth](/docs/reference/api). For error codes, see [Errors](/docs/reference/errors).

## Endpoints

| Method | Path | Description |
| - | - | - |
| POST | `/search` | [Search web](#search-web) |

## Search web

`POST /search`

Search the web using a query and get back relevant URLs and content.

This is a passthrough to the Linkup search API. All request parameters are forwarded as-is.
See https://docs.linkup.so for the full list of supported parameters.

**Request body**

| Name | Type | Required | Description |
| - | - | - | - |
| `q` | string | Yes | The search query |
| `depth` | string | No | Search depth: 'standard', 'fast', or 'deep' Default `standard`. |
| `outputType` | string | No | Output type: 'searchResults', 'sourcedAnswer', or 'structured' Default `searchResults`. |

```bash tab=cURL
curl -X POST "https://api.notte.cc/search" \
  -H "Authorization: Bearer $NOTTE_API_KEY" \
  -H "Content-Type: application/json" \
  -d '{"q": "..."}'
```

```python tab=Python
import os
import requests

url = "https://api.notte.cc/search"
headers = {
    "Authorization": f"Bearer {os.environ['NOTTE_API_KEY']}",
    "Content-Type": "application/json",
}
body = {'q': '...'}
response = requests.post(url, headers=headers, json=body)
response.raise_for_status()
print(response.text)
```

```typescript tab=TypeScript
const url = "https://api.notte.cc/search";
const response = await fetch(url, {
  method: "POST",
  headers: {
    "Authorization": `Bearer ${process.env.NOTTE_API_KEY}`,
    "Content-Type": "application/json",
  },
  body: JSON.stringify({"q": "..."}),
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
        "body",
        "q"
      ],
      "msg": "Invalid input",
      "type": "value_error"
    }
  ]
}
```
