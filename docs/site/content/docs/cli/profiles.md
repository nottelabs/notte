---
title: Profiles
description: Create, list and delete browser profiles, import cookies, and sync a local browser's logins into a Notte profile.
type: reference
reviewed: 2026-12-08
readFirst:
  - logins/profiles
related:
  - logins/profiles
  - cli/sessions
  - logins/browser-state
---

List, create and operate on browser profiles. A session started with `notte sessions start --profile-id <id>` gets the profile's state. See [Profiles](/docs/logins/profiles) for how profiles work.

## `notte profiles create`

Create a new profile.

| Flag | Description |
| - | - |
| `--name <string>` | Name of the profile |

## `notte profiles list`

List profiles.

| Flag | Description |
| - | - |
| `--include-deleted` | Include deleted profiles |
| `--name <string>` | Filter profiles by name |
| `--page <int>` | Page number, 1-indexed |
| `--page-size <int>`, `-n` | Number of items per page |

## `notte profiles show`

Show profile details.

| Flag | Description |
| - | - |
| `--profile-id <string>` | Profile ID. Required |

## `notte profiles delete`

Delete a profile.

| Flag | Description |
| - | - |
| `--profile-id <string>` | Profile ID. Required |

## `notte profiles cookies`

Get the cookies stored in a profile.

| Flag | Description |
| - | - |
| `--profile-id <string>` | Profile ID. Required |

## `notte profiles cookies-set`

Import cookies into a profile from a JSON file. The file may be a bare array of cookies, which is what Playwright and the Chrome extensions export, or an object with a `cookies` key.

| Flag | Description |
| - | - |
| `--file <string>` | Path to a cookies JSON file. Required |
| `--mode <string>` | `replace` the profile's cookies, or `append` to them |
| `--profile-id <string>` | Profile ID. Required |
| `--source-format <string>` | Format the cookies were exported in: `playwright` or `chrome` |

## `notte profiles sync`

Read cookies and localStorage from a local Firefox, Chrome, Brave, Edge, Chromium, Arc or Helium profile and upload them into a Notte profile, so remote sessions and agents start already logged in. Arc and Helium are supported on macOS only.

- Browser state is read from a private copy of the browser's files on this machine, and cookies are decrypted locally. Nothing leaves your computer until you confirm the upload. With `--domain` you choose exactly which sites are included.
- With `--cdp-url`, the command reads a running Chromium browser, including sessionStorage.
- From Chromium browsers, X Chat's key file is included, so cloud sessions open X Chat without its PIN.
- IndexedDB, other site files, partitioned storage and device-bound credentials are not transferred. To keep a site's IndexedDB, name its databases in `indexed_db` when a cloud session saves into the profile ([Profiles](/docs/logins/profiles#save-a-sites-indexeddb)).
- With `--profile-id`, state goes into an existing profile. Without it, a new profile is created and its ID is printed for you to reuse next time.

| Flag | Description |
| - | - |
| `--browser <string>` | Browser to read from: `firefox`, `chrome`, `brave`, `edge`, `chromium`, `arc` or `helium` |
| `--cdp-url <string>` | Read live Chromium cookies, localStorage and sessionStorage from a debugger HTTP origin or page WebSocket URL |
| `--domain <strings>` | Only sync state for these domains and their subdomains. Repeatable |
| `--local-profile <string>` | Local browser profile, by name or directory. Prompts if there is more than one |
| `--mode <string>` | Replace captured state, or append/update its keys. Default: `replace` |
| `--name <string>` | Name for the new profile when `--profile-id` is left out |
| `--profile-id <string>` | Existing Notte profile to sync into. Creates a new one if left out |
