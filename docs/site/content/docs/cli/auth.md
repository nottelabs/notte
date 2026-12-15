---
title: Auth
description: Log the Notte CLI in to a workspace, store an existing API key, log out, and check authentication status.
type: reference
reviewed: 2026-12-08
readFirst:
  - cli
related:
  - cli/other
  - cli
---

Log in, log out, and check authentication status. `notte login` and `notte logout` are shortcuts for `notte auth login` and `notte auth logout`. For the order in which the CLI looks for a key, see [Authentication](/docs/cli#authentication).

## `notte auth login`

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

## `notte auth logout`

Remove the stored API key from this machine.

A key created by `notte login` is also revoked, so it stops working everywhere. A key you stored with `--with-token` is only removed from this machine.

## `notte auth status`

Show the current authentication status.
