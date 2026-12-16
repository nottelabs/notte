# downloadBlob

Download a file's bytes as a `Blob` without touching the local filesystem.

```typescript
RemoteFileStorage.downloadBlob(fileId: string): Promise<Blob>;
```

## Parameters
- **`fileId`** (`string`, required)

## Returns

```typescript
Promise<Blob>
```
