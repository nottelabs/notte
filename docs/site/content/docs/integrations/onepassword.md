---
title: 1Password
description: Sign Notte browsers in to websites with 1Password, either with Agentic Autofill so passwords never reach your code, or with the 1Password SDK and a service account.
type: guide
reviewed: 2026-12-08
readFirst:
  - logins/browser-state
related:
  - logins/vaults
  - integrations/bitwarden
  - functions/deploy
  - functions/schedules
---

There are two ways to use 1Password with Notte:

| Method | Who approves | Where the values go |
| - | - | - |
| [Agentic Autofill](#sign-in-with-agentic-autofill) | A person, per login, in the 1Password app | 1Password fills the form in the Notte browser. Your code, your agent and Notte never see the values |
| [1Password SDK](#sign-in-with-the-1password-sdk) | Nobody: a service account reads the vault | Your code reads the values and types them into the page |

[Browser state](/docs/logins/browser-state) compares these with Notte's own vaults, profiles and Managed Auth.

## Before you begin

For Agentic Autofill, you need:

- A 1Password Business account whose administrator allows AI agents to autofill. See [1Password for agents security](https://support.1password.com/1password-for-agents-security/).
- 1Password connected in the [Notte Console](https://console.notte.cc): **Settings > Integrations > 1Password > Connect**, then sign in to 1Password. The connection belongs to you, not to your workspace.
- Your own Notte API key in `NOTTE_API_KEY`. The routes use the 1Password connection of the person who owns the key.

For the 1Password SDK, you need a Notte API key in `NOTTE_API_KEY`, from the [API keys page](https://console.notte.cc/apikeys), and a 1Password service account (see [below](#sign-in-with-the-1password-sdk)).

## Sign in with Agentic Autofill

With [1Password Agentic Autofill](https://developer.1password.com/docs/agentic-autofill/), your agent asks for access to a login, a person approves it in 1Password, and the 1Password browser extension fills and submits the login form in the Notte session. Notte keeps only opaque references to the approved logins.

> [!NOTE]
> Agentic Autofill is in partner preview. Its routes are not in the API reference or the Notte SDKs yet, so the examples call the HTTP API directly.

The flow has five steps:

1. Start a session with `"onepassword": true`. It starts in the `authenticating` state: CDP, page actions and live viewers are refused until you release it.
2. Create an access request for up to 5 websites. The response holds an `app_link`. Send it to the person, who opens it on the device where 1Password runs. Never put it in a model's context.
3. Poll the access request until it is no longer `pending`. Once `resolved`, it lists one grant per approved login.
4. Call `fill` with a grant and the login page URL. The extension fills the username and password and submits the form. For a login that spans several pages, call `fill` on each page.
5. Release the session. Fills stop, every page reloads, and the session opens to your code, CDP and viewers like any other session.

> [!WARNING]
> Run this program yourself, in your own terminal, on the machine where 1Password runs. Never run it through an agent: the approval link must stay out of a model's context.

```python tab=Python file=onepassword_autofill.py
# Run this yourself, in your own terminal, on the machine where 1Password runs.
# Never run it through an agent: the approval link must stay out of a model's context.
import os
import time
import webbrowser
from urllib.parse import urlsplit

import httpx

api = httpx.Client(
    base_url="https://api.notte.cc",
    headers={"Authorization": f"Bearer {os.environ['NOTTE_API_KEY']}"},
    timeout=90,
)


def is_login_step(url: str) -> bool:
    # GitHub's sign-in form and the page it shows after a refused login. Adapt to your site.
    return urlsplit(url).path in {"/login", "/session"}


# 1. Start a session with 1Password. It stays `authenticating` until you release it.
session_id = api.post("/sessions/start", json={"onepassword": True}).raise_for_status().json()["session_id"]
try:
    # 2. Ask for access to one login
    request = (
        api.post(
            f"/sessions/{session_id}/onepassword/access-requests",
            json={
                "goal": "Sign in to GitHub to review open pull requests",
                "entries": [{"website": "https://github.com", "reason": "Review pull requests"}],
            },
        )
        .raise_for_status()
        .json()
    )
    # Open the approval link in your browser, without printing it.
    # From an agent, send it to the person through a channel the model cannot read instead.
    if request["app_link"] and not webbrowser.open(request["app_link"]):
        raise RuntimeError("Could not open a browser for the approval link")

    # 3. Wait for the decision
    while request["state"] == "pending":
        time.sleep(5)
        request = (
            api.get(f"/sessions/{session_id}/onepassword/access-requests/{request['id']}").raise_for_status().json()
        )
    if request["state"] != "resolved" or not request["grants"]:
        raise RuntimeError(f"Access was not granted: {request['state']}")
    grant_id = request["grants"][0]["id"]

    # 4. 1Password fills and submits the login form, one page per call
    body: dict[str, str] = {"grant_id": grant_id, "url": "https://github.com/login"}
    page_url = ""
    for _attempt in range(3):
        fill = api.post(f"/sessions/{session_id}/onepassword/fill", json=body).raise_for_status().json()
        # `fill_submitted` means the form was sent, not that the site accepted it
        if fill["status"] != "fill_submitted":
            raise RuntimeError(f"1Password did not submit the form: {fill['status']}")
        page_url = fill["url"]
        if not is_login_step(page_url):
            break
        # Still on a login page: fill the current page again
        body = {"grant_id": grant_id}
    if is_login_step(page_url):
        raise RuntimeError(f"Sign-in did not finish, still at {page_url}")

    # 5. Release the session to your code. Fills stop for good after this.
    _ = api.post(f"/sessions/{session_id}/onepassword/release").raise_for_status()
except BaseException:
    try:
        _ = api.delete(f"/sessions/{session_id}/stop")
    except httpx.HTTPError:
        pass  # keep the original error
    raise

# Released: connect to the session as you would to any other, and check that you are signed in
released_session = session_id
```

```typescript tab=TypeScript file=onepassword_autofill.ts
// Run this yourself, in your own terminal, on the machine where 1Password runs.
// Never run it through an agent: the approval link must stay out of a model's context.
import { execFile } from 'node:child_process';

type AccessRequest = { id: string; state: string; app_link: string | null; grants: { id: string; website: string | null }[] };
type Fill = { status: string; url: string };

async function api<T>(method: string, path: string, body?: unknown): Promise<T> {
  const response = await fetch(`https://api.notte.cc${path}`, {
    method,
    headers: { Authorization: `Bearer ${process.env.NOTTE_API_KEY}`, 'Content-Type': 'application/json' },
    body: body === undefined ? undefined : JSON.stringify(body),
  });
  if (!response.ok) throw new Error(`${method} ${path}: ${response.status} ${await response.text()}`);
  return (response.status === 204 ? undefined : await response.json()) as T;
}

function openInBrowser(link: string): void {
  const opener = process.platform === 'darwin' ? 'open' : process.platform === 'win32' ? 'explorer.exe' : 'xdg-open';
  execFile(opener, [link], (error) => {
    if (error) console.error('Could not open a browser for the approval link');
  });
}

function isLoginStep(url: string): boolean {
  // GitHub's sign-in form and the page it shows after a refused login. Adapt to your site.
  return ['/login', '/session'].includes(new URL(url).pathname);
}

// 1. Start a session with 1Password. It stays `authenticating` until you release it.
const { session_id: sessionId } = await api<{ session_id: string }>('POST', '/sessions/start', { onepassword: true });
try {
  // 2. Ask for access to one login
  let request = await api<AccessRequest>('POST', `/sessions/${sessionId}/onepassword/access-requests`, {
    goal: 'Sign in to GitHub to review open pull requests',
    entries: [{ website: 'https://github.com', reason: 'Review pull requests' }],
  });
  // Open the approval link in your browser, without printing it.
  // From an agent, send it to the person through a channel the model cannot read instead.
  if (request.app_link) openInBrowser(request.app_link);

  // 3. Wait for the decision
  while (request.state === 'pending') {
    await new Promise((resolve) => setTimeout(resolve, 5_000));
    request = await api<AccessRequest>('GET', `/sessions/${sessionId}/onepassword/access-requests/${request.id}`);
  }
  if (request.state !== 'resolved' || request.grants.length === 0) {
    throw new Error(`Access was not granted: ${request.state}`);
  }
  const grantId = request.grants[0].id;

  // 4. 1Password fills and submits the login form, one page per call
  let body: { grant_id: string; url?: string } = { grant_id: grantId, url: 'https://github.com/login' };
  let pageUrl = '';
  for (let attempt = 0; attempt < 3; attempt++) {
    const fill = await api<Fill>('POST', `/sessions/${sessionId}/onepassword/fill`, body);
    // `fill_submitted` means the form was sent, not that the site accepted it
    if (fill.status !== 'fill_submitted') throw new Error(`1Password did not submit the form: ${fill.status}`);
    pageUrl = fill.url;
    if (!isLoginStep(pageUrl)) break;
    // Still on a login page: fill the current page again
    body = { grant_id: grantId };
  }
  if (isLoginStep(pageUrl)) throw new Error(`Sign-in did not finish, still at ${pageUrl}`);

  // 5. Release the session to your code. Fills stop for good after this.
  await api<void>('POST', `/sessions/${sessionId}/onepassword/release`);
} catch (error) {
  try {
    await fetch(`https://api.notte.cc/sessions/${sessionId}/stop`, {
      method: 'DELETE',
      headers: { Authorization: `Bearer ${process.env.NOTTE_API_KEY}` },
    });
  } catch {
    // keep the original error
  }
  throw error;
}

// Released: connect to the session as you would to any other, and check that you are signed in
export const releasedSession = sessionId;
```

### Routes

All routes take your API key as a bearer token.

| Route | Body | Returns |
| - | - | - |
| `POST /sessions/start` | `{"onepassword": true}` plus other session options | The session, including `session_id` |
| `POST /sessions/{session_id}/onepassword/access-requests` | `entries` (1 to 5) and an optional `goal` (up to 140 characters) | `id`, `state` and `app_link` |
| `GET /sessions/{session_id}/onepassword/access-requests/{request_id}` | | `id`, `state` and, once `resolved`, `grants` |
| `POST /sessions/{session_id}/onepassword/fill` | `grant_id` and an optional `url` | `status` and `url` |
| `POST /sessions/{session_id}/onepassword/release` | | `204 No Content` |

Each entry of an access request takes:

- `website`: the site's HTTPS URL. A bare host such as `github.com` is read as `https://github.com`.
- `reason` (optional): up to 100 characters, sent to 1Password with the request.
- `keywords` (optional): up to 5 words of up to 50 characters each, sent to 1Password with the request.

### Poll the access request

Notte checks with 1Password on a schedule: about every 2 seconds at first, then less often, down to once a minute for requests older than 3 minutes. Reading the request more often returns the last known state, so polling every few seconds is enough. Any state other than `pending` is final, and only `resolved` returns grants. A grant has an `id`, its `website` and `granted_at`.

### Fill the login form

With `url`, the session opens that page first. Without it, the fill runs on the current page. The page must be on the grant's website, or the fill fails with `origin_mismatch`.

`status` is 1Password's result. `fill_submitted` means the form was submitted, not that the site accepted the login. Check the returned `url` (without its query string or fragment) to see where the site sent you, and call `fill` again if it shows another login step.

### Release the session

If a fill is still running, release answers `409` with `onepassword_fill_in_progress`. Call it again. After release, `fill` is refused with `onepassword_session_released`. To sign in again, start a new session.

### Reuse grants

A grant stays valid for 30 days. Save its `id`, and in a later session started with `"onepassword": true`, call `fill` with it directly, without a new access request.

### Why the session is locked until release

While 1Password fills a form, the username and password are in the page until the form is submitted. Any script attached to the browser over CDP could read them. So a session with `onepassword: true` runs none of your code until you release it: no CDP, no page actions, no viewers. Release reloads every page, since a form submitted by script can keep the password in the page, and the browser refuses fills from then on. Request bodies are left out of the session's network logs before a fill, and session replay is off for these sessions.

After release, your code gets the signed-in browser, including its cookies. The integration protects the password, not the login session it produces.

### Limits

A session with `onepassword: true` cannot also use:

- a [secret proxy](/docs/integrations/secret-proxy), whose certificate authority could read the login request
- Demonstrate (`demonstrate`)
- `auth_ids`
- the routes that create a session and connect to it in one call

## Sign in with the 1Password SDK

The [1Password SDK](https://www.1password.dev/sdks) reads login fields with a service account, and your code fills them in a Notte browser. The values pass through your code. The [1Password example](https://github.com/nottelabs/notte/tree/main/examples/onepassword) submits a test form without printing the field values, in Python and TypeScript.

### Set up the service account

Create a [1Password service account](https://start.1password.com/developer-tools/infrastructure-secrets/serviceaccount/) with read access to a test vault that holds a dummy Login item. Set these environment variables:

- `OP_SERVICE_ACCOUNT_TOKEN`: the service account token.
- `OP_USERNAME_REF` and `OP_PASSWORD_REF`: field references in the form `op://vault/item/field`. See [1Password's reference syntax](https://www.1password.dev/sdks/load-secrets).

### Run the example

Clone the [Notte repository](https://github.com/nottelabs/notte) and open `examples/onepassword`. Its README has the install commands. Use Python 3.11 or later with [uv](https://docs.astral.sh/uv/), or Node.js 24 or later.

```bash tab=Python
uv sync --locked
uv run python python/demo.py
```

```bash tab=TypeScript
cd typescript
npm ci
npm start
```

The example fills and submits an in-memory test form. Each attempt gets its own Notte browser and closes it after success or failure. The result includes the session ID and the submission status.

To use your own login page, reuse the `fill_login` (Python) or `fillLogin` (TypeScript) helper and adapt the labeled field and button locators. It resolves only the two references you supply.

### Sign in from a Notte Function

The 1Password SDK (`onepassword`) is installed in the Functions runtime, so a scheduled [function](/docs/functions) can sign in with no person present:

1. Store the service account token as a Function Secret named `OP_SERVICE_ACCOUNT_TOKEN`, in the Console under **Settings > Function Secrets**. Every run gets it as an environment variable.
2. [Deploy](/docs/functions/deploy) the function with the code check relaxed (`restricted=False`), since reading environment variables needs `os`.

```python file=merchant_login.py
import os
from urllib.parse import urlsplit

from notte_sdk import NotteClient
from onepassword import Client
from playwright.async_api import async_playwright

# Fixed in code, not passed as a run variable, so a caller cannot send the login elsewhere.
LOGIN_URL = "https://portal.example.com/login"
LOGIN_ORIGIN = "https://portal.example.com"

client = NotteClient()


# The runtime recognizes this class by name: the run ends as rejected and is never self-healed.
class ExpectedFunctionError(Exception):
    pass


class WrongLoginSite(ExpectedFunctionError):
    pass


def origin(url: str) -> str:
    parts = urlsplit(url)
    return f"{parts.scheme}://{parts.netloc}"


async def run(username_ref: str, password_ref: str):
    vault = await Client.authenticate(
        auth=os.environ["OP_SERVICE_ACCOUNT_TOKEN"],
        integration_name="Notte Function",
        integration_version="1.0.0",
    )
    username = await vault.secrets.resolve(username_ref)
    password = await vault.secrets.resolve(password_ref)

    # No saved browser logs or replay, since the page holds the credentials.
    with client.Session(log_session=False, record_session=False) as session:
        async with async_playwright() as p:
            browser = await p.chromium.connect_over_cdp(session.cdp_url())
            page = browser.contexts[0].pages[0]
            await page.goto(LOGIN_URL)
            if origin(page.url) != LOGIN_ORIGIN:
                raise WrongLoginSite(f"Refusing to fill credentials on {origin(page.url)}")
            try:
                await page.get_by_label("Username").fill(username)
                await page.get_by_label("Password").fill(password)
            except Exception:
                # Playwright errors can quote the filled value: raise a fixed message instead.
                raise RuntimeError("Could not fill the login form") from None
            await page.get_by_role("button", name="Sign in").click()
            # Fails with a timeout if the site rejects the login.
            await page.get_by_role("button", name="Account", exact=True).wait_for(timeout=15_000)
            return {"session_id": session.session_id, "url": page.url}
```

Pass the secret references as run variables, never the values. Keep the login page fixed in code: the function rejects the run on any other origin, without self-healing, and fails if the sign-in does not succeed. The session saves no browser logs or replay, since the page holds the credentials. Adapt the URL and locators to your site, then [schedule](/docs/functions/schedules) the function.

## Check that it worked

With Agentic Autofill, the program ends without an error: the last `fill` returned `fill_submitted` with a `url` that is no longer a login step, and release succeeded. Connect to the released session and check that the site shows you signed in. With the SDK, the result has the submission status and session ID, and the function run returns the signed-in page's `url`.

## Troubleshooting

### `origin_mismatch`

The page you asked 1Password to fill is not on the grant's website. Pass a `url` on that website, or navigate there first.

### `onepassword_grant_invalid`

The saved grant expired after 30 days or is no longer valid. Create a new access request.

### `onepassword_needs_reauth`

Your 1Password connection expired or was revoked. Connect 1Password again under **Settings > Integrations** in the Notte Console.

### `409` with `onepassword_fill_in_progress` on release

A fill is still running. Call release again.

### `onepassword_session_released`

You called `fill` after release. Start a new session with `"onepassword": true` to sign in again.
