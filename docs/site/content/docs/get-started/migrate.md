---
title: Migrate to Notte
description: Move browser automation from another provider to Notte with an AI coding agent, and check the defaults that differ.
type: guide
reviewed: 2026-12-08
readFirst:
  - get-started/code
related:
  - sessions/configuration
  - logins/profiles
  - control/cdp
  - stealth/proxies
---

The Notte migration skills move an existing browser-automation codebase to Notte with a visible plan, a measured baseline, a safe proof, tests and a reversible rollout. They support migrations from Browserbase + Stagehand, Kernel, Anchor Browser, Browser Use Cloud, Steel, Hyperbrowser and Skyvern.

## Before you begin

You need a coding agent that supports skills, such as Codex, Claude Code or Cursor, opened at the root of the repository you want to migrate, and Node.js for `npx`.

## Install the skills

```bash
npx skills add nottelabs/notte-skills -y -g
```

The source is the [migration skill on GitHub](https://github.com/nottelabs/notte-skills/tree/main/plugins/notte-migrate/skills/migrate-to-notte).

## Give the prompt to your coding agent

Copy this prompt into your coding agent from the root of the repository.

```text
Use $migrate-to-notte to assess and migrate this codebase to Notte.

Start by publishing a clear, user-visible phase plan. Complete the Notte
Quickstart before inspecting the repository. Detect the current browser
provider, inventory every workflow and dependency, measure the current cost and
latency where data is available, and run a safe read-only Notte proof.

Build the replacement progressively in an isolated area, add tests, run static
analysis and the full relevant test suite, and preserve public contracts. Keep
every change reversible. Do not touch production resources, credentials,
billing, or deploy to production without my explicit approval.
```

The skill routes the agent to the migration reference for your current provider and keeps progress visible throughout the work. It also compares your current provider's cost with an equivalent Notte workload, so you can ask for that comparison before you start the migration.

## Check the defaults that differ

These defaults apply to Notte-hosted sessions and can change how migrated code behaves without raising an error. Set them explicitly when your current provider behaves differently. All of them are [session options](/docs/sessions/configuration).

| Setting | Notte default | What to check |
| - | - | - |
| `proxies` | `true`: residential proxies on | Built-in proxy traffic is billed per GB ([proxy billing](/docs/stealth/proxies#proxy-billing)). Set `proxies=False` if your current provider used direct egress. |
| `block_ads` | `true` | Set `block_ads=False` if your workflow needs ads or trackers to load. |
| `dialog_policy` | `auto`: Notte dismisses alert, confirm and prompt | Set `dialog_policy="client"` if your code accepts or answers dialogs itself. |
| `max_duration_minutes` | `15` | Plans cap it: 15 minutes on Free, 120 on Developer, 300 on Startup ([plans](https://www.notte.cc/pricing)). |
| `idle_timeout_minutes` | `3` (max `30`) | An open CDP connection with no traffic does not count as activity. See [Session lifecycle](/docs/sessions/lifecycle). |
| `record_session` | `true` | Set `record_session=False` to turn off saved replays. |
| `profile.persist` | `false` | Set `persist=True` to save state back to the profile when the session ends. |

Notte does not offer region selection, Chrome extensions, or a remote WebDriver URL for Selenium. To bring saved logins from another provider, see [Import state from another browser](/docs/logins/profiles#import-state-from-another-browser).

## Check that it worked

The agent publishes its phase plan first and reports the read-only Notte proof before it changes code. At the end, the relevant test suite passes against Notte and your old provider is still one reversible change away.

## Troubleshooting

### Proxy charges you did not expect

Notte turns residential proxies on by default. Set `proxies=False` on sessions that do not need them.

### Dialogs that your code answered are dismissed

Notte dismisses dialogs by default. Start the session with `dialog_policy="client"`.

### Sessions end sooner than on your old provider

Raise `idle_timeout_minutes` and `max_duration_minutes` within your plan's limits. An open CDP connection with no traffic counts as idle.

Need help with a migration? Join the [Notte community Slack](https://join.slack.com/t/nottelabs-dev/shared_invite/zt-39a8n6hr9-d_BG7RNfytimSpVo5H03mA).
