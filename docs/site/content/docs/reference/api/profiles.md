---
title: "Profiles API"
description: "Create, list, update and delete browser profiles that keep a browser's state between sessions."
type: reference
reviewed: 2026-12-08
readFirst:
  - reference/api
related:
  - reference/api
  - logins/profiles
  - reference/errors
---
Create, list, update and delete browser profiles that keep a browser's state between sessions. For the base URL, authentication and pagination, see [Conventions and auth](/docs/reference/api). For error codes, see [Errors](/docs/reference/errors).

## Endpoints

| Method | Path | Description |
| - | - | - |
| GET | `/profiles` | [List profiles](#list-profiles) |
| POST | `/profiles/create` | [Create profile](#create-profile) |
| GET | `/profiles/{profile_id}` | [Get profile](#get-profile) |
| DELETE | `/profiles/{profile_id}` | [Delete profile](#delete-profile) |
| GET | `/profiles/{profile_id}/cookies` | [Get profile cookies](#get-profile-cookies) |
| POST | `/profiles/{profile_id}/cookies` | [Set profile cookies](#set-profile-cookies) |
| POST | `/profiles/{profile_id}/duplicate` | [Duplicate profile](#duplicate-profile) |
| GET | `/profiles/{profile_id}/session-config` | [Get profile session config](#get-profile-session-config) |
| PUT | `/profiles/{profile_id}/session-config` | [Set profile session config](#set-profile-session-config) |
| DELETE | `/profiles/{profile_id}/session-config` | [Delete profile session config](#delete-profile-session-config) |
| POST | `/profiles/{profile_id}/state` | [Set profile state](#set-profile-state) |

## List profiles

`GET /profiles`

List all profiles for the authenticated user.

Supports pagination and filtering by name.

**Query parameters**

| Name | Type | Required | Description |
| - | - | - | - |
| `page` | integer | No | Page number Default `1`. |
| `page_size` | integer | No | Number of items per page Default `10`. |
| `name` | string | No | Filter profiles by name |
| `only_active` | boolean | No | Whether to only return active profiles Default `true`. |
| `only_current_token` | boolean | No | Whether to only return profiles for the current token (apikey) Default `false`. |

**Response**

| Field | Type | Description |
| - | - | - |
| `items` | object[] |  |
| `page` | integer |  |
| `page_size` | integer |  |
| `has_next` | boolean |  |
| `has_previous` | boolean |  |

```bash tab=cURL
curl -X GET "https://api.notte.cc/profiles?page=1&page_size=10" \
-H "Authorization: Bearer $NOTTE_API_KEY" \
-H "Content-Type: application/json"
```

```python tab=Python
from notte_sdk import NotteClient

notte = NotteClient()
# List all profiles with pagination
profiles = notte.profiles.list(page=1, page_size=10)
for profile in profiles:
    print(f"Profile: {profile.profile_id}, name: {profile.name}")
```

```typescript tab=TypeScript
const url = "https://api.notte.cc/profiles";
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
      "profile_id": "<string>",
      "name": null,
      "created_at": "2026-01-01T00:00:00Z",
      "updated_at": "2026-01-01T00:00:00Z",
      "persisted_domains": [
        "<string>"
      ],
      "session_config": null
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

## Create profile

`POST /profiles/create`

Create a new browser profile.

Browser profiles allow you to persist browser state (cookies, localStorage, sessionStorage)
across multiple sessions.

**Request body**

| Name | Type | Required | Description |
| - | - | - | - |
| `name` | string | No | Name of the profile |

**Response**

| Field | Type | Description |
| - | - | - |
| `profile_id` | string | Profile ID (format: `notte-profile-{16 hex chars}`) |
| `name` | string | Profile name |
| `created_at` | string | Profile creation timestamp |
| `updated_at` | string | Profile last update timestamp |
| `persisted_domains` | string[] |  |
| `session_config` | object | The session settings saved on the profile, which a session started with it applies by default, or null when none are saved. |

```bash tab=cURL
curl -X POST "https://api.notte.cc/profiles/create" \
-H "Authorization: Bearer $NOTTE_API_KEY" \
-H "Content-Type: application/json" \
-d '{
"name": "my-profile"
}'
```

```python tab=Python
from notte_sdk import NotteClient

notte = NotteClient()
# Create a new browser profile with a name
profile = notte.profiles.create(name="my-profile")
print(f"Created profile: {profile.profile_id}")
# Cleanup
_ = notte.profiles.delete(profile.profile_id)
```

```typescript tab=TypeScript
const url = "https://api.notte.cc/profiles/create";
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
  "profile_id": "<string>",
  "name": null,
  "created_at": "2026-01-01T00:00:00Z",
  "updated_at": "2026-01-01T00:00:00Z",
  "persisted_domains": [
    "<string>"
  ],
  "session_config": null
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

## Get profile

`GET /profiles/{profile_id}`

Get a profile by ID.

Retrieve profile metadata including creation and update timestamps.
Users can only access their own profiles.

**Path parameters**

| Name | Type | Required | Description |
| - | - | - | - |
| `profile_id` | string | Yes |  |

**Response**

| Field | Type | Description |
| - | - | - |
| `profile_id` | string | Profile ID (format: `notte-profile-{16 hex chars}`) |
| `name` | string | Profile name |
| `created_at` | string | Profile creation timestamp |
| `updated_at` | string | Profile last update timestamp |
| `persisted_domains` | string[] |  |
| `session_config` | object | The session settings saved on the profile, which a session started with it applies by default, or null when none are saved. |

```bash tab=cURL
curl -X GET "https://api.notte.cc/profiles/$profile_id" \
-H "Authorization: Bearer $NOTTE_API_KEY" \
-H "Content-Type: application/json"
```

```python tab=Python
from notte_sdk import NotteClient

notte = NotteClient()
# Create a profile first
profile = notte.profiles.create(name="test-profile")
# Get the profile by ID
retrieved = notte.profiles.get(profile.profile_id)
print(f"Profile: {retrieved.profile_id}, name: {retrieved.name}")
# Cleanup
_ = notte.profiles.delete(profile.profile_id)
```

```typescript tab=TypeScript
const url = `https://api.notte.cc/profiles/${process.env.PROFILE_ID}`;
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
  "profile_id": "<string>",
  "name": null,
  "created_at": "2026-01-01T00:00:00Z",
  "updated_at": "2026-01-01T00:00:00Z",
  "persisted_domains": [
    "<string>"
  ],
  "session_config": null
}
```

```json tab=422
{
  "detail": [
    {
      "loc": [
        "path",
        "profile_id"
      ],
      "msg": "Invalid input",
      "type": "value_error"
    }
  ]
}
```

## Delete profile

`DELETE /profiles/{profile_id}`

Delete a profile.

Permanently deletes a profile and all associated browser state from S3.
Users can only delete their own profiles.

**Path parameters**

| Name | Type | Required | Description |
| - | - | - | - |
| `profile_id` | string | Yes |  |

**Response**

| Field | Type | Description |
| - | - | - |
| `success` | boolean | Default `true`. |
| `message` | string | Default `Profile deleted successfully`. |

```bash tab=cURL
curl -X DELETE "https://api.notte.cc/profiles/$profile_id" \
-H "Authorization: Bearer $NOTTE_API_KEY" \
-H "Content-Type: application/json"
```

```python tab=Python
from notte_sdk import NotteClient

notte = NotteClient()
# Create a profile first
profile = notte.profiles.create(name="profile-to-delete")
# Delete the profile
deleted = notte.profiles.delete(profile.profile_id)
print(f"Profile deleted: {deleted}")
```

```typescript tab=TypeScript
const url = `https://api.notte.cc/profiles/${process.env.PROFILE_ID}`;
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
  "success": true,
  "message": "Profile deleted successfully"
}
```

```json tab=422
{
  "detail": [
    {
      "loc": [
        "path",
        "profile_id"
      ],
      "msg": "Invalid input",
      "type": "value_error"
    }
  ]
}
```

## Get profile cookies

`GET /profiles/{profile_id}/cookies`

Get cookies currently persisted in a browser profile.

**Path parameters**

| Name | Type | Required | Description |
| - | - | - | - |
| `profile_id` | string | Yes |  |

**Response**

| Field | Type | Description |
| - | - | - |
| `cookies` | object[] |  |

```bash tab=cURL
curl -X GET "https://api.notte.cc/profiles/$PROFILE_ID/cookies" \
  -H "Authorization: Bearer $NOTTE_API_KEY"
```

```python tab=Python
import os
import requests

url = f"https://api.notte.cc/profiles/{os.environ['PROFILE_ID']}/cookies"
headers = {
    "Authorization": f"Bearer {os.environ['NOTTE_API_KEY']}",
}
response = requests.get(url, headers=headers)
response.raise_for_status()
print(response.text)
```

```typescript tab=TypeScript
const url = `https://api.notte.cc/profiles/${process.env.PROFILE_ID}/cookies`;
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
  "cookies": [
    {
      "name": "<string>",
      "value": "<string>",
      "domain": "<string>",
      "path": "<string>",
      "httpOnly": true,
      "expirationDate": null,
      "hostOnly": null,
      "sameSite": null,
      "secure": null,
      "session": null,
      "storeId": null,
      "expires": null,
      "partitionKey": null
    }
  ]
}
```

```json tab=422
{
  "detail": [
    {
      "loc": [
        "path",
        "profile_id"
      ],
      "msg": "Invalid input",
      "type": "value_error"
    }
  ]
}
```

## Set profile cookies

`POST /profiles/{profile_id}/cookies`

Persist cookies into a browser profile.

This writes profile state directly, so cookies are available the next time a
session starts with this profile. Existing localStorage/sessionStorage is
preserved. ``mode="replace"`` replaces the profile cookie set; ``mode="append"``
upserts cookies by ``(domain, path, name)``.

**Path parameters**

| Name | Type | Required | Description |
| - | - | - | - |
| `profile_id` | string | Yes |  |

**Request body**

| Name | Type | Required | Description |
| - | - | - | - |
| `cookies` | object[] | Yes |  |
| `source_format` | string | No | One of `playwright`, `chrome`. Default `playwright`. |
| `mode` | string | No | One of `replace`, `append`. Default `replace`. |

**Response**

| Field | Type | Description |
| - | - | - |
| `success` | boolean |  |
| `message` | string |  |
| `cookies_count` | integer |  |
| `mode` | string | One of `replace`, `append`. |

```bash tab=cURL
curl -X POST "https://api.notte.cc/profiles/$PROFILE_ID/cookies" \
  -H "Authorization: Bearer $NOTTE_API_KEY" \
  -H "Content-Type: application/json" \
  -d '{"cookies": []}'
```

```python tab=Python
import os
import requests

url = f"https://api.notte.cc/profiles/{os.environ['PROFILE_ID']}/cookies"
headers = {
    "Authorization": f"Bearer {os.environ['NOTTE_API_KEY']}",
    "Content-Type": "application/json",
}
body = {'cookies': []}
response = requests.post(url, headers=headers, json=body)
response.raise_for_status()
print(response.text)
```

```typescript tab=TypeScript
const url = `https://api.notte.cc/profiles/${process.env.PROFILE_ID}/cookies`;
const response = await fetch(url, {
  method: "POST",
  headers: {
    "Authorization": `Bearer ${process.env.NOTTE_API_KEY}`,
    "Content-Type": "application/json",
  },
  body: JSON.stringify({"cookies": []}),
});
if (!response.ok) throw new Error(await response.text());
console.log(await response.text());
```

**Example response**

```json tab=200
{
  "success": true,
  "message": "<string>",
  "cookies_count": 1,
  "mode": "replace"
}
```

```json tab=422
{
  "detail": [
    {
      "loc": [
        "body",
        "cookies"
      ],
      "msg": "Invalid input",
      "type": "value_error"
    }
  ]
}
```

## Duplicate profile

`POST /profiles/{profile_id}/duplicate`

Duplicate a browser profile and its last persisted state snapshot.

When ``name`` is omitted, the source profile name is reused. A source
without persisted state produces a valid empty profile.

**Path parameters**

| Name | Type | Required | Description |
| - | - | - | - |
| `profile_id` | string | Yes |  |

**Request body**

| Name | Type | Required | Description |
| - | - | - | - |
| `name` | string | No | Optional name for the duplicate; defaults to the source profile name |

**Response**

| Field | Type | Description |
| - | - | - |
| `profile_id` | string | Profile ID (format: `notte-profile-{16 hex chars}`) |
| `name` | string | Profile name |
| `created_at` | string | Profile creation timestamp |
| `updated_at` | string | Profile last update timestamp |
| `persisted_domains` | string[] |  |
| `session_config` | object | The session settings saved on the profile, which a session started with it applies by default, or null when none are saved. |

```bash tab=cURL
curl -X POST "https://api.notte.cc/profiles/$PROFILE_ID/duplicate" \
  -H "Authorization: Bearer $NOTTE_API_KEY" \
  -H "Content-Type: application/json" \
  -d '{}'
```

```python tab=Python
import os
import requests

url = f"https://api.notte.cc/profiles/{os.environ['PROFILE_ID']}/duplicate"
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
const url = `https://api.notte.cc/profiles/${process.env.PROFILE_ID}/duplicate`;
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
  "profile_id": "<string>",
  "name": null,
  "created_at": "2026-01-01T00:00:00Z",
  "updated_at": "2026-01-01T00:00:00Z",
  "persisted_domains": [
    "<string>"
  ],
  "session_config": null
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

## Get profile session config

`GET /profiles/{profile_id}/session-config`

Get the session settings saved on a profile. `session_config` is null when none are saved. Answers 409 when the stored settings are no longer valid: save them again or delete them.

**Path parameters**

| Name | Type | Required | Description |
| - | - | - | - |
| `profile_id` | string | Yes |  |

**Response**

| Field | Type | Description |
| - | - | - |
| `profile_id` | string |  |
| `session_config` | object | The session config saved on the profile, or null when none is saved |

```bash tab=cURL
curl -X GET "https://api.notte.cc/profiles/$PROFILE_ID/session-config" \
  -H "Authorization: Bearer $NOTTE_API_KEY"
```

```python tab=Python
import os
import requests

url = f"https://api.notte.cc/profiles/{os.environ['PROFILE_ID']}/session-config"
headers = {
    "Authorization": f"Bearer {os.environ['NOTTE_API_KEY']}",
}
response = requests.get(url, headers=headers)
response.raise_for_status()
print(response.text)
```

```typescript tab=TypeScript
const url = `https://api.notte.cc/profiles/${process.env.PROFILE_ID}/session-config`;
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
  "profile_id": "<string>",
  "session_config": null
}
```

```json tab=422
{
  "detail": [
    {
      "loc": [
        "path",
        "profile_id"
      ],
      "msg": "Invalid input",
      "type": "value_error"
    }
  ]
}
```

## Set profile session config

`PUT /profiles/{profile_id}/session-config`

Save the session settings of a profile, replacing any saved before. A session started with this profile applies them unless it sets `use_profile_config` to false, and the fields sent in that start request take precedence over the saved ones. Only Notte proxies can be saved, never external proxies or credentials, and the settings must be a valid session start on their own.

**Path parameters**

| Name | Type | Required | Description |
| - | - | - | - |
| `profile_id` | string | Yes |  |

**Request body**

| Name | Type | Required | Description |
| - | - | - | - |
| `proxies` | object[] or boolean | No | The Notte proxy to use, or true/false to enable or disable the default proxies. External proxies cannot be saved on a profile. |
| `browser_type` | string | No | The browser type to use. One of `chromium`, `chrome`. |
| `solve_captchas` | boolean | No | Whether to try to automatically solve captchas |
| `block_ads` | boolean | No | Whether to block ads and trackers |
| `user_agent` | string | No | The user agent to use for the session |
| `viewport_width` | integer | No | The width of the viewport |
| `viewport_height` | integer | No | The height of the viewport |
| `idle_timeout_minutes` | integer | No | Idle timeout in minutes (resets on each operation). |
| `max_duration_minutes` | integer | No | Maximum session lifetime in minutes. |
| `start_url` | string | No | An http(s) URL the session opens in its first tab before the start returns. |

**Response**

| Field | Type | Description |
| - | - | - |
| `profile_id` | string |  |
| `session_config` | object | The session config saved on the profile, or null when none is saved |

```bash tab=cURL
curl -X PUT "https://api.notte.cc/profiles/$PROFILE_ID/session-config" \
  -H "Authorization: Bearer $NOTTE_API_KEY" \
  -H "Content-Type: application/json" \
  -d '{}'
```

```python tab=Python
import os
import requests

url = f"https://api.notte.cc/profiles/{os.environ['PROFILE_ID']}/session-config"
headers = {
    "Authorization": f"Bearer {os.environ['NOTTE_API_KEY']}",
    "Content-Type": "application/json",
}
body = {}
response = requests.put(url, headers=headers, json=body)
response.raise_for_status()
print(response.text)
```

```typescript tab=TypeScript
const url = `https://api.notte.cc/profiles/${process.env.PROFILE_ID}/session-config`;
const response = await fetch(url, {
  method: "PUT",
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
  "profile_id": "<string>",
  "session_config": null
}
```

```json tab=422
{
  "detail": [
    {
      "loc": [
        "body",
        "proxies"
      ],
      "msg": "Invalid input",
      "type": "value_error"
    }
  ]
}
```

## Delete profile session config

`DELETE /profiles/{profile_id}/session-config`

Remove the session settings saved on a profile. Sessions started with it then use only the settings of their own start request.

**Path parameters**

| Name | Type | Required | Description |
| - | - | - | - |
| `profile_id` | string | Yes |  |

**Response**

| Field | Type | Description |
| - | - | - |
| `profile_id` | string |  |
| `session_config` | object | The session config saved on the profile, or null when none is saved |

```bash tab=cURL
curl -X DELETE "https://api.notte.cc/profiles/$PROFILE_ID/session-config" \
  -H "Authorization: Bearer $NOTTE_API_KEY"
```

```python tab=Python
import os
import requests

url = f"https://api.notte.cc/profiles/{os.environ['PROFILE_ID']}/session-config"
headers = {
    "Authorization": f"Bearer {os.environ['NOTTE_API_KEY']}",
}
response = requests.delete(url, headers=headers)
response.raise_for_status()
print(response.text)
```

```typescript tab=TypeScript
const url = `https://api.notte.cc/profiles/${process.env.PROFILE_ID}/session-config`;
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
  "profile_id": "<string>",
  "session_config": null
}
```

```json tab=422
{
  "detail": [
    {
      "loc": [
        "path",
        "profile_id"
      ],
      "msg": "Invalid input",
      "type": "value_error"
    }
  ]
}
```

## Set profile state

`POST /profiles/{profile_id}/state`

Import cookies, origin-scoped local/session storage and the OPFS key files profiles keep from a local browser.

Uses the same state format as saving a running cloud browser. No live session
is needed. Values are never returned. With domains and mode=replace, only
matching sites are replaced; unrelated cloud logins remain untouched.
For partial live-tab snapshots, storage_scope=origins replaces only origins
present in each supplied storage map, preserving state from closed tabs.
A Playwright context.storage_state() export can be sent as is: its origins
become local_storage, and their IndexedDB (storage_state(indexed_db=True))
is stored in the profile.

**Path parameters**

| Name | Type | Required | Description |
| - | - | - | - |
| `profile_id` | string | Yes |  |

**Request body**

| Name | Type | Required | Description |
| - | - | - | - |
| `cookies` | object[] | No |  |
| `local_storage` | object | No |  |
| `session_storage` | object | No |  |
| `opfs` | object | No | Origin private file system (OPFS) files by origin, in the format profiles save them. Only the files profiles keep are accepted: X Chat's key file on https://x.com (backups/chat_<id>.db). Each origin sent replaces the files stored for it. |
| `domains` | array | No |  |
| `mode` | string | No | One of `replace`, `append`. Default `replace`. |
| `storage_scope` | string | No | Use origins for partial live-tab snapshots: replace only origins present in each storage map. One of `domains`, `origins`. Default `domains`. |
| `origins` | object[] | No | localStorage in the format of Playwright's context.storage_state(), so its export can be sent as is with its cookies. Imported as local_storage; cannot be combined with local_storage. |

**Response**

| Field | Type | Description |
| - | - | - |
| `success` | boolean |  |
| `cookies_count` | integer |  |
| `local_storage_origins` | integer |  |
| `session_storage_origins` | integer |  |
| `indexed_db_origins_not_imported` | string[] | Origins whose IndexedDB data in a Playwright export was not imported whole: a database or a record left out because it is not JSON or is too large (see origins). The rest of their IndexedDB was imported. |

```bash tab=cURL
curl -X POST "https://api.notte.cc/profiles/$PROFILE_ID/state" \
  -H "Authorization: Bearer $NOTTE_API_KEY" \
  -H "Content-Type: application/json" \
  -d '{}'
```

```python tab=Python
import os
import requests

url = f"https://api.notte.cc/profiles/{os.environ['PROFILE_ID']}/state"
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
const url = `https://api.notte.cc/profiles/${process.env.PROFILE_ID}/state`;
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
  "success": true,
  "cookies_count": 1,
  "local_storage_origins": 1,
  "session_storage_origins": 1,
  "indexed_db_origins_not_imported": [
    "<string>"
  ]
}
```

```json tab=422
{
  "detail": [
    {
      "loc": [
        "body",
        "cookies"
      ],
      "msg": "Invalid input",
      "type": "value_error"
    }
  ]
}
```
