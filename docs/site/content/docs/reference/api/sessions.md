---
title: "Sessions API"
description: "Start, list, inspect and stop cloud browser sessions, and work with their cookies, files, network logs and replays."
type: reference
reviewed: 2026-12-08
readFirst:
  - reference/api
related:
  - reference/api
  - sessions/lifecycle
  - sessions/configuration
  - reference/python/session
---
Start, list, inspect and stop cloud browser sessions, and work with their cookies, files, network logs and replays. For the base URL, authentication and pagination, see [Conventions and auth](/docs/reference/api). For error codes, see [Errors](/docs/reference/errors).

## Endpoints

| Method | Path | Description |
| - | - | - |
| POST | `/sessions/start` | [Start a session](#start-a-session) |
| GET | `/sessions/{session_id}/steps` | [List session steps](#list-session-steps) |
| POST | `/sessions/{session_id}/profile/save` | [Session profile save](#session-profile-save) |
| DELETE | `/sessions/{session_id}/stop` | [Stop a session](#stop-a-session) |
| GET | `/sessions/{session_id}/cookies` | [Get session cookies](#get-session-cookies) |
| POST | `/sessions/{session_id}/cookies` | [Set session cookies](#set-session-cookies) |
| GET | `/sessions/{session_id}/debug` | [Session debug info](#session-debug-info) |
| GET | `/sessions/{session_id}/offset` | [Session offset](#session-offset) |
| GET | `/sessions/{session_id}/files` | [List session files](#list-session-files) |
| POST | `/sessions/{session_id}/files` | [Upload session file](#upload-session-file) |
| GET | `/sessions/{session_id}/files/{file_id}` | [Download session file](#download-session-file) |
| DELETE | `/sessions/{session_id}/files/{file_id}` | [Delete session file](#delete-session-file) |
| GET | `/sessions/{session_id}/shares` | [List shares](#list-shares) |
| POST | `/sessions/{session_id}/shares` | [Create share](#create-share) |
| DELETE | `/sessions/{session_id}/shares/{share_id}` | [Revoke share](#revoke-share) |
| GET | `/sessions` | [List sessions](#list-sessions) |
| GET | `/sessions/{session_id}` | [Get a session](#get-a-session) |
| GET | `/sessions/{session_id}/auth` | [Session auth readiness](#session-auth-readiness) |
| GET | `/sessions/{session_id}/network/logs` | [Session network logs](#session-network-logs) |
| POST | `/sessions/{session_id}/pause` | [Pause session](#pause-session) |
| GET | `/sessions/{session_id}/profile-preview` | [Session profile preview](#session-profile-preview) |
| GET | `/sessions/{session_id}/replay` | [Get the session replay](#get-the-session-replay) |
| GET | `/sessions/{session_id}/replay/mouse` | [Session mouse replay](#session-mouse-replay) |
| POST | `/sessions/{session_id}/resume` | [Resume session](#resume-session) |
| GET | `/sessions/{session_id}/workflow/code` | [Get session script](#get-session-script) |
| GET | `/session-tag-limits` | [List session tag limits](#list-session-tag-limits) |
| POST | `/session-tag-limits` | [Create a session tag limit](#create-a-session-tag-limit) |
| PATCH | `/session-tag-limits/{rule_id}` | [Update a session tag limit](#update-a-session-tag-limit) |
| DELETE | `/session-tag-limits/{rule_id}` | [Delete a session tag limit](#delete-a-session-tag-limit) |

## Start a session

`POST /sessions/start`

Starts a cloud browser and returns the session. Every body field is optional: an empty object `{}` starts a session with the defaults.

| Name | Type | Required | Description |
| - | - | - | - |
| `max_duration_minutes` | integer | No | Maximum lifetime in minutes, whatever the activity. Default `15`, at most `1440`. |
| `idle_timeout_minutes` | integer | No | Minutes without any operation before the session closes. Default `3`, at most `30`, and not more than `max_duration_minutes`. |
| `proxies` | boolean or object[] | No | `true` (default) uses Notte's residential proxies. `false` turns them off. A list sets [proxies](/docs/stealth/proxies), such as `{"type": "notte", "country": "fr"}` or `{"type": "external", "server": "..."}`. |
| `solve_captchas` | boolean | No | Solve CAPTCHAs automatically. Default `true`. |
| `browser_type` | string | No | `chromium` (default), `chrome` or `chrome-nitro`. |
| `viewport_width` | integer | No | Viewport width in pixels, at least `320`. Set together with `viewport_height`. |
| `viewport_height` | integer | No | Viewport height in pixels, at least `500`. Set together with `viewport_width`. |
| `user_agent` | string | No | Overrides the user agent. This can make the fingerprint inconsistent. |
| `profile` | object | No | `{"id": "...", "persist": false}` loads a saved [profile](/docs/logins/profiles). `persist: true` saves the browser state back when the session ends. With `persist: true`, `indexed_db` names the site IndexedDB databases the save keeps: see [Save a site's IndexedDB](/docs/logins/profiles#save-a-sites-indexeddb). |
| `vault_id` | string | No | The [vault](/docs/logins/vaults) whose credentials the session can use. |
| `record_session` | boolean | No | Save a replay. Default `true`. `false` turns off saved replays for good. |
| `block_ads` | boolean | No | Block ads and trackers. Default `true`. |
| `advanced_stealth` | boolean | No | Run in Notte's highest-fidelity browser environment. Approved workspaces only. Default `false`. |
| `tags` | object | No | Up to 20 string key-value pairs, such as the end user the session runs for. Filter [List sessions](#list-sessions) by them. They cannot change after start. |

| Field | Type | Description |
| - | - | - |
| `session_id` | string | The session's ID. Pass it to every other session endpoint. |
| `status` | string | `active`, `authenticating`, `paused`, `closed`, `error` or `timed_out`. |
| `created_at` | string | When the session started (ISO 8601). |
| `idle_timeout_minutes` | integer | The idle timeout in effect. |
| `max_duration_minutes` | integer | The maximum lifetime in effect. |
| `cdp_url` | string or null | WebSocket URL to drive the browser over CDP. Treat it like a credential. |
| `viewer_url` | string or null | Signed [live view](/docs/observability/live-view) URL, valid for 12 hours. |
| `proxies` | boolean | Whether a proxy was applied. |
| `started_without_proxy` | boolean | `true` when no managed proxy was available and the session started without one. |
| `warnings` | object[] | Conditions the session started with, such as `PROXY_UNAVAILABLE_NO_PROXY_FALLBACK`. |

```bash tab=cURL
curl -X POST https://api.notte.cc/sessions/start \
  -H "Authorization: Bearer $NOTTE_API_KEY" \
  -H "Content-Type: application/json" \
  -d '{"max_duration_minutes": 10, "idle_timeout_minutes": 5}'
```

```python tab=Python file=start_session.py
from notte_sdk import NotteClient

client = NotteClient()

session = client.sessions.start(max_duration_minutes=10, idle_timeout_minutes=5)
print(session.session_id, session.status)
print(session.viewer_url)

client.sessions.stop(session.session_id)
```

```typescript tab=TypeScript file=start_session.ts
import { NotteClient } from "notte-sdk";

const client = new NotteClient();

const session = await client.sessions.start({
  max_duration_minutes: 10,
  idle_timeout_minutes: 5,
});
console.log(session.session_id, session.status);
console.log(session.viewer_url);

await client.sessions.stop(session.session_id);
```

**Example response**

```json tab=200
{
  "record_session": true,
  "log_session": true,
  "session_id": "sess_example",
  "idle_timeout_minutes": 5,
  "max_duration_minutes": 10,
  "created_at": "2026-01-01T00:00:00Z",
  "closed_at": null,
  "last_accessed_at": "2026-01-01T00:00:00Z",
  "duration": "<string>",
  "status": "active",
  "close_reason": null,
  "steps": [],
  "error": null,
  "proxies": false,
  "secret_proxy": null,
  "browser_type": "chromium",
  "network_request_bytes": 0,
  "network_response_bytes": 0,
  "user_agent": null,
  "viewport_width": null,
  "viewport_height": null,
  "solve_captchas": null,
  "cdp_url": null,
  "playwright_url": null,
  "viewer_url": null,
  "web_bot_auth": false,
  "auth_ids": [],
  "system_hidden": false,
  "pausable": false,
  "started_without_proxy": false,
  "warnings": [],
  "tags": {},
  "timeout_minutes": 10
}
```

```json tab=422
{
  "detail": [
    {
      "loc": [
        "body",
        "solve_captchas"
      ],
      "msg": "Invalid input",
      "type": "value_error"
    }
  ]
}
```

In application code, prefer `client.Session(...)` (a `with` block in Python, `use()` in TypeScript), which stops the session for you even when your code fails. See [Session lifecycle](/docs/sessions/lifecycle).

## List session steps

`GET /sessions/{session_id}/steps`

Lists the session's steps (actions and observations), oldest first, one page at a time. Works on active and closed sessions.

| Name | Type | Required | Description |
| - | - | - | - |
| `session_id` | string | Yes | The session's ID, in the path. |
| `cursor` | string | No | The `next_cursor` of the previous page. Omit it for the first page. |
| `limit` | integer | No | Maximum steps per page. Default `25`. |

| Field | Type | Description |
| - | - | - |
| `steps` | object[] | The steps on this page, in the format of `steps` in [Get a session](#get-a-session). |
| `next_cursor` | string or null | Pass it as `cursor` for the next page. `null` when the page ends with the latest step. An active session can add more later. |

```bash tab=cURL
curl "https://api.notte.cc/sessions/$SESSION_ID/steps?limit=50" \
  -H "Authorization: Bearer $NOTTE_API_KEY"
```

```python tab=Python
for step in client.sessions.iter_steps(session_id, limit=50):
    print(step)
```

```typescript tab=TypeScript
for await (const step of client.sessions.iterSteps(sessionId, { limit: 50 })) {
  console.log(step);
}
```

**Example response**

```json tab=200
{
  "steps": [
    {}
  ],
  "next_cursor": null
}
```

```json tab=422
{
  "detail": [
    {
      "loc": [
        "path",
        "session_id"
      ],
      "msg": "Invalid input",
      "type": "value_error"
    }
  ]
}
```

`iter_steps` and `iterSteps` follow `next_cursor` for you. For a single page, call `client.sessions.steps()`. A cursor that no longer applies answers `400` with `SessionStepsCursorExpiredError`: start again without a cursor.

## Session profile save

`POST /sessions/{session_id}/profile/save`

**Path parameters**

| Name | Type | Required | Description |
| - | - | - | - |
| `session_id` | string | Yes |  |

**Request body**

| Name | Type | Required | Description |
| - | - | - | - |
| `profile_id` | string | No | Existing profile to save the session's current browser state into. Cookies are replaced; web storage is replaced only for the sites the session has open in a tab, and kept for every other site. Omit it together with name to save into the profile the session was started with. |
| `name` | string | No | Create a new profile with this name and save into it. Mutually exclusive with profile_id. |
| `indexed_db` | object[] | No | IndexedDB databases to save into the profile, on top of the ones Notte saves by default, for sites that keep their sign-in in IndexedDB. Each entry names an origin and a database, and can narrow it to some stores and to the records of exact string keys. Only values that can be written as JSON are saved: a record holding a Blob, a Date, a `CryptoKey` or another non-JSON value is left out, and a database whose saved JSON passes 1 MiB is not saved. A saved database is written back when a session loads the profile, before the site's own code runs. At most 16 entries. Omit it to use the `profile.indexed_db` the session was started with, if any. |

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
curl -X POST "https://api.notte.cc/sessions/$SESSION_ID/profile/save" \
  -H "Authorization: Bearer $NOTTE_API_KEY" \
  -H "Content-Type: application/json" \
  -d '{}'
```

```python tab=Python
import os
import requests

url = f"https://api.notte.cc/sessions/{os.environ['SESSION_ID']}/profile/save"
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
const url = `https://api.notte.cc/sessions/${process.env.SESSION_ID}/profile/save`;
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
        "profile_id"
      ],
      "msg": "Invalid input",
      "type": "value_error"
    }
  ]
}
```

## Stop a session

`DELETE /sessions/{session_id}/stop`

Closes the session's browser and returns the session.

| Name | Type | Required | Description |
| - | - | - | - |
| `session_id` | string | Yes | The session's ID, in the path. |
| `wait` | boolean | No | Answer only after the close has finished: steps stored, replay finalized, network usage written. Waits at most 30 seconds. Default `false`. |
| `close_reason` | string | No | `manual` (default) or `error`. |
| `close_error` | string | No | With `close_reason=error`, what failed on your side, up to 500 characters. Kept for debugging. |

| Field | Type | Description |
| - | - | - |
| `session_id` | string | The session's ID. |
| `status` | string | `closed` after a successful stop. |
| `close_reason` | string | The reason recorded for the close. |
| `closed_at` | string | When the session closed. |

```bash tab=cURL
curl -X DELETE "https://api.notte.cc/sessions/$SESSION_ID/stop?wait=true" \
  -H "Authorization: Bearer $NOTTE_API_KEY"
```

```python tab=Python
session = client.sessions.stop(session_id, wait=True)
print(session.status)
```

```typescript tab=TypeScript
const session = await client.sessions.stop(sessionId, { wait: true });
console.log(session.status);
```

**Example response**

```json tab=200
{
  "record_session": true,
  "log_session": true,
  "session_id": "<string>",
  "idle_timeout_minutes": 1,
  "max_duration_minutes": 15,
  "created_at": "2026-01-01T00:00:00Z",
  "closed_at": null,
  "last_accessed_at": "2026-01-01T00:00:00Z",
  "duration": "<string>",
  "status": "active",
  "close_reason": null,
  "steps": [
    {}
  ],
  "error": null,
  "proxies": false,
  "secret_proxy": null,
  "browser_type": "chromium",
  "network_request_bytes": 0,
  "network_response_bytes": 0,
  "user_agent": null,
  "viewport_width": null,
  "viewport_height": null,
  "solve_captchas": null,
  "cdp_url": null,
  "playwright_url": null,
  "viewer_url": null,
  "web_bot_auth": false,
  "auth_ids": [],
  "system_hidden": false,
  "pausable": false,
  "started_without_proxy": false,
  "warnings": [
    {
      "code": "<string>",
      "message": "<string>"
    }
  ],
  "tags": {},
  "timeout_minutes": 1
}
```

```json tab=422
{
  "detail": [
    {
      "loc": [
        "path",
        "session_id"
      ],
      "msg": "Invalid input",
      "type": "value_error"
    }
  ]
}
```

Without `wait`, stopping a session that is already stopped answers `400`. With `wait`, it answers what is stored for the session.

## Get session cookies

`GET /sessions/{session_id}/cookies`

Returns the cookies in the session's browser. Save them to start a later session signed in, or use a [profile](/docs/logins/profiles) instead.

| Name | Type | Required | Description |
| - | - | - | - |
| `session_id` | string | Yes | The session's ID, in the path. |

| Field | Type | Description |
| - | - | - |
| `cookies` | object[] | The cookies. Each has `name`, `value`, `domain`, `path` and `httpOnly`, and can have `expires`, `secure` and `sameSite`. |

```bash tab=cURL
curl "https://api.notte.cc/sessions/$SESSION_ID/cookies" \
  -H "Authorization: Bearer $NOTTE_API_KEY"
```

```python tab=Python
response = client.sessions.get_cookies(session_id)
for cookie in response.cookies:
    print(cookie.name, cookie.domain)
```

```typescript tab=TypeScript
const { cookies } = await client.sessions.getCookies(sessionId);
for (const cookie of cookies) {
  console.log(cookie.name, cookie.domain);
}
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
        "session_id"
      ],
      "msg": "Invalid input",
      "type": "value_error"
    }
  ]
}
```

## Set session cookies

`POST /sessions/{session_id}/cookies`

Adds cookies to the session's browser, for example to restore a login.

| Name | Type | Required | Description |
| - | - | - | - |
| `session_id` | string | Yes | The session's ID, in the path. |
| `cookies` | object[] | Yes | The cookies to add. Each needs `name`, `value`, `domain`, `path` and `httpOnly`, and can have `expires` (Unix seconds), `secure` and `sameSite` (`Lax`, `Strict` or `None`). |

| Field | Type | Description |
| - | - | - |
| `success` | boolean | Whether the cookies were set. |
| `message` | string | What happened. |

```bash tab=cURL
curl -X POST "https://api.notte.cc/sessions/$SESSION_ID/cookies" \
  -H "Authorization: Bearer $NOTTE_API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
    "cookies": [
      {"name": "token", "value": "abc", "domain": "example.com", "path": "/", "httpOnly": true, "secure": true, "sameSite": "Lax"}
    ]
  }'
```

```python tab=Python
response = client.sessions.set_cookies(
    session_id,
    cookies=[
        {
            "name": "token",
            "value": "abc",
            "domain": "example.com",
            "path": "/",
            "httpOnly": True,
            "secure": True,
            "sameSite": "Lax",
        }
    ],
)
print(response.success)
```

```typescript tab=TypeScript
const response = await client.sessions.setCookies(sessionId, {
  cookies: [
    { name: "token", value: "abc", domain: "example.com", path: "/", httpOnly: true, secure: true, sameSite: "Lax" },
  ],
});
console.log(response.success);
```

**Example response**

```json tab=200
{
  "success": true,
  "message": "<string>"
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

## Session debug info

`GET /sessions/{session_id}/debug`

**Path parameters**

| Name | Type | Required | Description |
| - | - | - | - |
| `session_id` | string | Yes |  |

**Response**

| Field | Type | Description |
| - | - | - |
| `debug_url` | string |  |
| `ws` | object |  |
| `tabs` | object[] |  |

```bash tab=cURL
curl -X GET "https://api.notte.cc/sessions/$SESSION_ID/debug" \
  -H "Authorization: Bearer $NOTTE_API_KEY"
```

```python tab=Python
import os
import requests

url = f"https://api.notte.cc/sessions/{os.environ['SESSION_ID']}/debug"
headers = {
    "Authorization": f"Bearer {os.environ['NOTTE_API_KEY']}",
}
response = requests.get(url, headers=headers)
response.raise_for_status()
print(response.text)
```

```typescript tab=TypeScript
const url = `https://api.notte.cc/sessions/${process.env.SESSION_ID}/debug`;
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
  "debug_url": "<string>",
  "ws": {
    "cdp": "<string>",
    "recording": "<string>",
    "logs": "<string>"
  },
  "tabs": [
    {
      "metadata": {
        "tab_id": 1,
        "title": "<string>",
        "url": "<string>"
      },
      "debug_url": "<string>",
      "ws_url": "<string>"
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
        "session_id"
      ],
      "msg": "Invalid input",
      "type": "value_error"
    }
  ]
}
```

## Session offset

`GET /sessions/{session_id}/offset`

**Path parameters**

| Name | Type | Required | Description |
| - | - | - | - |
| `session_id` | string | Yes |  |

**Query parameters**

| Name | Type | Required | Description |
| - | - | - | - |
| `update_metadata` | boolean | No | Default `true`. |

**Response**

| Field | Type | Description |
| - | - | - |
| `offset` | integer | Current state of the session trajectory |

```bash tab=cURL
curl -X GET "https://api.notte.cc/sessions/$SESSION_ID/offset" \
  -H "Authorization: Bearer $NOTTE_API_KEY"
```

```python tab=Python
import os
import requests

url = f"https://api.notte.cc/sessions/{os.environ['SESSION_ID']}/offset"
headers = {
    "Authorization": f"Bearer {os.environ['NOTTE_API_KEY']}",
}
response = requests.get(url, headers=headers)
response.raise_for_status()
print(response.text)
```

```typescript tab=TypeScript
const url = `https://api.notte.cc/sessions/${process.env.SESSION_ID}/offset`;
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
  "offset": 1
}
```

```json tab=422
{
  "detail": [
    {
      "loc": [
        "path",
        "session_id"
      ],
      "msg": "Invalid input",
      "type": "value_error"
    }
  ]
}
```

## List session files

`GET /sessions/{session_id}/files`

**Path parameters**

| Name | Type | Required | Description |
| - | - | - | - |
| `session_id` | string | Yes |  |

**Query parameters**

| Name | Type | Required | Description |
| - | - | - | - |
| `source` | string | No | One of `user_upload`, `session_download`. |
| `limit` | integer | No | Default `100`. |
| `offset` | integer | No | Default `0`. |

**Response**

| Field | Type | Description |
| - | - | - |
| `files` | object[] |  |
| `total` | integer |  |
| `limit` | integer |  |
| `offset` | integer |  |

```bash tab=cURL
curl -X GET "https://api.notte.cc/sessions/$SESSION_ID/files" \
  -H "Authorization: Bearer $NOTTE_API_KEY"
```

```python tab=Python
import os
import requests

url = f"https://api.notte.cc/sessions/{os.environ['SESSION_ID']}/files"
headers = {
    "Authorization": f"Bearer {os.environ['NOTTE_API_KEY']}",
}
response = requests.get(url, headers=headers)
response.raise_for_status()
print(response.text)
```

```typescript tab=TypeScript
const url = `https://api.notte.cc/sessions/${process.env.SESSION_ID}/files`;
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
  "files": [
    {
      "id": "<string>",
      "session_id": "<string>",
      "filename": "<string>",
      "mime_type": "<string>",
      "size": 1,
      "checksum": "<string>",
      "created_at": "2026-01-01T00:00:00Z",
      "expires_at": "2026-01-01T00:00:00Z",
      "source": "user_upload",
      "browser_download_id": null
    }
  ],
  "total": 1,
  "limit": 1,
  "offset": 1
}
```

```json tab=422
{
  "detail": [
    {
      "loc": [
        "path",
        "session_id"
      ],
      "msg": "Invalid input",
      "type": "value_error"
    }
  ]
}
```

## Upload session file

`POST /sessions/{session_id}/files`

**Path parameters**

| Name | Type | Required | Description |
| - | - | - | - |
| `session_id` | string | Yes |  |

**Request body** (`multipart/form-data`)

| Name | Type | Required | Description |
| - | - | - | - |
| `file` | string | Yes |  |

**Response**

| Field | Type | Description |
| - | - | - |
| `id` | string |  |
| `session_id` | string |  |
| `filename` | string |  |
| `mime_type` | string |  |
| `size` | integer |  |
| `checksum` | string |  |
| `created_at` | string |  |
| `expires_at` | string |  |
| `source` | string | One of `user_upload`, `session_download`. |
| `browser_download_id` | string | The browser's id for the download this file came from: Chrome's download guid, which a CDP client reads from `Browser.downloadWillBegin`. Null for files that did not come from a browser download. |

```bash tab=cURL
curl -X POST "https://api.notte.cc/sessions/$SESSION_ID/files" \
  -H "Authorization: Bearer $NOTTE_API_KEY" \
  -F "file=@./file.txt"
```

```python tab=Python
import os
import requests

url = f"https://api.notte.cc/sessions/{os.environ['SESSION_ID']}/files"
headers = {
    "Authorization": f"Bearer {os.environ['NOTTE_API_KEY']}",
}
with open("./file.txt", "rb") as file:
    response = requests.post(url, headers=headers, files={"file": file})
response.raise_for_status()
print(response.text)
```

```typescript tab=TypeScript
import { readFile } from "node:fs/promises";

const form = new FormData();
form.append("file", new Blob([await readFile("./file.txt")]), "file.txt");

const url = `https://api.notte.cc/sessions/${process.env.SESSION_ID}/files`;
const response = await fetch(url, {
  method: "POST",
  headers: {
    "Authorization": `Bearer ${process.env.NOTTE_API_KEY}`,
  },
  body: form,
});
if (!response.ok) throw new Error(await response.text());
console.log(await response.text());
```

**Example response**

```json tab=201
{
  "id": "<string>",
  "session_id": "<string>",
  "filename": "<string>",
  "mime_type": "<string>",
  "size": 1,
  "checksum": "<string>",
  "created_at": "2026-01-01T00:00:00Z",
  "expires_at": "2026-01-01T00:00:00Z",
  "source": "user_upload",
  "browser_download_id": null
}
```

```json tab=422
{
  "detail": [
    {
      "loc": [
        "body",
        "file"
      ],
      "msg": "Invalid input",
      "type": "value_error"
    }
  ]
}
```

## Download session file

`GET /sessions/{session_id}/files/{file_id}`

**Path parameters**

| Name | Type | Required | Description |
| - | - | - | - |
| `session_id` | string | Yes |  |
| `file_id` | string | Yes |  |

```bash tab=cURL
curl -X GET "https://api.notte.cc/sessions/$SESSION_ID/files/$FILE_ID" \
  -H "Authorization: Bearer $NOTTE_API_KEY"
```

```python tab=Python
import os
import requests

url = f"https://api.notte.cc/sessions/{os.environ['SESSION_ID']}/files/{os.environ['FILE_ID']}"
headers = {
    "Authorization": f"Bearer {os.environ['NOTTE_API_KEY']}",
}
response = requests.get(url, headers=headers)
response.raise_for_status()
data = response.content
```

```typescript tab=TypeScript
const url = `https://api.notte.cc/sessions/${process.env.SESSION_ID}/files/${process.env.FILE_ID}`;
const response = await fetch(url, {
  method: "GET",
  headers: {
    "Authorization": `Bearer ${process.env.NOTTE_API_KEY}`,
  },
});
if (!response.ok) throw new Error(await response.text());
const data = await response.arrayBuffer();
```

**Example response**

```text tab=200
application/octet-stream
Binary file contents
```

```text tab=410
File expired
```

```json tab=422
{
  "detail": [
    {
      "loc": [
        "path",
        "session_id"
      ],
      "msg": "Invalid input",
      "type": "value_error"
    }
  ]
}
```

## Delete session file

`DELETE /sessions/{session_id}/files/{file_id}`

**Path parameters**

| Name | Type | Required | Description |
| - | - | - | - |
| `session_id` | string | Yes |  |
| `file_id` | string | Yes |  |

```bash tab=cURL
curl -X DELETE "https://api.notte.cc/sessions/$SESSION_ID/files/$FILE_ID" \
  -H "Authorization: Bearer $NOTTE_API_KEY"
```

```python tab=Python
import os
import requests

url = f"https://api.notte.cc/sessions/{os.environ['SESSION_ID']}/files/{os.environ['FILE_ID']}"
headers = {
    "Authorization": f"Bearer {os.environ['NOTTE_API_KEY']}",
}
response = requests.delete(url, headers=headers)
response.raise_for_status()
print(response.status_code)
```

```typescript tab=TypeScript
const url = `https://api.notte.cc/sessions/${process.env.SESSION_ID}/files/${process.env.FILE_ID}`;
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
        "session_id"
      ],
      "msg": "Invalid input",
      "type": "value_error"
    }
  ]
}
```

## List shares

`GET /sessions/{session_id}/shares`

**Path parameters**

| Name | Type | Required | Description |
| - | - | - | - |
| `session_id` | string | Yes |  |

**Response**: object

```bash tab=cURL
curl -X GET "https://api.notte.cc/sessions/$SESSION_ID/shares" \
  -H "Authorization: Bearer $NOTTE_API_KEY"
```

```python tab=Python
import os
import requests

url = f"https://api.notte.cc/sessions/{os.environ['SESSION_ID']}/shares"
headers = {
    "Authorization": f"Bearer {os.environ['NOTTE_API_KEY']}",
}
response = requests.get(url, headers=headers)
response.raise_for_status()
print(response.text)
```

```typescript tab=TypeScript
const url = `https://api.notte.cc/sessions/${process.env.SESSION_ID}/shares`;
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
{}
```

```json tab=422
{
  "detail": [
    {
      "loc": [
        "path",
        "session_id"
      ],
      "msg": "Invalid input",
      "type": "value_error"
    }
  ]
}
```

## Create share

`POST /sessions/{session_id}/shares`

**Path parameters**

| Name | Type | Required | Description |
| - | - | - | - |
| `session_id` | string | Yes |  |

**Request body**

| Name | Type | Required | Description |
| - | - | - | - |
| `expires_in_minutes` | integer | No | Default `1440`. |

**Response**: object

```bash tab=cURL
curl -X POST "https://api.notte.cc/sessions/$SESSION_ID/shares" \
  -H "Authorization: Bearer $NOTTE_API_KEY" \
  -H "Content-Type: application/json" \
  -d '{}'
```

```python tab=Python
import os
import requests

url = f"https://api.notte.cc/sessions/{os.environ['SESSION_ID']}/shares"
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
const url = `https://api.notte.cc/sessions/${process.env.SESSION_ID}/shares`;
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
{}
```

```json tab=422
{
  "detail": [
    {
      "loc": [
        "body",
        "expires_in_minutes"
      ],
      "msg": "Invalid input",
      "type": "value_error"
    }
  ]
}
```

## Revoke share

`DELETE /sessions/{session_id}/shares/{share_id}`

**Path parameters**

| Name | Type | Required | Description |
| - | - | - | - |
| `session_id` | string | Yes |  |
| `share_id` | string | Yes |  |

```bash tab=cURL
curl -X DELETE "https://api.notte.cc/sessions/$SESSION_ID/shares/$SHARE_ID" \
  -H "Authorization: Bearer $NOTTE_API_KEY"
```

```python tab=Python
import os
import requests

url = f"https://api.notte.cc/sessions/{os.environ['SESSION_ID']}/shares/{os.environ['SHARE_ID']}"
headers = {
    "Authorization": f"Bearer {os.environ['NOTTE_API_KEY']}",
}
response = requests.delete(url, headers=headers)
response.raise_for_status()
print(response.status_code)
```

```typescript tab=TypeScript
const url = `https://api.notte.cc/sessions/${process.env.SESSION_ID}/shares/${process.env.SHARE_ID}`;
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
        "session_id"
      ],
      "msg": "Invalid input",
      "type": "value_error"
    }
  ]
}
```

## List sessions

`GET /sessions`

Lists your sessions, newest first. By default it returns only active sessions, 10 per page.

| Name | Type | Required | Description |
| - | - | - | - |
| `page` | integer | No | Page number, from `1`. Default `1`. |
| `page_size` | integer | No | Sessions per page. Default `10`. |
| `only_active` | boolean | No | Return only active sessions. Default `true`. Set `false` to include closed ones. |
| `only_current_token` | boolean | No | Return only sessions started with the API key of this request. Default `false`. |
| `include_system` | boolean | No | Include internal system sessions. Default `true`. |
| `tags` | object | No | Only sessions with every one of these tags, as `tags[<key>]=<value>`, for example `tags[user]=123`. |

| Field | Type | Description |
| - | - | - |
| `items` | object[] | The sessions on this page, each as in [Start a session](#start-a-session). |
| `page` | integer | This page's number. |
| `page_size` | integer | The page size. |
| `has_next` | boolean | Whether there is a next page. |
| `has_previous` | boolean | Whether there is a previous page. |

```bash tab=cURL
curl "https://api.notte.cc/sessions?only_active=false&page_size=20" \
  -H "Authorization: Bearer $NOTTE_API_KEY"
```

```python tab=Python
sessions = client.sessions.list(only_active=False, page_size=20)
for session in sessions:
    print(session.session_id, session.status, session.created_at)
```

```typescript tab=TypeScript
const sessions = await client.sessions.list({ only_active: false, page_size: 20 });
for (const session of sessions) {
  console.log(session.session_id, session.status, session.created_at);
}
```

**Example response**

```json tab=200
{
  "items": [
    {
      "record_session": true,
      "log_session": true,
      "session_id": "<string>",
      "idle_timeout_minutes": 1,
      "max_duration_minutes": 15,
      "created_at": "2026-01-01T00:00:00Z",
      "closed_at": null,
      "last_accessed_at": "2026-01-01T00:00:00Z",
      "duration": "<string>",
      "status": "active",
      "close_reason": null,
      "steps": [
        {}
      ],
      "error": null,
      "proxies": false,
      "secret_proxy": null,
      "browser_type": "chromium",
      "network_request_bytes": 0,
      "network_response_bytes": 0,
      "user_agent": null,
      "viewport_width": null,
      "viewport_height": null,
      "solve_captchas": null,
      "cdp_url": null,
      "playwright_url": null,
      "viewer_url": null,
      "web_bot_auth": false,
      "auth_ids": [],
      "system_hidden": false,
      "pausable": false,
      "started_without_proxy": false,
      "warnings": [
        {
          "code": "<string>",
          "message": "<string>"
        }
      ],
      "tags": {},
      "timeout_minutes": 1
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

The SDKs return the sessions of the requested page as a list.

## Get a session

`GET /sessions/{session_id}`

Returns a session's current state, whether it is active or closed, including every step it ran.

| Name | Type | Required | Description |
| - | - | - | - |
| `session_id` | string | Yes | The session's ID, in the path. |

| Field | Type | Description |
| - | - | - |
| `session_id` | string | The session's ID. |
| `status` | string | `active`, `authenticating`, `paused`, `closed`, `error` or `timed_out`. |
| `close_reason` | string or null | Why it closed: `manual`, `idle_timeout`, `max_duration`, `error` or `unknown`. `null` while active. |
| `created_at` | string | When the session started. |
| `closed_at` | string or null | When the session closed. |
| `last_accessed_at` | string | The last operation, which resets the idle timeout. |
| `duration` | string | How long the session ran. |
| `steps` | object[] | Every action and observation, oldest first. For long sessions, use [List session steps](#list-session-steps). |
| `error` | string or null | The error message, if the session failed. |
| `network_request_bytes`, `network_response_bytes` | integer | Bytes sent and received, used for proxy billing. |
| `cdp_url`, `viewer_url` | string or null | As in [Start a session](#start-a-session). |

```bash tab=cURL
curl "https://api.notte.cc/sessions/$SESSION_ID" \
  -H "Authorization: Bearer $NOTTE_API_KEY"
```

```python tab=Python
session = client.sessions.status(session_id)
print(session.status, session.close_reason)
```

```typescript tab=TypeScript
const session = await client.sessions.status(sessionId);
console.log(session.status, session.close_reason);
```

**Example response**

```json tab=200
{
  "record_session": true,
  "log_session": true,
  "session_id": "<string>",
  "idle_timeout_minutes": 1,
  "max_duration_minutes": 15,
  "created_at": "2026-01-01T00:00:00Z",
  "closed_at": null,
  "last_accessed_at": "2026-01-01T00:00:00Z",
  "duration": "<string>",
  "status": "active",
  "close_reason": null,
  "steps": [
    {}
  ],
  "error": null,
  "proxies": false,
  "secret_proxy": null,
  "browser_type": "chromium",
  "network_request_bytes": 0,
  "network_response_bytes": 0,
  "user_agent": null,
  "viewport_width": null,
  "viewport_height": null,
  "solve_captchas": null,
  "cdp_url": null,
  "playwright_url": null,
  "viewer_url": null,
  "web_bot_auth": false,
  "auth_ids": [],
  "system_hidden": false,
  "pausable": false,
  "started_without_proxy": false,
  "warnings": [
    {
      "code": "<string>",
      "message": "<string>"
    }
  ],
  "tags": {},
  "timeout_minutes": 1
}
```

```json tab=422
{
  "detail": [
    {
      "loc": [
        "path",
        "session_id"
      ],
      "msg": "Invalid input",
      "type": "value_error"
    }
  ]
}
```

## Session auth readiness

`GET /sessions/{session_id}/auth`

**Path parameters**

| Name | Type | Required | Description |
| - | - | - | - |
| `session_id` | string | Yes |  |

**Response**

| Field | Type | Description |
| - | - | - |
| `session_id` | string |  |
| `status` | string | One of `authenticating`, `active`, `failed`, `closed`. |
| `operations` | object[] |  |
| `error` | string |  |

```bash tab=cURL
curl -X GET "https://api.notte.cc/sessions/$SESSION_ID/auth" \
  -H "Authorization: Bearer $NOTTE_API_KEY"
```

```python tab=Python
import os
import requests

url = f"https://api.notte.cc/sessions/{os.environ['SESSION_ID']}/auth"
headers = {
    "Authorization": f"Bearer {os.environ['NOTTE_API_KEY']}",
}
response = requests.get(url, headers=headers)
response.raise_for_status()
print(response.text)
```

```typescript tab=TypeScript
const url = `https://api.notte.cc/sessions/${process.env.SESSION_ID}/auth`;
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
  "session_id": "<string>",
  "status": "authenticating",
  "operations": [
    {
      "id": "<string>",
      "connection_id": "<string>",
      "session_id": null,
      "source": "<string>",
      "status": "pending",
      "phase": "<string>",
      "attempt": 0,
      "auth_retry": 0,
      "authenticated": null,
      "failure_code": null,
      "error": null,
      "deadline": "2026-01-01T00:00:00Z",
      "created_at": "2026-01-01T00:00:00Z",
      "updated_at": "2026-01-01T00:00:00Z"
    }
  ],
  "error": null
}
```

```json tab=422
{
  "detail": [
    {
      "loc": [
        "path",
        "session_id"
      ],
      "msg": "Invalid input",
      "type": "value_error"
    }
  ]
}
```

## Session network logs

`GET /sessions/{session_id}/network/logs`

Retrieve network request/response logs for a session.

Returns a list of batch files containing XHR/Fetch requests and responses
that occurred during the session. Each batch file is a JSON file containing
multiple requests and responses grouped together.

Viewer links (``interact`` tokens) get download URLs to a redacted copy of
each batch instead, without bodies and with credential headers redacted.
Batches recorded before the copy existed have no download URL.

**Path parameters**

| Name | Type | Required | Description |
| - | - | - | - |
| `session_id` | string | Yes |  |

**Query parameters**

| Name | Type | Required | Description |
| - | - | - | - |
| `limit` | integer | No | Maximum number of batch files to return Default `100`. |
| `download` | boolean | No | Whether to include download URLs for the logs Default `true`. |

**Response**

| Field | Type | Description |
| - | - | - |
| `session_id` | string |  |
| `format` | string | Default `batched_v1`. |
| `batches` | object[] |  |
| `total_batch_count` | integer |  |

```bash tab=cURL
curl -X GET "https://api.notte.cc/sessions/$SESSION_ID/network/logs" \
  -H "Authorization: Bearer $NOTTE_API_KEY"
```

```python tab=Python
import os
import requests

url = f"https://api.notte.cc/sessions/{os.environ['SESSION_ID']}/network/logs"
headers = {
    "Authorization": f"Bearer {os.environ['NOTTE_API_KEY']}",
}
response = requests.get(url, headers=headers)
response.raise_for_status()
print(response.text)
```

```typescript tab=TypeScript
const url = `https://api.notte.cc/sessions/${process.env.SESSION_ID}/network/logs`;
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
  "session_id": "<string>",
  "format": "batched_v1",
  "batches": [
    {
      "key": "<string>",
      "size": 1,
      "download_url": null,
      "download_url_expires_in_seconds": null
    }
  ],
  "total_batch_count": 1
}
```

```json tab=422
{
  "detail": [
    {
      "loc": [
        "path",
        "session_id"
      ],
      "msg": "Invalid input",
      "type": "value_error"
    }
  ]
}
```

## Pause session

`POST /sessions/{session_id}/pause`

**Path parameters**

| Name | Type | Required | Description |
| - | - | - | - |
| `session_id` | string | Yes |  |

**Response**

| Field | Type | Description |
| - | - | - |
| `record_session` | boolean | Whether saved session replay is enabled. Defaults to true. Default `true`. |
| `log_session` | boolean | Whether saved browser session logs are enabled. Defaults to true. Default `true`. |
| `session_id` | string | The ID of the session (created or existing). Use this ID to interact with the session for the next operation. |
| `idle_timeout_minutes` | integer | Session idle timeout in minutes. Will timeout if now() > last access time + idle_timeout_minutes |
| `max_duration_minutes` | integer | Session max duration in minutes. Will timeout if now() > creation time + max_duration_minutes Default `15`. |
| `created_at` | string | Session creation time |
| `closed_at` | string | Session closing time |
| `last_accessed_at` | string | Last access time |
| `duration` | string | Session duration |
| `status` | string | One of `active`, `authenticating`, `closed`, `error`, `timed_out`, `paused`. |
| `close_reason` | string | Reason the session closed, if it is no longer active One of `manual`, `idle_timeout`, `max_duration`, `error`, `unknown`. |
| `steps` | object[] | Steps of the session |
| `error` | string | Error message if the operation failed to complete |
| `proxies` | boolean | Whether proxies were used for the session. True if any proxy was applied during session creation. Default `false`. |
| `secret_proxy` | object | The session's secret proxy: its server, hosts and CA fingerprints, never its credentials. |
| `browser_type` | string | One of `chromium`, `chrome`, `firefox`, `chrome-nightly`, `chrome-turbo`. Default `chromium`. |
| `network_request_bytes` | integer | Total byte usage for network requests. Default `0`. |
| `network_response_bytes` | integer | Total byte usage for network responses. Default `0`. |
| `user_agent` | string | The user agent to use for the session |
| `viewport_width` | integer | The width of the viewport |
| `viewport_height` | integer | The height of the viewport |
| `solve_captchas` | boolean | Whether to solve captchas. |
| `cdp_url` | string | The URL to connect to the CDP server. |
| `playwright_url` | string | The WebSocket URL for Playwright's chromium.connect(), when supported by the server. Requires a matching Playwright client version. This is a live browser connection, not a replay URL. |
| `viewer_url` | string | The remote session viewer URL. |
| `web_bot_auth` | boolean | Whether to use web bot authentication. Default `false`. |
| `auth_ids` | string[] | Managed Auth connection IDs attached to this session. |
| `system_hidden` | boolean | Whether this session is an internal system run. Internal system runs are omitted from session.list() unless include_system=True is requested. Default `false`. |
| `pausable` | boolean | Whether the session can be paused now (POST /sessions/{session_id}/pause). Only in a status read. Default `false`. |
| `started_without_proxy` | boolean | True when the session asked for the default managed proxy, none was available, and it started without a proxy instead (its traffic leaves from Notte's own IP addresses). A workspace turns this fallback off in Settings > Proxies; its starts then fail instead. Default `false`. |
| `warnings` | object[] | Conditions the session started with that the caller should know about, such as `PROXY_UNAVAILABLE_NO_PROXY_FALLBACK` when no managed proxy was available and the session runs without one, `PROXY_FALLBACK_USED` when it runs on an entry of `proxies` after the first, and `PROXY_FALLBACK_ENTRY_DROPPED` for each later entry of `proxies` its connections never move to. |
| `tags` | object | The tags the session started with (`tags` on POST /sessions/start). Absent when it has none. |
| `timeout_minutes` | integer |  |

```bash tab=cURL
curl -X POST "https://api.notte.cc/sessions/$SESSION_ID/pause" \
  -H "Authorization: Bearer $NOTTE_API_KEY"
```

```python tab=Python
import os
import requests

url = f"https://api.notte.cc/sessions/{os.environ['SESSION_ID']}/pause"
headers = {
    "Authorization": f"Bearer {os.environ['NOTTE_API_KEY']}",
}
response = requests.post(url, headers=headers)
response.raise_for_status()
print(response.text)
```

```typescript tab=TypeScript
const url = `https://api.notte.cc/sessions/${process.env.SESSION_ID}/pause`;
const response = await fetch(url, {
  method: "POST",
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
  "record_session": true,
  "log_session": true,
  "session_id": "<string>",
  "idle_timeout_minutes": 1,
  "max_duration_minutes": 15,
  "created_at": "2026-01-01T00:00:00Z",
  "closed_at": null,
  "last_accessed_at": "2026-01-01T00:00:00Z",
  "duration": "<string>",
  "status": "active",
  "close_reason": null,
  "steps": [
    {}
  ],
  "error": null,
  "proxies": false,
  "secret_proxy": null,
  "browser_type": "chromium",
  "network_request_bytes": 0,
  "network_response_bytes": 0,
  "user_agent": null,
  "viewport_width": null,
  "viewport_height": null,
  "solve_captchas": null,
  "cdp_url": null,
  "playwright_url": null,
  "viewer_url": null,
  "web_bot_auth": false,
  "auth_ids": [],
  "system_hidden": false,
  "pausable": false,
  "started_without_proxy": false,
  "warnings": [
    {
      "code": "<string>",
      "message": "<string>"
    }
  ],
  "tags": {},
  "timeout_minutes": 1
}
```

```json tab=422
{
  "detail": [
    {
      "loc": [
        "path",
        "session_id"
      ],
      "msg": "Invalid input",
      "type": "value_error"
    }
  ]
}
```

## Session profile preview

`GET /sessions/{session_id}/profile-preview`

**Path parameters**

| Name | Type | Required | Description |
| - | - | - | - |
| `session_id` | string | Yes |  |

**Query parameters**

| Name | Type | Required | Description |
| - | - | - | - |
| `include_cookies` | boolean | No | Default `false`. |

**Response**

| Field | Type | Description |
| - | - | - |
| `profile` | object |  |
| `cookie_domains` | string[] |  |

```bash tab=cURL
curl -X GET "https://api.notte.cc/sessions/$SESSION_ID/profile-preview" \
  -H "Authorization: Bearer $NOTTE_API_KEY"
```

```python tab=Python
import os
import requests

url = f"https://api.notte.cc/sessions/{os.environ['SESSION_ID']}/profile-preview"
headers = {
    "Authorization": f"Bearer {os.environ['NOTTE_API_KEY']}",
}
response = requests.get(url, headers=headers)
response.raise_for_status()
print(response.text)
```

```typescript tab=TypeScript
const url = `https://api.notte.cc/sessions/${process.env.SESSION_ID}/profile-preview`;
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
  "profile": null,
  "cookie_domains": null
}
```

```json tab=422
{
  "detail": [
    {
      "loc": [
        "path",
        "session_id"
      ],
      "msg": "Invalid input",
      "type": "value_error"
    }
  ]
}
```

## Get the session replay

`GET /sessions/{session_id}/replay`

Returns presigned URLs for the session's video [recording](/docs/observability/recordings). The replay is ready after the session closes.

| Name | Type | Required | Description |
| - | - | - | - |
| `session_id` | string | Yes | The session's ID, in the path. |

| Field | Type | Description |
| - | - | - |
| `mp4_url` | string or null | Presigned URL of the MP4 video. |
| `playlist_content` | string or null | HLS playlist with presigned segment URLs, for any HLS player. |
| `expires_at` | string | When the presigned URLs expire, one hour after they are issued. |
| `video_duration_ms` | integer or null | Length of the video. |

When no replay is ready, the API answers `404` or `410` with a `replay_status` (`waiting_for_session`, `processing`, `disabled`, `failed`, `unavailable` or `unknown`) and a `retryable` flag.

```bash tab=cURL
curl "https://api.notte.cc/sessions/$SESSION_ID/replay" \
  -H "Authorization: Bearer $NOTTE_API_KEY"
```

```python tab=Python
replay = client.sessions.replay(session_id)  # waits until the replay is ready
replay.download("replay.mp4")
print(replay.expires_at)
```

```typescript tab=TypeScript
const replay = await client.sessions.replay(sessionId);
console.log(replay.mp4_url, replay.expires_at);
```

**Example response**

```json tab=200
{
  "playlist_content": null,
  "mp4_url": null,
  "expires_at": "<string>",
  "mouse_manifest_url": null,
  "mouse_chunk_urls": null,
  "mouse_next_offset": null,
  "video_start_ms": null,
  "video_duration_ms": null
}
```

```json tab=404
{
  "detail": "<string>",
  "session_id": null,
  "status": 1,
  "error": "<string>",
  "message": "<string>",
  "replay_status": "waiting_for_session",
  "retryable": true
}
```

```json tab=410
{
  "detail": "<string>",
  "session_id": null,
  "status": 1,
  "error": "<string>",
  "message": "<string>",
  "replay_status": "waiting_for_session",
  "retryable": true
}
```

```json tab=422
{
  "detail": [
    {
      "loc": [
        "path",
        "session_id"
      ],
      "msg": "Invalid input",
      "type": "value_error"
    }
  ]
}
```

The Python SDK polls until the replay is ready, for up to 240 seconds. The TypeScript `client.sessions.replay()` makes one request. To wait in TypeScript, call `session.replay()` on a `client.Session()` object.

## Session mouse replay

`GET /sessions/{session_id}/replay/mouse`

**Path parameters**

| Name | Type | Required | Description |
| - | - | - | - |
| `session_id` | string | Yes |  |

**Query parameters**

| Name | Type | Required | Description |
| - | - | - | - |
| `offset` | integer | No | Default `0`. |

**Response**

| Field | Type | Description |
| - | - | - |
| `mouse_manifest_url` | string |  |
| `mouse_chunk_urls` | array |  |
| `mouse_next_offset` | integer |  |

```bash tab=cURL
curl -X GET "https://api.notte.cc/sessions/$SESSION_ID/replay/mouse" \
  -H "Authorization: Bearer $NOTTE_API_KEY"
```

```python tab=Python
import os
import requests

url = f"https://api.notte.cc/sessions/{os.environ['SESSION_ID']}/replay/mouse"
headers = {
    "Authorization": f"Bearer {os.environ['NOTTE_API_KEY']}",
}
response = requests.get(url, headers=headers)
response.raise_for_status()
print(response.text)
```

```typescript tab=TypeScript
const url = `https://api.notte.cc/sessions/${process.env.SESSION_ID}/replay/mouse`;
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
  "mouse_manifest_url": null,
  "mouse_chunk_urls": null,
  "mouse_next_offset": null
}
```

```json tab=422
{
  "detail": [
    {
      "loc": [
        "path",
        "session_id"
      ],
      "msg": "Invalid input",
      "type": "value_error"
    }
  ]
}
```

## Resume session

`POST /sessions/{session_id}/resume`

**Path parameters**

| Name | Type | Required | Description |
| - | - | - | - |
| `session_id` | string | Yes |  |

**Response**

| Field | Type | Description |
| - | - | - |
| `record_session` | boolean | Whether saved session replay is enabled. Defaults to true. Default `true`. |
| `log_session` | boolean | Whether saved browser session logs are enabled. Defaults to true. Default `true`. |
| `session_id` | string | The ID of the session (created or existing). Use this ID to interact with the session for the next operation. |
| `idle_timeout_minutes` | integer | Session idle timeout in minutes. Will timeout if now() > last access time + idle_timeout_minutes |
| `max_duration_minutes` | integer | Session max duration in minutes. Will timeout if now() > creation time + max_duration_minutes Default `15`. |
| `created_at` | string | Session creation time |
| `closed_at` | string | Session closing time |
| `last_accessed_at` | string | Last access time |
| `duration` | string | Session duration |
| `status` | string | One of `active`, `authenticating`, `closed`, `error`, `timed_out`, `paused`. |
| `close_reason` | string | Reason the session closed, if it is no longer active One of `manual`, `idle_timeout`, `max_duration`, `error`, `unknown`. |
| `steps` | object[] | Steps of the session |
| `error` | string | Error message if the operation failed to complete |
| `proxies` | boolean | Whether proxies were used for the session. True if any proxy was applied during session creation. Default `false`. |
| `secret_proxy` | object | The session's secret proxy: its server, hosts and CA fingerprints, never its credentials. |
| `browser_type` | string | One of `chromium`, `chrome`, `firefox`, `chrome-nightly`, `chrome-turbo`. Default `chromium`. |
| `network_request_bytes` | integer | Total byte usage for network requests. Default `0`. |
| `network_response_bytes` | integer | Total byte usage for network responses. Default `0`. |
| `user_agent` | string | The user agent to use for the session |
| `viewport_width` | integer | The width of the viewport |
| `viewport_height` | integer | The height of the viewport |
| `solve_captchas` | boolean | Whether to solve captchas. |
| `cdp_url` | string | The URL to connect to the CDP server. |
| `playwright_url` | string | The WebSocket URL for Playwright's chromium.connect(), when supported by the server. Requires a matching Playwright client version. This is a live browser connection, not a replay URL. |
| `viewer_url` | string | The remote session viewer URL. |
| `web_bot_auth` | boolean | Whether to use web bot authentication. Default `false`. |
| `auth_ids` | string[] | Managed Auth connection IDs attached to this session. |
| `system_hidden` | boolean | Whether this session is an internal system run. Internal system runs are omitted from session.list() unless include_system=True is requested. Default `false`. |
| `pausable` | boolean | Whether the session can be paused now (POST /sessions/{session_id}/pause). Only in a status read. Default `false`. |
| `started_without_proxy` | boolean | True when the session asked for the default managed proxy, none was available, and it started without a proxy instead (its traffic leaves from Notte's own IP addresses). A workspace turns this fallback off in Settings > Proxies; its starts then fail instead. Default `false`. |
| `warnings` | object[] | Conditions the session started with that the caller should know about, such as `PROXY_UNAVAILABLE_NO_PROXY_FALLBACK` when no managed proxy was available and the session runs without one, `PROXY_FALLBACK_USED` when it runs on an entry of `proxies` after the first, and `PROXY_FALLBACK_ENTRY_DROPPED` for each later entry of `proxies` its connections never move to. |
| `tags` | object | The tags the session started with (`tags` on POST /sessions/start). Absent when it has none. |
| `timeout_minutes` | integer |  |

```bash tab=cURL
curl -X POST "https://api.notte.cc/sessions/$SESSION_ID/resume" \
  -H "Authorization: Bearer $NOTTE_API_KEY"
```

```python tab=Python
import os
import requests

url = f"https://api.notte.cc/sessions/{os.environ['SESSION_ID']}/resume"
headers = {
    "Authorization": f"Bearer {os.environ['NOTTE_API_KEY']}",
}
response = requests.post(url, headers=headers)
response.raise_for_status()
print(response.text)
```

```typescript tab=TypeScript
const url = `https://api.notte.cc/sessions/${process.env.SESSION_ID}/resume`;
const response = await fetch(url, {
  method: "POST",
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
  "record_session": true,
  "log_session": true,
  "session_id": "<string>",
  "idle_timeout_minutes": 1,
  "max_duration_minutes": 15,
  "created_at": "2026-01-01T00:00:00Z",
  "closed_at": null,
  "last_accessed_at": "2026-01-01T00:00:00Z",
  "duration": "<string>",
  "status": "active",
  "close_reason": null,
  "steps": [
    {}
  ],
  "error": null,
  "proxies": false,
  "secret_proxy": null,
  "browser_type": "chromium",
  "network_request_bytes": 0,
  "network_response_bytes": 0,
  "user_agent": null,
  "viewport_width": null,
  "viewport_height": null,
  "solve_captchas": null,
  "cdp_url": null,
  "playwright_url": null,
  "viewer_url": null,
  "web_bot_auth": false,
  "auth_ids": [],
  "system_hidden": false,
  "pausable": false,
  "started_without_proxy": false,
  "warnings": [
    {
      "code": "<string>",
      "message": "<string>"
    }
  ],
  "tags": {},
  "timeout_minutes": 1
}
```

```json tab=422
{
  "detail": [
    {
      "loc": [
        "path",
        "session_id"
      ],
      "msg": "Invalid input",
      "type": "value_error"
    }
  ]
}
```

## Get session script

`GET /sessions/{session_id}/workflow/code`

Generate a Python script from a session's trajectory.

This endpoint generates executable Python code that replicates the session's actions,
with proper `client.AgentFallback` blocks for steps that were executed by agents.

Returns both a Python script and JSON actions list.

**Path parameters**

| Name | Type | Required | Description |
| - | - | - | - |
| `session_id` | string | Yes |  |

**Query parameters**

| Name | Type | Required | Description |
| - | - | - | - |
| `as_workflow` | boolean | Yes | Whether to return code as standalone workflow or just relevant instructions |
| `infer_response_format` | boolean | No | Whether to infer response_format schema for scrape calls that have instructions but no schema Default `false`. |

**Response**

| Field | Type | Description |
| - | - | - |
| `python_script` | string | Python script to replicate agent steps |
| `json_actions` | object[] | Json actions to replicate agent steps |

```bash tab=cURL
curl -X GET "https://api.notte.cc/sessions/$SESSION_ID/workflow/code?as_workflow=true" \
  -H "Authorization: Bearer $NOTTE_API_KEY"
```

```python tab=Python
import os
import requests

url = f"https://api.notte.cc/sessions/{os.environ['SESSION_ID']}/workflow/code?as_workflow=true"
headers = {
    "Authorization": f"Bearer {os.environ['NOTTE_API_KEY']}",
}
response = requests.get(url, headers=headers)
response.raise_for_status()
print(response.text)
```

```typescript tab=TypeScript
const url = `https://api.notte.cc/sessions/${process.env.SESSION_ID}/workflow/code?as_workflow=true`;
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
  "python_script": "<string>",
  "json_actions": [
    {}
  ]
}
```

```json tab=422
{
  "detail": [
    {
      "loc": [
        "path",
        "session_id"
      ],
      "msg": "Invalid input",
      "type": "value_error"
    }
  ]
}
```

## List session tag limits

`GET /session-tag-limits`

**Response**

| Field | Type | Description |
| - | - | - |
| `items` | object[] | Each [rule](#create-a-session-tag-limit) includes its ID, tag key, optional value, session limit and timestamps. |

```bash tab=cURL
curl -X GET "https://api.notte.cc/session-tag-limits" \
  -H "Authorization: Bearer $NOTTE_API_KEY"
```

```python tab=Python
import os
import requests

url = "https://api.notte.cc/session-tag-limits"
headers = {
    "Authorization": f"Bearer {os.environ['NOTTE_API_KEY']}",
}
response = requests.get(url, headers=headers)
response.raise_for_status()
print(response.text)
```

```typescript tab=TypeScript
const url = "https://api.notte.cc/session-tag-limits";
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
      "key": "<string>",
      "value": null,
      "max_active_sessions": 1,
      "created_at": "2026-01-01T00:00:00Z",
      "updated_at": "2026-01-01T00:00:00Z"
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

## Create a session tag limit

`POST /session-tag-limits`

A rule for `project` with a limit of 1 lets each project run one session at a time. To give one project a different limit, create a second rule with the same key and that project's value. The value-specific rule takes precedence.

Use 1–40 letters, digits, underscores, dots or hyphens for the key. If you supply a value, use 1–256 characters. The limit ranges from 0 to 10,000. A successful request returns HTTP 201.

**Request body**

| Name | Type | Required | Description |
| - | - | - | - |
| `key` | string | Yes | The tag key, as sessions set it. |
| `value` | string | No | Limit only this value of the key, overriding the key's rule. Omit for every value. |
| `max_active_sessions` | integer | Yes | Most active or authenticating sessions one tag value may hold. 0 refuses every start with it. |

**Response**

| Field | Type | Description |
| - | - | - |
| `id` | string | The rule's id. |
| `key` | string | The tag key the rule applies to. |
| `value` | string | The one tag value the rule applies to, overriding the key's rule; null for every value of the key. |
| `max_active_sessions` | integer | Most live sessions each matching tag value may hold. |
| `created_at` | string |  |
| `updated_at` | string |  |

```bash tab=cURL
curl -X POST "https://api.notte.cc/session-tag-limits" \
  -H "Authorization: Bearer $NOTTE_API_KEY" \
  -H "Content-Type: application/json" \
  -d '{"key": "project", "max_active_sessions": 1}'
```

```python tab=Python
import os
import requests

url = "https://api.notte.cc/session-tag-limits"
headers = {
    "Authorization": f"Bearer {os.environ['NOTTE_API_KEY']}",
    "Content-Type": "application/json",
}
body = {'key': '...', 'max_active_sessions': 1}
response = requests.post(url, headers=headers, json=body)
response.raise_for_status()
print(response.text)
```

```typescript tab=TypeScript
const url = "https://api.notte.cc/session-tag-limits";
const response = await fetch(url, {
  method: "POST",
  headers: {
    "Authorization": `Bearer ${process.env.NOTTE_API_KEY}`,
    "Content-Type": "application/json",
  },
  body: JSON.stringify({"key": "...", "max_active_sessions": 1}),
});
if (!response.ok) throw new Error(await response.text());
console.log(await response.text());
```

**Example response**

```json tab=201
{
  "id": "<string>",
  "key": "<string>",
  "value": null,
  "max_active_sessions": 1,
  "created_at": "2026-01-01T00:00:00Z",
  "updated_at": "2026-01-01T00:00:00Z"
}
```

```json tab=422
{
  "detail": [
    {
      "loc": [
        "body",
        "key"
      ],
      "msg": "Invalid input",
      "type": "value_error"
    }
  ]
}
```

## Update a session tag limit

`PATCH /session-tag-limits/{rule_id}`

**Path parameters**

| Name | Type | Required | Description |
| - | - | - | - |
| `rule_id` | string | Yes | The rule ID from [List session tag limits](#list-session-tag-limits). |

**Request body**

| Name | Type | Required | Description |
| - | - | - | - |
| `max_active_sessions` | integer | Yes | Most active or authenticating sessions one tag value may hold. 0 refuses every start with it. |

**Response**

| Field | Type | Description |
| - | - | - |
| `id` | string | The rule's id. |
| `key` | string | The tag key the rule applies to. |
| `value` | string | The one tag value the rule applies to, overriding the key's rule; null for every value of the key. |
| `max_active_sessions` | integer | Most live sessions each matching tag value may hold. |
| `created_at` | string |  |
| `updated_at` | string |  |

```bash tab=cURL
curl -X PATCH "https://api.notte.cc/session-tag-limits/$RULE_ID" \
  -H "Authorization: Bearer $NOTTE_API_KEY" \
  -H "Content-Type: application/json" \
  -d '{"max_active_sessions": 1}'
```

```python tab=Python
import os
import requests

url = f"https://api.notte.cc/session-tag-limits/{os.environ['RULE_ID']}"
headers = {
    "Authorization": f"Bearer {os.environ['NOTTE_API_KEY']}",
    "Content-Type": "application/json",
}
body = {'max_active_sessions': 1}
response = requests.patch(url, headers=headers, json=body)
response.raise_for_status()
print(response.text)
```

```typescript tab=TypeScript
const url = `https://api.notte.cc/session-tag-limits/${process.env.RULE_ID}`;
const response = await fetch(url, {
  method: "PATCH",
  headers: {
    "Authorization": `Bearer ${process.env.NOTTE_API_KEY}`,
    "Content-Type": "application/json",
  },
  body: JSON.stringify({"max_active_sessions": 1}),
});
if (!response.ok) throw new Error(await response.text());
console.log(await response.text());
```

**Example response**

```json tab=200
{
  "id": "<string>",
  "key": "<string>",
  "value": null,
  "max_active_sessions": 1,
  "created_at": "2026-01-01T00:00:00Z",
  "updated_at": "2026-01-01T00:00:00Z"
}
```

```json tab=422
{
  "detail": [
    {
      "loc": [
        "body",
        "max_active_sessions"
      ],
      "msg": "Invalid input",
      "type": "value_error"
    }
  ]
}
```

## Delete a session tag limit

`DELETE /session-tag-limits/{rule_id}`

A successful deletion returns HTTP 204 with an empty body.

**Path parameters**

| Name | Type | Required | Description |
| - | - | - | - |
| `rule_id` | string | Yes | The rule ID from [List session tag limits](#list-session-tag-limits). |

```bash tab=cURL
curl -X DELETE "https://api.notte.cc/session-tag-limits/$RULE_ID" \
  -H "Authorization: Bearer $NOTTE_API_KEY"
```

```python tab=Python
import os
import requests

url = f"https://api.notte.cc/session-tag-limits/{os.environ['RULE_ID']}"
headers = {
    "Authorization": f"Bearer {os.environ['NOTTE_API_KEY']}",
}
response = requests.delete(url, headers=headers)
response.raise_for_status()
print(response.status_code)
```

```typescript tab=TypeScript
const url = `https://api.notte.cc/session-tag-limits/${process.env.RULE_ID}`;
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
        "rule_id"
      ],
      "msg": "Invalid input",
      "type": "value_error"
    }
  ]
}
```
