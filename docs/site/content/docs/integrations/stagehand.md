---
title: Stagehand
description: Use Stagehand 4.2.1 with a Notte cloud browser to act on pages, extract structured data and observe actions, in Python or TypeScript.
type: guide
reviewed: 2026-12-08
readFirst:
  - control/cdp
related:
  - control/cdp
  - integrations/browser-use
  - observability/live-view
---

[Stagehand](https://github.com/browserbase/stagehand) is a browser automation library that lets a model act on pages, extract structured data and list the actions a page offers. It connects to a browser over CDP, so you can hand it a Notte session's `cdp_url()` and run it on a Notte cloud browser. You use your own model provider key. You do not need a Browserbase account.

## Before you begin

You need:

- A Notte API key in `NOTTE_API_KEY`, from the [API keys page](https://console.notte.cc/apikeys).
- An Anthropic API key in `ANTHROPIC_API_KEY`, for the model Stagehand uses.
- Python 3.11 or later, or Node.js 22.18 or later.

Install the Notte SDK and exactly Stagehand 4.2.1:

```bash tab=Python
pip install notte-sdk stagehand==4.2.1
```

```bash tab=TypeScript
npm install notte-sdk @browserbasehq/stagehand@4.2.1 zod
```

> [!WARNING]
> Stagehand 4.3.0 and 4.4.0 fail to connect with `StagehandRuntimeIncompatibleError`. Pin 4.2.1.

## Connect and extract

Pass the session's CDP URL to Stagehand's `local_browser.connect()`. This program opens a page and extracts its heading into a typed schema. Both versions close Stagehand and the browser connection before the Notte session stops.

```python tab=Python file=notte_stagehand.py
import asyncio
import os

from notte_sdk import NotteClient
from pydantic import BaseModel
from stagehand import Stagehand, local_browser


class Heading(BaseModel):
    heading: str


async def main() -> dict[str, str]:
    with NotteClient().Session() as session:
        browser = await local_browser.connect(cdp_url=session.cdp_url())
        try:
            stagehand = await Stagehand.create(
                browser=browser,
                model="anthropic/claude-sonnet-4-6",
                model_api_key=os.environ["ANTHROPIC_API_KEY"],
            )
            try:
                page = await browser.context.new_page()
                await page.goto("https://example.com")
                result = await stagehand.extract("Extract the main heading", Heading, page=page)
                print(result.data.heading)
                return {"heading": result.data.heading, "session_id": session.session_id}
            finally:
                await stagehand.close()
        finally:
            await browser.close()


result = asyncio.run(main())
```

```typescript tab=TypeScript file=notte_stagehand.ts
import { NotteClient } from 'notte-sdk';
import { localBrowser, Stagehand } from '@browserbasehq/stagehand';
import { z } from 'zod';

export const result = await new NotteClient().Session().use(async (session) => {
  const browser = await localBrowser.connect({ cdpUrl: await session.cdpUrl() });
  try {
    const stagehand = await Stagehand.create({
      browser,
      model: {
        modelName: 'anthropic/claude-sonnet-4-6',
        apiKey: process.env.ANTHROPIC_API_KEY!,
      },
    });
    try {
      const page = await browser.context.newPage();
      await page.goto('https://example.com');
      const result = await stagehand.extract(
        'Extract the main heading', z.object({ heading: z.string() }), { page },
      );
      console.log(result.data.heading);
      return { heading: result.data.heading, session_id: session.getId()! };
    } finally {
      await stagehand.close();
    }
  } finally {
    await browser.close();
  }
});
```

You can also call `stagehand.act()` and `stagehand.observe()` on the connected browser. Browserbase-managed services and experimental callback batches are not supported.

## Check that it worked

Both programs print `Example Domain`, the page's heading. In [Sessions](https://console.notte.cc/sessions) in the Notte Console, the run shows as a closed session with its recording.

## Troubleshooting

### `StagehandRuntimeIncompatibleError` at connect

The error says `Protocol major mismatch: client 3.x, server 2.1.1`. You installed Stagehand 4.3.0, 4.4.0 or another release newer than 4.2.1. Pin the package back to 4.2.1.
