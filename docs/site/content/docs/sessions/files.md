---
title: Files
description: Upload files for a session to attach to forms, and download the files the browser saves.
type: guide
reviewed: 2026-12-08
readFirst:
  - sessions
related:
  - reference/python/file-storage
  - reference/typescript/file-storage
  - reference/python/actions
  - cli/files
---

Every session has its own file storage. You upload local files to it so the browser can attach them to forms with the `upload_file` action, and the files the browser saves with the `download_file` action land in it for you to download. Each file belongs to the session that holds it.

| Source | What it holds | How it gets there |
| - | - | - |
| `user_upload` | Files you upload for the session to use | `storage.upload()` |
| `session_download` | Files the session downloads from websites | the `download_file` action |

## Before you begin

Put your API key in `NOTTE_API_KEY`, and install the SDK:

```bash tab=Python
pip install notte-sdk
```

```bash tab=TypeScript
npm install notte-sdk
```

## Upload a file and attach it to a form

Upload the file, open the form, and run `upload_file` with the file input's selector and the uploaded file's name. After the session, download what it saved.

```python tab=Python file=files_quickstart.py
from notte_sdk import NotteClient

client = NotteClient()
with client.Session() as session:
    # Every file belongs to this session
    session.storage.upload("document.pdf")

    session.execute(type="goto", url="https://example.com/upload")
    session.execute(type="upload_file", selector='input[type="file"]', file_path="document.pdf")
    session.execute(type="download_file", selector="a.receipt")

# Download the files the session saved
for file in session.storage.list("session_download").files:
    session.storage.download(file.id, local_dir="./downloads")
```

```typescript tab=TypeScript file=files-quickstart.mts
import { NotteClient } from "notte-sdk";

const client = new NotteClient();
const storage = client.FileStorage();

await client.Session({ storage }).use(async (session) => {
  await storage.upload("document.pdf");

  await session.execute({ type: "goto", url: "https://example.com/upload" });
  await session.execute({ type: "upload_file", selector: 'input[type="file"]', file_path: "document.pdf" });
  await session.execute({ type: "download_file", selector: "a.receipt" });

  for (const file of (await storage.list({ source: "session_download" })).files) {
    await storage.download(file.id, "./downloads");
  }
});
```

```bash tab=cURL
curl -X POST "https://api.notte.cc/sessions/$SESSION_ID/files" \
  -H "Authorization: Bearer $NOTTE_API_KEY" \
  -F "file=@document.pdf"
```

In TypeScript, create the storage unbound with `client.FileStorage()` and pass it as `storage` to `client.Session()`: the session binds it when it starts. To work with the files of an existing session, pass its ID: `client.FileStorage(sessionId)`.

> [!NOTE]
> Each file can be up to **1 GiB**, with up to **10 GiB** stored per session. For larger files, contact [support@notte.cc](mailto:support@notte.cc).

## Rename a file on upload

Pass a second argument to store the file under another name. Then list the uploads.

```python tab=Python
from datetime import datetime

from notte_sdk import NotteClient

client = NotteClient()
timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")

with client.Session() as session:
    session.storage.upload("report.pdf", upload_file_name=f"report_{timestamp}.pdf")
    print(session.storage.list(source="user_upload").files)
```

```typescript tab=TypeScript
import { NotteClient } from "notte-sdk";

const client = new NotteClient();
const now = new Date();
const pad = (n: number) => String(n).padStart(2, "0");
const timestamp = `${now.getFullYear()}${pad(now.getMonth() + 1)}${pad(now.getDate())}_${pad(now.getHours())}${pad(now.getMinutes())}${pad(now.getSeconds())}`;

const storage = client.FileStorage();
await client.Session({ storage }).use(async () => {
  await storage.upload("report.pdf", `report_${timestamp}.pdf`);
  console.log((await storage.list({ source: "user_upload" })).files);
});
```

A descriptive name, such as one with a timestamp, makes the file easy to find later.

## Attach a file from a URL

In a cloud session, pass a public HTTP(S) URL, including a signed URL, as `file_path` to the `upload_file` action, with the upload element's selector or observed ID. Notte downloads the file and attaches it without leaving the form, and without a separate `storage.upload()` call.

```python tab=Python file=url_upload.py
from notte_sdk import NotteClient

client = NotteClient()

with client.Session() as session:
    session.execute(type="goto", url="https://test-resources-lovat.vercel.app/upload_fixture.html")
    session.execute(
        type="upload_file",
        selector='input[type="file"]',
        file_path="https://test-resources-lovat.vercel.app/text1.txt",
    )
```

```typescript tab=TypeScript file=url-upload.mts
import { NotteClient } from "notte-sdk";

const client = new NotteClient();

await client.Session().use(async (session) => {
  await session.execute({ type: "goto", url: "https://test-resources-lovat.vercel.app/upload_fixture.html" });
  await session.execute({
    type: "upload_file",
    selector: 'input[type="file"]',
    file_path: "https://test-resources-lovat.vercel.app/text1.txt",
  });
});
```

The download runs on Notte's servers. It does not use the browser's cookies, proxy settings or custom authentication headers. The URL must resolve to a public address, including after redirects. Files fetched this way are temporary: Notte removes them when the session is cleaned up, and they are not added to the session's file list. `storage.upload()` itself only accepts local files.

## Download files the browser saved

Run `download_file` on the link, then list the session's downloads and save them locally. The files stay available after the session stops.

```python tab=Python file=download_files.py
from notte_sdk import NotteClient

client = NotteClient()
with client.Session() as session:
    session.execute(type="goto", url="https://example.com/account")
    session.execute(type="download_file", selector="a.invoice")

files = session.storage.list("session_download").files
if not files:
    print("No files were downloaded")
for file in files:
    session.storage.download(file.id, local_dir="./invoices")
```

```typescript tab=TypeScript file=download-files.mts
import { NotteClient } from "notte-sdk";

const client = new NotteClient();
const storage = client.FileStorage();

await client.Session({ storage }).use(async (session) => {
  await session.execute({ type: "goto", url: "https://example.com/account" });
  await session.execute({ type: "download_file", selector: "a.invoice" });
});

const { files } = await storage.list({ source: "session_download" });
if (files.length === 0) console.log("No files were downloaded");
for (const file of files) await storage.download(file.id, "./invoices");
```

```bash tab=cURL
# List the session's files
curl "https://api.notte.cc/sessions/$SESSION_ID/files" \
  -H "Authorization: Bearer $NOTTE_API_KEY"

# Get a download link for one file (valid for 5 minutes)
curl "https://api.notte.cc/sessions/$SESSION_ID/files/$FILE_ID" \
  -H "Authorization: Bearer $NOTTE_API_KEY"
```

`download()` does not overwrite an existing local file. Pass `force=True` (Python) or `{ force: true }` (TypeScript) to replace it. To read the files of a session later, bind storage to its ID:

```python tab=Python
from notte_sdk import NotteClient

client = NotteClient()
storage = client.FileStorage("<session-id>")
storage.download("<file-id>", local_dir="./downloads", force=True)
```

```typescript tab=TypeScript
import { NotteClient } from "notte-sdk";

const client = new NotteClient();
const storage = client.FileStorage("<session-id>");
await storage.download("<file-id>", "./downloads", { force: true });
```

In TypeScript, `downloadBlob()` returns a file's bytes in memory and `stream()` returns a readable stream, without writing to disk.

## Storage methods

| Python method | What it does |
| - | - |
| `upload(file_path, upload_file_name=None)` | Uploads a local file. `upload_file_name` stores it under another name. |
| `list(source=None, limit=100, offset=0)` | Lists the session's files, optionally only `"user_upload"` or `"session_download"`. Page with `limit` and `offset` (100 per page by default). |
| `download(file_id, local_dir=".", force=False)` | Saves a file to `local_dir`. `file_id` is `SessionFile.id`, from `upload()` or `list()`. `force` overwrites an existing local file. |
| `delete(file_id)` | Deletes a file from storage. |
| `list_uploaded_files()` | Lists the files you uploaded. |
| `list_downloaded_files()` | Lists the files the session downloaded. |

The TypeScript `RemoteFileStorage` has `upload`, `list`, `download`, `downloadBlob`, `stream`, `metadata` and `delete`. See the [Python](/docs/reference/python/file-storage) and [TypeScript](/docs/reference/typescript/file-storage) references.

Common file types work: documents (PDF, DOCX, XLSX, TXT, CSV), images (PNG, JPG, JPEG, GIF, WEBP), archives (ZIP, RAR, TAR, GZ), media (MP4, MP3) and data (JSON, XML).

## Check that it worked

`storage.list()` shows the uploaded file under `user_upload` and the saved file under `session_download`, and `download()` writes it to the local folder.

## Troubleshooting

### `list("session_download")` is empty

The click did not start a download, for example because the link opens the file in a tab. Check the selector, and read the session's [recording](/docs/observability/recordings) to see what happened.

### `FileExistsError` on download

A file with the same name is already in the local folder. Pass `force=True`, or download to another folder.

### A URL upload fails

The URL needs cookies or authentication headers, or does not resolve to a public address. Download the file yourself, then use `storage.upload()`.

### The upload is rejected as too large

A file can be up to 1 GiB and a session can store up to 10 GiB. Contact [support@notte.cc](mailto:support@notte.cc) for larger files.
