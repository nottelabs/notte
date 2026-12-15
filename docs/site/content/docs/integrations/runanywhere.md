---
title: RunAnywhere
description: Run act() and structured extraction in local Notte sessions on open models served by RunAnywhere Wally Cloud.
type: guide
reviewed: 2026-12-08
readFirst:
  - control/ai-actions
related:
  - control/ai-actions
  - data/fetch
  - integrations
---

[RunAnywhere](https://www.runanywhere.ai) serves open models, such as DeepSeek, GLM, Kimi and MiniMax, through Wally Cloud, an [OpenAI-compatible API](https://docs.runanywhere.ai/wally-cloud/api). Point the open-source Notte framework at it to run [`act()`](/docs/control/ai-actions) and [structured extraction](/docs/data/fetch) on those models, with no OpenRouter key.

This applies to local sessions (`notte.Session()`) only. Cloud sessions use the platform's server-side model settings.

## Before you begin

You need:

- Python 3.11 or later and a Wally Cloud key (`sk-runa-...`), from the [RunAnywhere console](https://console.runanywhere.ai).
- The `notte` package with its LLM extra, and Chromium for local sessions:

```bash
pip install "notte[llm]"
patchright install --with-deps chromium
```

> [!NOTE]
> `session.act()` and `session.check()` need notte 1.10.2 or later. With earlier versions, these settings apply only to structured extraction.

## Point Notte at RunAnywhere

Set the endpoint, your key and a model:

```bash
export NOTTE_LLM_BASE_URL=https://inference.runanywhere.ai/v1
export NOTTE_LLM_API_KEY=sk-runa-...
export NOTTE_LLM_MODEL=deepseek-v4.1-flash-fast
```

With no `TYPESAFE_API_KEY` or `OPENROUTER_API_KEY` set, `act()` uses this endpoint both to decide each step and to write the text it types. If one of those keys is set, also set `NOTTE_ACT_DECIDER=llm` to keep `act()` on RunAnywhere.

## Run actions and extraction

This program searches Wikipedia, opens an article, checks that it is the right page, and extracts two fields, all with the RunAnywhere model.

```python file=runanywhere.py
from pydantic import BaseModel

import notte

# needs `pip install "notte[llm]"` and the NOTTE_LLM_* variables pointing at RunAnywhere


class Article(BaseModel):
    title: str
    born: str


with notte.Session() as session:
    _ = session.execute(type="goto", url="https://en.wikipedia.org/wiki/Main_Page")

    # act() decides each step and writes field values with the RunAnywhere model
    result = session.act("type Ada Lovelace in the search box")
    result = session.act("open the Ada Lovelace article")
    # a successful step is not proof of the destination: ask about the page itself
    if not result.success or session.check("Is this the Ada Lovelace article?") < 0.5:
        raise RuntimeError("the Ada Lovelace article did not open")

    # structured extraction uses the same endpoint
    article = session.scrape(instructions="Extract the article title and birth date", response_format=Article)
    print(article)
```

## Choose a model

List the models your key can call:

```bash
curl https://inference.runanywhere.ai/v1/models -H "Authorization: Bearer $NOTTE_LLM_API_KEY"
```

Use the `id` of a model whose `mode` is `chat`. The example above was tested with `deepseek-v4.1-flash-fast`, `deepseek-v4-flash-0731` and `glm-5.3-flash`.

To use different models in `act()`, set `NOTTE_ACT_MODEL` for decisions and `NOTTE_ACT_TEXT_MODEL` for typed text. The text model defaults to the decision model, which defaults to `NOTTE_LLM_MODEL`.

`NOTTE_ACT_REASONING` applies only to OpenRouter. On RunAnywhere, each model thinks at its own default level, which `/v1/models` reports under `reasoning`. Models that think by default take longer per step.

## Check that it worked

The program prints an `Article` with the title `Ada Lovelace` and her birth date. If the article did not open, it raises `RuntimeError`.
