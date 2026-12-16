---
title: Tunnel
description: Route a session's public traffic through this machine's internet connection with a Tailscale exit node.
type: reference
reviewed: 2026-12-08
readFirst:
  - stealth/proxies
related:
  - stealth/proxies
  - cli/sessions
---

`notte tunnel` routes session traffic through this machine's internet connection using Tailscale. `notte tunnel up` offers this machine as a Tailscale exit node and saves it as a named tunnel. `notte tunnel check` verifies it end to end. `notte sessions start --tunnel <name>` then sends the session's public traffic out through it.

## Requirements

- Tailscale running and signed in on this machine.
- A Tailscale OAuth client with the `auth_keys` write scope, tagged `tag:notte` only. Connect it once in the [Notte Console](https://console.notte.cc) (**Settings > Integrations**), or pass it to `tunnel up` to keep it on this machine.
- A tailnet policy that lets `tag:notte` reach `autogroup:internet`.
- This machine approved as an exit node.

## `notte tunnel up`

Offer this machine as a Tailscale exit node and save it as a named tunnel.

Without credentials, the tunnel uses the Tailscale OAuth client connected to your Notte workspace in the console, and nothing secret is stored on this machine. To keep the client on this machine instead, pass `--oauth-client-id` and `--oauth-client-secret` (or set `NOTTE_TAILNET_OAUTH_CLIENT_SECRET`). The secret is stored in the keyring, never in the config file. Running `up` again for a saved tunnel reuses its stored credentials.

| Flag | Description |
| - | - |
| `--name <string>` | Tunnel name. Default: this machine's MagicDNS host name |
| `--oauth-client-id <string>` | Tailscale OAuth client ID. Default: the workspace's console connection |
| `--oauth-client-secret <string>` | Tailscale OAuth client secret, or set `NOTTE_TAILNET_OAUTH_CLIENT_SECRET` |

```bash
notte tunnel up --name home-mac
notte tunnel up --name home-mac --oauth-client-id <id> --oauth-client-secret <secret>
notte sessions start --tunnel home-mac
```

## `notte tunnel check`

Verify that sessions leave through a saved tunnel. The check starts a short session through the tunnel, opens an IP lookup inside it, and compares the session's public IP with this machine's. The session is billed like any other (usually well under a minute) and is closed when the check ends.

If the workspace has no Tailscale connection, connect one in the console (**Settings > Integrations**) first.

| Flag | Description |
| - | - |
| `--name <string>` | Tunnel to check. Default: this machine's MagicDNS host name |

```bash
notte tunnel check
notte tunnel check --name home-mac
```

## `notte tunnel down`

Stop offering this machine as a Tailscale exit node. Saved tunnels are kept, so `notte tunnel up` can bring it back without credentials.

## `notte tunnel list`

List saved tunnels.

## `notte tunnel remove <name>`

Delete a saved tunnel and its stored credentials.
