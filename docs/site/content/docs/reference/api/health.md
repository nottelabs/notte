---
title: "Health API"
description: "Check that the API is up."
type: reference
reviewed: 2026-12-08
readFirst:
  - reference/api
related:
  - reference/api
  - reference/errors
---
Check that the API is up. For the base URL, authentication and pagination, see [Conventions and auth](/docs/reference/api). For error codes, see [Errors](/docs/reference/errors).

## Endpoints

| Method | Path | Description |
| - | - | - |
| GET | `/health` | [Check health](#check-health) |
| GET | `/ready` | [Check ready](#check-ready) |

## Check health

`GET /health`

**Response**

| Field | Type | Description |
| - | - | - |
| `status` | string | Default `healthy`. |
| `version` | string | Default `1.10.30`. |
| `description` | string |  |

```bash tab=cURL
curl -X GET "https://api.notte.cc/health"
```

```python tab=Python
import os
import requests

url = "https://api.notte.cc/health"
response = requests.get(url)
response.raise_for_status()
print(response.text)
```

```typescript tab=TypeScript
const url = "https://api.notte.cc/health";
const response = await fetch(url, {
  method: "GET",
});
if (!response.ok) throw new Error(await response.text());
console.log(await response.text());
```

**Example response**

```json tab=200
{
  "status": "healthy",
  "version": "1.10.30",
  "description": "Notte API is healthy and ready to serve requests. Docs available at https://docs.notte.cc"
}
```

## Check ready

`GET /ready`

**Response**

| Field | Type | Description |
| - | - | - |
| `status` | string | Default `healthy`. |
| `version` | string | Default `1.10.30`. |
| `description` | string |  |

```bash tab=cURL
curl -X GET "https://api.notte.cc/ready"
```

```python tab=Python
import os
import requests

url = "https://api.notte.cc/ready"
response = requests.get(url)
response.raise_for_status()
print(response.text)
```

```typescript tab=TypeScript
const url = "https://api.notte.cc/ready";
const response = await fetch(url, {
  method: "GET",
});
if (!response.ok) throw new Error(await response.text());
console.log(await response.text());
```

**Example response**

```json tab=200
{
  "status": "healthy",
  "version": "1.10.30",
  "description": "Notte API is healthy and ready to serve requests. Docs available at https://docs.notte.cc"
}
```
