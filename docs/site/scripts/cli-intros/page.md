---
title: Page
description: Navigate, click, fill, scroll, screenshot and run JavaScript in a session's current page with notte page commands.
type: reference
reviewed: 2026-12-08
readFirst:
  - cli/sessions
related:
  - control/ai-actions
  - cli/sessions
  - cli/files
---

`notte page` runs page actions in a session with a short command syntax. It is shorthand for `notte sessions execute`.

An element is addressed by its ID from `notte page observe` (for example `B3`) or by a CSS selector. The ID is detected automatically; the legacy `@` prefix also works.

```bash
notte page click "#btn"
notte page click B3         # element ID (auto-detected)
notte page click @B3        # @-prefix also works (legacy)
notte page fill I1 "hello"
notte page goto "https://example.com"
```

Every `notte page` command takes `--session-id <string>`. Without it, the command runs in the current session. The tables below list the other flags.
