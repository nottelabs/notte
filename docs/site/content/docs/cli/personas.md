---
title: Personas
description: Create, list, rename and delete personas, and read the emails and SMS they receive, from the Notte CLI.
type: reference
reviewed: 2026-12-08
readFirst:
  - logins/personas
related:
  - logins/personas
  - cli/vaults
---

List, create and operate on personas. See [Personas](/docs/logins/personas).

## `notte personas create`

Create a new persona.

| Flag | Description |
| - | - |
| `--create-phone-number` | Create a phone number for the persona. API default: `false` |
| `--create-vault` | Create a vault for the persona. API default: `false` |
| `--email-domain <string>` | Domain of the persona's email address, for the `notte` provider only. Defaults to the standard domain. Any other domain must be one Notte has enabled; other values are refused with the list of allowed domains |
| `--email-provider <string>` | Email provider: `notte`, `agentmail` or `resend`. API default: `notte` |
| `--name <string>` | Name of the persona |

## `notte personas list`

List all personas.

| Flag | Description |
| - | - |
| `--include-deleted` | Include deleted personas |
| `--page <int>` | Page number, 1-indexed |
| `--page-size <int>`, `-n` | Number of items per page |

## `notte personas show`

Show persona details.

| Flag | Description |
| - | - |
| `--persona-id <string>` | Persona ID. Required |

## `notte personas update`

Rename a persona.

| Flag | Description |
| - | - |
| `--name <string>` | New name for the persona. Required |
| `--persona-id <string>` | Persona ID. Required |

## `notte personas delete`

Delete the persona.

| Flag | Description |
| - | - |
| `--persona-id <string>` | Persona ID. Required |

## `notte personas emails`

List the persona's emails.

| Flag | Description |
| - | - |
| `--persona-id <string>` | Persona ID. Required |

## `notte personas sms`

List the persona's SMS messages.

| Flag | Description |
| - | - |
| `--persona-id <string>` | Persona ID. Required |
