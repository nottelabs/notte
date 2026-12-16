---
title: Browser state
description: Compare profiles, cookies, vaults, personas and Managed Auth, see what each keeps, and pick the right one for staying signed in.
type: concept
reviewed: 2026-12-08
related:
  - logins/profiles
  - logins/vaults
  - sessions/configuration
  - sessions/lifecycle
---

Each Notte session starts with a fresh browser: no cookies, no storage, no logins. When a session stops, its browser state is gone. To stay signed in across sessions, either save the state and load it into the next session, or let the next session sign in again with stored credentials. Notte has five tools for this.

| Tool | What it keeps | Where it lives | Use it when |
| - | - | - | - |
| [Profiles](/docs/logins/profiles) | Cookies, local storage, session storage and IndexedDB | Notte, by profile ID | Sessions should pick up where the last one stopped, signed in. |
| [Cookies](/docs/sessions/cookies) | Cookies only | A JSON file or list you manage | You already have the cookies, or only need to inject a token. |
| [Vaults](/docs/logins/vaults) | Encrypted logins: email, username, password, 2FA secret, and payment cards | Notte, by vault ID | The session must sign in, and the real password must stay out of your code and the model. |
| [Personas](/docs/logins/personas) | An email inbox and an optional phone number, with an optional vault | Notte, by persona ID | The automation creates accounts or reads verification emails and SMS codes. |
| [Managed Auth](/docs/logins/managed-auth) | A connection to an account, verified and logged in when needed | Notte, by connection ID | You start sessions for many end users' accounts and want them ready before your code runs. |

## Profiles

A profile is a saved copy of the browser's cookies, local storage and session storage. Start a session with `profile={"id": ..., "persist": True}` to save its state when it stops, or call `save_profile()` on a running session. Later sessions that start from the profile load that state. A profile also saves the IndexedDB of common sign-in libraries, such as Firebase Auth. For a site that keeps its login in another IndexedDB database, name it in [`indexed_db`](/docs/logins/profiles#save-a-sites-indexeddb). The HTTP cache, history and extensions are not saved, and neither are non-extractable keys, passkeys or IndexedDB values that are not JSON.

## Cookies

`session.get_cookies()` and `session.set_cookies()` read and write the cookies of a running session. In Python, `cookie_file="cookies.json"` loads the file when the session starts and saves the cookies to it when the session ends. Cookies are the lightest option, but they leave out web storage, and you keep the file safe yourself.

## Vaults

A vault stores credentials per website. With `vault_id` set on the session, a `fill` or `form_fill` action that contains a placeholder, such as `PASSWORD` or `MFA`, gets the real value inside the browser. The real value never appears in your code, your logs or a model prompt. A vault signs in again each time. Combine it with a profile to sign in once and reuse the result. To keep real passwords out of Notte entirely, use a [secret proxy](/docs/secret-proxies) instead: see [Secret proxy or vault](/docs/logins/credentials#secret-proxy-or-vault).

## Personas

A persona is an identity for an automation: a name, an email inbox, an optional phone number and an optional vault. Your code reads the persona's emails and SMS messages to finish sign-ups and verification steps without a person forwarding codes. Each persona adds charges for its email and phone.

## Managed Auth

Managed Auth checks saved authentication connections when a session starts, and logs in when a connection needs it. You create connections through a connect link, keep their IDs, and pass up to 10 of them in `auth_ids`. The session is `authenticating` until the logins are ready, and the SDK waits for that by default.

## Which one to use

- One account, sessions that should stay signed in: a profile. Start it with a vault the first time if the login needs a password.
- A password you cannot put in code: a vault.
- A password or card that must never reach Notte: a [secret proxy](/docs/secret-proxies).
- Cookies exported from another tool: import them into a profile with `profiles.state_set()`, or set them on the session directly.
- New accounts, or email and SMS verification: a persona.
- Many end users' accounts behind your product: Managed Auth.
