---
title: "File storage"
description: "Upload files to sessions and download the files they produce."
type: reference
reviewed: 2026-12-08
related:
  - reference/python
  - reference/api
  - get-started/code
---
Upload and download files for your automations

File storage allows browser sessions to upload and download files from websites. Storage is persistent and session-scoped so you can retrieve files after the session ends.

```python file=quickstart.py
from notte_sdk import NotteClient

client = NotteClient()
with client.Session() as session:
    # Every file belongs to this session.
    session.storage.upload("document.pdf")

    session.execute(type="goto", url="https://example.com/upload")
    session.execute(type="upload_file", selector='input[type="file"]', file_path="document.pdf")
    session.execute(type="download_file", selector="a.receipt")

# Download the files the session retrieved
for file in session.storage.list("session_download").files:
    session.storage.download(file.id, local_dir="./downloads")
```

## Methods

### upload

```python
upload(file_path: str, upload_file_name: str | None = None) -> bool
```

Upload a local file to storage.

**Parameters:**

* `file_path` - Path to the local file
* `upload_file_name` - Optional custom name for the file in storage

**Returns:** `bool` - Success status

***

### download

```python
download(file_name: str, local_dir: str, force: bool = False) -> bool
```

Download a file from storage to a local directory.

**Parameters:**

* `file_name` - Name of the file in storage
* `local_dir` - Local directory to save the file
* `force` - Overwrite existing file (default: False)

**Returns:** `bool` - Success status

***

### list\_uploaded\_files

```python
list_uploaded_files() -> list[str]
```

List files you've uploaded to storage.

**Returns:** `list[str]` - List of uploaded filenames

***

### list\_downloaded\_files

```python
list_downloaded_files() -> list[str]
```

List files downloaded by browser sessions.

**Returns:** `list[str]` - List of downloaded filenames

## Parameters

- **`session_id`** (`str | None`, default `None`)

## download

No description available

### Parameters

- **`file_id`** (`str`, required)
- **`local_dir`** (`str`, default `.`)
- **`force`** (`bool`, default `False`)

### Returns

`str`

## list_uploaded_files

List uploaded files

### Returns

`list`

## upload

No description available

### Parameters

- **`file_path`** (`str`, required)
- **`upload_file_name`** (`str | None`, default `None`)

### Returns

[`SessionFile`](/docs/reference/python/types#sessionfile)
