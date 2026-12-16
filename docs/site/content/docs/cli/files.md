---
title: Files
description: Upload files to a browser session, list a session's uploads and downloads, and download them by file ID.
type: reference
reviewed: 2026-12-08
readFirst:
  - cli
related:
  - sessions
  - cli/page
  - cli/sessions
---

Upload, list and download files owned by a browser session. Every command takes `--session-id <string>`; without it, the CLI uses the current session (see `notte sessions pin` in [Sessions](/docs/cli/sessions)).

## `notte files download <file-id>`

Download a user upload or a browser download by its immutable file ID.

| Flag | Description |
| - | - |
| `--path <string>` | Output file path. Defaults to the current directory |
| `--session-id <string>` | Session ID. Uses the current session if not set |

## `notte files list`

List all files owned by a browser session. Use `--from uploads` or `--from session` to filter by source.

| Flag | Description |
| - | - |
| `--from <string>` | File source: `uploads` or `session`. Default: all |
| `--session-id <string>` | Session ID. Uses the current session if not set |

## `notte files upload <file-path>`

Upload a file to a browser session.

| Flag | Description |
| - | - |
| `--session-id <string>` | Session ID. Uses the current session if not set |
