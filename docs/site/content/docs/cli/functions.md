---
title: Functions
description: Create, update, run, schedule, roll back and configure Notte functions, and manage their secrets, from the CLI.
type: reference
reviewed: 2026-12-08
readFirst:
  - functions/deploy
related:
  - functions/deploy
  - functions/run
  - functions/schedules
  - functions/manage
---

List, create and operate on functions. Commands that act on one function take `--function-id <string>`; without it, they use the current function. See [Functions](/docs/functions) for how functions work.

## `notte functions create`

Create a new function.

| Flag | Description |
| - | - |
| `--description <string>` | Function description |
| `--file <string>` | Path to the function file. Required |
| `--name <string>` | Function name |
| `--response-format <string>` | JSON Schema of `run()`'s return value, computed by the caller from its pydantic model, as inline JSON, `@file`, or `-` for stdin |
| `--sdk-generation <string>` | The Notte SDK release the code runs with: `v19` (notte 1.9) or `v110` (notte 1.10). Python only. Without it, the uploading client's SDK version decides. `v110` code is checked for APIs notte 1.10 removed |
| `--shared` | Make the function public. API default: `false` |

## `notte functions update`

Deploy new code for a function. For a function linked to a GitHub repository, use `notte functions pull-request` instead (see [Functions linked to GitHub](#functions-linked-to-github)).

| Flag | Description |
| - | - |
| `--file <string>` | Path to the updated function file. Required |
| `--function-id <string>` | Function ID. Uses the current function if not set |
| `--response-format <string>` | JSON Schema of `run()`'s return value, as inline JSON, `@file`, or `-` for stdin |
| `--sdk-generation <string>` | `v19` (notte 1.9) or `v110` (notte 1.10). Python only. Without it, the uploading client's SDK version decides. `v110` code is checked for APIs notte 1.10 removed |

## `notte functions run`

Start the function, print its run ID, and poll until it finishes. Use `--no-wait` to return after startup, then `run-metadata --wait` to wait separately. `--timeout` limits each API request, not the total execution time. Interrupting the CLI does not stop the function; use `run-stop` to cancel it.

| Flag | Description |
| - | - |
| `--function-id <string>` | Function ID. Uses the current function if not set |
| `--no-stream` | Suppress log output while waiting for the final run metadata |
| `--no-wait` | Return the run ID after startup without waiting for completion |
| `--runtime <string>` | Run on `standard` or `extended` for this run only, overriding the function's default runtime |
| `--var <stringArray>` | Variable as a `key=value` pair. Repeatable |
| `--vars <string>` | Variables as a JSON object string |
| `--version <version>` | Run this version instead of the live one. Only the function's owner can run another version, including the preview of an open pull request (see `notte functions git`) |
| `--wait-timeout <duration>` | Maximum time to wait for completion, for example `30m`. `0` waits indefinitely |

## `notte functions run-metadata`

Get a function run's metadata.

| Flag | Description |
| - | - |
| `--function-id <string>` | Function ID. Uses the current function if not set |
| `--no-stream` | Suppress log output while waiting for the final run metadata |
| `--run-id <string>` | Run ID. Required |
| `--wait` | Poll until the run finishes. `--timeout` applies to each request |
| `--wait-timeout <duration>` | Maximum time to wait for completion, for example `30m`. `0` waits indefinitely |

## `notte functions run-stop`

Stop a function run.

| Flag | Description |
| - | - |
| `--function-id <string>` | Function ID. Uses the current function if not set |
| `--run-id <string>` | Run ID. Required |

## `notte functions runs`

List function runs.

| Flag | Description |
| - | - |
| `--function-id <string>` | Function ID. Uses the current function if not set |
| `--page <int>` | Page number, 1-indexed |
| `--page-size <int>`, `-n` | Number of items per page |
| `--running` | Only show runs that are still executing |

## `notte functions list`

List functions.

| Flag | Description |
| - | - |
| `--include-deleted` | Include deleted functions |
| `--page <int>` | Page number, 1-indexed |
| `--page-size <int>`, `-n` | Number of items per page |

## `notte functions show`

Show function details. Takes `--function-id`.

## `notte functions configure`

Update a function's metadata. Only the flags you pass are sent; omitted fields stay unchanged.

- `--shared` enables a public code and fork link; `--shared=false` disables it. Code literals become public. Runs, results and runtime secrets stay private. It does not enable public execution.
- `--deletion-protected` refuses deletes until it is turned off with `--deletion-protected=false`, which takes the key of a workspace admin or owner.
- `--run-instructions` is documentation for whoever calls the function: how long a run takes, what each variable is for, which sites it trips over. It is not input to the self-healing agent.
- `--default-runtime` is the runtime every run uses unless that run passes `functions run --runtime`.
- `--response-format` is the JSON Schema of what `run()` returns (inline JSON, `@file`, or `-` for stdin).

| Flag | Description |
| - | - |
| `--default-runtime <string>` | Runtime this function's runs use unless a run overrides it: `standard` or `extended` |
| `--deletion-protected` | Turn deletion protection on or off. While it is on, the function cannot be deleted. Any workspace member's key can turn it on; turning it off takes the key of a workspace admin or owner |
| `--description <string>` | Description |
| `--domain <string>` | Domain |
| `--expected-errors <strings>` | Exception class names the function raises on purpose. A failed run whose exception has one of these names in its class hierarchy ends `rejected` and is never self-healed. Replaces the stored list; send `[]` to clear it. Repeatable |
| `--function-id <string>` | Function ID. Uses the current function if not set |
| `--name <string>` | Name |
| `--response-format <string>` | JSON Schema of `run()`'s return value, computed by the caller from its pydantic model, as inline JSON, `@file`, or `-` for stdin |
| `--run-instructions <string>` | Notes for whoever calls this function: how long a run takes, what the variables mean, what it trips over |
| `--self-healing` | Let an agent repair the function when a run fails |
| `--shared` | Enable or disable public code sharing and forking. Source code, including embedded credentials, becomes public. Runs, results and stored runtime secrets stay private. Does not enable public execution |
| `--slug <string>` | Rename the function's short name in `https://functions.notte.cc/<slug>`: 3 to 48 lowercase letters, digits and inner hyphens, unique across all functions (`409` when another function has it) |

## `notte functions rollback`

Restore an earlier version of the function.

| Flag | Description |
| - | - |
| `--function-id <string>` | Function ID. Uses the current function if not set |
| `--version <string>` | A version from the function's version history to restore. Required |

## `notte functions download <file-path>`

Download the function's code to disk.

| Flag | Description |
| - | - |
| `--function-id <string>` | Function ID. Uses the current function if not set |
| `--version <string>` | Function version. Defaults to the latest |

## `notte functions fork`

Fork (duplicate) the function. Takes `--function-id`.

## `notte functions delete`

Delete the function. Takes `--function-id`.

## `notte functions health`

Show the function runtime's health and available packages.

## Functions linked to GitHub

### `notte functions git`

Show whether the function is a file of a linked GitHub repository. For a linked function, it prints the repository, the file, the production branch, whether the live version came from a deployment of the repository, and the previews of its open pull requests. Takes `--function-id`.

Change a linked function with `notte functions pull-request`, and one that is not linked with `notte functions update`.

### `notte functions pull-request`

Open a pull request with new code for a function linked to a GitHub repository, or update the pull request already open for it. The change is proposed, not deployed. The pull request gets a preview version of the function, so you can run the change before merging with `notte functions run --version <version>`. `notte functions git` lists the open previews and their versions.

A function that is not linked is refused: deploy its code with `notte functions update`.

| Flag | Description |
| - | - |
| `--body <string>` | Pull request description |
| `--file <string>` | Path to the function file to propose. Required |
| `--function-id <string>` | Function ID. Uses the current function if not set |
| `--title <string>` | Pull request title |

```bash
# Propose the file as the function's new code
notte functions pull-request --file workflow.py

# With a title and a description for the pull request
notte functions pull-request --file workflow.py --title "Handle empty results" --body "Returns [] instead of raising."
```

## Schedules

Every `--cron` flag takes an AWS EventBridge schedule expression: six space-separated fields, minutes first (`minutes hours day-of-month month day-of-week year`). It is neither five-field Unix crontab nor the seconds-first six-field dialect of Quartz and cron-parser. Exactly one of day-of-month and day-of-week must be `?`, the other a real value. Schedules fire in UTC. `0 12 ? * * *` runs daily at noon UTC. `rate(...)` expressions such as `rate(1 hour)` also work. See [Schedules](/docs/functions/schedules).

### `notte functions schedules add`

Add a schedule to the function.

| Flag | Description |
| - | - |
| `--cron <expression>` | Schedule expression. Required |
| `--function-id <string>` | Function ID. Uses the current function if not set |
| `--var <stringArray>` | Variable as a `key=value` pair. Repeatable |
| `--vars <string>` | Variables as a JSON object string |

```bash
# Every weekday at 9:00 UTC, for Paris
notte functions schedules add --cron "0 9 ? * MON-FRI *" --var city=paris

# Every day at 18:00 UTC, with JSON variables
notte functions schedules add --cron "0 18 ? * * *" --vars '{"city": "tokyo", "limit": 5}'
```

### `notte functions schedules list`

List the function's schedules. Takes `--function-id`.

### `notte functions schedules update <schedule-id>`

Change a schedule's cron expression or variables. What you do not pass keeps its value: `--cron` alone keeps the variables, and `--var` or `--vars` alone keeps the cron expression. Variables you pass replace all of the schedule's variables.

| Flag | Description |
| - | - |
| `--cron <expression>` | New schedule expression |
| `--function-id <string>` | Function ID. Uses the current function if not set |
| `--var <stringArray>` | Variable as a `key=value` pair. Repeatable |
| `--vars <string>` | Variables as a JSON object string |

### `notte functions schedules remove <schedule-id>`

Remove one schedule from the function. Alias: `rm`. Takes `--function-id`.

### `notte functions schedules resume`

Resume the function's paused schedules without changing them. Takes `--function-id`.

### `notte functions schedule`

Set a cron schedule for the function.

| Flag | Description |
| - | - |
| `--cron <expression>` | Schedule expression. Required |
| `--function-id <string>` | Function ID. Uses the current function if not set |

### `notte functions unschedule`

Remove the schedule from the function. Takes `--function-id`.

## Secrets

Environment secrets are available to the function's runs.

| Command | What it does |
| - | - |
| `notte functions secrets list` | List function environment secrets |
| `notte functions secrets get <name>` | Get a secret's value |
| `notte functions secrets set <name> [value]` | Set a secret. The value can also be passed with `--value <string>` |
| `notte functions secrets delete <secret-id>` | Delete a secret. Alias: `rm` |
