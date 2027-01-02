---
title: Errors
description: Every HTTP status, error class and action error code that the Notte API returns, with what it means and how to fix it.
type: reference
reviewed: 2026-12-07
related:
  - reference/api
  - reference/api/sessions
  - troubleshooting
---

The Notte API uses standard HTTP status codes. Most error responses also carry an `X-Error-Class` header that names the error type. Use the status code and this header to tell errors apart, not the message text. For problems grouped by what you are doing, see [Troubleshooting](/docs/troubleshooting).

## Response format

Most errors share this envelope. `detail`, `error` and `message` carry the same text.

```json
{
  "detail": "Unauthorized. Invalid API key.",
  "session_id": null,
  "status": 401,
  "error": "Unauthorized. Invalid API key.",
  "message": "Unauthorized. Invalid API key."
}
```

`session_id` is the session involved, or `null`.

Request validation errors (`422`) use a different envelope, with each error summarized in `message`:

```json
{
  "status_code": 10422,
  "message": "1 validation error: {'type': 'missing', 'loc': ('body', 'url'), 'msg': 'Field required'}",
  "data": null
}
```

## HTTP status codes

| Status | Meaning | Fix |
| - | - | - |
| `200` | Success. | |
| `400` | The request cannot be served as sent, for example a steps `cursor` that no longer applies. | Read the `X-Error-Class` and the message. For steps, restart without a cursor. |
| `401` | The API key is missing or invalid, or the access token is expired or revoked. | Check `NOTTE_API_KEY` or mint a new token. |
| `402` | The workspace has no credits left (`NotteApiPlanLimitExceededError`), or a spend limit of your plan is reached. Agent runs still answer `401` for exhausted credits. | Buy credits or upgrade on the [Billing](https://console.notte.cc/billing) page. |
| `403` | The route does not accept your credential, such as an access token on a route that needs an API key. | Use an API key, or a full token instead of a restricted one. |
| `404` | The resource does not exist, or not yet, for example a replay that is still processing. | Check the ID. For a replay, wait and retry. |
| `410` | The resource is gone, for example a replay that will never be available. | Read `replay_status` in the body. |
| `422` | The request is malformed or a parameter is invalid. | Fix the field named in `message`. Upgrade the SDK if the message says "extra inputs not permitted". |
| `429` | A rate limit window is exhausted, or you have the maximum number of active sessions, vaults or personas for your plan. | Back off and retry, or stop resources you no longer need. |
| `500` | An operation failed while running, or an internal error. | Retry once. If it repeats, contact support with the `session_id`. |
| `529` | Capacity refusal or worker timeout. | Check `X-Error-Class` before [retrying](/docs/production/retries). |

## Error classes

The `X-Error-Class` header names one of these classes.

### `NotteApiInvalidApiKeyError`

Status `401`. Message: `Unauthorized. Invalid API key.` The API key is missing, mistyped or deleted. Copy a key from the [API keys page](https://console.notte.cc/apikeys) into `NOTTE_API_KEY`, and send it as `Authorization: Bearer <key>`.

### `NotteApiAccessTokenExpiredError`

Status `401`. Message: `access token expired at <time>; mint a new one`. Access tokens last at most an hour. Mint a new token from your API key.

### `NotteApiAccessTokenInvalidError`

Status `401`. Message: `invalid or revoked access token; mint a new one with your API key (POST /access-tokens)`. The token was revoked or is malformed. Mint a new one.

### `NotteApiAccessTokenNotAllowedError`

Status `403`. Message: `access tokens are not accepted on this route; use an API key`. Minting and revoking tokens, admin routes, and starting an existing function run by its ID (`POST /functions/{function_id}/runs/{run_id}`) take an API key only. Check the scope required by the route before changing credentials. See [access tokens](/docs/get-started/access-tokens).

### `NotteApiRateLimitExceededError`

Status `429`. Message such as `Rate limit exceeded: 50 per 1 minute`. You started sessions (`POST /sessions/start`) or called a prompt helper faster than your plan allows. Follow `Retry-After` when present. Otherwise retry with bounded exponential backoff and jitter. See [rate limits](/docs/reference/api#rate-limits).

### `NotteApiMaxActiveResourcesError`

Status `429`. Message such as `Max active sessions limit exceeded (limit: 5, current: 5)`. You already have as many active sessions, vaults or personas as your plan allows. Stop sessions you no longer need, or upgrade your plan. Retrying without freeing resources does not help.

### `NotteApiExecutionError`

Status `500`. An operation failed while it ran, for example an action on the page. Read the message, check the session's [recording](/docs/observability/recordings), and retry only if the operation is safe to repeat.

### `SessionStepsCursorExpiredError`

Status `400`, from `GET /sessions/{session_id}/steps`. The `cursor` no longer applies to the session. Restart from the first page, without a cursor.

## Cluster overloaded

Status `529`, with a `Retry-After` header. The body is:

```json
{
  "error": "Cluster is under heavy load. Please try again in a few minutes.",
  "detail": "Cluster is under heavy load. Please try again in a few minutes."
}
```

No browser is free to start your session. Wait for the `Retry-After` seconds, then retry. The SDKs retry capacity refusals by default.

### Worker timeout

A `529` with `X-Error-Class: WorkerRequestTimeout` means the worker did not respond in time. It may have completed the request. Check the result before repeating a write. The Python and TypeScript SDKs retry only idempotent methods for this error.

## Replay errors

`GET /sessions/{session_id}/replay` answers `404` or `410` with a `replay_status` and a `retryable` flag when no replay is available.

| `replay_status` | Meaning |
| - | - |
| `waiting_for_session` | The session is still active. The replay is built after it closes. |
| `processing` | The replay is being built. Retry shortly. |
| `disabled` | The session started with `record_session=False`. |
| `failed` | Building the replay failed. |
| `unavailable` | No replay exists for this session. |
| `unknown` | The state could not be determined. |

## Action error codes

These codes appear in the `code` of an action result, such as the result of `session.execute()`.

### `captcha_rejected`

The site rejected the CAPTCHA answer and showed the CAPTCHA again. The SDKs raise `CaptchaRejectedError`. Start a new session instead of retrying on the same page. See [CAPTCHA solving](/docs/stealth/captcha-solving).

### `captcha_check_timeout`

An action waited for a CAPTCHA check that did not finish within the request's time. With `action_executed: false`, the action did not run, so send it again.

## SDK exceptions

The SDKs turn error responses into exceptions.

| Python (`notte_sdk.errors`) | TypeScript (`notte-sdk`) | Raised when |
| - | - | - |
| `AuthenticationError` | `AuthenticationError` | The API key is missing or invalid. |
| `InvalidRequestError` | `InvalidRequestError` | A parameter is invalid, or (TypeScript) the API URL is not supported. |
| `NotteAPIError` | `NotteAPIError` | Any HTTP error. Read `status_code` (Python) or `statusCode` (TypeScript). |
| `NotteAPIExecutionError` | `ActionExecutionError` | An action or operation failed while it ran. |
| `CaptchaRejectedError` | `CaptchaRejectedError` | The site rejected a CAPTCHA answer. |
| `SessionClosedError` | `SessionClosedError` | The SDK cannot reach the browser because the session closed. The message says why, for example `it timed out after 3 minutes without activity`. |
| `FailedToRunCloudFunctionError` | `FailedToRunCloudFunctionError` | A [function](/docs/functions) run failed. |
| `FunctionRunRejectedError` | `FunctionRunRejectedError` | A function run raised an expected error and ended as `rejected`. |
| | `NotteTimeoutError` | A request or wait passed its deadline. |

In Python, import the function errors from `notte_sdk.endpoints.functions`. The Python `NotteAPIError` exposes `status_code` and the parsed body in `error`, but not the response headers. To read `X-Error-Class`, use an HTTP client that keeps the headers.
