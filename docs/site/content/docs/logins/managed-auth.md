---
title: Managed Auth
description: Start sessions with saved authentication connections that Notte verifies, and logs in again when needed, before your code runs.
type: guide
reviewed: 2026-12-08
readFirst:
  - logins/browser-state
related:
  - sessions/lifecycle
  - sessions/configuration
  - reference/api/managed-auth
  - reference/typescript/managed-auth
---

Managed Auth verifies saved authentication connections when you start a session, and logs in when a connection needs it. A [profile](/docs/logins/profiles) restores saved browser state as it is. Managed Auth instead checks that each connection you ask for is ready to use. Use it when you start sessions for many end users' accounts. [Browser state](/docs/logins/browser-state) compares it with profiles, vaults and personas.

## Before you begin

- Put your API key in `NOTTE_API_KEY`, and install the SDK (`pip install notte-sdk` or `npm install notte-sdk`).
- Create each connection through your application's Managed Auth connect flow, and keep its connection ID. The [TypeScript SDK reference](/docs/reference/typescript/managed-auth) has the connection lifecycle methods.
- Never expose your Notte API key to the browser. Create connect links on your server.

## Create a connect link

A connect link is a page where your end user connects an account. Create it with `POST /managed-auth/connect-links`, then send the user to `connect_url`. `template_id` (the connector) and `label` (the name of the resulting connection) are required.

```bash
curl -X POST https://api.notte.cc/managed-auth/connect-links \
  -H "Authorization: Bearer $NOTTE_API_KEY" \
  -H "Content-Type: application/json" \
  -d '{"template_id": "YOUR_TEMPLATE_ID", "label": "jane-github", "external_user_id": "user_123"}'
```

The response has `connect_link_id`, `connect_url`, a `token` that is returned only once, and `expires_at`. A link stays usable for `ttl_seconds`, 900 by default, between 60 and 86400. Other optional fields set the second factor (`two_fa_method`: `email`, `sms` or `totp`, with `mailbox_id` for email codes), redirects (`success_redirect_uri`, `error_redirect_uri`), a signed completion `webhook_url`, and whether the connection re-authenticates on a `schedule` (default `true`). The [API reference](/docs/reference/api/managed-auth) lists every field and the link's status values.

## Start a session with connections

Pass up to 10 connection IDs in `auth_ids`. Notte verifies them before the session returns. By default, the SDK also waits until any login it started is done, so the session is ready when your code gets it.

```python tab=Python file=managed_auth.py
from notte_sdk import NotteClient

client = NotteClient()

with client.Session(auth_ids=["CONNECTION_ID"]) as session:
    # The connections are verified and logged in
    session.execute(type="goto", url="https://github.com")
```

```typescript tab=TypeScript file=managed_auth.ts
import { NotteClient } from "notte-sdk";

const client = new NotteClient();

await client.Session({ auth_ids: ["CONNECTION_ID"] }).use(async (session) => {
  // The connections are verified and logged in
  await session.execute({ type: "goto", url: "https://github.com" });
});
```

```bash tab=cURL
curl -X POST https://api.notte.cc/sessions/start \
  -H "Authorization: Bearer $NOTTE_API_KEY" \
  -H "Content-Type: application/json" \
  -d '{"auth_ids": ["CONNECTION_ID"]}'
```

Over the API, the session returns as `authenticating` when a login is needed. Poll `GET /sessions/{session_id}/auth` until its `status` is `active`, or `failed`.

## Start without waiting

Set `wait_for_authentication=False` in Python, or `wait_for_authentication: false` in TypeScript, to get the session back as soon as the connections are verified. It can then be `authenticating`. Wait for it before any browser action or CDP connection.

```python tab=Python file=managed_auth_nowait.py
from notte_sdk import NotteClient

client = NotteClient()

with client.Session(auth_ids=["CONNECTION_ID"], wait_for_authentication=False) as session:
    # ... other setup while the login runs ...
    session.wait_for_auth()
    session.execute(type="goto", url="https://github.com")
```

```typescript tab=TypeScript file=managed_auth_nowait.ts
import { NotteClient } from "notte-sdk";

const client = new NotteClient();

await client.Session({ auth_ids: ["CONNECTION_ID"], wait_for_authentication: false }).use(async (session) => {
  // ... other setup while the login runs ...
  await session.waitForAuth();
  await session.execute({ type: "goto", url: "https://github.com" });
});
```

See [Session lifecycle](/docs/sessions/lifecycle) for the session states. Stop the session when you are done, with Python's context manager or TypeScript's `session.use()`. A timeout while waiting does not stop the session.

## Retry transient login failures

Set `auth_retry` to retry a login that failed for a transient reason, with 0 to 2 extra attempts (default 0). Retries do not help with expired credentials or a connection that needs the user: send the user through the connect flow again.

```python file=managed_auth_retry.py
from notte_sdk import NotteClient

client = NotteClient()

with client.Session(auth_ids=["CONNECTION_ID"], auth_retry=2) as session:
    session.execute(type="goto", url="https://github.com")
```

## Check that it worked

`GET /sessions/{session_id}/auth` returns `status: "active"`, and each entry in `operations` has `status: "succeeded"` and `authenticated: true`. In the [live view](/docs/observability/live-view), the site shows the account signed in.

## Troubleshooting

### The session ends up `failed`

A login failed. Read `error` and each operation's `failure_code`. Expired credentials or a connection that needs user interaction must be fixed through the connection flow. Do not keep creating replacement sessions while the connection needs attention.

### Browser actions run before the login is done

You started with `wait_for_authentication` set to false. Call `wait_for_auth()` (`waitForAuth()` in TypeScript) before the first action or CDP connection.

### Waiting timed out

The login took longer than the wait. The session is still running: wait again, or stop it.
