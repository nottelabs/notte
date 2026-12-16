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
