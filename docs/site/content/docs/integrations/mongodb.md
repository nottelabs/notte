---
title: MongoDB
description: Scrape a page in a Notte session and save it as a document in MongoDB, in Python or TypeScript.
type: guide
reviewed: 2026-12-08
readFirst:
  - data/fetch
related:
  - data/fetch
  - sessions/lifecycle
  - integrations
---

The MongoDB drivers store what a Notte session reads. This example scrapes a page through Notte, inserts it as a document into a MongoDB collection, and closes both connections.

## Before you begin

You need:

- A Notte API key in `NOTTE_API_KEY`, from the [API keys page](https://console.notte.cc/apikeys).
- A [MongoDB connection string](https://www.mongodb.com/docs/atlas/driver-connection/) in `MONGODB_URI`, for a local MongoDB server or an existing Atlas deployment.
- Python 3.11 or later, or Node.js 24 or later.

Install the Notte SDK and the MongoDB driver. In TypeScript, also set `"type": "module"` in `package.json`.

```bash tab=Python
pip install notte-sdk pymongo==4.19.0
```

```bash tab=TypeScript
npm install notte-sdk mongodb@7.7.0
```

## Save a page

The program checks the MongoDB connection, opens `https://example.com` in a Notte session with a three-minute limit, scrapes it as Markdown, and inserts one document. If a step fails, the error names the step, the session ID and the MongoDB error code.

```python tab=Python file=notte_mongodb.py
import os
from typing import Any

from notte_sdk import NotteClient
from pymongo import MongoClient
from pymongo.errors import OperationFailure

url = "https://example.com"
uri = os.environ.get("MONGODB_URI")
if not uri:
    raise ValueError("Set MONGODB_URI before running this example")

with NotteClient().Session(max_duration_minutes=3) as session:
    stage = "MongoDB connection"
    try:
        with MongoClient[dict[str, Any]](uri, timeoutMS=10_000, serverSelectionTimeoutMS=10_000) as mongo:
            mongo.admin.command("ping")
            collection = mongo[os.environ.get("MONGODB_DATABASE", "notte")][
                os.environ.get("MONGODB_COLLECTION", "pages")
            ]
            stage = "browser navigation"
            session.execute(type="goto", url=url)
            stage = "browser scrape"
            markdown = session.scrape()
            stage = "MongoDB insert"
            inserted = collection.insert_one({"url": url, "markdown": markdown, "session_id": session.session_id})
            result = {"document_id": str(inserted.inserted_id), "session_id": session.session_id}
            print(result["document_id"])
    except Exception as error:
        code = error.code if isinstance(error, OperationFailure) else None
        raise RuntimeError(
            f"MongoDB export failed (session {session.session_id}, code {code}): {stage}: {type(error).__name__}"
        ) from None
```

```typescript tab=TypeScript file=notte_mongodb.ts
import { MongoClient, MongoServerError } from 'mongodb';
import { NotteClient } from 'notte-sdk';

const url = 'https://example.com';
const uri = process.env.MONGODB_URI;
if (!uri) throw new Error('Set MONGODB_URI before running this example');

export const result = await new NotteClient().Session({ max_duration_minutes: 3 }).use(async (session) => {
  let stage = 'MongoDB connection';
  try {
    const mongo = new MongoClient(uri, { timeoutMS: 10_000, serverSelectionTimeoutMS: 10_000 });
    let documentId: string;
    let cleanupFailed = false;
    try {
      await mongo.connect();
      const collection = mongo.db(process.env.MONGODB_DATABASE || 'notte')
        .collection(process.env.MONGODB_COLLECTION || 'pages');
      stage = 'browser navigation';
      await session.execute({ type: 'goto', url });
      stage = 'browser scrape';
      const markdown = await session.scrape();
      stage = 'MongoDB insert';
      const inserted = await collection.insertOne({ url, markdown, session_id: session.getId()! });
      console.log(inserted.insertedId.toHexString());
      documentId = inserted.insertedId.toHexString();
    } finally {
      try {
        await mongo.close();
      } catch {
        cleanupFailed = true;
      }
    }
    if (cleanupFailed) {
      stage = 'MongoDB cleanup';
      throw new Error('MongoDB disconnect failed');
    }
    return { document_id: documentId, session_id: session.getId()! };
  } catch (error) {
    const code = error instanceof MongoServerError && typeof error.code === 'number' ? error.code : undefined;
    const type = error instanceof Error ? error.name : 'UnknownError';
    throw new Error(`MongoDB export failed (session ${session.getId()!}, code ${code}): ${stage}: ${type}`);
  }
});
```

Run it:

```bash tab=Python
python notte_mongodb.py
```

```bash tab=TypeScript
node --experimental-strip-types notte_mongodb.ts
```

Each document holds the source `url`, the scraped `markdown` and the Notte `session_id`. Set `MONGODB_DATABASE` and `MONGODB_COLLECTION` to choose where it goes. They default to `notte` and `pages`.

## Check that it worked

The program prints the inserted document's ID. Find it in the `pages` collection of the `notte` database, for example in MongoDB Compass or Atlas Data Explorer. See [Fetch](/docs/data/fetch) for other ways to read a page, and [Session lifecycle](/docs/sessions/lifecycle) for timeouts.
