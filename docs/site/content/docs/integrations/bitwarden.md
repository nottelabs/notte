---
title: Bitwarden
description: Fill logins from Bitwarden Password Manager or Bitwarden Secrets Manager into local Notte sessions, with only placeholders in your code.
type: guide
reviewed: 2026-12-08
readFirst:
  - logins/vaults
related:
  - logins/vaults
  - integrations/onepassword
  - logins/credentials
---

Two vaults read logins from Bitwarden for a local `notte.Session`. Fill actions use the `notte.USERNAME`, `notte.PASSWORD` and `notte.MFA` placeholders. The vault looks up the login for the page's domain and puts the real value in the browser, so your fill action holds only placeholders. A stored TOTP seed fills `notte.MFA` with the current code.

| Vault | Reads from | Use it when |
| - | - | - |
| `AacVault` | Your Bitwarden Password Manager, through [Agent Access](https://github.com/bitwarden/agent-access) | A person approves each login from their own vault |
| `BitwardenVault` | [Bitwarden Secrets Manager](https://bitwarden.com/products/secrets-manager/) | Automations run unattended with a machine account |

> [!NOTE]
> Both vaults work with local sessions only. Cloud sessions (`client.Session(vault_id=...)`) use a [Notte vault](/docs/logins/vaults).

## Before you begin

Both vaults are part of the open-source `notte` package and run local sessions. Install Chromium for local sessions:

```bash
patchright install chromium
```

## Fill logins from Password Manager

Agent Access connects your script to `aac listen`, which runs next to a person's Bitwarden vault. That person approves each request. Your script asks for one domain at a time, when a fill needs it. Closing the vault removes its private paired connection.

On the machine with your Bitwarden vault:

1. Install the [Bitwarden CLI](https://bitwarden.com/help/cli/) (`bw`) and log in.
2. Install `aac` v0.11.0 from the [Agent Access release](https://github.com/bitwarden/agent-access/releases/tag/v0.11.0).
3. Run `aac listen`. Type `/unlock` to unlock your vault, then `/pair` to print a pairing token such as `ABC-DEF-GHI`.

On the machine running Notte, install `notte` and the same `aac` CLI, and set `AAC_TOKEN` to the pairing token.

```python file=bitwarden_agent_access.py
from notte_core.credentials.aac import AacVault

import notte

# Pairs with the token from `aac listen`, read from AAC_TOKEN (or pass token="ABC-DEF-GHI")
with AacVault() as vault, notte.Session(vault=vault) as session:
    _ = session.execute(type="goto", url="https://github.com/login")
    # Bitwarden returns the github.com login; the browser gets it, your code only sees placeholders
    _ = session.execute(type="form_fill", value={"username": notte.USERNAME, "current_password": notte.PASSWORD})
```

The first fill pairs with the token. `aac listen` asks you to confirm the pairing, then to approve each login request. Later requests reuse the connection until the vault closes. A pairing token from `/pair` works once, so run `/pair` again for each new `AacVault`.

`AacVault` only reads. It cannot add or delete logins, and `list_credentials()` returns an empty list. Set `timeout=` to change how long a request waits for approval. It defaults to 120 seconds.

## Fill logins from Secrets Manager

Install the extra:

```bash
pip install "notte[bitwarden]"
```

Create a [machine account](https://bitwarden.com/help/machine-accounts/) with access to a project, and an [access token](https://bitwarden.com/help/access-tokens/) for it. Set `BWS_ACCESS_TOKEN` to the token and `BWS_ORGANIZATION_ID` to your organization ID.

Store each login as a secret whose value is JSON:

```json
{"url": "https://github.com", "username": "...", "password": "..."}
```

`url` and `password` are required. `username`, `email` and `mfa_secret` (a TOTP seed or `otpauth` URI) are optional. Include `username` for the example below. Secrets with other values are skipped.

```python file=bitwarden_secrets_manager.py
from notte_core.credentials.bitwarden import BitwardenVault

import notte

# Reads BWS_ACCESS_TOKEN and BWS_ORGANIZATION_ID
with BitwardenVault() as vault, notte.Session(vault=vault) as session:
    _ = session.execute(type="goto", url="https://github.com/login")
    # The secret whose url matches github.com fills the form
    _ = session.execute(type="form_fill", value={"username": notte.USERNAME, "current_password": notte.PASSWORD})
```

The vault loads the organization's secrets when it starts. An exact URL match wins over a root-domain match. If several secrets match, reads use the first one and deletion raises an ambiguity error.

`add_credentials()` writes a new secret and needs `project_id=`. For a self-hosted or EU server, pass `api_url=` and `identity_url=`.

## Check that it worked

After the fill, the login form holds your username and password and the site signs you in. With `AacVault`, each request also shows in `aac listen` for approval.

## Troubleshooting

### The fill waits and then fails with `AacVault`

Nobody approved the request in `aac listen` within `timeout` (120 seconds by default). Approve it there, or raise `timeout=`.

### Pairing fails with a token that worked before

A `/pair` token works once. Run `/pair` again for each new `AacVault`.

### `BitwardenVault` fills the wrong login

Several secrets match the page, and reads use the first one. Give the secret you want an exact `url`, which wins over root-domain matches.
