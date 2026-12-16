---
title: Box
description: Capture a page in a Notte browser and store the PNG in Box.
type: guide
reviewed: 2026-12-08
readFirst:
  - sessions/lifecycle
related:
  - integrations
  - sessions/files
  - sessions/lifecycle
---

The [Box example](https://github.com/nottelabs/notte/tree/main/examples/box) saves a browser capture to [Box](https://developer.box.com/). Notte hosts the browser, and the Box API stores the PNG and checks its size and SHA1. You need no local browser. It comes in Python and TypeScript.

## Before you begin

You need:

- Python 3.12 or later, or Node.js 24 or later.
- A Notte API key in `NOTTE_API_KEY`, from the [API keys page](https://console.notte.cc/apikeys).
- A Box access token in `BOX_ACCESS_TOKEN`, from your app in the [Box Developer Console](https://app.box.com/developers/console).
- Optionally, a folder ID in `BOX_FOLDER_ID`. The default, `0`, is the root folder of the authenticated account.

## Save a capture to Box

Clone the [Notte repository](https://github.com/nottelabs/notte) and run the example from `examples/box`:

```bash tab=Python
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python main.py
```

```bash tab=TypeScript
npm ci
npm start
```

The example closes its Notte session before it uploads the file.

[Developer tokens](https://developer.box.com/guides/authentication/tokens/developer-tokens/) expire after 60 minutes and are for testing. For a deployed workflow, use [Box OAuth or server authentication](https://developer.box.com/guides/authentication/).

## Check that it worked

The result contains `box_file_id` and the `session_id` of the stopped browser. The file stays in your Box folder.
