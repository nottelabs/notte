---
title: Fetch a page
description: Get a page as markdown, or extract structured data from it with an LLM, in one call or inside a session.
type: guide
reviewed: 2026-12-08
readFirst:
  - data
related:
  - data/search
  - data/raw-fetch
  - logins/vaults
  - functions
---

Fetch returns a web page's content as markdown, or extracts structured data from it with an LLM. In the SDKs it is `scrape`, and in the [Console](https://console.notte.cc) it is **Fetch**. Use `client.scrape(url)` for a one-off page, and `session.scrape()` when you first need to navigate or sign in. To get raw HTML, markdown or product data without an LLM, use [Raw fetch](/docs/data/raw-fetch).

## Before you begin

Put your API key in `NOTTE_API_KEY`, and install the SDK. The TypeScript examples use `zod` for schemas.

```bash tab=Python
pip install notte-sdk
```

```bash tab=TypeScript
npm install notte-sdk zod
```

## Get a page as markdown

With no `instructions` and no `response_format`, `scrape` returns the page as markdown.

```python tab=Python
from notte_sdk import NotteClient

client = NotteClient()

markdown = client.scrape("https://example.com")
print(markdown)
```

```typescript tab=TypeScript
import { NotteClient } from "notte-sdk";

const client = new NotteClient();

const markdown = await client.scrape("https://example.com");
console.log(markdown);
```

```bash tab=cURL
curl -X POST https://api.notte.cc/scrape \
  -H "Authorization: Bearer $NOTTE_API_KEY" \
  -H "Content-Type: application/json" \
  -d '{"url": "https://example.com"}'
```

## Extract structured data

Pass a schema as `response_format`, a Pydantic model in Python or a zod schema in TypeScript, and `instructions` that say what to extract. An LLM reads the page and fills the fields. Lists and nested objects work too.

```python tab=Python file=hacker_news.py
from notte_sdk import NotteClient
from pydantic import BaseModel


class HackerNewsPost(BaseModel):
    title: str
    url: str
    points: int
    author: str


class HackerNewsFeed(BaseModel):
    posts: list[HackerNewsPost]


client = NotteClient()

result = client.scrape(
    url="https://news.ycombinator.com",
    response_format=HackerNewsFeed,
    instructions="Extract the top 5 posts from the front page",
)

for i, post in enumerate(result.posts, 1):
    print(f"{i}. {post.points} - {post.title}")
```

```typescript tab=TypeScript file=hacker_news.ts
import { z } from "zod";
import { NotteClient } from "notte-sdk";

const HackerNewsPost = z.object({
  title: z.string(),
  url: z.string(),
  points: z.number(),
  author: z.string(),
});

const HackerNewsFeed = z.object({
  posts: z.array(HackerNewsPost),
});

const client = new NotteClient();

const result = await client.scrape("https://news.ycombinator.com", {
  instructions: "Extract the top 5 posts from the front page",
  response_format: HackerNewsFeed,
});

result.posts.forEach((post, index) => {
  console.log(`${index + 1}. ${post.points} - ${post.title}`);
});
```

Without a schema, pass only `instructions`. The result is a dict of what the LLM extracted:

```python tab=Python
from notte_sdk import NotteClient

client = NotteClient()

result = client.scrape(
    "https://example.com/article",
    instructions="Extract the article title, author, and publication date",
)
print(result)
```

```typescript tab=TypeScript
import { NotteClient } from "notte-sdk";

const client = new NotteClient();

const result = await client.scrape("https://example.com/article", {
  instructions: "Extract the article title, author, and publication date",
});
console.log(result);
```

### What `scrape` returns

| You pass | You get |
| - | - |
| Nothing | `str` (markdown) |
| `instructions` | `dict` with the extracted data |
| `response_format` | An instance of your model |

Pass `raise_on_failure=False` to get a `StructuredData` wrapper with `success`, `error` and `data` fields instead.

### Design the schema

- Match the schema to what the page shows. A field the page does not have makes extraction fail or guess.
- Make fields optional when the page may omit them: `discount_price: float | None = None` in Pydantic, `z.number().nullable().optional()` in zod.
- Ask only for the data you need.
- Write specific instructions: "Extract the product name, price in USD, and availability status" works better than "Get product info".

```python file=schema_design.py
from pydantic import BaseModel


class Product(BaseModel):
    product_url: str
    name: str
    price: float | None = None
    description: str | None = None
    image_url: str | None = None


class ProductList(BaseModel):
    products: list[Product]
```

### Choose the extraction model

Extraction runs on the platform's default model. Set `model` to use another one, for example `client.scrape(url, instructions="...", model="anthropic/claude-sonnet-4-5")`.

## Fetch after signing in

When the data is behind a login or several clicks, open a [session](/docs/sessions), navigate, then call `session.scrape()`. This example signs in with credentials from a [vault](/docs/logins/vaults), so the password never appears in code.

```python tab=Python file=authenticated_scrape.py
from notte_core.credentials import EMAIL, PASSWORD
from notte_sdk import NotteClient
from pydantic import BaseModel


class LinkedInConversation(BaseModel):
    recipient: str
    messages: list[str]


client = NotteClient()
vault = client.Vault(vault_id="<your-vault-id>")

with client.Session(vault_id=vault.vault_id) as session:
    # The vault replaces the EMAIL and PASSWORD placeholders with your credentials
    session.execute(type="goto", url="https://www.linkedin.com/login")
    session.execute(type="form_fill", value={"email": EMAIL, "current_password": PASSWORD})
    session.execute(type="click", selector="button[type='submit']")

    session.execute(type="goto", url="https://www.linkedin.com/messaging/")
    conversation = session.scrape(
        instructions="Extract the last 10 messages from my most recent conversation",
        response_format=LinkedInConversation,
    )

print(conversation)
```

```typescript tab=TypeScript file=session_scrape.ts
import { NotteClient } from "notte-sdk";

const client = new NotteClient();

await client.Session().use(async (session) => {
  await session.execute({ type: "goto", url: "https://example.com/login" });
  await session.execute({ type: "fill", selector: "input[name='email']", value: "user@example.com" });
  await session.execute({ type: "fill", selector: "input[name='password']", value: "password" });
  await session.execute({ type: "click", selector: "button[type='submit']" });

  await session.execute({ type: "goto", url: "https://example.com/dashboard" });
  const content = await session.scrape();
  console.log(content);
});
```

## Scope and trim the output

| Option | Default | Effect |
| - | - | - |
| `only_main_content` | `False` | Keep only the main content, without navbars, footers and sidebars |
| `scrape_links` | `True` | Include links in the markdown |
| `use_link_placeholders` | `False` | Replace links and images with placeholders to shrink the output |
| `selector` | none | Only scrape inside this Playwright selector |
| `ignored_tags` | none | HTML tags to ignore |

```python tab=Python
from notte_sdk import NotteClient

client = NotteClient()
url = "https://example.com"

markdown = client.scrape(url, only_main_content=True, scrape_links=False)
markdown = client.scrape(url, use_link_placeholders=True)

with client.Session() as session:
    session.execute(type="goto", url=url)
    content = session.scrape(selector="article.main-content")
```

```typescript tab=TypeScript
import { NotteClient } from "notte-sdk";

const client = new NotteClient();
const url = "https://example.com";

let markdown = await client.scrape(url, { only_main_content: true, scrape_links: false });
markdown = await client.scrape(url, { use_link_placeholders: true });

await client.Session().use(async (session) => {
  await session.execute({ type: "goto", url });
  const content = await session.scrape({ selector: "article.main-content" });
});
```

`client.scrape()` starts a session for you, so it also takes session options such as `solve_captchas`, `proxies`, `profile` and `vault_id`. See [POST /scrape](/docs/reference/api/scrape) for the full list.

## Extract locally with your own LLM

The open-source Python package can run extraction on your machine. Install `notte[llm]` and set `OPENROUTER_API_KEY`. The default model is `google/gemini-3.5-flash-lite` at `https://openrouter.ai/api/v1`. Cloud sessions always use the platform's server-side extraction.

For another OpenAI-compatible endpoint, set `NOTTE_LLM_API_KEY` and use the endpoint's own model ID:

| Provider | `NOTTE_LLM_BASE_URL` | `NOTTE_LLM_MODEL` |
| - | - | - |
| OpenAI | `https://api.openai.com/v1` | `gpt-4o` |
| Gemini | `https://generativelanguage.googleapis.com/v1beta/openai` | `gemini-3.5-flash-lite` |
| Ollama or custom | `http://localhost:11434/v1` | your local model, with `NOTTE_LLM_API_KEY=ollama` for an unauthenticated server |

Ollama is documented but has not been live-tested.

- `NOTTE_LLM_API_KEY` takes precedence over `OPENROUTER_API_KEY`, which is used only at the default OpenRouter URL.
- Custom endpoints need an explicit model, set with `NOTTE_LLM_MODEL` or `LlmExtractor(model=...)`. A model passed to `extract(..., model=...)` applies to that call only.
- `NOTTE_LLM_TEMPERATURE` defaults to `0.0`, `NOTTE_LLM_NB_RETRIES_STRUCTURED_OUTPUT` to `2`, and `NOTTE_LLM_CONTEXT_TOKENS` to `128000`. Document clipping estimates four characters per token.
- Outside OpenRouter, OpenAI reasoning models (o-series, GPT-5 and later) are sent no temperature unless the request sets `reasoning_effort` to `none`.
- The client uses a 60-second HTTP timeout and retries transient errors after 2 and 5 seconds.
- Typed extraction tries strict schemas first, then JSON-object output with the schema in the prompt. If the endpoint also rejects JSON-object mode, the schema stays in the prompt alone.

## Check that it worked

The Hacker News example prints five lines such as `1. 312 - Show HN: ...`. If you get markdown instead of your model, check that you passed `response_format`.

## Troubleshooting

### Extraction fails or returns empty fields

The schema asks for fields the page does not show, or the instructions are vague. Make missing fields optional, and name exactly what to extract. Pass `raise_on_failure=False` to read the `error`.

### The markdown is too long

Set `only_main_content=True`, `use_link_placeholders=True`, or scope the scrape with `selector` inside a session.

### `422` with `scrape_images` or `only_images`

Image scraping was removed. Remove those fields from the request.

### The page shows a login wall

`client.scrape()` opens a fresh browser. Sign in inside a session first, as in [Fetch after signing in](#fetch-after-signing-in), or start from a [profile](/docs/logins/profiles).
