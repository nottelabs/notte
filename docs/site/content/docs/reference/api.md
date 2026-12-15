---
title: API conventions
description: The base URL, authentication, request and response format, pagination, rate limits and errors shared by every Notte API endpoint, and the SDKs that wrap them.
type: reference
reviewed: 2026-12-07
related:
  - reference/api/sessions
  - reference/errors
  - get-started/code
---

The Notte API is a REST API over HTTPS with JSON bodies. Everything the SDKs do goes through it, so you can call it from any language. This page covers the rules that every endpoint shares. For the session endpoints, see [Sessions API](/docs/reference/api/sessions).

## Base URL

```text
https://api.notte.cc
```

Paths have no version prefix, for example `POST https://api.notte.cc/sessions/start`. The machine-readable contract is the OpenAPI spec at [https://api.notte.cc/openapi.json](https://api.notte.cc/openapi.json).

## Authentication

Every request needs a Bearer token in the `Authorization` header.

1. Sign in to the [Notte Console](https://console.notte.cc).
2. Open the [API keys page](https://console.notte.cc/apikeys) and create or copy a key.
3. Put it in the `NOTTE_API_KEY` environment variable. Both SDKs read it automatically.

```bash tab=cURL
curl https://api.notte.cc/sessions \
  -H "Authorization: Bearer $NOTTE_API_KEY"
```

```python tab=Python
from notte_sdk import NotteClient

client = NotteClient()  # reads NOTTE_API_KEY
```

```typescript tab=TypeScript
import { NotteClient } from "notte-sdk";

const client = new NotteClient(); // reads NOTTE_API_KEY
```

To give an agent or a sandbox a credential that expires, mint a short-lived access token (`nat_...`) from your API key and send it in the same `Authorization: Bearer` header. A token expires within an hour and can be revoked at any time. A full token works everywhere except minting and revoking tokens, admin routes, and `POST /functions/{function_id}/runs/{run_id}`. Restricted tokens allow selected browser and data operations. Read-only tokens allow selected list and detail requests. See [access tokens](/docs/get-started/access-tokens).

> [!WARNING]
> `POST /functions/{function_id}/runs/start` needs the API key twice: as `Authorization: Bearer` and as the `x-notte-api-key` header. The SDKs send both. See [Call a function](/docs/functions/run).

## Requests and responses

| Header | Required | Value |
| - | - | - |
| `Authorization` | Yes | `Bearer` followed by your API key or access token. |
| `Content-Type` | For `POST` and `PATCH` | `application/json`. |

Request and response fields use `snake_case` (`max_duration_minutes`, `viewer_url`), and the SDKs keep the same names for session options. Times are ISO 8601 strings. Identifiers are strings: keep them as returned and pass them back as they are.

Optional request fields have defaults, so `POST /sessions/start` with an empty JSON object `{}` starts a session with the default settings.

## Pagination

List endpoints page their results in one of two ways.

**Page numbers.** `GET /sessions` takes `page` (from `1`) and `page_size`. The response has `items`, `page`, `page_size`, `has_next` and `has_previous`. Request the next page while `has_next` is `true`.

```bash
curl "https://api.notte.cc/sessions?page=2&page_size=20&only_active=false" \
  -H "Authorization: Bearer $NOTTE_API_KEY"
```

**Cursors.** `GET /sessions/{session_id}/steps` takes `cursor` and `limit`, and returns `next_cursor`. Pass `next_cursor` back as `cursor`, as is, until it is `null`. A cursor belongs to the session it came from. If it no longer applies, the API answers `400` with `SessionStepsCursorExpiredError`, and you restart without a cursor.

## Rate limits

Some endpoints are rate limited per API key, with a separate budget for each endpoint and a per-minute, per-hour and per-day window. The window sizes depend on your plan.

| Endpoint | Limited because |
| - | - |
| `POST /sessions/start` | It starts a browser. |
| `POST /prompts/improve`, `POST /prompts/nudge` | Prompt helpers. |

Two other limits return `429` too:

- **Active resources.** Your plan caps how many sessions, vaults and personas can be active at once. Over the cap, the API answers `429` with `NotteApiMaxActiveResourcesError`. Stop resources you no longer need.
- **Shared functions.** Running a function that someone else published is limited to 10 runs per minute and 100 runs per hour per caller.

Session start rate limits can return `X-RateLimit-Limit`, `X-RateLimit-Remaining`, `X-RateLimit-Reset` and `Retry-After`. Wait for the number of seconds in `Retry-After` when present. Otherwise use bounded exponential backoff with jitter. For capacity refusals and worker timeouts, see [failure recovery](/docs/production/retries). To raise your limits, [contact Notte](https://cal.com/team/notte/demo).

## Errors

Errors use standard HTTP status codes, a JSON body with `detail`, `status` and `message`, and an `X-Error-Class` header that names the error type.

| Status | Meaning |
| - | - |
| `401` | Missing or invalid API key, or expired access token. |
| `402` | Credits exhausted or a plan spend limit reached. |
| `403` | The route does not accept your credential. |
| `422` | Invalid request or parameter. |
| `429` | Rate limit or active-resource limit reached. |
| `500` | The operation failed while running. |
| `529` | Capacity refusal or worker timeout. Check [the error class](/docs/production/retries) before retrying. |

[Errors](/docs/reference/errors) lists every status and error class with its fix.

## SDKs

The SDKs wrap the API, read `NOTTE_API_KEY`, retry transient failures and manage the session lifecycle for you.

```bash tab=Python
pip install notte-sdk
```

```bash tab=TypeScript
npm install notte-sdk
```

- Python: [`notte-sdk` on PyPI](https://pypi.org/project/notte-sdk/), [reference](/docs/reference/python).
- TypeScript: [`notte-sdk` on npm](https://www.npmjs.com/package/notte-sdk), [reference](/docs/reference/typescript).

If the API rejects a field with "extra inputs not permitted", your SDK is older than the API expects. Upgrade it with `pip install --upgrade notte-sdk` or `npm install notte-sdk@latest`.
