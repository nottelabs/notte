---
title: "Secrets API"
description: "Store and manage secrets for functions and sessions."
type: reference
reviewed: 2026-12-08
readFirst:
  - reference/api
related:
  - reference/api
  - reference/errors
---
Store and manage secrets for functions and sessions. For the base URL, authentication and pagination, see [Conventions and auth](/docs/reference/api). For error codes, see [Errors](/docs/reference/errors).

## Endpoints

| Method | Path | Description |
| - | - | - |
| GET | `/secrets` | [List secrets](#list-secrets) |
| POST | `/secrets` | [Store secret](#store-secret) |
| GET | `/secrets/{name}` | [Get secret](#get-secret) |
| DELETE | `/secrets/{secret_id}` | [Delete secret](#delete-secret) |

## List secrets

`GET /secrets`

**Query parameters**

| Name | Type | Required | Description |
| - | - | - | - |
| `namespace` | string | No | One of `llm_provider`, `function_env`, `tailscale`. |

**Response**

| Field | Type | Description |
| - | - | - |
| `items` | object[] |  |

```bash tab=cURL
curl -X GET "https://api.notte.cc/secrets" \
  -H "Authorization: Bearer $NOTTE_API_KEY"
```

```python tab=Python
import os
import requests

url = "https://api.notte.cc/secrets"
headers = {
    "Authorization": f"Bearer {os.environ['NOTTE_API_KEY']}",
}
response = requests.get(url, headers=headers)
response.raise_for_status()
print(response.text)
```

```typescript tab=TypeScript
const url = "https://api.notte.cc/secrets";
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
      "id": "<string>",
      "namespace": "llm_provider",
      "name": "<string>",
      "key_hint": "<string>",
      "created_at": "2026-01-01T00:00:00Z",
      "last_used_at": null
    }
  ]
}
```

```json tab=422
{
  "detail": [
    {
      "loc": [
        "query",
        "namespace"
      ],
      "msg": "Invalid input",
      "type": "value_error"
    }
  ]
}
```

## Store secret

`POST /secrets`

**Request body**

| Name | Type | Required | Description |
| - | - | - | - |
| `namespace` | string | Yes | One of `llm_provider`, `function_env`, `tailscale`. |
| `name` | string | Yes |  |
| `value` | string | Yes |  |

**Response**

| Field | Type | Description |
| - | - | - |
| `id` | string |  |
| `namespace` | string | One of `llm_provider`, `function_env`, `tailscale`. |
| `name` | string |  |
| `key_hint` | string |  |
| `created_at` | string |  |
| `last_used_at` | string |  |

```bash tab=cURL
curl -X POST "https://api.notte.cc/secrets" \
  -H "Authorization: Bearer $NOTTE_API_KEY" \
  -H "Content-Type: application/json" \
  -d '{"namespace": "llm_provider", "name": "...", "value": "..."}'
```

```python tab=Python
import os
import requests

url = "https://api.notte.cc/secrets"
headers = {
    "Authorization": f"Bearer {os.environ['NOTTE_API_KEY']}",
    "Content-Type": "application/json",
}
body = {'namespace': 'llm_provider', 'name': '...', 'value': '...'}
response = requests.post(url, headers=headers, json=body)
response.raise_for_status()
print(response.text)
```

```typescript tab=TypeScript
const url = "https://api.notte.cc/secrets";
const response = await fetch(url, {
  method: "POST",
  headers: {
    "Authorization": `Bearer ${process.env.NOTTE_API_KEY}`,
    "Content-Type": "application/json",
  },
  body: JSON.stringify({"namespace": "llm_provider", "name": "...", "value": "..."}),
});
if (!response.ok) throw new Error(await response.text());
console.log(await response.text());
```

**Example response**

```json tab=201
{
  "id": "<string>",
  "namespace": "llm_provider",
  "name": "<string>",
  "key_hint": "<string>",
  "created_at": "2026-01-01T00:00:00Z",
  "last_used_at": null
}
```

```json tab=422
{
  "detail": [
    {
      "loc": [
        "body",
        "namespace"
      ],
      "msg": "Invalid input",
      "type": "value_error"
    }
  ]
}
```

## Get secret

`GET /secrets/{name}`

**Path parameters**

| Name | Type | Required | Description |
| - | - | - | - |
| `name` | string | Yes |  |

**Query parameters**

| Name | Type | Required | Description |
| - | - | - | - |
| `namespace` | string | Yes | One of `llm_provider`, `function_env`, `tailscale`. |

**Response**

| Field | Type | Description |
| - | - | - |
| `value` | string |  |

```bash tab=cURL
curl -X GET "https://api.notte.cc/secrets/$NAME?namespace=llm_provider" \
  -H "Authorization: Bearer $NOTTE_API_KEY"
```

```python tab=Python
import os
import requests

url = f"https://api.notte.cc/secrets/{os.environ['NAME']}?namespace=llm_provider"
headers = {
    "Authorization": f"Bearer {os.environ['NOTTE_API_KEY']}",
}
response = requests.get(url, headers=headers)
response.raise_for_status()
print(response.text)
```

```typescript tab=TypeScript
const url = `https://api.notte.cc/secrets/${process.env.NAME}?namespace=llm_provider`;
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
  "value": "<string>"
}
```

```json tab=422
{
  "detail": [
    {
      "loc": [
        "path",
        "name"
      ],
      "msg": "Invalid input",
      "type": "value_error"
    }
  ]
}
```

## Delete secret

`DELETE /secrets/{secret_id}`

**Path parameters**

| Name | Type | Required | Description |
| - | - | - | - |
| `secret_id` | string | Yes |  |

```bash tab=cURL
curl -X DELETE "https://api.notte.cc/secrets/$SECRET_ID" \
  -H "Authorization: Bearer $NOTTE_API_KEY"
```

```python tab=Python
import os
import requests

url = f"https://api.notte.cc/secrets/{os.environ['SECRET_ID']}"
headers = {
    "Authorization": f"Bearer {os.environ['NOTTE_API_KEY']}",
}
response = requests.delete(url, headers=headers)
response.raise_for_status()
print(response.status_code)
```

```typescript tab=TypeScript
const url = `https://api.notte.cc/secrets/${process.env.SECRET_ID}`;
const response = await fetch(url, {
  method: "DELETE",
  headers: {
    "Authorization": `Bearer ${process.env.NOTTE_API_KEY}`,
  },
});
if (!response.ok) throw new Error(await response.text());
console.log(response.status);
```

**Example response**

```text tab=204
No response body
```

```json tab=422
{
  "detail": [
    {
      "loc": [
        "path",
        "secret_id"
      ],
      "msg": "Invalid input",
      "type": "value_error"
    }
  ]
}
```
