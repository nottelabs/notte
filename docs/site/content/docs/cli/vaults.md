---
title: Vaults
description: Create and manage vaults, and add, read and delete the credentials stored in them, from the Notte CLI.
type: reference
reviewed: 2026-12-08
readFirst:
  - logins/vaults
related:
  - logins/vaults
  - cli/page
  - cli/sessions
---

List, create and operate on vaults, which store credentials for your sessions. Attach a vault with `notte sessions start --vault-id <id>`, then fill fields from it with `notte page fill --vault-field`. See [Vaults](/docs/logins/vaults).

## `notte vaults create`

Create a new vault.

| Flag | Description |
| - | - |
| `--name <string>` | Name of the vault. API default: `default` |

## `notte vaults list`

List all vaults.

| Flag | Description |
| - | - |
| `--include-deleted` | Include deleted vaults |
| `--page <int>` | Page number, 1-indexed |
| `--page-size <int>`, `-n` | Number of items per page |

## `notte vaults update`

Update vault details.

| Flag | Description |
| - | - |
| `--name <string>` | New name for the vault. Required |
| `--vault-id <string>` | Vault ID. Required |

## `notte vaults delete`

Delete the vault.

| Flag | Description |
| - | - |
| `--vault-id <string>` | Vault ID. Required |

## `notte vaults credentials add`

Add credentials (password and optional MFA secret) to a vault.

| Flag | Description |
| - | - |
| `--email <string>` | Email |
| `--mfa-secret <string>` | MFA secret |
| `--password <string>` | Password. Required |
| `--url <string>` | URL the credentials are for. Required |
| `--username <string>` | Username |
| `--vault-id <string>` | Vault ID. Required |

```bash
notte vaults credentials add --vault-id <id> --url <url> \
  --email me@example.com --password "$MY_PASSWORD"
```

> [!WARNING]
> Values passed with `--password` and `--mfa-secret` are read from argv, so they are visible in `ps` output and process snapshots while the command runs. Expanding them from an environment variable, as above, keeps the literal value out of your shell history, but the shell still passes it to `notte` as an argument.

Example values in the docs, such as `EXAMPLEMFASECRET`, are placeholders, not real secrets.

## `notte vaults credentials list`

List all credentials in the vault.

| Flag | Description |
| - | - |
| `--vault-id <string>` | Vault ID. Required |

## `notte vaults credentials get`

Get the credentials for a URL.

| Flag | Description |
| - | - |
| `--url <string>` | URL to get credentials for. Required |
| `--vault-id <string>` | Vault ID. Required |

## `notte vaults credentials delete`

Delete the credentials for a URL.

| Flag | Description |
| - | - |
| `--url <string>` | URL to delete credentials for. Required |
| `--vault-id <string>` | Vault ID. Required |
