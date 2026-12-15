---
title: Notte CLI
description: Install the Notte CLI, sign in, and drive sessions, functions, vaults and every other Notte resource from your terminal.
type: reference
reviewed: 2026-12-13
readFirst:
  - get-started/agent-setup
related:
  - cli/sessions
  - cli/page
  - cli/functions
  - mcp
---

Drive a cloud browser from your terminal, then reuse the same commands in scripts or CI. If you want a coding agent to handle installation, use the [setup prompt](/docs/get-started/agent-setup).

## Install the CLI

```bash tab="Install script" note="Run in a macOS or Linux terminal."
curl -fsSL https://notte.cc/install-cli.sh | sh
```

```bash tab=Homebrew note="Add the Notte tap and install the CLI with Homebrew."
brew tap nottelabs/notte-cli https://github.com/nottelabs/notte-cli.git
brew install notte
```

```bash tab=Go note="Install with Go and make sure your Go bin directory is on PATH."
go install github.com/nottelabs/notte-cli/cmd/notte@latest
```

## Sign in

```bash tab=Terminal note="Open the link and approve the sign-in for your workspace."
notte login
notte auth status
```

```bash tab=CI note="Set NOTTE_API_KEY in your CI secret store and expose it to the job."
notte auth status
```

Check that the CLI reports an authenticated account. For CI, create a key in [API keys](https://console.notte.cc/apikeys). If you see the wrong workspace, check [credential priority](#authentication).

## Run your first session

Open a page, read its contents and close the browser. Run these commands in order in the same terminal.

```bash
if notte sessions start; then
  notte page goto https://example.com && notte page observe
  notte sessions stop
fi
```

Look for **Example Domain** in the observation. The CLI remembers the session you started. If you work with several browsers, pass `--session-id` to target one explicitly. If you interrupt the example, stop the browser from [Sessions](https://console.notte.cc/sessions).

## Check for updates

Run `notte version` to check the installed release. Use `notte upgrade` to update through Homebrew or the install script. See the [CLI repository](https://github.com/nottelabs/notte-cli) for releases and the [Notte skill](https://notte.cc/skill.md) for the browser-to-code workflow.

## Authentication

The CLI reads your API key from the first of these that is set:

1. The file named by `NOTTE_API_KEY_FILE`.
2. The `NOTTE_API_KEY` environment variable.
3. The system keyring, set by `notte login`.
4. `~/.notte/cli/config.json`.

`NOTTE_API_KEY_FILE` is read again by every new command, so a runtime can rotate a short-lived access token in the file without restarting the agent. A long-running command keeps the credential it started with.

When `NOTTE_API_KEY_FILE` is set, the file is the only source. A missing, unreadable, empty or oversized (above 64 KiB) file is an error, never a fallback to the other sources. `NOTTE_API_KEY` is then ignored, with a note on stderr, and `notte login` and `notte logout` exit with an error.

See [Auth](/docs/cli/auth) for `notte login` and how the key is stored.

## Commands

| Command | What it does |
| - | - |
| [`notte auth`](/docs/cli/auth) | Log in, log out, check authentication status |
| [`notte sessions`](/docs/cli/sessions) | Start, list, inspect and stop browser sessions |
| [`notte page`](/docs/cli/page) | Run page actions in a session (shorthand for `sessions execute`) |
| [`notte files`](/docs/cli/files) | Upload, list and download a session's files |
| [`notte profiles`](/docs/cli/profiles) | Manage browser profiles and sync local browser state |
| [`notte vaults`](/docs/cli/vaults) | Manage vaults and their credentials |
| [`notte personas`](/docs/cli/personas) | Manage personas, read their emails and SMS |
| [`notte functions`](/docs/cli/functions) | Deploy, run, schedule and manage functions |
| [`notte payment`](/docs/cli/payment) | Request a temporary card for a browser session |
| [`notte tunnel`](/docs/cli/tunnel) | Route sessions through this machine's internet connection |
| [`notte usage`](/docs/cli/usage) | Show credits, costs, quotas and API request logs |
| [`notte skill`](/docs/cli/skill) | Install the Notte skill for AI coding assistants |
| [Other commands](/docs/cli/other) | `clear`, `health`, `login`, `logout`, `search`, `upgrade`, `version`, `whoami` |

## Global flags

These flags work with every command.

| Flag | Description |
| - | - |
| `--no-color` | Disable color output |
| `--output <string>`, `-o` | Output format: `text` or `json`. `NOTTE_OUTPUT` sets the default. Default: `text` |
| `--timeout <int>` | API request timeout in seconds. Default: `60` |
| `--verbose`, `-v` | Verbose output |
| `--yes`, `-y` | Skip confirmation prompts. Needed to delete without a terminal |

## JSON output

Commands that return data accept `--output json` (or `-o json`) for machine-readable output. Commands that wrap another tool, such as `skill add`, print that tool's output as is.

```bash
notte sessions list -o json
notte functions list -o json
```
