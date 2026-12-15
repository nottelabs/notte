---
title: Usage
description: Show your workspace's credits, costs and quotas, and list the API requests made with its keys.
type: reference
reviewed: 2026-12-08
readFirst:
  - cli
related:
  - resources/control-your-spend
  - reference/api/usage
---

Show usage statistics, including credits, costs and quotas, and the API request log.

## `notte usage`

Show usage statistics, including credits, costs and quotas.

| Flag | Description |
| - | - |
| `--period <string>` | Monthly period to get usage for, for example `'May 2025'` |

## `notte usage logs`

List the API requests made with this workspace's credentials, newest first.

| Flag | Description |
| - | - |
| `--endpoint <string>` | Only show requests to this endpoint, for example `/sessions/start` |
| `--include-system` | Include Notte's own internal requests |
| `--only-current-token` | Only show requests made with the API key in use now |
| `--page <int>` | Page number, 1-indexed |
| `--page-size <int>`, `-n` | Number of items per page |
