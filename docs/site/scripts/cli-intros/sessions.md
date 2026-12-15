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
