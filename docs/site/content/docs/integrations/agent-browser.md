---
title: Vercel agent-browser
description: Run Vercel agent-browser CLI commands on a Notte cloud browser by passing the session's CDP URL.
type: guide
reviewed: 2026-12-08
readFirst:
  - control/cdp
related:
  - control/cdp
  - sessions/lifecycle
  - integrations/selenium
---

[agent-browser](https://agent-browser.dev/) is Vercel's browser automation CLI. It connects to a browser over CDP, so you can point it at a Notte session and use its commands to navigate, inspect pages and interact with elements, while the browser runs on Notte.

## Before you begin

You need:

- A Notte API key in `NOTTE_API_KEY`, from the [API keys page](https://console.notte.cc/apikeys).
- Node.js 24 or later, for the CLI. Install it with `npm install -g agent-browser@0.39.1`.
- For Python, Python 3.11 or later. For TypeScript, a project with `"type": "module"` in `package.json`.

Install the Notte SDK:

```bash tab=Python
pip install notte-sdk
```

```bash tab=TypeScript
npm install notte-sdk
```

## Connect and read a page

The program starts a Notte session and runs agent-browser with `AGENT_BROWSER_CDP` set to the session's CDP URL. Each run uses its own CLI session name, `notte-<session_id>`. It passes only a short list of environment variables to the CLI, and replaces CLI errors with a generic message, because they can include the authenticated CDP URL.

Save it as `notte_agent_browser.py` and run `python notte_agent_browser.py`, or save it as `notte_agent_browser.ts` and run `node --experimental-strip-types notte_agent_browser.ts`.

```python tab=Python file=notte_agent_browser.py
import json
import os
import subprocess
from typing import Any

from notte_sdk import NotteClient

client = NotteClient()
with client.Session() as session:
    command = ["agent-browser", "--session", f"notte-{session.session_id}", "--json"]
    names = (
        "PATH",
        "HOME",
        "TMPDIR",
        "TEMP",
        "TMP",
        "SystemRoot",
        "WINDIR",
        "PATHEXT",
        "USERPROFILE",
        "XDG_RUNTIME_DIR",
    )
    environment = {name: os.environ[name] for name in names if name in os.environ}
    environment["AGENT_BROWSER_CDP"] = session.cdp_url()

    def browser(*args: str) -> dict[str, Any]:
        try:
            completed = subprocess.run(
                command + list(args), env=environment, capture_output=True, text=True, timeout=120, check=False
            )
            response = json.loads(completed.stdout)
            if (
                completed.returncode
                or not isinstance(response, dict)
                or response.get("success") is not True
                or not isinstance(response.get("data"), dict)
            ):
                raise RuntimeError("agent-browser command failed")
            return response["data"]
        except (OSError, subprocess.SubprocessError, ValueError, TypeError, KeyError):
            raise RuntimeError("agent-browser command failed") from None

    failed = False
    try:
        _ = browser("open", "https://example.com")
        title = browser("get", "title")["title"]
        if not isinstance(title, str):
            raise RuntimeError("The title was not returned")
        print(title)
        result = {"title": title, "session_id": session.session_id}
    except BaseException:
        failed = True
        raise
    finally:
        try:
            _ = browser("close")
        except Exception:
            if not failed:
                raise
```

```typescript tab=TypeScript file=notte_agent_browser.ts
import { execFile } from 'node:child_process';
import { promisify } from 'node:util';
import { NotteClient } from 'notte-sdk';

const execute = promisify(execFile);

const client = new NotteClient();
export const result = await client.Session().use(async (session) => {
  const command = ['--session', `notte-${session.getId()!}`, '--json'];
  const names = ['PATH', 'HOME', 'TMPDIR', 'TEMP', 'TMP', 'SystemRoot', 'WINDIR', 'PATHEXT', 'USERPROFILE', 'XDG_RUNTIME_DIR'];
  const env = Object.fromEntries(names.map(name => [name, process.env[name]]));
  env.AGENT_BROWSER_CDP = await session.cdpUrl();
  async function browser(...args: string[]): Promise<Record<string, unknown>> {
    try {
      const { stdout } = await execute('agent-browser', [...command, ...args], { env, timeout: 120_000 });
      const response = JSON.parse(stdout);
      if (!response?.success || typeof response.data !== 'object' || response.data === null) throw new Error('Unsuccessful CLI command');
      return response.data;
    } catch {
      // CLI errors can include the authenticated CDP URL.
      throw new Error('agent-browser command failed');
    }
  }
  let failed = false;
  try {
    await browser('open', 'https://example.com');
    const { title } = await browser('get', 'title');
    if (typeof title !== 'string') throw new Error('The title was not returned');
    console.log(title);
    return { title, session_id: session.getId()! };
  } catch (error) {
    failed = true;
    throw error;
  } finally {
    try { await browser('close'); }
    catch (error) { if (!failed) throw error; }
  }
});
```

The CLI disconnects in `finally`, and the outer session scope stops the Notte browser.

## Interact with elements

Run `snapshot -i` to list the page's interactive elements with references such as `@e1`. Then run `click @e1` or `fill @e1 value`. Take a new snapshot after the page changes. [agent-browser commands](https://agent-browser.dev/commands) lists every command, and [Session lifecycle](/docs/sessions/lifecycle) explains how long the Notte browser stays up.

## Check that it worked

Both programs print `Example Domain`. In [Sessions](https://console.notte.cc/sessions) in the Notte Console, the run shows as a closed session.
