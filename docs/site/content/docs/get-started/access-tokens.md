---
title: Access tokens
description: Mint short-lived, revocable tokens from an API key, and give them to agents and sandboxes instead of the key.
type: guide
reviewed: 2026-12-08
readFirst:
  - get-started/agent-setup
related:
  - reference/errors
  - reference/rate-limits
  - sessions/lifecycle
  - functions/run
---

An access token is a short-lived credential that you mint from an API key. Give it to an agent, a sandbox or any other process you trust less than your own code, instead of your API key. A token acts as the API key it was minted from, expires after at most one hour, and you can revoke it at any time without touching the key. Its [scope](#choose-a-scope) decides which routes it can call. The Console offers full and restricted access.

| | API key | Full access token | Restricted access token |
| - | - | - | - |
| Looks like | `sk-notte-...` | `nat_...` | `nat_...` |
| Lifetime | Until revoked or rotated | 60 seconds to 1 hour, 15 minutes by default | 60 seconds to 1 hour, 15 minutes by default |
| Routes | All | [All but token and admin routes](#full-tokens) | [Sessions, page actions, session files, search, scrape, usage and health](#restricted-tokens) |
| Can mint or revoke tokens | Yes | No | No |

The flow:

1. Your code keeps the API key and mints a token with `POST /access-tokens`.
2. You pass only the token to the agent or sandbox, for example as its `NOTTE_API_KEY` environment variable.
3. The agent sends the token as a bearer token, exactly like an API key.
4. If the work runs longer than the token's lifetime, your code mints a new one. Tokens cannot be refreshed or extended.
5. When the work is done, your code revokes the token and stops the sessions it started.

If the token leaks, it stops working on its own when it expires, and it cannot be used to mint more tokens. Choose the [narrowest scope](#choose-a-scope) that covers the task.

## Before you begin

You need a Notte API key (`sk-notte-...`) in `NOTTE_API_KEY`. The Python examples use `requests` (`pip install requests`). Only an API key can mint tokens; a token cannot mint or revoke other tokens.

## Mint a token

Send `POST /access-tokens` with your API key.

```python tab=Python
import os
import requests

response = requests.post(
    "https://api.notte.cc/access-tokens",
    headers={"Authorization": f"Bearer {os.environ['NOTTE_API_KEY']}"},
    json={"expires_in": 900, "label": "sandbox-42", "scope": "restricted"},
)
response.raise_for_status()
data = response.json()
```

```typescript tab=TypeScript
const response = await fetch("https://api.notte.cc/access-tokens", {
  method: "POST",
  headers: {
    Authorization: `Bearer ${process.env.NOTTE_API_KEY}`,
    "Content-Type": "application/json",
  },
  body: JSON.stringify({"expires_in": 900, "label": "sandbox-42", "scope": "restricted"}),
});
if (!response.ok) throw new Error(await response.text());
const data = await response.json();
```

```bash tab=cURL
curl -X POST https://api.notte.cc/access-tokens \
  -H "Authorization: Bearer $NOTTE_API_KEY" \
  -H "Content-Type: application/json" \
  -d '{"expires_in": 900, "label": "sandbox-42", "scope": "restricted"}'
```

| Field | Type | Default | Description |
| - | - | - | - |
| `expires_in` | integer | `900` | Lifetime in seconds, from `60` to `3600`. |
| `label` | string | none | Optional free text of up to 128 characters, for example the ID of the sandbox that receives the token. |
| `scope` | string | `full` | Use `restricted` for browser tasks or `full` for trusted callers. The API also accepts `read_only` for selected reads. |

The body is optional. Without one, the token lives 15 minutes, has no label and has full access. The API answers `201 Created`:

```json
{
  "id": "<token id>",
  "token": "nat_...",
  "expires_at": "2026-11-12T21:15:00Z",
  "label": "sandbox-42",
  "scope": "restricted"
}
```

> [!WARNING]
> The `token` value is shown only in this response. Notte stores a hash of it, never the token itself, so it cannot be shown again. Keep the `id`: you need it to revoke the token.

An API key can have up to 50 active tokens at once; minting more answers `409`. Minting is also rate limited per API key, and answers `429` when you go over the limit.

## Use a token

Send the token in the `Authorization` header, the same way as an API key.

```python tab=Python
import os
import requests

response = requests.post(
    "https://api.notte.cc/sessions/start",
    headers={"Authorization": f"Bearer {os.environ['NOTTE_ACCESS_TOKEN']}"},
    json={},
)
response.raise_for_status()
data = response.json()
```

```typescript tab=TypeScript
const response = await fetch("https://api.notte.cc/sessions/start", {
  method: "POST",
  headers: {
    Authorization: `Bearer ${process.env.NOTTE_ACCESS_TOKEN}`,
    "Content-Type": "application/json",
  },
  body: JSON.stringify({}),
});
if (!response.ok) throw new Error(await response.text());
const data = await response.json();
```

```bash tab=cURL
curl -X POST https://api.notte.cc/sessions/start \
  -H "Authorization: Bearer $NOTTE_ACCESS_TOKEN" \
  -H "Content-Type: application/json" \
  -d '{}'
```

On the routes its scope allows, the request runs as the parent API key: the same workspace, plan, usage and rate limits. To give a token to code that uses the SDK or CLI, set it as that process's `NOTTE_API_KEY`.

## Revoke a token

Revoke a token with the API key that minted it.

```python tab=Python
import os
import requests

response = requests.delete(
    f"https://api.notte.cc/access-tokens/{os.environ['TOKEN_ID']}",
    headers={"Authorization": f"Bearer {os.environ['NOTTE_API_KEY']}"},
)
response.raise_for_status()
print(response.status_code)
```

```typescript tab=TypeScript
const response = await fetch(`https://api.notte.cc/access-tokens/${process.env.TOKEN_ID}`, {
  method: "DELETE",
  headers: {
    Authorization: `Bearer ${process.env.NOTTE_API_KEY}`,
  },
});
if (!response.ok) throw new Error(await response.text());
console.log(response.status);
```

```bash tab=cURL
curl -X DELETE https://api.notte.cc/access-tokens/$TOKEN_ID \
  -H "Authorization: Bearer $NOTTE_API_KEY"
```

The API answers `204 No Content`. Revoking is idempotent: revoking a token that is already revoked also answers `204`. Another API key gets `404`, and a token cannot revoke tokens.

A revoked token stops working within seconds. Deleting the parent API key, or removing the key's owner from the workspace, stops its tokens within 60 seconds.

## Choose a scope

A full token can start Functions that use workspace secrets. Only give full access to trusted code. The hosted Function receives its own run token. Do not rely on the caller’s API key being available inside the Function.

### Read-only tokens

With `scope: "read_only"`, the API permits only the list and detail GET routes for sessions, Functions and Function runs. This scope cannot start a browser or run a Function. Use the API to request this scope.

### Full tokens

A full token, the default, acts as its API key on every route the key can call, except:

- minting and revoking tokens (`POST /access-tokens`, `DELETE /access-tokens/{token_id}`), which answer `403` with `NotteApiAccessTokenNotAllowedError`;
- admin routes, which take an API key only.

Function runs work with a full token, with one exception today:

- Start a run with `POST /functions/{function_id}/runs/start`, sending the token in both the `Authorization` and the `x-notte-api-key` headers.
- Starting an existing run by its ID (`POST /functions/{function_id}/runs/{run_id}`), which the SDK's `function.run()` uses, answers `400` to a full token. Use an API key there.

### Restricted tokens

A restricted token works on these routes, and nowhere else:

| Area | Routes |
| - | - |
| Sessions | `POST /sessions/start` `GET /sessions` `GET /sessions/{session_id}` `DELETE /sessions/{session_id}/stop` |
| Page actions | `POST /sessions/{session_id}/page/observe` `POST /sessions/{session_id}/page/execute` `POST /sessions/{session_id}/page/scrape` `POST /sessions/{session_id}/page/screenshot` |
| Launch presets and steps | `POST /launch-presets/recommend` `GET /sessions/{session_id}/steps` |
| Session debug, replay and network logs | `GET /sessions/{session_id}/debug` `GET /sessions/{session_id}/offset` `GET /sessions/{session_id}/network/logs` `GET /sessions/{session_id}/replay` |
| Session files | `GET /sessions/{session_id}/files` `POST /sessions/{session_id}/files` `GET /sessions/{session_id}/files/{file_id}` |
| Search and scrape | `POST /search` `POST /scrape` |
| Usage and health | `GET /usage` `GET /health` |

Every other route answers `403` with `NotteApiAccessTokenNotAllowedError` when it receives a restricted token, including minting and revoking tokens, functions and their runs, vaults, personas and profiles. Minting and revoking tokens, admin routes, and starting an existing run by its ID take an API key only; for the other routes, use an API key or a full token.

## Know what outlives a token

The token itself lives for `expires_in` seconds, one hour at most, or until you revoke it. Some routes return other credentials, such as session links and signed download URLs. Those keep their own lifetime: when the token expires or is revoked, they keep working.

| Credential | Returned by | Valid for |
| - | - | - |
| Session CDP, viewer and debug links | `POST /sessions/start`, `GET /sessions/{session_id}`, `GET /sessions/{session_id}/debug` | Until the session ends |
| Signed replay URLs | `GET /sessions/{session_id}/replay` | Up to 1 hour |
| Signed network log URLs | `GET /sessions/{session_id}/network/logs` | Up to 1 hour |
| File download links | `GET /sessions/{session_id}/files/{file_id}` | 5 minutes |

> [!WARNING]
> Whoever holds a session's CDP link controls its browser: they can read the session's cookies and any secret the session fills in. Stopping the session cuts off its CDP, viewer and debug links. When you revoke a token, also stop the sessions it started.

## Manage tokens in the Console

Where access tokens are enabled, open **Settings → Access tokens** in the [Console](https://console.notte.cc) to:

- create a token: choose a name, the API key it acts as, a lifetime of up to one hour and its access, **Full access** (the default) or **Restricted**. The Console shows the token once.
- list tokens, filtered by status: active, expired or revoked. The **Access** column shows each token's scope.
- revoke a token.

## Check that it worked

Call `GET /sessions` with the token as the bearer. A `200` means the token is valid. In the Console, the token is listed as active under **Settings → Access tokens**. After you revoke it, the same call answers `401`.

## Troubleshooting

Token errors use the standard [error envelope](/docs/reference/errors) and name their error class in the `X-Error-Class` header. Check the status code and the `X-Error-Class` header rather than the message text.

### `401` with `NotteApiAccessTokenExpiredError`

The token has expired (`detail`: `access token expired at <time>; mint a new one`). Mint a new token with the API key.

### `401` with `NotteApiAccessTokenInvalidError`

The token is unknown or revoked (`detail`: `invalid or revoked access token; mint a new one with your API key (POST /access-tokens)`). Mint a new token with the API key.

### `403` with `NotteApiAccessTokenNotAllowedError`

The route does not accept tokens, or not tokens of this scope (`detail`: `access tokens are not accepted on this route; use an API key`). Call the route with an API key, or with a full token if the route is not a token or admin route, or the start of an existing run by its ID.

### `409` when you mint a token

The API key already has 50 active tokens. Revoke tokens you no longer need, or wait for some to expire.

### `400` from `function.run()` with a full token

Starting an existing run by its ID does not accept tokens. Use an API key, or start the run with `POST /functions/{function_id}/runs/start` and the token in both the `Authorization` and `x-notte-api-key` headers.
