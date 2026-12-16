---
title: "Payments API"
description: "Connect payment methods and manage agent payments."
type: reference
reviewed: 2026-12-08
readFirst:
  - reference/api
related:
  - reference/api
  - reference/errors
---
Connect payment methods and manage agent payments. For the base URL, authentication and pagination, see [Conventions and auth](/docs/reference/api). For error codes, see [Errors](/docs/reference/errors).

## Endpoints

| Method | Path | Description |
| - | - | - |
| POST | `/payments/connect` | [Connect payment wallet](#connect-payment-wallet) |
| POST | `/payments/disconnect` | [Disconnect payment wallet](#disconnect-payment-wallet) |
| POST | `/sessions/{session_id}/payments` | [Create payment](#create-payment) |
| GET | `/payments/connection` | [Get payment wallet connection](#get-payment-wallet-connection) |
| GET | `/payments/{payment_id}` | [Get payment](#get-payment) |
| GET | `/payments` | [List payment requests](#list-payment-requests) |

## Connect payment wallet

`POST /payments/connect`

**Request body**

| Name | Type | Required | Description |
| - | - | - | - |
| `mode` | string | No | One of `test`, `live`. Default `live`. |

**Response**

| Field | Type | Description |
| - | - | - |
| `id` | string |  |
| `mode` | string |  |
| `status` | string |  |
| `connection_url` | string |  |
| `connection_phrase` | string |  |
| `expires_at` | string |  |
| `error_code` | string |  |

```bash tab=cURL
curl -X POST "https://api.notte.cc/payments/connect" \
  -H "Authorization: Bearer $NOTTE_API_KEY" \
  -H "Content-Type: application/json" \
  -d '{}'
```

```python tab=Python
import os
import requests

url = "https://api.notte.cc/payments/connect"
headers = {
    "Authorization": f"Bearer {os.environ['NOTTE_API_KEY']}",
    "Content-Type": "application/json",
}
body = {}
response = requests.post(url, headers=headers, json=body)
response.raise_for_status()
print(response.text)
```

```typescript tab=TypeScript
const url = "https://api.notte.cc/payments/connect";
const response = await fetch(url, {
  method: "POST",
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
  "id": "<string>",
  "mode": "<string>",
  "status": "<string>",
  "connection_url": null,
  "connection_phrase": null,
  "expires_at": null,
  "error_code": null
}
```

```json tab=422
{
  "detail": [
    {
      "loc": [
        "body",
        "mode"
      ],
      "msg": "Invalid input",
      "type": "value_error"
    }
  ]
}
```

## Disconnect payment wallet

`POST /payments/disconnect`

**Request body**

| Name | Type | Required | Description |
| - | - | - | - |
| `mode` | string | No | One of `test`, `live`. Default `live`. |

**Response**

| Field | Type | Description |
| - | - | - |
| `mode` | string | One of `test`, `live`. |
| `status` | string | Default `disconnected`. |

```bash tab=cURL
curl -X POST "https://api.notte.cc/payments/disconnect" \
  -H "Authorization: Bearer $NOTTE_API_KEY" \
  -H "Content-Type: application/json" \
  -d '{}'
```

```python tab=Python
import os
import requests

url = "https://api.notte.cc/payments/disconnect"
headers = {
    "Authorization": f"Bearer {os.environ['NOTTE_API_KEY']}",
    "Content-Type": "application/json",
}
body = {}
response = requests.post(url, headers=headers, json=body)
response.raise_for_status()
print(response.text)
```

```typescript tab=TypeScript
const url = "https://api.notte.cc/payments/disconnect";
const response = await fetch(url, {
  method: "POST",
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
  "mode": "test",
  "status": "disconnected"
}
```

```json tab=403
{
  "detail": "<string>"
}
```

```json tab=409
{
  "detail": "<string>"
}
```

```json tab=422
{
  "detail": [
    {
      "loc": [
        "body",
        "mode"
      ],
      "msg": "Invalid input",
      "type": "value_error"
    }
  ]
}
```

```json tab=503
{
  "detail": "<string>"
}
```

## Create payment

`POST /sessions/{session_id}/payments`

**Path parameters**

| Name | Type | Required | Description |
| - | - | - | - |
| `session_id` | string | Yes |  |

**Query parameters**

| Name | Type | Required | Description |
| - | - | - | - |
| `update_metadata` | boolean | No | Default `true`. |

**Headers**

| Name | Type | Required | Description |
| - | - | - | - |
| `idempotency-key` | string | Yes |  |

**Request body**

| Name | Type | Required | Description |
| - | - | - | - |
| `amount` | number or string | Yes | Amount in currency units, e.g. 100.91 means USD 100.91. Never rounded. |
| `currency` | string | Yes |  |
| `merchant_url` | string | Yes |  |
| `merchant_name` | string | Yes |  |
| `description` | string | Yes |  |
| `mode` | string | No | One of `test`, `live`. Default `live`. |
| `provider` | string | No | `link` (the caller's Link wallet, approved per payment) or `agentcard` (the workspace's Agentcard account, no approval step, USD only). One of `link`, `agentcard`. Default `link`. |

**Response**

| Field | Type | Description |
| - | - | - |
| `id` | string |  |
| `session_id` | string |  |
| `status` | string |  |
| `mode` | string |  |
| `amount` | string | Amount in currency units, serialized as an exact decimal string. |
| `currency` | string |  |
| `merchant_name` | string |  |
| `merchant_url` | string |  |
| `vault_id` | string |  |
| `approval_url` | string |  |
| `connection_url` | string |  |
| `connection_phrase` | string |  |
| `expires_at` | string |  |
| `error_code` | string |  |
| `next_action` | object |  |
| `purchase_status` | string | Default `unverified`. |
| `provider` | string | One of `link`, `agentcard`. Default `link`. |
| `outcome` | string | What happened to an Agentcard card once the payment ended: `charged`, `declined` (only declined charges) or `unused` (closed without a charge). Null until known, and for Link. One of `charged`, `declined`, `unused`. |
| `outcome_amount` | string | The amount charged on the card, as an exact decimal string. Null until known. |

```bash tab=cURL
curl -X POST "https://api.notte.cc/sessions/$SESSION_ID/payments" \
  -H "Authorization: Bearer $NOTTE_API_KEY" \
  -H "idempotency-key: $IDEMPOTENCY_KEY" \
  -H "Content-Type: application/json" \
  -d '{"amount": "...", "currency": "...", "merchant_url": "...", "merchant_name": "...", "description": "..."}'
```

```python tab=Python
import os
import requests

url = f"https://api.notte.cc/sessions/{os.environ['SESSION_ID']}/payments"
headers = {
    "Authorization": f"Bearer {os.environ['NOTTE_API_KEY']}",
    "idempotency-key": f"{os.environ['IDEMPOTENCY_KEY']}",
    "Content-Type": "application/json",
}
body = {'amount': '...', 'currency': '...', 'merchant_url': '...', 'merchant_name': '...', 'description': '...'}
response = requests.post(url, headers=headers, json=body)
response.raise_for_status()
print(response.text)
```

```typescript tab=TypeScript
const url = `https://api.notte.cc/sessions/${process.env.SESSION_ID}/payments`;
const response = await fetch(url, {
  method: "POST",
  headers: {
    "Authorization": `Bearer ${process.env.NOTTE_API_KEY}`,
    "idempotency-key": `${process.env.IDEMPOTENCY_KEY}`,
    "Content-Type": "application/json",
  },
  body: JSON.stringify({"amount": "...", "currency": "...", "merchant_url": "...", "merchant_name": "...", "description": "..."}),
});
if (!response.ok) throw new Error(await response.text());
console.log(await response.text());
```

**Example response**

```json tab=202
{
  "id": "<string>",
  "session_id": "<string>",
  "status": "<string>",
  "mode": "<string>",
  "amount": "<string>",
  "currency": "<string>",
  "merchant_name": "<string>",
  "merchant_url": "<string>",
  "vault_id": null,
  "approval_url": null,
  "connection_url": null,
  "connection_phrase": null,
  "expires_at": null,
  "error_code": null,
  "next_action": null,
  "purchase_status": "unverified",
  "provider": "link",
  "outcome": null,
  "outcome_amount": null
}
```

```json tab=422
{
  "detail": [
    {
      "loc": [
        "body",
        "amount"
      ],
      "msg": "Invalid input",
      "type": "value_error"
    }
  ]
}
```

## Get payment wallet connection

`GET /payments/connection`

**Query parameters**

| Name | Type | Required | Description |
| - | - | - | - |
| `mode` | string | No | One of `test`, `live`. Default `live`. |

**Response**

| Field | Type | Description |
| - | - | - |
| `id` | string | Null when the caller has never connected a wallet in this mode. |
| `mode` | string | One of `test`, `live`. |
| `status` | string | One of `not_connected`, `creating`, `awaiting_connection`, `connected`, `expired`, `failed`. |
| `connection_url` | string |  |
| `connection_phrase` | string |  |
| `expires_at` | string |  |
| `error_code` | string |  |
| `created_at` | string |  |
| `updated_at` | string |  |

```bash tab=cURL
curl -X GET "https://api.notte.cc/payments/connection" \
  -H "Authorization: Bearer $NOTTE_API_KEY"
```

```python tab=Python
import os
import requests

url = "https://api.notte.cc/payments/connection"
headers = {
    "Authorization": f"Bearer {os.environ['NOTTE_API_KEY']}",
}
response = requests.get(url, headers=headers)
response.raise_for_status()
print(response.text)
```

```typescript tab=TypeScript
const url = "https://api.notte.cc/payments/connection";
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
  "id": null,
  "mode": "test",
  "status": "not_connected",
  "connection_url": null,
  "connection_phrase": null,
  "expires_at": null,
  "error_code": null,
  "created_at": null,
  "updated_at": null
}
```

```json tab=422
{
  "detail": [
    {
      "loc": [
        "query",
        "mode"
      ],
      "msg": "Invalid input",
      "type": "value_error"
    }
  ]
}
```

## Get payment

`GET /payments/{payment_id}`

**Path parameters**

| Name | Type | Required | Description |
| - | - | - | - |
| `payment_id` | string | Yes |  |

**Response**

| Field | Type | Description |
| - | - | - |
| `id` | string |  |
| `session_id` | string |  |
| `status` | string |  |
| `mode` | string |  |
| `amount` | string | Amount in currency units, serialized as an exact decimal string. |
| `currency` | string |  |
| `merchant_name` | string |  |
| `merchant_url` | string |  |
| `vault_id` | string |  |
| `approval_url` | string |  |
| `connection_url` | string |  |
| `connection_phrase` | string |  |
| `expires_at` | string |  |
| `error_code` | string |  |
| `next_action` | object |  |
| `purchase_status` | string | Default `unverified`. |
| `provider` | string | One of `link`, `agentcard`. Default `link`. |
| `outcome` | string | What happened to an Agentcard card once the payment ended: `charged`, `declined` (only declined charges) or `unused` (closed without a charge). Null until known, and for Link. One of `charged`, `declined`, `unused`. |
| `outcome_amount` | string | The amount charged on the card, as an exact decimal string. Null until known. |

```bash tab=cURL
curl -X GET "https://api.notte.cc/payments/$PAYMENT_ID" \
  -H "Authorization: Bearer $NOTTE_API_KEY"
```

```python tab=Python
import os
import requests

url = f"https://api.notte.cc/payments/{os.environ['PAYMENT_ID']}"
headers = {
    "Authorization": f"Bearer {os.environ['NOTTE_API_KEY']}",
}
response = requests.get(url, headers=headers)
response.raise_for_status()
print(response.text)
```

```typescript tab=TypeScript
const url = `https://api.notte.cc/payments/${process.env.PAYMENT_ID}`;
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
  "id": "<string>",
  "session_id": "<string>",
  "status": "<string>",
  "mode": "<string>",
  "amount": "<string>",
  "currency": "<string>",
  "merchant_name": "<string>",
  "merchant_url": "<string>",
  "vault_id": null,
  "approval_url": null,
  "connection_url": null,
  "connection_phrase": null,
  "expires_at": null,
  "error_code": null,
  "next_action": null,
  "purchase_status": "unverified",
  "provider": "link",
  "outcome": null,
  "outcome_amount": null
}
```

```json tab=422
{
  "detail": [
    {
      "loc": [
        "path",
        "payment_id"
      ],
      "msg": "Invalid input",
      "type": "value_error"
    }
  ]
}
```

## List payment requests

`GET /payments`

List payments, newest first.

With an organization API key, owners and admins see every payment of the
organization, members their own. With a personal key, your own payments.
Approval and verification links are returned only on your own payments.

**Query parameters**

| Name | Type | Required | Description |
| - | - | - | - |
| `page` | integer | No | Page number Default `1`. |
| `page_size` | integer | No | Number of items per page Default `20`. |
| `session_id` | string | No | Only payments of this session |
| `status` | string | No | Only payments in this state One of `awaiting_connection`, `creating`, `awaiting_approval`, `requires_action`, `approved`, `provisioning`, `ready`, `declined`, `expired`, `failed`, `closed`. |
| `mode` | string | No | Only test or live payments One of `test`, `live`. |
| `user_id` | string | No | Only payments this user requested. Members see only their own payments. |

**Response**

| Field | Type | Description |
| - | - | - |
| `items` | object[] |  |
| `page` | integer |  |
| `page_size` | integer |  |
| `has_next` | boolean |  |
| `has_previous` | boolean |  |

```bash tab=cURL
curl -X GET "https://api.notte.cc/payments" \
  -H "Authorization: Bearer $NOTTE_API_KEY"
```

```python tab=Python
import os
import requests

url = "https://api.notte.cc/payments"
headers = {
    "Authorization": f"Bearer {os.environ['NOTTE_API_KEY']}",
}
response = requests.get(url, headers=headers)
response.raise_for_status()
print(response.text)
```

```typescript tab=TypeScript
const url = "https://api.notte.cc/payments";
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
      "session_id": "<string>",
      "status": "<string>",
      "mode": "<string>",
      "amount": "<string>",
      "currency": "<string>",
      "merchant_name": "<string>",
      "merchant_url": "<string>",
      "vault_id": null,
      "approval_url": null,
      "connection_url": null,
      "connection_phrase": null,
      "expires_at": null,
      "error_code": null,
      "next_action": null,
      "purchase_status": "unverified",
      "provider": "link",
      "outcome": null,
      "outcome_amount": null,
      "user_id": "<string>",
      "created_at": "2026-01-01T00:00:00Z",
      "updated_at": "2026-01-01T00:00:00Z"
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
