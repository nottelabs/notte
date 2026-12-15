---
title: "Mailboxes API"
description: "Connect mailboxes and read their messages."
type: reference
reviewed: 2026-12-08
readFirst:
  - reference/api
related:
  - reference/api
  - reference/errors
---
Connect mailboxes and read their messages. For the base URL, authentication and pagination, see [Conventions and auth](/docs/reference/api). For error codes, see [Errors](/docs/reference/errors).

## Endpoints

| Method | Path | Description |
| - | - | - |
| GET | `/mailboxes` | [List mailboxs](#list-mailboxs) |
| POST | `/mailboxes/connect-token` | [Mailbox connect token](#mailbox-connect-token) |
| POST | `/mailboxes/sync` | [Mailbox sync](#mailbox-sync) |
| GET | `/mailboxes/{mailbox_id}` | [Get mailbox](#get-mailbox) |
| PATCH | `/mailboxes/{mailbox_id}` | [Update mailbox](#update-mailbox) |
| DELETE | `/mailboxes/{mailbox_id}` | [Delete mailbox](#delete-mailbox) |

## List mailboxs

`GET /mailboxes`

**Response**

| Field | Type | Description |
| - | - | - |
| `items` | object[] |  |

```bash tab=cURL
curl -X GET "https://api.notte.cc/mailboxes" \
  -H "Authorization: Bearer $NOTTE_API_KEY"
```

```python tab=Python
import os
import requests

url = "https://api.notte.cc/mailboxes"
headers = {
    "Authorization": f"Bearer {os.environ['NOTTE_API_KEY']}",
}
response = requests.get(url, headers=headers)
response.raise_for_status()
print(response.text)
```

```typescript tab=TypeScript
const url = "https://api.notte.cc/mailboxes";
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
      "provider": "gmail",
      "email_address": "<string>",
      "healthy": true,
      "authorized_scopes": [
        "<string>"
      ],
      "allow_all_senders": true,
      "allowed_sender_domains": [
        "<string>"
      ],
      "created_at": null,
      "updated_at": null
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

## Mailbox connect token

`POST /mailboxes/connect-token`

**Request body**

| Name | Type | Required | Description |
| - | - | - | - |
| `provider` | string | No | One of `gmail`, `microsoft_outlook`. Default `gmail`. |
| `success_redirect_uri` | string | Yes |  |
| `error_redirect_uri` | string | Yes |  |
| `allowed_origin` | string | Yes |  |
| `mailbox_id` | string | No |  |

**Response**

| Field | Type | Description |
| - | - | - |
| `connect_link_url` | string |  |
| `expires_at` | string |  |
| `mailbox_id` | string |  |

```bash tab=cURL
curl -X POST "https://api.notte.cc/mailboxes/connect-token" \
  -H "Authorization: Bearer $NOTTE_API_KEY" \
  -H "Content-Type: application/json" \
  -d '{"success_redirect_uri": "...", "error_redirect_uri": "...", "allowed_origin": "..."}'
```

```python tab=Python
import os
import requests

url = "https://api.notte.cc/mailboxes/connect-token"
headers = {
    "Authorization": f"Bearer {os.environ['NOTTE_API_KEY']}",
    "Content-Type": "application/json",
}
body = {'success_redirect_uri': '...', 'error_redirect_uri': '...', 'allowed_origin': '...'}
response = requests.post(url, headers=headers, json=body)
response.raise_for_status()
print(response.text)
```

```typescript tab=TypeScript
const url = "https://api.notte.cc/mailboxes/connect-token";
const response = await fetch(url, {
  method: "POST",
  headers: {
    "Authorization": `Bearer ${process.env.NOTTE_API_KEY}`,
    "Content-Type": "application/json",
  },
  body: JSON.stringify({"success_redirect_uri": "...", "error_redirect_uri": "...", "allowed_origin": "..."}),
});
if (!response.ok) throw new Error(await response.text());
console.log(await response.text());
```

**Example response**

```json tab=200
{
  "connect_link_url": "<string>",
  "expires_at": null,
  "mailbox_id": "<string>"
}
```

```json tab=422
{
  "detail": [
    {
      "loc": [
        "body",
        "provider"
      ],
      "msg": "Invalid input",
      "type": "value_error"
    }
  ]
}
```

## Mailbox sync

`POST /mailboxes/sync`

**Request body**

| Name | Type | Required | Description |
| - | - | - | - |
| `mailbox_id` | string | No |  |
| `provider` | string | No | One of `gmail`, `microsoft_outlook`. |

**Response**

| Field | Type | Description |
| - | - | - |
| `items` | object[] |  |

```bash tab=cURL
curl -X POST "https://api.notte.cc/mailboxes/sync" \
  -H "Authorization: Bearer $NOTTE_API_KEY" \
  -H "Content-Type: application/json" \
  -d '{}'
```

```python tab=Python
import os
import requests

url = "https://api.notte.cc/mailboxes/sync"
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
const url = "https://api.notte.cc/mailboxes/sync";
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
  "items": [
    {
      "id": "<string>",
      "provider": "gmail",
      "email_address": "<string>",
      "healthy": true,
      "authorized_scopes": [
        "<string>"
      ],
      "allow_all_senders": true,
      "allowed_sender_domains": [
        "<string>"
      ],
      "created_at": null,
      "updated_at": null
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

## Get mailbox

`GET /mailboxes/{mailbox_id}`

**Path parameters**

| Name | Type | Required | Description |
| - | - | - | - |
| `mailbox_id` | string | Yes |  |

**Response**

| Field | Type | Description |
| - | - | - |
| `id` | string |  |
| `provider` | string | One of `gmail`, `microsoft_outlook`. Default `gmail`. |
| `email_address` | string |  |
| `healthy` | boolean | Default `true`. |
| `authorized_scopes` | string[] |  |
| `allow_all_senders` | boolean | Default `true`. |
| `allowed_sender_domains` | string[] |  |
| `created_at` | string |  |
| `updated_at` | string |  |

```bash tab=cURL
curl -X GET "https://api.notte.cc/mailboxes/$MAILBOX_ID" \
  -H "Authorization: Bearer $NOTTE_API_KEY"
```

```python tab=Python
import os
import requests

url = f"https://api.notte.cc/mailboxes/{os.environ['MAILBOX_ID']}"
headers = {
    "Authorization": f"Bearer {os.environ['NOTTE_API_KEY']}",
}
response = requests.get(url, headers=headers)
response.raise_for_status()
print(response.text)
```

```typescript tab=TypeScript
const url = `https://api.notte.cc/mailboxes/${process.env.MAILBOX_ID}`;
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
  "provider": "gmail",
  "email_address": "<string>",
  "healthy": true,
  "authorized_scopes": [
    "<string>"
  ],
  "allow_all_senders": true,
  "allowed_sender_domains": [
    "<string>"
  ],
  "created_at": null,
  "updated_at": null
}
```

```json tab=422
{
  "detail": [
    {
      "loc": [
        "path",
        "mailbox_id"
      ],
      "msg": "Invalid input",
      "type": "value_error"
    }
  ]
}
```

## Update mailbox

`PATCH /mailboxes/{mailbox_id}`

**Path parameters**

| Name | Type | Required | Description |
| - | - | - | - |
| `mailbox_id` | string | Yes |  |

**Request body**

| Name | Type | Required | Description |
| - | - | - | - |
| `allow_all_senders` | boolean | Yes |  |
| `allowed_sender_domains` | string[] | No |  |

**Response**

| Field | Type | Description |
| - | - | - |
| `id` | string |  |
| `provider` | string | One of `gmail`, `microsoft_outlook`. Default `gmail`. |
| `email_address` | string |  |
| `healthy` | boolean | Default `true`. |
| `authorized_scopes` | string[] |  |
| `allow_all_senders` | boolean | Default `true`. |
| `allowed_sender_domains` | string[] |  |
| `created_at` | string |  |
| `updated_at` | string |  |

```bash tab=cURL
curl -X PATCH "https://api.notte.cc/mailboxes/$MAILBOX_ID" \
  -H "Authorization: Bearer $NOTTE_API_KEY" \
  -H "Content-Type: application/json" \
  -d '{"allow_all_senders": true}'
```

```python tab=Python
import os
import requests

url = f"https://api.notte.cc/mailboxes/{os.environ['MAILBOX_ID']}"
headers = {
    "Authorization": f"Bearer {os.environ['NOTTE_API_KEY']}",
    "Content-Type": "application/json",
}
body = {'allow_all_senders': True}
response = requests.patch(url, headers=headers, json=body)
response.raise_for_status()
print(response.text)
```

```typescript tab=TypeScript
const url = `https://api.notte.cc/mailboxes/${process.env.MAILBOX_ID}`;
const response = await fetch(url, {
  method: "PATCH",
  headers: {
    "Authorization": `Bearer ${process.env.NOTTE_API_KEY}`,
    "Content-Type": "application/json",
  },
  body: JSON.stringify({"allow_all_senders": true}),
});
if (!response.ok) throw new Error(await response.text());
console.log(await response.text());
```

**Example response**

```json tab=200
{
  "id": "<string>",
  "provider": "gmail",
  "email_address": "<string>",
  "healthy": true,
  "authorized_scopes": [
    "<string>"
  ],
  "allow_all_senders": true,
  "allowed_sender_domains": [
    "<string>"
  ],
  "created_at": null,
  "updated_at": null
}
```

```json tab=422
{
  "detail": [
    {
      "loc": [
        "body",
        "allow_all_senders"
      ],
      "msg": "Invalid input",
      "type": "value_error"
    }
  ]
}
```

## Delete mailbox

`DELETE /mailboxes/{mailbox_id}`

**Path parameters**

| Name | Type | Required | Description |
| - | - | - | - |
| `mailbox_id` | string | Yes |  |

```bash tab=cURL
curl -X DELETE "https://api.notte.cc/mailboxes/$MAILBOX_ID" \
  -H "Authorization: Bearer $NOTTE_API_KEY"
```

```python tab=Python
import os
import requests

url = f"https://api.notte.cc/mailboxes/{os.environ['MAILBOX_ID']}"
headers = {
    "Authorization": f"Bearer {os.environ['NOTTE_API_KEY']}",
}
response = requests.delete(url, headers=headers)
response.raise_for_status()
print(response.status_code)
```

```typescript tab=TypeScript
const url = `https://api.notte.cc/mailboxes/${process.env.MAILBOX_ID}`;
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
        "mailbox_id"
      ],
      "msg": "Invalid input",
      "type": "value_error"
    }
  ]
}
```
