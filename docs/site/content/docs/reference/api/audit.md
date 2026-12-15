---
title: "Audit API"
description: "Read the audit trail of account and workspace changes."
type: reference
reviewed: 2026-12-08
readFirst:
  - reference/api
related:
  - reference/api
  - reference/errors
---
Read the audit trail of account and workspace changes. For the base URL, authentication and pagination, see [Conventions and auth](/docs/reference/api). For error codes, see [Errors](/docs/reference/errors).

## Endpoints

| Method | Path | Description |
| - | - | - |
| GET | `/audit-events` | [List audit events](#list-audit-events) |

## List audit events

`GET /audit-events`

List audit events for the caller's workspace, newest first.

With an organization API key, owners and admins get the whole organization's
audit trail; members only get events about them or performed by them. A
personal API key returns the personal workspace's events. Only approved customer-facing details appear in `metadata`.

**Query parameters**

| Name | Type | Required | Description |
| - | - | - | - |
| `limit` | integer | No | Events per page Default `50`. |
| `cursor` | string | No | `next_cursor` from the previous page |
| `since` | string | No | Only events at or after this time (ISO-8601) |
| `until` | string | No | Only events before this time (ISO-8601) |
| `action` | string | No | Only events with this action, e.g. `created` |
| `entity_type` | string | No | Only events about this kind of resource, e.g. `api_key` |
| `actor_id` | string | No | Only events performed by this user |

**Response**

| Field | Type | Description |
| - | - | - |
| `items` | object[] |  |
| `next_cursor` | string | Opaque cursor for the next (older) page. Null when there are no more events. |
| `has_more` | boolean |  |

```bash tab=cURL
curl -X GET "https://api.notte.cc/audit-events" \
  -H "Authorization: Bearer $NOTTE_API_KEY"
```

```python tab=Python
import os
import requests

url = "https://api.notte.cc/audit-events"
headers = {
    "Authorization": f"Bearer {os.environ['NOTTE_API_KEY']}",
}
response = requests.get(url, headers=headers)
response.raise_for_status()
print(response.text)
```

```typescript tab=TypeScript
const url = "https://api.notte.cc/audit-events";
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
      "id": 1,
      "created_at": "2026-01-01T00:00:00Z",
      "entity_type": "<string>",
      "entity_id": "<string>",
      "action": "<string>",
      "user_id": null,
      "actor_id": null,
      "actor_type": "<string>",
      "actor_email": null,
      "actor_name": null,
      "resource_name": null,
      "source": "<string>",
      "metadata": {},
      "org_id": null
    }
  ],
  "next_cursor": null,
  "has_more": true
}
```

```json tab=422
{
  "detail": [
    {
      "loc": [
        "query",
        "limit"
      ],
      "msg": "Invalid input",
      "type": "value_error"
    }
  ]
}
```
