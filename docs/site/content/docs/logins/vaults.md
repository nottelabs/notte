---
title: Vaults
description: Store website logins in an encrypted vault, and let a session fill them from placeholders so real passwords stay out of your code and the model.
type: guide
reviewed: 2026-12-08
readFirst:
  - logins/browser-state
related:
  - logins/profiles
  - logins/credentials
  - control/ai-actions
  - sessions/configuration
---

A vault stores credentials per website: an email or username, a password, and a 2FA secret. Secrets are encrypted at rest and in transit, and only authorized API clients and sessions can use a vault. When a session has a vault attached, a `fill` or `form_fill` action that contains a placeholder such as `PASSWORD` gets the real value inside the browser. Your code, your logs and any model prompt only ever see the placeholder. Use a vault when a session must sign in. To sign in once and reuse the login, save the result in a [profile](/docs/logins/profiles). [Browser state](/docs/logins/browser-state) compares the options.

## Before you begin

Put your API key in `NOTTE_API_KEY`, and install the SDK:

```bash tab=Python
pip install notte-sdk
```

```bash tab=TypeScript
npm install notte-sdk
```

## Create a vault and add a login

Create a vault, then add credentials for a website. The vault keys them by root domain: credentials added for `https://github.com/login` apply to `github.com`. Each login takes a `password` with an `email` or `username`, and an optional `mfa_secret`, the base32 TOTP seed of the account's authenticator app.

```python tab=Python file=create_vault.py
import os

from notte_sdk import NotteClient

client = NotteClient()

vault = client.Vault(name="github")
vault.add_credentials(
    url="https://github.com/",
    email="me@example.com",
    password=os.environ["GITHUB_PASSWORD"],
    mfa_secret=os.environ["GITHUB_MFA_SECRET"],
)
print(vault.vault_id)
```

```typescript tab=TypeScript file=create-vault.mts
import { NotteClient } from "notte-sdk";

const client = new NotteClient();

const vault = client.Vault({ name: "github" });
await vault.addCredentials("https://github.com/", {
  email: "me@example.com",
  password: process.env.GITHUB_PASSWORD!,
  mfa_secret: process.env.GITHUB_MFA_SECRET!,
});
console.log(vault.vaultId);
```

```bash tab=cURL
curl -X POST https://api.notte.cc/vaults/create \
  -H "Authorization: Bearer $NOTTE_API_KEY" \
  -H "Content-Type: application/json" \
  -d '{"name": "github"}'

curl -X POST https://api.notte.cc/vaults/$VAULT_ID/credentials \
  -H "Authorization: Bearer $NOTTE_API_KEY" \
  -H "Content-Type: application/json" \
  -d '{"url": "https://github.com/", "credentials": {"email": "me@example.com", "password": "'"$GITHUB_PASSWORD"'"}}'
```

Read the secrets from environment variables or your own secret manager, never from source code. In TypeScript, the vault is created on its first API call, so `vaultId` is available after `addCredentials()`. To open an existing vault, pass its ID: `client.Vault(vault_id="vault-id")` in Python, `client.Vault({ vault_id: "vault-id" })` in TypeScript.

## Sign in with placeholders

The placeholders (`EMAIL`, `USERNAME`, `PASSWORD`, `MFA`) come from `notte_core.credentials` in Python, and the CLI sends them for you. Start the session with `vault_id`, then fill the login form with placeholders instead of values. Notte replaces each placeholder with the vault's credential for the current site, in the browser.

```python file=vault_login.py
from notte_core.credentials import EMAIL, PASSWORD
from notte_sdk import NotteClient

client = NotteClient()

with client.Session(vault_id="VAULT_ID") as session:
    session.execute(type="goto", url="https://github.com/login")
    session.execute(type="form_fill", value={"email": EMAIL, "current_password": PASSWORD})
    session.execute(type="click", selector='input[type="submit"]')
```

If the site then asks for a 2FA code, fill its field with the `MFA` placeholder. The vault computes the current code from `mfa_secret`.

From the CLI, attach the vault with `--vault-id` and pick the credential with `--vault-field` (`email`, `username`, `password` or `mfa`). The CLI sends the matching placeholder.

```bash
SESSION_ID=$(notte sessions start --vault-id "$VAULT_ID" -o json | jq -r '.session_id')
notte page goto --session-id "$SESSION_ID" "https://github.com/login"
notte page fill --session-id "$SESSION_ID" "#login_field" --vault-field email
notte page fill --session-id "$SESSION_ID" "#password" --vault-field password --enter
notte sessions stop --session-id "$SESSION_ID"
```

With [AI actions](/docs/control/ai-actions), credential fields get the vault placeholders, and values the vault typed stay masked in later model requests. On cloud sessions, some sessions with a vault answer `409` to `act()` for now: use `execute()` with placeholders for the login step.

![A fill action with a vault placeholder](/vault-fill-action.png)

## Sign in once and keep the login

A vault signs in every time a session needs it. To sign in once, start the login session with both the vault and a profile with `persist: true`. Later sessions start from the profile, already signed in, and keep the vault attached only in case the login expired.

```python
from notte_core.credentials import EMAIL, PASSWORD
from notte_sdk import NotteClient

client = NotteClient()

profile = client.profiles.create(name="github-login")

with client.Session(vault_id="VAULT_ID", profile={"id": profile.profile_id, "persist": True}) as session:
    session.execute(type="goto", url="https://github.com/login")
    session.execute(type="form_fill", value={"email": EMAIL, "current_password": PASSWORD})
    session.execute(type="click", selector='input[type="submit"]')
```


## Manage credentials

List the websites a vault holds logins for, check one, or delete it. Passwords are never returned by the list.

```python tab=Python
from notte_sdk import NotteClient

client = NotteClient()

vault = client.Vault(vault_id="VAULT_ID")
print(vault.list_credentials())
print(vault.has_credential("https://github.com/"))
vault.delete_credentials(url="https://github.com/")

print(client.vaults.list())
```

```typescript tab=TypeScript
import { NotteClient } from "notte-sdk";

const client = new NotteClient();

const vault = client.Vault({ vault_id: "VAULT_ID" });
console.log(await vault.listCredentials());
console.log(await vault.hasCredential("https://github.com/"));
await vault.deleteCredentials("https://github.com/");

console.log(await client.vaults.list());
```

```bash tab=cURL
curl https://api.notte.cc/vaults/$VAULT_ID \
  -H "Authorization: Bearer $NOTTE_API_KEY"
```

`vault.delete()` deletes the vault and every credential in it.

## Check that it worked

`list_credentials()` (`listCredentials()` in TypeScript) lists `github.com`. After the login program runs, open the session in [Sessions](https://console.notte.cc/sessions) in the Console. The recording shows the form filled and the account page loaded. The session's steps show the placeholders, not the password.

## Troubleshooting

### The field gets the placeholder text instead of the password

The session has no vault, or the vault has no credentials for this site. Start the session with `vault_id`, and check that `has_credential()` returns `true` for the page's URL. Credentials match the root domain, so a login on `accounts.example.com` uses credentials added for `example.com`.

### `422` when you add credentials

The API rejected the URL, the credentials or the MFA secret. Pass a full URL with its scheme, a `password` with an `email` or `username`, and an `mfa_secret` in base32.

### The 2FA code is refused

The seed in `mfa_secret` is wrong, or two logins used the same code: many sites accept a TOTP code only once, and a new one comes every 30 seconds. Re-add the credentials with the seed from the site's 2FA setup, and space logins at least one interval apart.

### The site still shows a real value

A vault keeps secrets out of your code and the model, not out of the page. A site can display what it received, and recordings, screenshots, page content and downloaded files capture it, so treat them as sensitive and do not log secrets. To keep real values out of Notte entirely, use a [secret proxy](/docs/secret-proxies). See [Secret proxy or vault](/docs/logins/credentials#secret-proxy-or-vault).
