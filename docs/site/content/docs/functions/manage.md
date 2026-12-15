---
title: Manage functions
description: List and update functions, pin and roll back versions, monitor runs, fork, share, download, protect and delete functions.
type: guide
reviewed: 2026-12-08
readFirst:
  - functions/deploy
related:
  - functions/run
  - functions/schedules
  - functions/errors
  - reference/api/functions
---

After you deploy a function, you update its code and metadata, pick which version runs, watch its runs, and decide who can see it. Every code upload adds a version, and older versions stay available for pinned runs and rollback.

## Before you begin

Put your API key in `NOTTE_API_KEY`, install the SDK, and set the ID of a deployed function. See [Deploy a function](/docs/functions/deploy).

```bash tab=Python
pip install notte-sdk
```

```bash tab=TypeScript
npm install notte-sdk
```

```bash
export NOTTE_FUNCTION_ID=your_function_id
```

## List functions

List calls are paginated: 10 items per page by default, up to 100 with `page_size`. Use `page` and the response's `has_next` to read further pages. In Python, `client.functions.list()` and `list_runs()` default to `only_active=True`.

```python tab=Python file=list_functions.py
from notte_sdk import NotteClient

client = NotteClient()

functions = client.functions.list()

for func in functions.items:
    print(func.function_id, func.name, func.created_at)
    print(f"Versions: {', '.join(func.versions)} (latest {func.latest_version})")
```

```typescript tab=TypeScript file=list_functions.ts
import { NotteClient } from "notte-sdk";

const client = new NotteClient();

const functions = await client.functions.list();

for (const fn of functions) {
  console.log(fn.function_id, fn.name, fn.created_at);
  console.log(`Versions: ${fn.versions.join(", ")} (latest ${fn.latest_version})`);
}
```

## Get a function

```python tab=Python file=get_function.py
import os

from notte_sdk import NotteClient

client = NotteClient()
function = client.Function(function_id=os.environ["NOTTE_FUNCTION_ID"])

print(function.function_id)
print(function.response.name, function.response.description)
print(function.response.versions, function.response.latest_version)
```

```typescript tab=TypeScript file=get_function.ts
import { NotteClient } from "notte-sdk";

const client = new NotteClient();
const fn = client.NotteFunction({ function_id: process.env.NOTTE_FUNCTION_ID! });
const response = await fn.get();

console.log(response.function_id);
console.log(response.name, response.description);
console.log(response.versions, response.latest_version);
```

## Update the code

Upload a new file. Notte stores it as a new version and makes it the latest. Previous versions stay available.

```python tab=Python file=update_code.py
import os

from notte_sdk import NotteClient

client = NotteClient()
function = client.Function(function_id=os.environ["NOTTE_FUNCTION_ID"])

function.update(path="updated_function.py")
print(f"Updated to version: {function.response.latest_version}")
```

```typescript tab=TypeScript file=update_code.ts
import { NotteClient } from "notte-sdk";

const client = new NotteClient();
const fn = client.NotteFunction({ function_id: process.env.NOTTE_FUNCTION_ID! });

await fn.update({ path: "./updated_function.py" });
console.log((await fn.get()).latest_version);
```

Before a large change, save the current code with `function.download()` (see [Download the code](#download-the-code)), or deploy the new file as a separate staging function, run it against a test site, and update production only if the run ends `closed`.

## Update the metadata

Change the name, description and other settings with `PATCH /functions/{function_id}`, `client.functions.metadata_update()` in Python, or `fn.updateMetadata()` in TypeScript. The same call sets [`expected_errors`](/docs/functions/errors#mark-existing-exceptions-as-expected), [`deletion_protected`](#protect-a-function-from-deletion) and [`shared`](#share-a-function).

```python tab=Python file=update_metadata.py
import os

import requests

endpoint = f"https://api.notte.cc/functions/{os.environ['NOTTE_FUNCTION_ID']}"
headers = {"Authorization": f"Bearer {os.environ['NOTTE_API_KEY']}"}

response = requests.patch(
    endpoint,
    headers=headers,
    json={"name": "Price monitor", "description": "Checks competitor prices"},
    timeout=30,
)
response.raise_for_status()

metadata = requests.get(endpoint, headers=headers, timeout=30)
metadata.raise_for_status()
print(metadata.json()["name"])
```

```typescript tab=TypeScript file=update_metadata.ts
import { NotteClient } from "notte-sdk";

const client = new NotteClient();
const fn = client.NotteFunction({ function_id: process.env.NOTTE_FUNCTION_ID! });

await fn.updateMetadata({ name: "Price monitor", description: "Checks competitor prices" });
const metadata = await fn.get();
console.log(metadata.name);
```

```bash tab=cURL
curl -X PATCH "https://api.notte.cc/functions/$NOTTE_FUNCTION_ID" \
  -H "Authorization: Bearer $NOTTE_API_KEY" \
  -H "Content-Type: application/json" \
  -d '{"name": "Price monitor", "description": "Checks competitor prices"}'
```

## Run a specific version

A run executes the latest version unless you pass `version`, one of the values in `versions`. Use it to keep production on a known-good version while you test changes: `update` adds new versions, and runs that pass `version` keep executing the one they name.

Pass `version` to `function.run()` or `function.create_run()` in Python, to `fn.run(variables, { version })` or `fn.createRun({ version })` in TypeScript, or in the body of `POST /functions/{function_id}/runs/start`. A run keeps the version it was created with, so for a run made with `create_run()`, pass `version` there. An unknown version returns `404`. Only the function's owner can choose a version other than the latest.

## Roll back to a previous version

Rolling back changes the latest version itself, so it affects every run that does not pass `version`, including schedules. Notte redeploys the old code as a new latest version. Runs pinned to a version are unaffected. Roll back with `POST /functions/{function_id}/rollback` and a version from `versions`, or `fn.rollback({ version })` in TypeScript.

```python tab=Python file=run_specific_version.py
import os

import requests
from notte_sdk import NotteClient

client = NotteClient()
function = client.Function(function_id=os.environ["NOTTE_FUNCTION_ID"])
print(function.response.versions)

# Without a version, a run executes the latest version
result = function.run(url="https://example.com")

# Pin a run to a saved version, for example a known-good one
known_good = function.response.versions[0]
pinned = function.run(version=known_good, url="https://example.com")

# A run created ahead of time keeps the version it was created with
created = function.create_run(version=known_good)
later = function.run(function_run_id=created.function_run_id, url="https://example.com")

# Roll back: the old code becomes a new latest version
response = requests.post(
    f"https://api.notte.cc/functions/{function.function_id}/rollback",
    headers={"Authorization": f"Bearer {os.environ['NOTTE_API_KEY']}"},
    json={"version": known_good},
)
response.raise_for_status()
print(response.json()["latest_version"])
```

```typescript tab=TypeScript file=run_specific_version.ts
import { NotteClient } from "notte-sdk";

const client = new NotteClient();
const fn = client.NotteFunction({ function_id: process.env.NOTTE_FUNCTION_ID! });
const { versions } = await fn.get();
const knownGood = versions[0];

// Pin a run to a saved version
const pinned = await fn.run({ url: "https://example.com" }, { version: knownGood });

// A run created ahead of time keeps the version it was created with
const created = await fn.createRun({ version: knownGood });

// Roll back: the old code becomes a new latest version
await fn.rollback({ version: knownGood });
```

## View run history

`list_runs()` returns the function's runs. Pass `only_active=False` to include finished, failed and rejected runs.

```python tab=Python file=view_run_history.py
import os

from notte_sdk import NotteClient

client = NotteClient()
function_id = os.environ["NOTTE_FUNCTION_ID"]

runs = client.functions.list_runs(function_id=function_id, only_active=False)

for run in runs.items:
    print(run.function_run_id, run.status, run.created_at, run.updated_at)
```

```typescript tab=TypeScript file=view_run_history.ts
import { NotteClient } from "notte-sdk";

const client = new NotteClient();
const fn = client.NotteFunction({ function_id: process.env.NOTTE_FUNCTION_ID! });

const runs = await fn.runs({ only_active: false });

for (const run of runs.items) {
  console.log(run.function_run_id, run.status, run.created_at, run.updated_at);
}
```

With `only_active=True` (`only_active: true`), the list holds only running executions.

Run statuses:

- `active`: the function is running.
- `closed`: the run finished.
- `failed`: the run raised an error.
- `rejected`: the run refused on purpose by raising an [expected error](/docs/functions/errors).

## Check a run

Read one run's status, result and session ID:

```python tab=Python file=check_run_status.py
import os

from notte_sdk import NotteClient

client = NotteClient()

run = client.functions.run_get_metadata(os.environ["NOTTE_FUNCTION_ID"], os.environ["NOTTE_RUN_ID"])

print(run.status, run.result, run.session_id)
```

```typescript tab=TypeScript file=check_run_status.ts
import { NotteClient } from "notte-sdk";

const client = new NotteClient();
const fn = client.NotteFunction({ function_id: process.env.NOTTE_FUNCTION_ID! });

const run = await fn.getRun(process.env.NOTTE_RUN_ID!);
console.log(run.status, run.result, run.session_id);
```

When a run failed, `result` holds the error. If it opened a session, download that session's replay to see what happened:

```python file=troubleshoot_run.py
import os

from notte_sdk import NotteClient

client = NotteClient()

run = client.functions.run_get_metadata(os.environ["NOTTE_FUNCTION_ID"], os.environ["NOTTE_RUN_ID"])

if run.status == "failed":
    print(f"Error: {run.result}")
    if run.session_id is not None:
        replay = client.sessions.replay(session_id=run.session_id)
        replay.download("debug_replay.mp4")
```

To find failure patterns, list runs with `only_active=False`, keep those with `status == "failed"`, and read each one's `result` with `run_get_metadata()` (`fn.getRun()` in TypeScript).

## Watch a long run

`run()` blocks until the run ends. To poll while it executes, create the run first so you know its ID, start it in the background, and read its status every few seconds.

```python tab=Python file=monitor_runs.py
import os
import time
from concurrent.futures import ThreadPoolExecutor

from notte_sdk import NotteClient

client = NotteClient()
function_id = os.environ["NOTTE_FUNCTION_ID"]
function = client.Function(function_id=function_id)

run_id = function.create_run().function_run_id

with ThreadPoolExecutor(max_workers=1) as executor:
    execution = executor.submit(
        function.run,
        function_run_id=run_id,
        url="https://example.com",
        stream=False,
    )

    while True:
        if execution.done():
            execution.result()  # surface a rejected start instead of polling forever
        status = client.functions.run_get_metadata(function_id, run_id)
        print(f"Status: {status.status}")
        if status.status in ["closed", "failed"]:
            print(f"Final result: {status.result}")
            break
        time.sleep(5)

    execution.result()
```

```typescript tab=TypeScript file=monitor_runs.ts
import { setTimeout as sleep } from "node:timers/promises";
import { NotteClient } from "notte-sdk";

const client = new NotteClient();
const fn = client.NotteFunction({ function_id: process.env.NOTTE_FUNCTION_ID! });

const { function_run_id: runId } = await fn.createRun();

// Start it without awaiting: run() resolves only when the run finishes
let callError: unknown;
const execution = fn
  .run({ url: "https://example.com" }, { functionRunId: runId, stream: false })
  .catch((error: unknown) => {
    callError = error;
  });

while (true) {
  if (callError) {
    console.log("Run failed:", callError);
    break;
  }
  const status = await fn.getRun(runId);
  console.log(`Status: ${status.status}`);
  if (status.status === "closed" || status.status === "failed") {
    console.log("Final result:", status.result);
    break;
  }
  await sleep(5000);
}

await execution;
```

## Stop a run

```python
client.functions.run_stop(function_id, run_id)
```

## Fork a function

Forking copies a shared function, from a teammate or the marketplace, into your workspace as a new function. You can then update and run your copy without touching the original.

```python file=fork_function.py
from notte_sdk import NotteClient

client = NotteClient()

original = client.Function(function_id="shared_function_id")
forked = original.fork()
print(f"Forked function ID: {forked.function_id}")

# Change and run your copy
forked.update(path="my_modified_version.py")
result = forked.run(url="https://example.com")
```

## Share a function

Functions are private by default. Sharing turns on a public link that lets others view and fork the code. The original stays under your control, and others cannot change your version. Set `shared` when you create the function, or change it later:

```python tab=Python
client.functions.metadata_update(function_id, shared=True)
```

```typescript tab=TypeScript
await client.functions.metadataUpdate(functionId, { shared: true });
// or, on an existing wrapper: await fn.updateMetadata({ shared: true });
```

```bash tab=cURL
curl -X PATCH "https://api.notte.cc/functions/$NOTTE_FUNCTION_ID" \
  -H "Authorization: Bearer $NOTTE_API_KEY" \
  -H "Content-Type: application/json" \
  -d '{"shared": true}'
```

From the CLI, run `notte functions configure --function-id ID --shared`, or `--shared=false` to turn it off. Send `False` or `false` to disable the fork link. Omitting `shared`, or sending `null`, keeps the current setting. Over HTTP, `shared` must be a real boolean, not the string `"true"` or `"false"`.

> [!WARNING]
> Sharing exposes the source code, including any literals in it. Runs, results and stored runtime secrets stay private. Sharing does not let others run your function.

Disabling the link stops new forks. Copies already forked into other workspaces keep working. Share the URL `<console origin>/fork/<function_id>`, using the Console of the same environment.

## Download the code

`function.download()` returns the source code, or writes it to a file with `path`. It works for functions you own or have access to. Notte-managed functions also need their decryption key, passed as `decryption_key` when you create the `Function` object.

```python file=download_code.py
import os

from notte_sdk import NotteClient

client = NotteClient()
function = client.Function(function_id=os.environ["NOTTE_FUNCTION_ID"])
# For a Notte-managed function: client.Function(function_id=..., decryption_key="...")

code = function.download()
print(code)

function.download(path="downloaded_function.py")
```

To back up every function, loop over `client.functions.list().items` and download each one into a file named after its `name` and `latest_version`.

## Protect a function from deletion

Turn on deletion protection for functions you rely on in production. While it is on, the function cannot be deleted from the Console, API, SDK or CLI, and a delete returns `409`. Code updates, rollbacks and runs still work.

```python tab=Python file=deletion_protection.py
import os

from notte_sdk import NotteClient

client = NotteClient()
function = client.Function(function_id=os.environ["NOTTE_FUNCTION_ID"])

function.set_deletion_protection(True)
print(function.response.deletion_protected)

# Turning it off takes the key of a workspace admin or owner
function.set_deletion_protection(False)
```

```typescript tab=TypeScript file=deletion_protection.ts
import { NotteClient } from "notte-sdk";

const client = new NotteClient();
const fn = client.NotteFunction({ function_id: process.env.NOTTE_FUNCTION_ID! });

const { deletion_protected } = await fn.updateMetadata({ deletion_protected: true });
console.log(deletion_protected);

// Turning it off takes the key of a workspace admin or owner
await fn.updateMetadata({ deletion_protected: false });
```

Any workspace member can turn protection on. Only a workspace admin or owner can turn it off, and an API key acts with its owner's role.

## Delete a function

Deletion is permanent: it removes every version and cannot be undone. The SDKs ask you to confirm with `confirm=True` in Python or `{ confirm: true }` in TypeScript.

```python file=delete_function.py
import os

from notte_sdk import NotteClient

client = NotteClient()
function = client.Function(function_id=os.environ["NOTTE_FUNCTION_ID"])

function.delete(confirm=True)
print("Function deleted")
```

## Check that it worked

After `update()`, `latest_version` moves forward and `versions` lists the new version. After a rollback, the response's `latest_version` is a new version with the old code. The [Notte Console](https://console.notte.cc) shows the same versions, run history and sharing state under **Functions**.

## Troubleshooting

### `409` when deleting a function

Deletion protection is on. A workspace admin or owner must turn it off first with `set_deletion_protection(False)` or `{ deletion_protected: false }`.

### `404` when running with `version`

The version is not in `versions`, or you are not the function's owner. Only the owner can run a version other than the latest.

### `list_runs()` shows no finished runs

`list_runs()` defaults to `only_active=True` in Python. Pass `only_active=False`.

### `download()` fails on a Notte-managed function

Pass the function's `decryption_key` when you create the `Function` object.

### The rollback did not change pinned runs

That is expected. Rollback changes only the latest version. Runs that pass `version` keep the version they name.
