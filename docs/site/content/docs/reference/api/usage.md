---
title: "Usage API"
description: "Read usage and usage logs."
type: reference
reviewed: 2026-12-08
readFirst:
  - reference/api
related:
  - reference/api
  - resources/control-your-spend
  - reference/errors
---
Read usage and usage logs. For the base URL, authentication and pagination, see [Conventions and auth](/docs/reference/api). For error codes, see [Errors](/docs/reference/errors).

## Endpoints

| Method | Path | Description |
| - | - | - |
| GET | `/usage` | [Get usage](#get-usage) |
| GET | `/usage/logs` | [Get usage logs](#get-usage-logs) |

## Get usage

`GET /usage`

Get the monthly usage information for the user including (current plan, credits consumption, etc.)

**Query parameters**

| Name | Type | Required | Description |
| - | - | - | - |
| `period` | string | No | The montly period to get usage for, i.e May 2025 |

**Response**

| Field | Type | Description |
| - | - | - |
| `plan_type` | string |  |
| `period` | string |  |
| `session_count` | integer |  |
| `function_count` | integer |  |
| `browser_usage_cost` | number |  |
| `proxy_usage_cost` | number |  |
| `llm_usage_cost` | number |  |
| `function_usage_cost` | number |  |
| `total_cost` | number |  |
| `subscription_limit_amount` | number |  |
| `topup_limit_amount` | number |  |
| `subscription_balance_amount` | number |  |
| `topup_balance_amount` | number |  |
| `balance_amount` | number |  |
| `is_usage_limit_exceeded` | boolean |  |

```bash tab=cURL
curl -X GET "https://api.notte.cc/usage" \
  -H "Authorization: Bearer $NOTTE_API_KEY"
```

```python tab=Python
import os
import requests

url = "https://api.notte.cc/usage"
headers = {
    "Authorization": f"Bearer {os.environ['NOTTE_API_KEY']}",
}
response = requests.get(url, headers=headers)
response.raise_for_status()
print(response.text)
```

```typescript tab=TypeScript
const url = "https://api.notte.cc/usage";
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
  "plan_type": "free",
  "period": "<string>",
  "session_count": 1,
  "function_count": 1,
  "browser_usage_cost": 1,
  "proxy_usage_cost": 1,
  "llm_usage_cost": 1,
  "function_usage_cost": 1,
  "total_cost": 1,
  "subscription_limit_amount": 1,
  "topup_limit_amount": 1,
  "subscription_balance_amount": 1,
  "topup_balance_amount": 1,
  "balance_amount": 1,
  "is_usage_limit_exceeded": true
}
```

```json tab=422
{
  "detail": [
    {
      "loc": [
        "query",
        "period"
      ],
      "msg": "Invalid input",
      "type": "value_error"
    }
  ]
}
```

## Get usage logs

`GET /usage/logs`

Get the usage logs of the user, i.e all the API calls made by the user. Can be filtered by endpoint.

**Query parameters**

| Name | Type | Required | Description |
| - | - | - | - |
| `endpoint` | string | No | The endpoint to filter logs by |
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
curl -X GET "https://api.notte.cc/usage/logs" \
  -H "Authorization: Bearer $NOTTE_API_KEY"
```

```python tab=Python
import os
import requests

url = "https://api.notte.cc/usage/logs"
headers = {
    "Authorization": f"Bearer {os.environ['NOTTE_API_KEY']}",
}
response = requests.get(url, headers=headers)
response.raise_for_status()
print(response.text)
```

```typescript tab=TypeScript
const url = "https://api.notte.cc/usage/logs";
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
      "created_at": "2026-01-01T00:00:00Z",
      "duration_ms": 1,
      "endpoint": "<string>"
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
        "endpoint"
      ],
      "msg": "Invalid input",
      "type": "value_error"
    }
  ]
}
```
