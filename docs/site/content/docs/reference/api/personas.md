---
title: "Personas API"
description: "Create personas with an email address and phone number, and read their messages."
type: reference
reviewed: 2026-12-08
readFirst:
  - reference/api
related:
  - reference/api
  - logins/personas
  - reference/errors
---
Create personas with an email address and phone number, and read their messages. For the base URL, authentication and pagination, see [Conventions and auth](/docs/reference/api). For error codes, see [Errors](/docs/reference/errors).

## Endpoints

| Method | Path | Description |
| - | - | - |
| GET | `/personas` | [List personas](#list-personas) |
| POST | `/personas/create` | [Create persona](#create-persona) |
| GET | `/personas/{persona_id}` | [Get persona](#get-persona) |
| PATCH | `/personas/{persona_id}` | [Update persona](#update-persona) |
| DELETE | `/personas/{persona_id}` | [Delete persona](#delete-persona) |
| GET | `/personas/{persona_id}/emails` | [List persona emails](#list-persona-emails) |
| GET | `/personas/{persona_id}/sms` | [List persona sms](#list-persona-sms) |

## List personas

`GET /personas`

Retrieves all active personas associated to the user's account.

**Query parameters**

| Name | Type | Required | Description |
| - | - | - | - |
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
curl -X GET "https://api.notte.cc/personas" \
  -H "Authorization: Bearer $NOTTE_API_KEY"
```

```python tab=Python
import os
import requests

url = "https://api.notte.cc/personas"
headers = {
    "Authorization": f"Bearer {os.environ['NOTTE_API_KEY']}",
}
response = requests.get(url, headers=headers)
response.raise_for_status()
print(response.text)
```

```typescript tab=TypeScript
const url = "https://api.notte.cc/personas";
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
      "persona_id": "<string>",
      "status": "<string>",
      "first_name": "<string>",
      "last_name": "<string>",
      "email": "<string>",
      "internal_email": "<string>",
      "vault_id": null,
      "phone_number": null,
      "email_provider": "notte",
      "name": null,
      "created_at": "2026-01-01T00:00:00Z"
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

## Create persona

`POST /personas/create`

Create a new persona, i.e. a digital identity for your agent.
By default, a persona holds a ID (name), email address, and can be attributed a phone number and a secure vault to store credentials.

You can update the `create_vault` parameter and `create_phone_number` parameters to create a persona with a vault and a phone number.
An optional `name` can be provided to label the persona; it can also be changed later via `PATCH /personas/{persona_id}`.

**Request body**

| Name | Type | Required | Description |
| - | - | - | - |
| `create_vault` | boolean | No | Whether to create a vault for the persona Default `false`. |
| `create_phone_number` | boolean | No | Whether to create a phone number for the persona Default `false`. |
| `email_provider` | string | No | One of `notte`, `agentmail`, `resend`. |
| `name` | string | No |  |
| `email_domain` | string | No | Domain of the persona's email address, for the `notte` provider only. Defaults to the standard domain. Any other domain must be one Notte has enabled; other values are refused with the list of allowed domains. |

**Response**

| Field | Type | Description |
| - | - | - |
| `persona_id` | string | ID of the created persona |
| `status` | string | Status of the persona (active, closed) |
| `first_name` | string | First name of the persona |
| `last_name` | string | Last name of the persona |
| `email` | string | Public, human-readable email address of the persona |
| `internal_email` | string | Internal UUID-backed mailbox address of the persona |
| `vault_id` | string | ID of the vault |
| `phone_number` | string | Phone number of the persona (optional) |
| `email_provider` | string | One of `notte`, `agentmail`, `resend`. |
| `name` | string |  |
| `created_at` | string |  |

```bash tab=cURL
curl -X POST "https://api.notte.cc/personas/create" \
  -H "Authorization: Bearer $NOTTE_API_KEY" \
  -H "Content-Type: application/json" \
  -d '{}'
```

```python tab=Python
import os
import requests

url = "https://api.notte.cc/personas/create"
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
const url = "https://api.notte.cc/personas/create";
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
  "persona_id": "<string>",
  "status": "<string>",
  "first_name": "<string>",
  "last_name": "<string>",
  "email": "<string>",
  "internal_email": "<string>",
  "vault_id": null,
  "phone_number": null,
  "email_provider": "notte",
  "name": null,
  "created_at": "2026-01-01T00:00:00Z"
}
```

```json tab=422
{
  "detail": [
    {
      "loc": [
        "body",
        "create_vault"
      ],
      "msg": "Invalid input",
      "type": "value_error"
    }
  ]
}
```

## Get persona

`GET /personas/{persona_id}`

Retrieve a persona data by its <persona_id>.
This is usefull to retrieve the persona's email address, phone number, and vault ID after creation.

**Path parameters**

| Name | Type | Required | Description |
| - | - | - | - |
| `persona_id` | string | Yes |  |

**Response**

| Field | Type | Description |
| - | - | - |
| `persona_id` | string | ID of the created persona |
| `status` | string | Status of the persona (active, closed) |
| `first_name` | string | First name of the persona |
| `last_name` | string | Last name of the persona |
| `email` | string | Public, human-readable email address of the persona |
| `internal_email` | string | Internal UUID-backed mailbox address of the persona |
| `vault_id` | string | ID of the vault |
| `phone_number` | string | Phone number of the persona (optional) |
| `email_provider` | string | One of `notte`, `agentmail`, `resend`. |
| `name` | string |  |
| `created_at` | string |  |

```bash tab=cURL
curl -X GET "https://api.notte.cc/personas/$persona_id" \
-H "Authorization: Bearer $NOTTE_API_KEY" \
-H "Content-Type: application/json"
```

```python tab=Python
from notte_sdk.client import NotteClient

notte = NotteClient()
# retrieve an existing persona or use console.notte.cc/personas to create a new one
persona = notte.Persona("<my-persona-id>")
print(
    f"{persona.info.email=} {persona.info.phone_number=}"
)
```

```typescript tab=TypeScript
import { NotteClient } from "notte-sdk";

const notte = new NotteClient();
// retrieve an existing persona or use console.notte.cc/personas to create a new one
const persona = notte.Persona({ persona_id: "<my-persona-id>" });
const info = await persona.get();
console.log(`email=${info.email} phone_number=${info.phone_number}`);
```

**Example response**

```json tab=200
{
  "persona_id": "<string>",
  "status": "<string>",
  "first_name": "<string>",
  "last_name": "<string>",
  "email": "<string>",
  "internal_email": "<string>",
  "vault_id": null,
  "phone_number": null,
  "email_provider": "notte",
  "name": null,
  "created_at": "2026-01-01T00:00:00Z"
}
```

```json tab=422
{
  "detail": [
    {
      "loc": [
        "path",
        "persona_id"
      ],
      "msg": "Invalid input",
      "type": "value_error"
    }
  ]
}
```

## Update persona

`PATCH /personas/{persona_id}`

Update persona name.

Updates the name of an existing persona. The name must be between 3 and 50 characters
and can only contain letters, numbers, spaces, hyphens, and underscores.

**Path parameters**

| Name | Type | Required | Description |
| - | - | - | - |
| `persona_id` | string | Yes |  |

**Request body**

| Name | Type | Required | Description |
| - | - | - | - |
| `name` | string | Yes |  |

**Response**

| Field | Type | Description |
| - | - | - |
| `persona_id` | string | ID of the created persona |
| `status` | string | Status of the persona (active, closed) |
| `first_name` | string | First name of the persona |
| `last_name` | string | Last name of the persona |
| `email` | string | Public, human-readable email address of the persona |
| `internal_email` | string | Internal UUID-backed mailbox address of the persona |
| `vault_id` | string | ID of the vault |
| `phone_number` | string | Phone number of the persona (optional) |
| `email_provider` | string | One of `notte`, `agentmail`, `resend`. |
| `name` | string |  |
| `created_at` | string |  |

```bash tab=cURL
curl -X PATCH "https://api.notte.cc/personas/$PERSONA_ID" \
  -H "Authorization: Bearer $NOTTE_API_KEY" \
  -H "Content-Type: application/json" \
  -d '{"name": "..."}'
```

```python tab=Python
import os
import requests

url = f"https://api.notte.cc/personas/{os.environ['PERSONA_ID']}"
headers = {
    "Authorization": f"Bearer {os.environ['NOTTE_API_KEY']}",
    "Content-Type": "application/json",
}
body = {'name': '...'}
response = requests.patch(url, headers=headers, json=body)
response.raise_for_status()
print(response.text)
```

```typescript tab=TypeScript
const url = `https://api.notte.cc/personas/${process.env.PERSONA_ID}`;
const response = await fetch(url, {
  method: "PATCH",
  headers: {
    "Authorization": `Bearer ${process.env.NOTTE_API_KEY}`,
    "Content-Type": "application/json",
  },
  body: JSON.stringify({"name": "..."}),
});
if (!response.ok) throw new Error(await response.text());
console.log(await response.text());
```

**Example response**

```json tab=200
{
  "persona_id": "<string>",
  "status": "<string>",
  "first_name": "<string>",
  "last_name": "<string>",
  "email": "<string>",
  "internal_email": "<string>",
  "vault_id": null,
  "phone_number": null,
  "email_provider": "notte",
  "name": null,
  "created_at": "2026-01-01T00:00:00Z"
}
```

```json tab=422
{
  "detail": [
    {
      "loc": [
        "body",
        "name"
      ],
      "msg": "Invalid input",
      "type": "value_error"
    }
  ]
}
```

## Delete persona

`DELETE /personas/{persona_id}`

Delete a persona for the authenticated user.

**Path parameters**

| Name | Type | Required | Description |
| - | - | - | - |
| `persona_id` | string | Yes |  |

**Response**

| Field | Type | Description |
| - | - | - |
| `status` | string | Status of the deletion One of `success`, `failure`. |
| `message` | string | Message of the deletion Default `Persona deleted successfully`. |

```bash tab=cURL
curl -X DELETE "https://api.notte.cc/personas/$PERSONA_ID" \
  -H "Authorization: Bearer $NOTTE_API_KEY"
```

```python tab=Python
import os
import requests

url = f"https://api.notte.cc/personas/{os.environ['PERSONA_ID']}"
headers = {
    "Authorization": f"Bearer {os.environ['NOTTE_API_KEY']}",
}
response = requests.delete(url, headers=headers)
response.raise_for_status()
print(response.text)
```

```typescript tab=TypeScript
const url = `https://api.notte.cc/personas/${process.env.PERSONA_ID}`;
const response = await fetch(url, {
  method: "DELETE",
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
  "status": "success",
  "message": "Persona deleted successfully"
}
```

```json tab=422
{
  "detail": [
    {
      "loc": [
        "path",
        "persona_id"
      ],
      "msg": "Invalid input",
      "type": "value_error"
    }
  ]
}
```

## List persona emails

`GET /personas/{persona_id}/emails`

Lists emails in the persona's inbox.
Emails are sorted by date (newest first) and can be filtered by timedelta and only_unread.

**Path parameters**

| Name | Type | Required | Description |
| - | - | - | - |
| `persona_id` | string | Yes |  |

**Query parameters**

| Name | Type | Required | Description |
| - | - | - | - |
| `limit` | integer | No | Maximum number of emails Default `10`. |
| `timedelta` | string | No | Maximum time since email reception |
| `only_unread` | boolean | No | Whether to only return unread messages Default `false`. |
| `mark_read` | boolean | No | Whether to mark the returned messages as read Default `true`. |

**Response** (array of objects)

| Field | Type | Description |
| - | - | - |
| `subject` | string | Subject of the email |
| `email_id` | string | Email UUID |
| `created_at` | string | Creation date |
| `sender_email` | string | Email address of the sender |
| `sender_name` | string | Name (if available) of the sender |
| `text_content` | string | Raw textual body, can be uncorrelated with html content |
| `html_content` | string | HTML body, can be uncorrelated with raw content |
| `attachments` | object[] | Files attached to the email, with short-lived download URLs |
| `read` | boolean | Whether the email was read before this request |

```bash tab=cURL
curl -X GET "https://api.notte.cc/personas/$persona_id/emails?limit=10&only_unread=true" \
-H "Authorization: Bearer $NOTTE_API_KEY" \
-H "Content-Type: application/json"
```

```python tab=Python
import datetime as dt

from notte_sdk.client import NotteClient

notte = NotteClient()
# retrieve an existing persona or use console.notte.cc/personas to create a new one
persona = notte.Persona("<my-persona-id>")
# read recent emails (received in the past 5 minutes)
recent_emails = persona.emails(
    only_unread=True,
    limit=10,
    timedelta=dt.timedelta(minutes=5),
)
print(f"Recent emails: {recent_emails}")
```

```typescript tab=TypeScript
import { NotteClient } from "notte-sdk";

const notte = new NotteClient();
// retrieve an existing persona or use console.notte.cc/personas to create a new one
const persona = notte.Persona({ persona_id: "<my-persona-id>" });
// read recent emails (received in the past 5 minutes)
const recentEmails = await persona.emails({
  only_unread: true,
  limit: 10,
  timedelta: "5m",
});
console.log("Recent emails:", recentEmails);
```

**Example response**

```json tab=200
[
  {
    "subject": "<string>",
    "email_id": "<string>",
    "created_at": "2026-01-01T00:00:00Z",
    "sender_email": null,
    "sender_name": null,
    "text_content": null,
    "html_content": null,
    "attachments": [
      {
        "filename": "<string>",
        "content_type": "<string>",
        "size_bytes": 1,
        "download_url": "<string>"
      }
    ],
    "read": true
  }
]
```

```json tab=422
{
  "detail": [
    {
      "loc": [
        "path",
        "persona_id"
      ],
      "msg": "Invalid input",
      "type": "value_error"
    }
  ]
}
```

## List persona sms

`GET /personas/{persona_id}/sms`

Lists SMS Messages in the persona's inbox.
Messages are sorted by date (newest first) and can be filtered by timedelta and only_unread.

Note: this endpoint is not available for personas without a phone number.

**Path parameters**

| Name | Type | Required | Description |
| - | - | - | - |
| `persona_id` | string | Yes |  |

**Query parameters**

| Name | Type | Required | Description |
| - | - | - | - |
| `limit` | integer | No | Maximum number of emails Default `10`. |
| `timedelta` | string | No | Maximum time since email reception |
| `only_unread` | boolean | No | Whether to only return unread messages Default `false`. |
| `mark_read` | boolean | No | Whether to mark the returned messages as read Default `true`. |

**Response** (array of objects)

| Field | Type | Description |
| - | - | - |
| `body` | string | SMS message body |
| `sms_id` | string | SMS UUID |
| `created_at` | string | Creation date |
| `sender` | string | SMS sender phone number |
| `read` | boolean | Whether the message was read before this request |

```bash tab=cURL
curl -X GET "https://api.notte.cc/personas/$persona_id/sms?limit=10&only_unread=true" \
-H "Authorization: Bearer $NOTTE_API_KEY" \
-H "Content-Type: application/json"
```

```python tab=Python
import datetime as dt

from notte_sdk.client import NotteClient

notte = NotteClient()
# retrieve an existing persona or use console.notte.cc/personas to create a new one
persona = notte.Persona("<my-persona-id>")
# read recent sms (received in the past 5 minutes)
recent_sms = persona.sms(
    only_unread=True,
    limit=10,
    timedelta=dt.timedelta(minutes=5),
)
print(f"Recent sms: {recent_sms}")
```

```typescript tab=TypeScript
import { NotteClient } from "notte-sdk";

const notte = new NotteClient();
// retrieve an existing persona or use console.notte.cc/personas to create a new one
const persona = notte.Persona({ persona_id: "<my-persona-id>" });
// read recent sms (received in the past 5 minutes)
const recentSms = await persona.sms({
  only_unread: true,
  limit: 10,
  timedelta: "5m",
});
console.log("Recent sms:", recentSms);
```

**Example response**

```json tab=200
[
  {
    "body": "<string>",
    "sms_id": "<string>",
    "created_at": "2026-01-01T00:00:00Z",
    "sender": null,
    "read": true
  }
]
```

```json tab=422
{
  "detail": [
    {
      "loc": [
        "path",
        "persona_id"
      ],
      "msg": "Invalid input",
      "type": "value_error"
    }
  ]
}
```
