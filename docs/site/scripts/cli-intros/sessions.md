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

List, start and operate on browser sessions. Commands with `--session-id` use the current session when you omit the flag. Starting a session makes it current. To switch, run `notte sessions pin <session-id>` or run `notte sessions pin` without an ID to choose from active sessions.

> [!NOTE]
> Hosted sessions default to Chromium. Use `notte sessions start --browser-type chrome-nitro` for a managed Chrome Nitro session. See [Session configuration](/docs/sessions/configuration) for supported settings.
