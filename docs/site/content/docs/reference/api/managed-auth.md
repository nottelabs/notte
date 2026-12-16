---
title: "Managed auth API"
description: "Create connect links and manage connections that keep users signed in to third-party sites."
type: reference
reviewed: 2026-12-08
readFirst:
  - reference/api
related:
  - reference/api
  - logins/managed-auth
  - reference/errors
---
Create connect links and manage connections that keep users signed in to third-party sites. For the base URL, authentication and pagination, see [Conventions and auth](/docs/reference/api). For error codes, see [Errors](/docs/reference/errors).

## Endpoints

| Method | Path | Description |
| - | - | - |
| POST | `/managed-auth/connect-links` | [Create managed auth connect link](#create-managed-auth-connect-link) |
| POST | `/managed-auth/connect-links/context` | [Connect link context](#connect-link-context) |
| POST | `/managed-auth/connect-links/mailboxes` | [Connect link mailboxes](#connect-link-mailboxes) |
| POST | `/managed-auth/connect-links/mailboxes/connect` | [Connect link mailbox connect](#connect-link-mailbox-connect) |
| POST | `/managed-auth/connect-links/mailboxes/sync` | [Connect link mailbox sync](#connect-link-mailbox-sync) |
| POST | `/managed-auth/connect-links/submit` | [Connect link submit](#connect-link-submit) |
| GET | `/managed-auth/connect-links/status` | [Connect link status](#connect-link-status) |

## Create managed auth connect link

`POST /managed-auth/connect-links`

**Request body**

| Name | Type | Required | Description |
| - | - | - | - |
| `template_id` | string | Yes | Connector this link collects credentials for. |
| `label` | string | Yes | Name the resulting connection is created with. |
| `external_user_id` | string | No | Your own identifier for the end user. Echoed back on the completion webhook. |
| `two_fa_method` | string | No | Second factor this connection will use. Required when the connector supports more than one, because the choice decides whether a mailbox is needed. One of `email`, `sms`, `totp`. |
| `mailbox_id` | string | No | Mailbox to read email 2FA codes from. Required when the resolved method is email. |
| `success_redirect_uri` | string | No | Where the end user is sent once the account is connected. |
| `error_redirect_uri` | string | No | Where the end user is sent when the connection cannot be completed. |
| `webhook_url` | string | No | Receives the signed completion callback. See the connect-link webhook docs. |
| `ttl_seconds` | integer | No | How long the link stays usable. Default `900`. |
| `schedule` | boolean | No | Whether the resulting connection re-authenticates on a schedule. Default `true`. |

**Response**

| Field | Type | Description |
| - | - | - |
| `connect_link_id` | string |  |
| `connect_url` | string | Send your end user here. |
| `token` | string | Returned once and never again - only its hash is stored. |
| `expires_at` | string |  |
| `webhook_signing_secret` | string | Workspace secret to verify the completion webhook with. Present only when a webhook_url was supplied. Stable across links, so it is safe to store once. |

```bash tab=cURL
curl -X POST "https://api.notte.cc/managed-auth/connect-links" \
-H "Authorization: Bearer $NOTTE_API_KEY" \
-H "Content-Type: application/json" \
-d '{
"template_id": "template_id",
"label": "Acme user Airbnb account",
"external_user_id": "your-user-42",
"success_redirect_uri": "https://acme.example.com/settings?connected=1",
"error_redirect_uri": "https://acme.example.com/settings?connected=0",
"webhook_url": "https://acme.example.com/hooks/notte",
"ttl_seconds": 900
}'
```

```python tab=Python
import os
import requests

url = "https://api.notte.cc/managed-auth/connect-links"
headers = {
    "Authorization": f"Bearer {os.environ['NOTTE_API_KEY']}",
    "Content-Type": "application/json",
}
body = {'template_id': '...', 'label': '...'}
response = requests.post(url, headers=headers, json=body)
response.raise_for_status()
print(response.text)
```

```typescript tab=TypeScript
const url = "https://api.notte.cc/managed-auth/connect-links";
const response = await fetch(url, {
  method: "POST",
  headers: {
    "Authorization": `Bearer ${process.env.NOTTE_API_KEY}`,
    "Content-Type": "application/json",
  },
  body: JSON.stringify({"template_id": "...", "label": "..."}),
});
if (!response.ok) throw new Error(await response.text());
console.log(await response.text());
```

**Example response**

```json tab=201
{
  "connect_link_id": "<string>",
  "connect_url": "<string>",
  "token": "<string>",
  "expires_at": "2026-01-01T00:00:00Z",
  "webhook_signing_secret": null
}
```

```json tab=422
{
  "detail": [
    {
      "loc": [
        "body",
        "template_id"
      ],
      "msg": "Invalid input",
      "type": "value_error"
    }
  ]
}
```

## Connect link context

`POST /managed-auth/connect-links/context`

**Headers**

| Name | Type | Required | Description |
| - | - | - | - |
| `X-Notte-Connect-Token` | string | Yes | The connect token from the link URL. |

**Response**

| Field | Type | Description |
| - | - | - |
| `service_name` | string |  |
| `domain` | string |  |
| `logo_color` | string |  |
| `status` | string | One of `pending`, `submitted`, `completed`, `failed`, `expired`. |
| `requires_totp_secret` | boolean | Whether the form must collect a TOTP seed. |
| `requires_mailbox` | boolean | Whether the connector reads its second factor from email, so the page must ask which inbox the code will arrive in. |
| `attempts_remaining` | integer |  |
| `expires_at` | string |  |

```bash tab=cURL
curl -X POST "https://api.notte.cc/managed-auth/connect-links/context" \
  -H "X-Notte-Connect-Token: $X_NOTTE_CONNECT_TOKEN"
```

```python tab=Python
import os
import requests

url = "https://api.notte.cc/managed-auth/connect-links/context"
headers = {
    "X-Notte-Connect-Token": f"{os.environ['X_NOTTE_CONNECT_TOKEN']}",
}
response = requests.post(url, headers=headers)
response.raise_for_status()
print(response.text)
```

```typescript tab=TypeScript
const url = "https://api.notte.cc/managed-auth/connect-links/context";
const response = await fetch(url, {
  method: "POST",
  headers: {
    "X-Notte-Connect-Token": `${process.env.X_NOTTE_CONNECT_TOKEN}`,
  },
});
if (!response.ok) throw new Error(await response.text());
console.log(await response.text());
```

**Example response**

```json tab=200
{
  "service_name": "<string>",
  "domain": "<string>",
  "logo_color": "<string>",
  "status": "pending",
  "requires_totp_secret": true,
  "requires_mailbox": true,
  "attempts_remaining": 1,
  "expires_at": "2026-01-01T00:00:00Z"
}
```

```json tab=422
{
  "detail": [
    {
      "loc": [
        "header",
        "X-Notte-Connect-Token"
      ],
      "msg": "Invalid input",
      "type": "value_error"
    }
  ]
}
```

## Connect link mailboxes

`POST /managed-auth/connect-links/mailboxes`

**Headers**

| Name | Type | Required | Description |
| - | - | - | - |
| `X-Notte-Connect-Token` | string | Yes | The connect token from the link URL. |

**Response** (array of objects)

| Field | Type | Description |
| - | - | - |
| `id` | string |  |
| `email_address` | string |  |
| `provider` | string |  |
| `healthy` | boolean |  |

```bash tab=cURL
curl -X POST "https://api.notte.cc/managed-auth/connect-links/mailboxes" \
  -H "X-Notte-Connect-Token: $X_NOTTE_CONNECT_TOKEN"
```

```python tab=Python
import os
import requests

url = "https://api.notte.cc/managed-auth/connect-links/mailboxes"
headers = {
    "X-Notte-Connect-Token": f"{os.environ['X_NOTTE_CONNECT_TOKEN']}",
}
response = requests.post(url, headers=headers)
response.raise_for_status()
print(response.text)
```

```typescript tab=TypeScript
const url = "https://api.notte.cc/managed-auth/connect-links/mailboxes";
const response = await fetch(url, {
  method: "POST",
  headers: {
    "X-Notte-Connect-Token": `${process.env.X_NOTTE_CONNECT_TOKEN}`,
  },
});
if (!response.ok) throw new Error(await response.text());
console.log(await response.text());
```

**Example response**

```json tab=200
[
  {
    "id": "<string>",
    "email_address": "<string>",
    "provider": "<string>",
    "healthy": true
  }
]
```

```json tab=422
{
  "detail": [
    {
      "loc": [
        "header",
        "X-Notte-Connect-Token"
      ],
      "msg": "Invalid input",
      "type": "value_error"
    }
  ]
}
```

## Connect link mailbox connect

`POST /managed-auth/connect-links/mailboxes/connect`

**Headers**

| Name | Type | Required | Description |
| - | - | - | - |
| `X-Notte-Connect-Token` | string | Yes | The connect token from the link URL. |

**Request body**

| Name | Type | Required | Description |
| - | - | - | - |
| `provider` | string | No | One of `gmail`, `outlook`. Default `gmail`. |

**Response**

| Field | Type | Description |
| - | - | - |
| `connect_link_url` | string |  |
| `mailbox_id` | string |  |

```bash tab=cURL
curl -X POST "https://api.notte.cc/managed-auth/connect-links/mailboxes/connect" \
  -H "X-Notte-Connect-Token: $X_NOTTE_CONNECT_TOKEN" \
  -H "Content-Type: application/json" \
  -d '{}'
```

```python tab=Python
import os
import requests

url = "https://api.notte.cc/managed-auth/connect-links/mailboxes/connect"
headers = {
    "X-Notte-Connect-Token": f"{os.environ['X_NOTTE_CONNECT_TOKEN']}",
    "Content-Type": "application/json",
}
body = {}
response = requests.post(url, headers=headers, json=body)
response.raise_for_status()
print(response.text)
```

```typescript tab=TypeScript
const url = "https://api.notte.cc/managed-auth/connect-links/mailboxes/connect";
const response = await fetch(url, {
  method: "POST",
  headers: {
    "X-Notte-Connect-Token": `${process.env.X_NOTTE_CONNECT_TOKEN}`,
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
  "connect_link_url": "<string>",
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

## Connect link mailbox sync

`POST /managed-auth/connect-links/mailboxes/sync`

**Headers**

| Name | Type | Required | Description |
| - | - | - | - |
| `X-Notte-Connect-Token` | string | Yes | The connect token from the link URL. |

**Request body**

| Name | Type | Required | Description |
| - | - | - | - |
| `mailbox_id` | string | Yes |  |
| `provider` | string | No | One of `gmail`, `outlook`. Default `gmail`. |

**Response** (array of objects)

| Field | Type | Description |
| - | - | - |
| `id` | string |  |
| `email_address` | string |  |
| `provider` | string |  |
| `healthy` | boolean |  |

```bash tab=cURL
curl -X POST "https://api.notte.cc/managed-auth/connect-links/mailboxes/sync" \
  -H "X-Notte-Connect-Token: $X_NOTTE_CONNECT_TOKEN" \
  -H "Content-Type: application/json" \
  -d '{"mailbox_id": "..."}'
```

```python tab=Python
import os
import requests

url = "https://api.notte.cc/managed-auth/connect-links/mailboxes/sync"
headers = {
    "X-Notte-Connect-Token": f"{os.environ['X_NOTTE_CONNECT_TOKEN']}",
    "Content-Type": "application/json",
}
body = {'mailbox_id': '...'}
response = requests.post(url, headers=headers, json=body)
response.raise_for_status()
print(response.text)
```

```typescript tab=TypeScript
const url = "https://api.notte.cc/managed-auth/connect-links/mailboxes/sync";
const response = await fetch(url, {
  method: "POST",
  headers: {
    "X-Notte-Connect-Token": `${process.env.X_NOTTE_CONNECT_TOKEN}`,
    "Content-Type": "application/json",
  },
  body: JSON.stringify({"mailbox_id": "..."}),
});
if (!response.ok) throw new Error(await response.text());
console.log(await response.text());
```

**Example response**

```json tab=200
[
  {
    "id": "<string>",
    "email_address": "<string>",
    "provider": "<string>",
    "healthy": true
  }
]
```

```json tab=422
{
  "detail": [
    {
      "loc": [
        "body",
        "mailbox_id"
      ],
      "msg": "Invalid input",
      "type": "value_error"
    }
  ]
}
```

## Connect link submit

`POST /managed-auth/connect-links/submit`

**Headers**

| Name | Type | Required | Description |
| - | - | - | - |
| `X-Notte-Connect-Token` | string | Yes | The connect token from the link URL. |

**Request body**

| Name | Type | Required | Description |
| - | - | - | - |
| `credentials` | object | Yes |  |
| `mailbox_id` | string | No | Inbox the second-factor code will arrive in. Required when the connector reads its code from email and the link did not already name one. |

**Response**

| Field | Type | Description |
| - | - | - |
| `status` | string | One of `pending`, `submitted`, `completed`, `failed`, `expired`. |
| `connection_status` | string |  |
| `failure_code` | string | One of `invalid_credentials`, `mfa_required`, `mfa_invalid`, `account_locked`, `captcha`, `site_changed`, `transient`, `unknown`. |
| `message` | string |  |
| `attempts_remaining` | integer |  |
| `success_redirect_uri` | string |  |
| `error_redirect_uri` | string |  |
| `step` | string | One of `starting`, `signing_in`, `retrying`, `confirming`, `saving`. |
| `login_attempt` | integer |  |
| `max_login_attempts` | integer |  |
| `started_at` | string |  |
| `expected_seconds` | integer |  |

```bash tab=cURL
curl -X POST "https://api.notte.cc/managed-auth/connect-links/submit" \
  -H "X-Notte-Connect-Token: $X_NOTTE_CONNECT_TOKEN" \
  -H "Content-Type: application/json" \
  -d '{"credentials": {"password": "..."}}'
```

```python tab=Python
import os
import requests

url = "https://api.notte.cc/managed-auth/connect-links/submit"
headers = {
    "X-Notte-Connect-Token": f"{os.environ['X_NOTTE_CONNECT_TOKEN']}",
    "Content-Type": "application/json",
}
body = {'credentials': {'password': '...'}}
response = requests.post(url, headers=headers, json=body)
response.raise_for_status()
print(response.text)
```

```typescript tab=TypeScript
const url = "https://api.notte.cc/managed-auth/connect-links/submit";
const response = await fetch(url, {
  method: "POST",
  headers: {
    "X-Notte-Connect-Token": `${process.env.X_NOTTE_CONNECT_TOKEN}`,
    "Content-Type": "application/json",
  },
  body: JSON.stringify({"credentials": {"password": "..."}}),
});
if (!response.ok) throw new Error(await response.text());
console.log(await response.text());
```

**Example response**

```json tab=202
{
  "status": "pending",
  "connection_status": null,
  "failure_code": null,
  "message": null,
  "attempts_remaining": 1,
  "success_redirect_uri": null,
  "error_redirect_uri": null,
  "step": null,
  "login_attempt": null,
  "max_login_attempts": null,
  "started_at": null,
  "expected_seconds": null
}
```

```json tab=422
{
  "detail": [
    {
      "loc": [
        "body",
        "credentials"
      ],
      "msg": "Invalid input",
      "type": "value_error"
    }
  ]
}
```

## Connect link status

`GET /managed-auth/connect-links/status`

**Headers**

| Name | Type | Required | Description |
| - | - | - | - |
| `X-Notte-Connect-Token` | string | Yes | The connect token from the link URL. |

**Response**

| Field | Type | Description |
| - | - | - |
| `status` | string | One of `pending`, `submitted`, `completed`, `failed`, `expired`. |
| `connection_status` | string |  |
| `failure_code` | string | One of `invalid_credentials`, `mfa_required`, `mfa_invalid`, `account_locked`, `captcha`, `site_changed`, `transient`, `unknown`. |
| `message` | string |  |
| `attempts_remaining` | integer |  |
| `success_redirect_uri` | string |  |
| `error_redirect_uri` | string |  |
| `step` | string | One of `starting`, `signing_in`, `retrying`, `confirming`, `saving`. |
| `login_attempt` | integer |  |
| `max_login_attempts` | integer |  |
| `started_at` | string |  |
| `expected_seconds` | integer |  |

```bash tab=cURL
curl -X GET "https://api.notte.cc/managed-auth/connect-links/status" \
  -H "X-Notte-Connect-Token: $X_NOTTE_CONNECT_TOKEN"
```

```python tab=Python
import os
import requests

url = "https://api.notte.cc/managed-auth/connect-links/status"
headers = {
    "X-Notte-Connect-Token": f"{os.environ['X_NOTTE_CONNECT_TOKEN']}",
}
response = requests.get(url, headers=headers)
response.raise_for_status()
print(response.text)
```

```typescript tab=TypeScript
const url = "https://api.notte.cc/managed-auth/connect-links/status";
const response = await fetch(url, {
  method: "GET",
  headers: {
    "X-Notte-Connect-Token": `${process.env.X_NOTTE_CONNECT_TOKEN}`,
  },
});
if (!response.ok) throw new Error(await response.text());
console.log(await response.text());
```

**Example response**

```json tab=200
{
  "status": "pending",
  "connection_status": null,
  "failure_code": null,
  "message": null,
  "attempts_remaining": 1,
  "success_redirect_uri": null,
  "error_redirect_uri": null,
  "step": null,
  "login_attempt": null,
  "max_login_attempts": null,
  "started_at": null,
  "expected_seconds": null
}
```

```json tab=422
{
  "detail": [
    {
      "loc": [
        "header",
        "X-Notte-Connect-Token"
      ],
      "msg": "Invalid input",
      "type": "value_error"
    }
  ]
}
```
