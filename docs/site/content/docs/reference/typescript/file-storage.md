---
title: "File storage"
description: "Upload and download session files from TypeScript."
type: reference
reviewed: 2026-12-08
related:
  - reference/typescript
  - reference/api
  - get-started/code
---
File storage bound to a session. Create it unbound and pass it to `client.Session({ storage })`
so the session binds it on start, or bind it yourself with a session ID.

```typescript
const storage = client.FileStorage(sessionId);
const uploaded = await storage.upload('./resume.pdf');
const localPath = await storage.download(uploaded.id, './downloads');
const blob = await storage.downloadBlob(uploaded.id);
```

`download()` saves to disk; `downloadBlob()` returns bytes in memory, and
`stream()` returns a readable stream. For lower-level session file access,
see [NotteClient.Files](/docs/reference/typescript#available-tooling).

## Create RemoteFileStorage

Use [NotteClient.FileStorage](/docs/reference/typescript#available-tooling) to create this object from your configured client.

```typescript
client.FileStorage(sessionId?: string): RemoteFileStorage;
```

- **`sessionId`** (`string`)

## Usage

* [download](/docs/reference/typescript/file-storage#download): Download a file to `<localDir>/<filename>` and return the local path. The file is written atomically (temporary file + rename). Rejects with `FileExistsError` when the destination exists unless `force` is set.
* [downloadBlob](/docs/reference/typescript/file-storage#downloadblob): Download a file's bytes as a `Blob` without touching the local filesystem.
* [upload](/docs/reference/typescript/file-storage#upload): Upload a file to the session. A string is read as a local path and its basename becomes the uploaded filename unless `uploadFileName` is set.
* [list](/docs/reference/typescript/file-storage#list): List the session's files.
* [metadata](/docs/reference/typescript/file-storage#metadata): Metadata of a file by ID. Rejects with `FileNotFoundError` when unknown.
* [stream](/docs/reference/typescript/file-storage#stream): Stream a file's bytes without buffering the whole file in memory.
* [delete](/docs/reference/typescript/file-storage#delete): Delete a session file.

**Direct constructor reference**
>
> ```typescript
> new RemoteFileStorage(client: NotteClient, sessionId?: string): RemoteFileStorage;
> ```
>
> **client** `NotteClient` *required*
>
> **sessionId** `string`

**Properties**
>
> ### sessionId
>
> ```typescript
> sessionId: string
> ```
>
> ID of the bound session. Throws `InvalidRequestError` while the storage is unbound.
>
> ### isBound
>
> ```typescript
> isBound: boolean
> ```
>
> Whether the storage has been bound to a session yet.

## delete

Delete a session file.

```typescript
RemoteFileStorage.delete(fileId: string): Promise<void>;
```

### Parameters

- **`fileId`** (`string`, required): ID of the session file to delete.

### Returns

```typescript
Promise<void>
```

Resolves when deletion succeeds.

### Raises

* NotteAPIError if the storage API request fails.
* InvalidRequestError if storage has not been bound to a session.

## download

Download a file to `<localDir>/<filename>` and return the local path. The
file is written atomically (temporary file + rename). Rejects with
`FileExistsError` when the destination exists unless `force` is set.

```typescript
RemoteFileStorage.download(fileId: string, localDir?: string, options?: FileDownloadOptions): Promise<string>;
```

### Parameters

- **`fileId`** (`string`, required): ID of the file to download.
- **`localDir`** (`string`): Destination directory, created if needed. Defaults to the current directory. Default:

```typescript
'.'
```

- **`options`** (`FileDownloadOptions`): Set `force` to overwrite an existing destination; defaults to false. Default:

```typescript
{}
```

### Returns

```typescript
Promise<string>
```

The local file path after the download has been written successfully.

### Raises

* NotteAPIError if the storage API request fails.
* InvalidRequestError if storage has not been bound to a session.
* FileExistsError if the destination exists and `force` is false. Filesystem errors also propagate.

### Example

```typescript
const path = await storage.download(fileId, './downloads', { force: true });
```

### Related types

* [FileDownloadOptions](/docs/reference/typescript/types#filedownloadoptions)

## downloadBlob

Download a file's bytes as a `Blob` without touching the local filesystem.

```typescript
RemoteFileStorage.downloadBlob(fileId: string): Promise<Blob>;
```

### Parameters
- **`fileId`** (`string`, required)

### Returns

```typescript
Promise<Blob>
```

## list

List the session's files.

```typescript
RemoteFileStorage.list(options?: FileListOptions): Promise<SessionFilesPage>;
```

### Parameters

- **`options`** (`FileListOptions`): Optional source filter and pagination. Defaults to all sources, limit 100, and offset 0. Default:

```typescript
{}
```

### Returns

```typescript
Promise<SessionFilesPage>
```

One page of non-expired files and the total count; pagination is not automatic.

### Raises

* NotteAPIError if the storage API request fails.
* InvalidRequestError if storage has not been bound to a session.

### Example

```typescript
const downloads = await storage.list({ source: 'session_download', limit: 1000 });
```

### Related types

* [FileListOptions](/docs/reference/typescript/types#filelistoptions)
* [SessionFilesPage](/docs/reference/typescript/types#sessionfilespage)

## metadata

Metadata of a file by ID. Rejects with `FileNotFoundError` when unknown.

```typescript
RemoteFileStorage.metadata(fileId: string): Promise<SessionFile>;
```

### Parameters

- **`fileId`** (`string`, required): ID of a file belonging to this session.

### Returns

```typescript
Promise<SessionFile>
```

The matching file's metadata.

### Raises

* NotteAPIError if the storage API request fails.
* FileNotFoundError if the file ID is unknown or expired.
* InvalidRequestError if storage has not been bound to a session.

### Related types

* [SessionFile](/docs/reference/typescript/types#sessionfile)

## stream

Stream a file's bytes without buffering the whole file in memory.

```typescript
RemoteFileStorage.stream(fileId: string): Promise<ReadableStream<Uint8Array>>;
```

### Parameters

- **`fileId`** (`string`, required)

### Returns

```typescript
Promise<ReadableStream<Uint8Array>>
```

## upload

Upload a file to the session. A string is read as a local path and its
basename becomes the uploaded filename unless `uploadFileName` is set.

```typescript
RemoteFileStorage.upload(file: UploadableFile, uploadFileName?: string): Promise<SessionFile>;
```

### Parameters

- **`file`** (`UploadableFile`, required): Local file path, Blob, File, or buffer to upload.
- **`uploadFileName`** (`string`): Optional stored filename. Local paths default to their basename; File objects keep their name.

### Returns

```typescript
Promise<SessionFile>
```

Metadata for the uploaded file, including its ID, name, and size.

### Raises

* NotteAPIError if the storage API request fails.
* InvalidRequestError if storage has not been bound to a session.
* InvalidRequestError if a supplied local path is not a file.

### Example

```typescript
await storage.upload('./data/resume.pdf');
await storage.upload(Buffer.from('hello'), 'hello.txt');
```

### Related types

* [SessionFile](/docs/reference/typescript/types#sessionfile)
* [UploadableFile](/docs/reference/typescript/types#uploadablefile)
