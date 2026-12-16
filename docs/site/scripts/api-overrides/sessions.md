---
title: Sessions API
description: Start, list, get and stop sessions with the Notte API, and read or set their cookies, steps and replay.
type: reference
reviewed: 2026-12-07
readFirst:
  - reference/api
related:
  - reference/api
  - reference/errors
  - sessions/lifecycle
  - sessions/configuration
---

A session is one cloud browser that Notte runs for you. These endpoints start, list, get and stop sessions, and work with a session's cookies, steps and replay. For the base URL, authentication and pagination, see [API conventions](/docs/reference/api). For error codes, see [Errors](/docs/reference/errors).

The first example is a complete program. The later examples reuse its `client`, and the ID of a session in `SESSION_ID` (cURL), `session_id` (Python) or `sessionId` (TypeScript).

## Endpoints

| Method | Path | Description |
| - | - | - |
| `POST` | `/sessions/start` | [Start a session](#start-a-session) |
| `GET` | `/sessions` | [List sessions](#list-sessions) |
| `GET` | `/sessions/{session_id}` | [Get a session](#get-a-session) |
| `DELETE` | `/sessions/{session_id}/stop` | [Stop a session](#stop-a-session) |
| `GET` | `/sessions/{session_id}/cookies` | [Get session cookies](#get-session-cookies) |
| `POST` | `/sessions/{session_id}/cookies` | [Set session cookies](#set-session-cookies) |
| `GET` | `/sessions/{session_id}/steps` | [List session steps](#list-session-steps) |
| `GET` | `/sessions/{session_id}/replay` | [Get the session replay](#get-the-session-replay) |

Other session endpoints run page actions (`/sessions/{session_id}/page/execute`, `/page/observe`, `/page/scrape`), pause and resume a session, save its browser state to a profile, and read network logs and files. The [OpenAPI spec](https://api.notte.cc/openapi.json) lists all of them.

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

In application code, prefer `client.Session(...)` (a `with` block in Python, `use()` in TypeScript), which stops the session for you even when your code fails. See [Session lifecycle](/docs/sessions/lifecycle).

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

`iter_steps` and `iterSteps` follow `next_cursor` for you. For a single page, call `client.sessions.steps()`. A cursor that no longer applies answers `400` with `SessionStepsCursorExpiredError`: start again without a cursor.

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

The Python SDK polls until the replay is ready, for up to 240 seconds. The TypeScript `client.sessions.replay()` makes one request. To wait in TypeScript, call `session.replay()` on a `client.Session()` object.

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
