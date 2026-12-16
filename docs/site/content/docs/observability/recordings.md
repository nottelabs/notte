---
title: Recordings
description: Download the video replay of a session after it ends, get it by session ID, and keep replays of failed runs for debugging.
type: guide
reviewed: 2026-12-08
readFirst:
  - sessions/lifecycle
related:
  - observability/live-view
  - sessions/lifecycle
  - reference/api/sessions
  - troubleshooting
---

Notte records every session by default. After the session ends, you get a video replay as an MP4 file or an HLS playlist, so you can see exactly what the browser showed. Use recordings to debug failed runs, review what an agent did, or keep evidence of a completed task. To watch a session while it runs, use the [live view](/docs/observability/live-view).

## Before you begin

Put your Notte API key in the `NOTTE_API_KEY` environment variable, then install the SDK.

```bash tab=Python
pip install notte-sdk
```

```bash tab=TypeScript
npm install notte-sdk
```

Recording is on by default (`record_session=True`). A session started with `record_session=False` never has a replay. Live view still works for it.

## Download a session's replay

The replay is ready after the session closes. `replay()` waits for it, then returns presigned URLs. This program runs a short session, then saves its video to a file.

```python tab=Python file=download_replay.py
from notte_sdk import NotteClient

client = NotteClient()

with client.Session() as session:
    session.execute(type="goto", url="https://example.com")
    session.execute(type="wait", time_ms=2000)

# The session object still works after the with block
replay = session.replay()
replay.download("session.mp4")
print(replay.mp4_url, replay.expires_at)
```

```typescript tab=TypeScript file=download_replay.ts
import { NotteClient } from "notte-sdk";

const client = new NotteClient();
const session = client.Session();

await session.use(async (s) => {
  await s.execute({ type: "goto", url: "https://example.com" });
  await s.execute({ type: "wait", time_ms: 2000 });
});

// use() stopped the session; the replay is finalized now
const replay = await session.replay();
console.log(replay.mp4_url, replay.expires_at);
const file = await session.downloadReplay("session.mp4");
console.log(`Saved to ${file}`);
```

The response has these fields:

- `mp4_url`: a presigned URL for the MP4 file.
- `playlist_content`: an HLS playlist with presigned segment URLs, for any HLS player.
- `expires_at`: when the presigned URLs stop working.

The recording starts when the session is created, so the video also covers the time before your first action.

## Get a replay by session ID

You only need the session ID. Use this from a different process, or for a session that a [function](/docs/functions) or another service started.

```python tab=Python file=replay_by_id.py
import os

from notte_sdk import NotteClient

client = NotteClient()

replay = client.sessions.replay(os.environ["SESSION_ID"])
replay.download("replay.mp4")
```

```typescript tab=TypeScript file=replay_by_id.ts
import { NotteClient } from "notte-sdk";

const client = new NotteClient();

const replay = await client.sessions.replay(process.env.SESSION_ID!);
console.log(replay.mp4_url);
```

In Python, `client.sessions.replay()` waits for the replay to be ready, for up to 240 seconds by default (`timeout`). Pass `wait=False` to fail at once instead. The TypeScript `client.sessions.replay()` makes one request, and answers 404 while the replay is still processing. Over HTTP, call `GET /sessions/{session_id}/replay` (see [Sessions API](/docs/reference/api/sessions#get-the-session-replay)).

## Save the replay of a failed run

Keep the session ID, and fetch the replay only when something goes wrong.

```python tab=Python file=replay_on_failure.py
from notte_sdk import NotteClient

client = NotteClient()
session_id = None

try:
    with client.Session() as session:
        session_id = session.session_id
        session.execute(type="goto", url="https://example.com")
        session.execute(type="click", selector="button.sometimes-missing")
except Exception as error:
    print(f"Automation failed: {error}")
    if session_id:
        client.sessions.replay(session_id).download(f"failed_{session_id}.mp4")
```

```typescript tab=TypeScript file=replay_on_failure.ts
import { NotteClient } from "notte-sdk";

const client = new NotteClient();
const session = client.Session();

try {
  await session.use(async (s) => {
    await s.execute({ type: "goto", url: "https://example.com" });
    await s.execute({ type: "click", selector: "button.sometimes-missing" });
  });
} catch (error) {
  console.error("Automation failed:", error);
  const id = session.getId();
  if (id) await session.downloadReplay(`failed_${id}.mp4`);
}
```

## Name and clean up local recordings

Name downloaded files after the run, for example with the session ID and a timestamp, and delete old ones you no longer need. The replay itself stays stored on Notte's servers; this only manages your local copies.

```python file=name_and_cleanup.py
import time
from datetime import datetime
from pathlib import Path

from notte_sdk import NotteClient

client = NotteClient()

with client.Session() as session:
    session.execute(type="goto", url="https://example.com")

Path("recordings").mkdir(exist_ok=True)
timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
session.replay().download(f"recordings/login_test_{session.session_id}_{timestamp}.mp4")


def cleanup_old_recordings(directory: str, days: int = 7) -> None:
    cutoff = time.time() - days * 86400
    for recording in Path(directory).glob("*.mp4"):
        if recording.stat().st_mtime < cutoff:
            recording.unlink()
            print(f"Deleted: {recording}")


cleanup_old_recordings("recordings/", days=7)
```

## What a recording contains

A recording shows what the browser displayed: page loads, clicks, typing, scrolling and content that changes on the page, at real-time speed. It does not contain audio, network request details or console logs. For network traffic, use `GET /sessions/{session_id}/network/logs` or a [CDP client](/docs/control/cdp#listen-to-browser-events), and for console output, your own logging. Recordings are stored on Notte's servers after the session ends. To see each action and its result, list the session's [steps](/docs/reference/api/sessions#list-session-steps).

## Check that it worked

The program prints an `mp4_url` and writes `session.mp4`. Open the file in a video player and you see the session's browser. You can also open the session in the [Notte Console](https://console.notte.cc) to watch its replay.

## Troubleshooting

### `replay()` times out

The replay was not ready within the wait time. Long sessions take longer to process, so call `replay()` again or raise `timeout` (Python) or `timeoutMs` (TypeScript).

### `replay()` says the session is still active

Recordings are finalized only after the session closes. Stop the session first, or call `replay()` after the `with` block or the `use()` callback.

### The presigned URL returns 403

Presigned URLs expire one hour after they are issued. Check `expires_at` and call `replay()` again to get fresh URLs.

### There is no replay for a session

The session started with `record_session=False`, which turns off saved replays for good. The API answers with a `replay_status` such as `disabled`, `failed` or `unavailable`.
