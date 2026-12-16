---
title: Sessions
description: Start, list, pin, inspect and stop Notte browser sessions from the CLI, and export their cookies, steps, replays and code.
type: reference
reviewed: 2026-12-08
readFirst:
  - cli
related:
  - sessions/configuration
  - cli/page
  - cli/profiles
  - sessions/lifecycle
---

List, start and operate on browser sessions. Commands that act on one session take `--session-id <string>`; without it, they use the current session, which `notte sessions start` sets and `notte sessions pin` changes.

> [!NOTE]
> Hosted sessions use Notte-managed Chromium. Browser-type flags and their legacy aliases are accepted for compatibility; they do not select a different hosted browser build. See [Session configuration](/docs/sessions/configuration) for supported settings.

## `notte sessions start`

Start a new browser session. "API default" is the value the API uses when you leave the flag out.

| Flag | Description |
| - | - |
| `--advanced-stealth` | Enable Notte's highest-fidelity browser environment for sites with sophisticated bot detection. Available to approved workspaces. API default: `false` |
| `--aspect-ratio <string>` | Viewport shape preset. The backend fits the largest rectangle of this aspect ratio inside the sampled available screen area. Cannot be combined with `--viewport-width`/`--viewport-height` |
| `--auth-ids <strings>` | Managed Auth connection IDs to verify and, when needed, authenticate inside this session. Initial verification runs before the command returns; when login is needed, the session returns as `authenticating`. Poll `/sessions/{id}/auth` for readiness. Repeatable |
| `--auth-retry <int>` | Auth retries. API default: `0` |
| `--block-ads` | Block ads and trackers in managed browsers using Basic filtering. Set `false` to disable. Does not configure externally supplied CDP browsers. API default: `true` |
| `--browser-type <string>` | `chromium`, `chrome`, `chrome-nitro`, `firefox`, `chrome-nightly` or `chrome-turbo`. `chrome-nitro` creates a managed Chrome Nitro session. `chrome-nightly` and `chrome-turbo` are legacy aliases for `chrome`. API default: `chromium` |
| `--chrome-args <strings>` | Overwrite the Chrome instance arguments. Repeatable |
| `--count <int>`, `-n` | Number of sessions to start in parallel with the same settings, at most 20. Default: `1` |
| `--demonstrate` | Enable the Notte recorder extension for this session. The extension is installed but stays inactive when this is false. API default: `false` |
| `--dialog-policy <string>` | Who answers JavaScript dialogs (alert, confirm, prompt, beforeunload). `auto`: Notte dismisses alert, confirm and prompt and accepts beforeunload. `client`: Notte leaves them for your CDP client, and dismisses one nobody answers within 10 seconds. API default: `auto` |
| `--extra-http-headers <string>` | Extra HTTP headers as JSON, for example `'{"Authorization": "Bearer xxx"}'` |
| `--idle-timeout-minutes <int>` | Close the session after this many minutes without activity. Resets on each operation. API default: `3` |
| `--log-session` | Save browser session logs. `false` permanently disables saved logs, without disabling metering. API default: `true` |
| `--max-duration-minutes <int>` | Maximum session lifetime in minutes, whatever the activity. API default: `15` |
| `--no-solve-captchas` | Do not try to solve captchas automatically |
| `--os <string>` | Operating system the browser presents: `windows`, `macos` or `android`. `android` starts an Android phone session (mobile viewport, touch, Android user agent, viewport from the device). When unset, each session gets `windows` or `macos` at random among those the environment offers |
| `--preset-id <string>` | Reusable launch preset revision from `POST /launch-presets/recommend`. Explicit request and saved profile settings take precedence. Does not navigate or restrict the session. During the pilot, starting with a preset returns `403` in production |
| `--profile-id <string>` | Profile to start the session from |
| `--profile-persist` | Save browser state to the profile when the session closes. API default: `false` |
| `--proxy` | Use default proxies |
| `--proxy-country <string>` | Proxy country code, for example `us`, `gb`, `fr`. Selects a proxy on its own; do not combine with `--proxy` |
| `--proxy-external-server <string>` | External proxy server URL, for example `http://proxy:8080`. Enables an external proxy |
| `--proxy-external-username <string>` | External proxy username |
| `--proxy-external-password <string>` | External proxy password |
| `--proxy-tailnet-client-id <string>` | Tailnet OAuth client ID. Enables the Tailscale proxy |
| `--proxy-tailnet-client-secret <string>` | Tailnet OAuth client secret |
| `--proxy-tailnet-exit-node <string>` | Tailscale exit node for public traffic (stable node ID, hostname, MagicDNS name or Tailscale IP). Enables the Tailscale proxy; without `--proxy-tailnet-client-id` it uses the workspace's Tailscale connection |
| `--record-session` | Save the session replay. `false` permanently disables saved replay; Live View stays available. API default: `true` |
| `--screenshot-type <string>` | `raw`, `full` or `last_action`. Ignored since notte 1.10: screenshots are returned without highlighting. API default: `last_action` |
| `--solve-captchas` | Try to solve captchas automatically. API default: `true` |
| `--tunnel <string>` | Route public traffic through a saved tunnel. See [Tunnel](/docs/cli/tunnel) |
| `--user-agent <string>` | User agent for the session |
| `--vault-id <string>` | Vault to use for the session |
| `--viewport-width <int>` | Viewport width in pixels, minimum 320. Set together with `--viewport-height` |
| `--viewport-height <int>` | Viewport height in pixels, minimum 500. Set together with `--viewport-width` |
| `--wait-for-authentication` | SDK waiting preference. The API always verifies inline and returns `authenticating` when background login is needed; SDKs wait by polling readiness. API default: `true` |
| `--web-bot-auth` | Use web bot authentication. API default: `false` |

## `notte sessions list`

List active sessions. The current session is marked `*`.

| Flag | Description |
| - | - |
| `--all`, `-a` | Include stopped sessions |
| `--page <int>` | Page number, 1-indexed |
| `--page-size <int>`, `-n` | Number of items per page |

## `notte sessions pin [session-id]`

Pin an active session as the current one: the session commands use when `--session-id` is left out, marked `*` in `notte sessions list`.

Pass a session ID, or enough of its start to be unique. Without one, pick from a numbered list of active sessions.

```bash
notte sessions pin 3e1103a1
notte browser pin
```

## `notte sessions status [session-id]`

Get the session's status.

| Flag | Description |
| - | - |
| `--auth` | Show Managed Auth readiness and operations |
| `--session-id <string>` | Session ID. Uses the current session if not set |

## `notte sessions stop [session-id]`

Stop the session.

| Flag | Description |
| - | - |
| `--all`, `-a` | Stop every active session |
| `--session-id <string>` | Session ID. Uses the current session if not set |

## `notte sessions viewer`

Open the session viewer in your browser.

| Flag | Description |
| - | - |
| `--session-id <string>` | Session ID. Uses the current session if not set |

## `notte sessions steps`

List the session's steps, oldest first, one page at a time. When more steps follow, the next page's cursor is printed on stderr; pass it back with `--cursor`.

| Flag | Description |
| - | - |
| `--cursor <string>` | Cursor of the page to read, from the previous page's `next_cursor` |
| `--limit <int>`, `-n` | Maximum number of steps to return |
| `--session-id <string>` | Session ID. Uses the current session if not set |

```bash
notte sessions steps
notte sessions steps --limit 20
notte sessions steps --cursor <next-cursor>
```

## `notte sessions cookies`

Get all cookies of the session.

| Flag | Description |
| - | - |
| `--session-id <string>` | Session ID. Uses the current session if not set |

## `notte sessions cookies-set`

Set cookies from a JSON file.

| Flag | Description |
| - | - |
| `--file <string>` | JSON file with the cookies as `{"cookies": [...]}`. Required |
| `--session-id <string>` | Session ID. Uses the current session if not set |

## `notte sessions save-profile`

Save the running session's browser state (cookies, localStorage, sessionStorage) into a browser profile. The session keeps running.

Pass `--profile-id` to overwrite an existing profile, or `--name` to create a new one. With neither, the state is saved into the profile the session was started with.

| Flag | Description |
| - | - |
| `--name <string>` | Create a new profile with this name and save into it |
| `--profile-id <string>` | Existing profile to overwrite |
| `--session-id <string>` | Session ID. Uses the current session if not set |

## `notte sessions network`

Get the session's network logs.

| Flag | Description |
| - | - |
| `--path <string>` | Output directory for downloaded files. Defaults to a temp directory |
| `--session-id <string>` | Session ID. Uses the current session if not set |
| `--urls-only` | Only show download URLs, without downloading |

## `notte sessions replay`

Download the session's replay video (MP4).

| Flag | Description |
| - | - |
| `--path <string>` | Output path for the replay video. Defaults to a temp directory |
| `--session-id <string>` | Session ID. Uses the current session if not set |

```bash
notte sessions replay                       # saves to temp directory
notte sessions replay --path replay.mp4     # saves to specified path
```

## `notte sessions code`

Get a Python script for the session's steps.

| Flag | Description |
| - | - |
| `--session-id <string>` | Session ID. Uses the current session if not set |

## `notte sessions function-code`

Export the session's steps as code.

| Flag | Description |
| - | - |
| `--session-id <string>` | Session ID. Uses the current session if not set |

## `notte sessions offset`

Get the session's offset info.

| Flag | Description |
| - | - |
| `--session-id <string>` | Session ID. Uses the current session if not set |
