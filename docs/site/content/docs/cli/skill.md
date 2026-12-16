---
title: Skill
description: Install, upgrade and remove the Notte browser automation skill for AI coding assistants such as Claude Code and Cursor.
type: reference
reviewed: 2026-12-08
readFirst:
  - get-started/agent-setup
related:
  - get-started/agent-setup
  - mcp
---

Install and manage the Notte skill for AI coding assistants. The skill lets assistants such as Cursor and Claude Code control browser sessions through natural language commands.

## `notte skill add`

Install the Notte browser automation skill with `npx`. It runs:

```bash
npx skills add nottelabs/notte-skills
```

With `--upgrade` (or `-f`), it runs `npx skills update notte-browser` instead, to refresh an installed skill to the latest version.

`npx skills` asks which AI assistants to install to. Pass `--yes` (`-y`) to skip that prompt and install to all detected assistants. This is required when running non-interactively (CI, scripts).

| Flag | Description |
| - | - |
| `--upgrade`, `-f` | Force a reinstall by updating an installed skill to the latest version |

## `notte skill remove`

Remove the Notte browser automation skill with `npx`. It runs `npx skills remove --skill notte-browser`. Alias: `rm`.
