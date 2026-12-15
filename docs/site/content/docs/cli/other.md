---
title: Other commands
description: Top-level Notte CLI commands to log in and out, search the web, check API health, upgrade, and clear local state.
type: reference
reviewed: 2026-12-08
readFirst:
  - cli
related:
  - cli/auth
  - data/search
  - cli
---

Top-level commands that do not belong to a resource group.

## `notte login`

Log in to Notte from any machine.

The CLI prints a link and a code. Open the link in a browser on any device, check that the code matches, choose a workspace and approve. The CLI then receives a new API key named after this machine (`CLI · <host> · <date>`). You can revoke it from the console's [API keys page](https://console.notte.cc/apikeys) or with `notte logout`.

Nothing listens on this machine, so this also works over SSH, in containers and in sandboxes.

To store a key you already have instead, pipe it in:

```bash
echo "$NOTTE_API_KEY" | notte login --with-token
```

The API key is stored in your system credential store: the macOS Keychain, the Windows Credential Manager, or a Secret Service, KWallet or pass on Linux. Without one (headless hosts, containers), it goes to an encrypted file in the config directory whose password is fixed. That file is protected no better than a file only your user can read.

| Flag | Description |
| - | - |
| `--no-browser` | Print the link without trying to open a browser |
| `--with-token` | Read an existing API key from standard input instead of logging in through the console |

## `notte logout`

Remove the stored API key from this machine. A key created by `notte login` is also revoked, so it stops working everywhere. A key you stored with `--with-token` is only removed from this machine.

## `notte whoami`

Show which API key and environment the CLI uses.

## `notte search <query>`

Search the web with the Notte search API. Returns a list of search results, or an LLM-generated answer with sources, depending on `--output-type`.

| Flag | Description |
| - | - |
| `--depth <string>` | Search depth: `standard`, `fast` or `deep` |
| `--output-type <string>` | Output type: `searchResults`, `sourcedAnswer` or `structured` |

```bash
notte search "what is anthropic"
notte search what is anthropic
notte search "latest llm releases" --depth deep
notte search "what is anthropic" --output-type sourcedAnswer
```

## `notte health`

Check that the Notte API is healthy and responding.

## `notte clear`

Clear all locally stored state, including the current session, viewer URL and function. Credentials and settings are not affected.

## `notte upgrade`

Upgrade the CLI to the latest release. Uses Homebrew when the CLI was installed with Homebrew. Otherwise it re-runs the [install script](https://notte.cc/install-cli.sh), replacing the running binary. On Windows it prints the manual steps instead.

## `notte version`

Print version information.
