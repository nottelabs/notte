---
title: "Function"
description: "Deploy, run, schedule and manage functions from TypeScript."
type: reference
reviewed: 2026-12-08
related:
  - reference/typescript
  - reference/api
  - get-started/code
---
Use `NotteFunction` to manage a cloud function from TypeScript.

```typescript
const fn = client.NotteFunction({ function_id: '<your-function-id>' });
const result = await fn.run({ url: 'https://example.com' });

const created = client.NotteFunction({ path: './scraper.py', name: 'Scraper' });
await created.run(); // uploads scraper.py first
```

## Deploy and run a function

Deploy a local function file.

```typescript file=deploy_function.ts
import { NotteClient } from 'notte-sdk';

const client = new NotteClient();

// Deploy function
const fn = client.NotteFunction({
  path: 'my_automation.py',
  name: 'Search Automation',
  description: 'Searches a website and extracts results',
});

const response = await fn.get();
console.log(`Function deployed: ${response.function_id}`);
console.log(`Version: ${response.latest_version}`);
```

Run an existing deployment by its ID.

```typescript file=invoke_sdk.ts
import { NotteClient } from 'notte-sdk';

const client = new NotteClient();
const fn = client.NotteFunction({ function_id: process.env.NOTTE_FUNCTION_ID! });

const result = await fn.run({ url: 'https://example.com', search_query: 'laptop' });

console.log(result.result);
```

## Create NotteFunction

Use [NotteClient.NotteFunction](/docs/reference/typescript#available-operations) to create this object from your configured client.

```typescript
client.NotteFunction(options: FunctionConstructor): NotteFunction;
```

- **`options`** (`FunctionConstructor`, required)

## Related types

* [FunctionConstructor](/docs/reference/typescript/types#functionconstructor)

## Usage

* [createRun](/docs/reference/typescript/function#createrun): Create a cloud run record without starting execution. Use this only when you need the ID before execution, then pass it to `run(variables, { functionRunId })`. `run()` otherwise creates a new run on its own.
* [run](/docs/reference/typescript/function#run): Run the function on the cloud and wait for its result, streaming logs by default.
* [getRun](/docs/reference/typescript/function#getrun): Get metadata for a specific function run.
* [download](/docs/reference/typescript/function#download): Download the function code as a python file. Returns the code, and writes it to `path` when one is provided.
* [getUrl](/docs/reference/typescript/function#geturl): Get the download URL of the function code, decrypting it when the API returns an encrypted one (Notte managed functions).
* [get](/docs/reference/typescript/function#get): Get the function metadata together with its download URL.
* [update](/docs/reference/typescript/function#update): Upload a new version of the code.
* [updateMetadata](/docs/reference/typescript/function#updatemetadata): Update the function metadata (name, description, default runtime, ...).
* [delete](/docs/reference/typescript/function#delete): Delete the function permanently. This cannot be undone, so it must be confirmed.
* [setSchedule](/docs/reference/typescript/function#setschedule): Schedule the function to run on a cron expression.
* [deleteSchedule](/docs/reference/typescript/function#deleteschedule): Remove the function schedule.
* [rollback](/docs/reference/typescript/function#rollback): Roll the function back to a previous version.
* [updateRun](/docs/reference/typescript/function#updaterun): Update a run, uploading fields above 1 MiB directly to private storage.
* [runs](/docs/reference/typescript/function#runs): List the runs of this function.

**Direct constructor reference**
>
> ```typescript
> new NotteFunction(client: NotteClient, options: FunctionConstructor): NotteFunction;
> ```
>
> **client** `NotteClient` *required*
>
> **options** `FunctionConstructor` *required*
>
> ## Related types
>
> * [FunctionConstructor](/docs/reference/typescript/types#functionconstructor)

**Properties**
>
> ### decryptionKey
>
> ```typescript
> decryptionKey?: string | undefined
> ```
>
> ### functionId
>
> ```typescript
> functionId: string
> ```
>
> The function ID. Throws before a `path`-constructed function has been uploaded.

## createRun

Create a cloud run record without starting execution. Use this only when you need the ID
before execution, then pass it to `run(variables, { functionRunId })`.
`run()` otherwise creates a new run on its own.

```typescript
NotteFunction.createRun(options?: FunctionRunCreateOptions): Promise<FunctionRunCreateResult>;
```

### Parameters

- **`options`** (`FunctionRunCreateOptions`): Run-record settings; `local` defaults to false. Node execution remains cloud-only. `version` pins a saved version; omitted means the latest. Default:

```typescript
{}
```

### Returns

```typescript
Promise<FunctionRunCreateResult>
```

A created run record and its ID. No function code has executed yet.

### Raises

* NotteAPIError if run creation is rejected.

### Example

```typescript
const created = await fn.createRun();
const result = await fn.run({ url: 'https://example.com' }, { functionRunId: created.function_run_id });

const { versions } = await fn.get();
const pinned = await fn.createRun({ version: versions[0] });
```

### Related types

* [FunctionRunCreateOptions](/docs/reference/typescript/types#functionruncreateoptions)
* [FunctionRunCreateResult](/docs/reference/typescript/types#functionruncreateresult)

## delete

Delete the function permanently. This cannot be undone, so it must be confirmed.

A function with deletion protection on cannot be deleted until it is turned off
with `updateMetadata({ deletion_protected: false })`.

```typescript
NotteFunction.delete(options: FunctionDeleteOptions): Promise<DeleteFunctionResponse>;
```

### Parameters

- **`options`** (`FunctionDeleteOptions`, required): Must set `confirm` to `true`.

### Returns

```typescript
Promise<DeleteFunctionResponse>
```

The API's function-deletion confirmation.

### Raises

* InvalidRequestError if `confirm` is not `true`.
* NotteAPIError if the function cannot be deleted.

### Example

```typescript
await fn.delete({ confirm: true });
```

### Related types

* [DeleteFunctionResponse](/docs/reference/typescript/types#deletefunctionresponse)
* [FunctionDeleteOptions](/docs/reference/typescript/types#functiondeleteoptions)

## deleteSchedule

Remove the function schedule.

```typescript
NotteFunction.deleteSchedule(): Promise<ScheduleDeleteResponse>;
```

### Returns

```typescript
Promise<ScheduleDeleteResponse>
```

The API's schedule-deletion confirmation.

### Raises

* NotteAPIError if schedule deletion fails.

### Example

```typescript
await fn.deleteSchedule();
```

### Related types

* [ScheduleDeleteResponse](/docs/reference/typescript/types#scheduledeleteresponse)

## download

Download the function code as a python file. Returns the code, and writes
it to `path` when one is provided.

```typescript
NotteFunction.download(options?: FunctionDownloadOptions): Promise<string>;
```

### Parameters

- **`options`** (`FunctionDownloadOptions`): Optional version, decryption key, and local `.py` destination path. Default:

```typescript
{}
```

### Returns

```typescript
Promise<string>
```

The Python source text, including when a local destination is supplied.

### Raises

* InvalidRequestError if the destination does not end in `.py` or the decryption key is invalid.
* NotteError if the source download fails. Local filesystem failures also propagate.

### Example

```typescript
const code = await fn.download({ path: './scraper.py' });
```

### Related types

* [FunctionDownloadOptions](/docs/reference/typescript/types#functiondownloadoptions)

## get

Get the function metadata together with its download URL.

```typescript
NotteFunction.get(options?: FunctionGetOptions): Promise<FunctionWithLinkResponse>;
```

### Parameters

- **`options`** (`FunctionGetOptions`): Optional version selector; omitted means the latest version. Default:

```typescript
{}
```

### Returns

```typescript
Promise<FunctionWithLinkResponse>
```

Function metadata, version history, and the download link returned by the API.

### Raises

* NotteAPIError if the function cannot be retrieved.

### Example

```typescript
const { latest_version, versions } = await fn.get();
```

### Related types

* [FunctionGetOptions](/docs/reference/typescript/types#functiongetoptions)
* [FunctionWithLinkResponse](/docs/reference/typescript/types#functionwithlinkresponse)

## getRun

Get metadata for a specific function run.

```typescript
NotteFunction.getRun(functionRunId: string): Promise<GetFunctionRunResponse>;
```

### Parameters

- **`functionRunId`** (`string`, required): ID of a run belonging to this function.

### Returns

```typescript
Promise<GetFunctionRunResponse>
```

The run's current status, logs, and result metadata. This does not wait for completion.

### Raises

* NotteAPIError if the run cannot be retrieved.

### Example

```typescript
const run = await fn.getRun(result.function_run_id);
console.log(run.status, run.logs);
```

### Related types

* [GetFunctionRunResponse](/docs/reference/typescript/types#getfunctionrunresponse)

## getUrl

Get the download URL of the function code, decrypting it when the API
returns an encrypted one (Notte managed functions).

```typescript
NotteFunction.getUrl(options?: FunctionUrlOptions): Promise<string>;
```

### Parameters

- **`options`** (`FunctionUrlOptions`): Optional version and decryption-key override. Default:

```typescript
{}
```

### Returns

```typescript
Promise<string>
```

An HTTP(S) URL for downloading the function source.

### Raises

* InvalidRequestError if an encrypted URL has no usable decryption key.
* NotteError if decryption does not produce an HTTP(S) URL.

### Example

```typescript
const url = await fn.getUrl({ version: 'v1' });
```

### Related types

* [FunctionUrlOptions](/docs/reference/typescript/types#functionurloptions)

## rollback

Roll the function back to a previous version.

```typescript
NotteFunction.rollback(options: FunctionRollbackOptions): Promise<FunctionResponse>;
```

### Parameters

- **`options`** (`FunctionRollbackOptions`, required): Target version and optional code-access restriction, which defaults to true.

### Returns

```typescript
Promise<FunctionResponse>
```

Updated function metadata after rollback.

### Raises

* NotteAPIError if the requested version cannot be restored.

### Example

```typescript
const { versions } = await fn.get();
await fn.rollback({ version: versions[0] });
```

### Related types

* [FunctionResponse](/docs/reference/typescript/types#functionresponse)
* [FunctionRollbackOptions](/docs/reference/typescript/types#functionrollbackoptions)

## run

Run the function on the cloud and wait for its result, streaming logs by
default.

Pass `{ stream: false }` to receive the backend's JSON response without
live logs; execution still blocks until completion. Pass `functionRunId`
to execute a record returned by `createRun()`; otherwise a new run record
is created first. Pass `version` to run a saved
version instead of the latest one. A failed execution throws
`FailedToRunCloudFunctionError` and a rejected one (the function raised an
`ExpectedFunctionError`) its subclass `FunctionRunRejectedError`, unless
`raiseOnFailure` is false; the wait is aborted with `NotteTimeoutError` after `timeoutMs`.

```typescript
NotteFunction.run(variables?: Record<string, unknown>, options?: FunctionRunOptions): Promise<FunctionRunResult>;
```

### Parameters

- **`variables`** (`Record\<string, unknown\>`): JSON-serializable keyword arguments passed to the Python function's `run` entry point. Default:

```typescript
{}
```

- **`options`** (`FunctionRunOptions`): Log streaming, failure handling, runtime, run ID, version, and timeout settings. Default:

```typescript
{}
```

### Returns

```typescript
Promise<FunctionRunResult>
```

The completed execution response. The function's return value is in `result`. Disabling streaming still waits for completion.

### Raises

* FailedToRunCloudFunctionError if execution fails and `raiseOnFailure` is true.
* FunctionRunRejectedError if the run is rejected and `raiseOnFailure` is true.
* NotteTimeoutError if the execution request exceeds `timeoutMs`.
* InvalidRequestError if the run options are invalid.

### Example

```typescript
const result = await fn.run({ url: 'https://example.com' });
console.log(result.result);

const { versions } = await fn.get();
await fn.run({ url: 'https://example.com' }, { version: versions[0] });

await fn.run({ url: 'https://example.com' }, { runtime: 'extended', onLog: line => logger.info(line) });
```

### Related types

* [FunctionRunOptions](/docs/reference/typescript/types#functionrunoptions)
* [FunctionRunResult](/docs/reference/typescript/types#functionrunresult)

## runs

List the runs of this function.

Includes completed runs by default. Set `only_active: true` to retrieve
only in-flight runs. Use the response pagination metadata to request
additional pages.

```typescript
NotteFunction.runs(options?: FunctionRunListOptions): Promise<PaginatedResponseFunctionRunListItemResponse>;
```

### Parameters

- **`options`** (`FunctionRunListOptions`): Pagination and filtering options. `only_active` defaults to false, including completed runs. Default:

```typescript
{}
```

### Returns

```typescript
Promise<PaginatedResponseFunctionRunListItemResponse>
```

One page of run records and pagination metadata; additional pages require another call.

### Raises

* NotteAPIError if the run history cannot be retrieved.

### Example

```typescript
const { items } = await fn.runs({ page_size: 20 });
```

### Related types

* [FunctionRunListOptions](/docs/reference/typescript/types#functionrunlistoptions)
* [PaginatedResponseFunctionRunListItemResponse](/docs/reference/typescript/types#paginatedresponsefunctionrunlistitemresponse)

## setSchedule

Schedule the function to run on a cron expression.

```typescript
NotteFunction.setSchedule(options: FunctionScheduleOptions): Promise<ScheduleResponse>;
```

### Parameters

- **`options`** (`FunctionScheduleOptions`, required): Cron expression and optional variables passed to each scheduled execution.

### Returns

```typescript
Promise<ScheduleResponse>
```

The saved schedule configuration.

### Raises

* NotteAPIError if the schedule cannot be saved.

### Example

```typescript
await fn.setSchedule({ cron: '0 9 * * *', variables: { url: 'https://example.com' } });
```

### Related types

* [FunctionScheduleOptions](/docs/reference/typescript/types#functionscheduleoptions)
* [ScheduleResponse](/docs/reference/typescript/types#scheduleresponse)

## update

Upload a new version of the code.

```typescript
NotteFunction.update(options: FunctionUpdateOptions): Promise<FunctionResponse>;
```

### Parameters

- **`options`** (`FunctionUpdateOptions`, required): Local Python file path, optional version, and code-access settings.

### Returns

```typescript
Promise<FunctionResponse>
```

Updated function metadata, including its latest version.

### Raises

* InvalidRequestError if the path is missing or does not end in `.py`.
* NotteAPIError if the upload is rejected.

### Example

```typescript
const updated = await fn.update({ path: './scraper.py' });
console.log(updated.latest_version);
```

### Related types

* [FunctionResponse](/docs/reference/typescript/types#functionresponse)
* [FunctionUpdateOptions](/docs/reference/typescript/types#functionupdateoptions)

## updateMetadata

Update the function metadata (name, description, default runtime, ...).

```typescript
NotteFunction.updateMetadata(options: FunctionMetadataUpdateOptions): Promise<FunctionResponse>;
```

### Parameters

- **`options`** (`FunctionMetadataUpdateOptions`, required): Metadata fields to update, such as name, description, or default runtime.

### Returns

```typescript
Promise<FunctionResponse>
```

Updated function metadata.

### Raises

* NotteAPIError if the metadata update is rejected.

### Example

```typescript
await fn.updateMetadata({ name: 'Price monitor', default_runtime: 'extended' });
```

### Related types

* [FunctionMetadataUpdateOptions](/docs/reference/typescript/types#functionmetadataupdateoptions)
* [FunctionResponse](/docs/reference/typescript/types#functionresponse)

## updateRun

Update a run, uploading fields above 1 MiB directly to private storage.

```typescript
NotteFunction.updateRun(functionRunId: string, fields: FunctionRunUpdateRequest): Promise<UpdateFunctionRunResponse>;
```

### Parameters

- **`functionRunId`** (`string`, required): ID of a run belonging to this function.
- **`fields`** (`FunctionRunUpdateRequest`, required): Status and fields to update. Omitted fields remain unchanged.

### Returns

```typescript
Promise<UpdateFunctionRunResponse>
```

Confirmation of the persisted update.

### Raises

* Error if a field exceeds 256 MiB or an upload fails; the update is not finalized.

### Example

```typescript
await fn.updateRun(runId, { status: 'closed', result: { records } });
```

### Related types

* [FunctionRunUpdateRequest](/docs/reference/typescript/types#functionrunupdaterequest)
* [UpdateFunctionRunResponse](/docs/reference/typescript/types#updatefunctionrunresponse)
