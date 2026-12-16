---
title: "Page actions API"
description: "Run actions in a session's page: execute, observe, scrape, act, choose, check and screenshot."
type: reference
reviewed: 2026-12-08
readFirst:
  - reference/api
related:
  - reference/api
  - control/ai-actions
  - control
  - reference/python/actions
---
Run actions in a session's page: execute, observe, scrape, act, choose, check and screenshot. For the base URL, authentication and pagination, see [Conventions and auth](/docs/reference/api). For error codes, see [Errors](/docs/reference/errors).

## Endpoints

| Method | Path | Description |
| - | - | - |
| POST | `/sessions/{session_id}/page/observe` | [Page observe](#page-observe) |
| POST | `/sessions/{session_id}/page/screenshot` | [Page screenshot](#page-screenshot) |
| POST | `/sessions/{session_id}/page/execute` | [Execute page](#execute-page) |
| POST | `/sessions/{session_id}/page/scrape` | [Page scrape](#page-scrape) |
| POST | `/sessions/{session_id}/page/act` | [Page act](#page-act) |
| POST | `/sessions/{session_id}/page/choose` | [Page choose](#page-choose) |
| POST | `/sessions/{session_id}/page/check` | [Check page](#check-page) |
| POST | `/sessions/{session_id}/page/document` | [Read page document](#read-page-document) |
| POST | `/sessions/{session_id}/page/execute/file` | [Execute session file](#execute-session-file) |

## Page observe

`POST /sessions/{session_id}/page/observe`

**Path parameters**

| Name | Type | Required | Description |
| - | - | - | - |
| `session_id` | string | Yes |  |

**Query parameters**

| Name | Type | Required | Description |
| - | - | - | - |
| `update_metadata` | boolean | No | Default `true`. |

**Request body**

| Name | Type | Required | Description |
| - | - | - | - |
| `min_nb_actions` | integer | No | The minimum number of actions to list before stopping. If not provided, the listing will continue until the maximum number of actions is reached. |
| `max_nb_actions` | integer | No | The maximum number of actions to list after which the listing will stop. Used when min_nb_actions is not provided. Default `100`. |
| `instructions` | string | No | Deprecated: removed on December 1, 2026. Additional instructions to use for the observation. Instead, use session.act() on a local session of the Python SDK, which picks the action and runs it, or call observe() without instructions and pick from the returned actions. See https://docs.notte.cc/features/sessions/observe-migration |
| `perception_type` | string | No | Whether to run with fast or deep perception. `deep` is deprecated and removed on December 1, 2026; use `fast` (the default). See https://docs.notte.cc/features/sessions/observe-migration One of `fast`, `deep`. |

**Response**

| Field | Type | Description |
| - | - | - |
| `started_at` | string |  |
| `ended_at` | string |  |
| `metadata` | object |  |
| `screenshot` | object |  |
| `space` | object |  |
| `element_states` | object | Live state of the interactive elements that have one (current value, checked state, select options, aria state), by action id. Not rendered into the action descriptions. |
| `fingerprint` | string | Hash of the page URL and of the id, label and live state of every interactive element: it changes when the page offers other actions or a field value changes. |

```bash tab=cURL
curl -X POST "https://api.notte.cc/sessions/$session_id/page/observe" \
  -H "Authorization: Bearer $NOTTE_API_KEY" \
  -H "Content-Type: application/json" \
  -d '{}'
```

```python tab=Python
from notte_sdk import NotteClient, actions

notte = NotteClient()
with notte.Session() as session:
    # Observe the state of a webpage

    _ = session.execute(
        actions.Goto(url="https://google.com/travel/flights")
    )
    obs = session.observe()
    print("Page Title:", obs.metadata.title)
    print(
        "Available Actions:\n",
        obs.space.description,
    )
    # # Example Output:
    # # Flight Search
    # * I1: Enter departure location
    # ...
```

```typescript tab=TypeScript
import { NotteClient } from "notte-sdk";

const notte = new NotteClient();
await notte.Session().use(async (session) => {
  // Observe the state of a webpage
  await session.execute({
    type: "goto",
    url: "https://google.com/travel/flights",
  });
  const obs = await session.observe();
  console.log("Page Title:", obs.metadata.title);
  console.log(
    "Available Actions:\n",
    obs.space.description
  );
  // Example Output:
  // Flight Search
  // * I1: Enter departure location
  // ...
});
```

**Example response**

```json tab=200
{
  "started_at": "2026-01-01T00:00:00Z",
  "ended_at": "2026-01-01T00:00:00Z",
  "metadata": {
    "title": "<string>",
    "url": "<string>",
    "viewport": {
      "scroll_x": 1,
      "scroll_y": 1,
      "viewport_width": 1,
      "viewport_height": 1,
      "total_width": 1,
      "total_height": 1
    },
    "tabs": [
      {
        "tab_id": 1,
        "title": "<string>",
        "url": "<string>"
      }
    ],
    "timestamp": "2026-01-01T00:00:00Z"
  },
  "screenshot": {
    "raw": "<string>",
    "bboxes": [
      {
        "x": 1,
        "y": 1,
        "width": 1,
        "height": 1,
        "scroll_x": 1,
        "scroll_y": 1,
        "viewport_width": 1,
        "viewport_height": 1
      }
    ]
  },
  "space": {
    "description": "<string>",
    "interaction_actions": [],
    "category": null,
    "actions": [],
    "browser_actions": [],
    "markdown": "<string>"
  },
  "element_states": null,
  "fingerprint": null
}
```

```json tab=422
{
  "detail": [
    {
      "loc": [
        "body",
        "min_nb_actions"
      ],
      "msg": "Invalid input",
      "type": "value_error"
    }
  ]
}
```

## Page screenshot

`POST /sessions/{session_id}/page/screenshot`

**Path parameters**

| Name | Type | Required | Description |
| - | - | - | - |
| `session_id` | string | Yes |  |

**Query parameters**

| Name | Type | Required | Description |
| - | - | - | - |
| `update_metadata` | boolean | No | Default `true`. |

```bash tab=cURL
curl -X POST "https://api.notte.cc/sessions/$SESSION_ID/page/screenshot" \
  -H "Authorization: Bearer $NOTTE_API_KEY"
```

```python tab=Python
import os
import requests

url = f"https://api.notte.cc/sessions/{os.environ['SESSION_ID']}/page/screenshot"
headers = {
    "Authorization": f"Bearer {os.environ['NOTTE_API_KEY']}",
}
response = requests.post(url, headers=headers)
response.raise_for_status()
print(response.text)
```

```typescript tab=TypeScript
const url = `https://api.notte.cc/sessions/${process.env.SESSION_ID}/page/screenshot`;
const response = await fetch(url, {
  method: "POST",
  headers: {
    "Authorization": `Bearer ${process.env.NOTTE_API_KEY}`,
  },
});
if (!response.ok) throw new Error(await response.text());
console.log(await response.text());
```

**Example response**

```text tab=200
application/json
Response schema not specified
```

```json tab=422
{
  "detail": [
    {
      "loc": [
        "path",
        "session_id"
      ],
      "msg": "Invalid input",
      "type": "value_error"
    }
  ]
}
```

## Execute page

`POST /sessions/{session_id}/page/execute`

Run one action on the session's current page.

## While a CAPTCHA is being solved

While a CAPTCHA on the page is unsolved or being solved (automatically with `solve_captchas: true`, or after a `captcha_solve` action), the action is **not run**. The request still answers HTTP 200, at once, with:

- `success: false` and `action_executed: false`
- `code: "captcha_in_progress"`, with a human-readable `message` that can vary
- `captcha`: the solve's `captcha_id`, `page_id`, `generation`, `state: "solving"` and `retry_after_ms`

This applies to every action except `goto`, `wait` included: `{"type": "wait", "time_ms": 5000}` returns right away without waiting. An HTTP 200 does not mean the action ran: check `action_executed`, `code` and `captcha.state` on every response, not `message`.

To wait for the solve, either:

- poll it: send `{"type": "captcha_solve"}` with the query parameter `captcha_id` set to `captcha.captcha_id`, every `retry_after_ms`, until `captcha.state` is no longer `"solving"`. A poll is read-only: it runs no action and starts no new solve.
- or sleep on your side for `retry_after_ms` and send the action again.

A solve ends `solved` (`code: "captcha_solved"`), `failed` (`code: "captcha_failed"`) or `cancelled` (`code: "captcha_cancelled"`, for example after a `goto`). With `solve_captchas: true`, after `failed`, actions on that page keep answering `captcha_failed` without running while the CAPTCHA is still there; a `goto` still runs.

When the site rejects the answers our solver delivers, solving that CAPTCHA stops on the page: at once when the site's own response refuses an answer, or after 3 answers in a row that the site took and then showed the CAPTCHA again right away (before the third, the CAPTCHA is solved again). The solve then ends `failed` with `code: "captcha_rejected"` and `captcha.failure_reason: "rejected"`: actions on that page keep answering `captcha_rejected` without running while it is there. A site that refuses an answer this way often refuses every later one in the same browser session, so start a new session (for example through another proxy) instead of waiting. A `captcha_solve` action still tries again.

After `solved`, send the action again only if its response had `action_executed: false`. To make sure it runs on the same page, add the query parameters `target_page_id` and `target_generation` from the last `captcha` status; if the page changed, the answer is `code: "captcha_page_changed"` and nothing runs. An action that ran and then brought up a CAPTCHA answers `action_executed: true` with a `captcha` status: keep its result, poll the solve, and do not send the action again.

A `goto` cancels a solve in progress, then waits for that solve to release the page: when this takes longer than the request's remaining time, the answer is `code: "captcha_check_timeout"` and the `goto` did not navigate. `captcha_timeout_seconds` (default 180) is the budget of a solve the request starts. An action, a `goto` too, can first wait for a CAPTCHA check already running on the page, and any action but a `goto` then checks the page itself. When that wait or check cannot finish within the request's time and no solve is in progress, the answer is `code: "captcha_check_timeout"` with `action_executed: false`: the action did not run (a `goto` did not navigate), so send it again. `observe`, `scrape` and `screenshot` are not blocked by a solve: they read the page as it is.

**Path parameters**

| Name | Type | Required | Description |
| - | - | - | - |
| `session_id` | string | Yes |  |

**Query parameters**

| Name | Type | Required | Description |
| - | - | - | - |
| `captcha_id` | string | No |  |
| `captcha_timeout_seconds` | number | No | Default `180`. |
| `target_page_id` | string | No |  |
| `target_generation` | integer | No |  |

**Response**

| Field | Type | Description |
| - | - | - |
| `started_at` | string |  |
| `ended_at` | string |  |
| `action` | object |  |
| `success` | boolean |  |
| `message` | string |  |
| `data` | object |  |
| `exception` | string |  |
| `exception_detail` | object |  |
| `captcha` | object |  |
| `action_executed` | boolean |  |
| `code` | string |  |
| `failed_navigation_url` | string |  |

```bash tab=cURL
curl -X POST "https://api.notte.cc/sessions/$session_id/page/execute" \
-H "Authorization: Bearer $NOTTE_API_KEY" \
-H "Content-Type: application/json" \
-d '{
    "type": "goto",
    "url": "https://www.duckduckgo.com"
}'
```

```python tab=Python
from notte_sdk import NotteClient, actions

notte = NotteClient()
with notte.Session() as session:
    # go to DuckDuckGo
    _ = session.execute(actions.Goto(url="https://www.duckduckgo.com"))

    # fill the search bar with our query
    _ = session.execute(
        actions.Fill(
            value="dog pictures",
            selector='textarea[name="q"][aria-label="Search with DuckDuckGo"]',
        )
    )
```

```typescript tab=TypeScript
import { NotteClient } from "notte-sdk";

const notte = new NotteClient();
await notte.Session().use(async (session) => {
  // go to duckduckgo
  await session.execute({
    type: "goto",
    url: "https://www.duckduckgo.com",
  });

  // fill the search bar with our query
  await session.execute({
    type: "fill",
    value: "dog pictures",
    selector: 'textarea[name="q"][aria-label="Search with DuckDuckGo"]',
  });
});
```

**Example response**

```json tab=200
{
  "started_at": "2026-01-01T00:00:00Z",
  "ended_at": "2026-01-01T00:00:00Z",
  "action": {
    "type": "goto",
    "url": "https://example.com"
  },
  "success": true,
  "message": "<string>",
  "data": null,
  "exception": null,
  "exception_detail": null,
  "captcha": null,
  "action_executed": null,
  "code": null,
  "failed_navigation_url": null
}
```

```json tab=422
{
  "detail": [
    {
      "loc": [
        "path",
        "session_id"
      ],
      "msg": "Invalid input",
      "type": "value_error"
    }
  ]
}
```

## Page scrape

`POST /sessions/{session_id}/page/scrape`

**Path parameters**

| Name | Type | Required | Description |
| - | - | - | - |
| `session_id` | string | Yes |  |

**Query parameters**

| Name | Type | Required | Description |
| - | - | - | - |
| `update_metadata` | boolean | No | Default `true`. |

**Request body**

| Name | Type | Required | Description |
| - | - | - | - |
| `selector` | string | No | Playwright selector to scope the scrape to. Only content inside this selector will be scraped. |
| `scrape_links` | boolean | No | Whether to scrape links from the page. Links are scraped by default. Default `true`. |
| `scrape_images` | boolean | No | Image scraping was removed; true returns 422. Default `false`. |
| `ignored_tags` | string[] | No | HTML tags to ignore from the page |
| `only_main_content` | boolean | No | Whether to only scrape the main content of the page. If True, navbars, footers, etc. are excluded. Default `false`. |
| `response_format` | any | No | The response format to use for the scrape. You can use a Pydantic model or a JSON Schema dict (cf. https://docs.pydantic.dev/latest/concepts/json_schema/#generating-json-schema.) |
| `instructions` | string | No | Additional instructions to use for the scrape. E.g. 'Extract only the title, date and content of the articles.' |
| `model` | string | No | Model used for structured extraction. Canonical OpenRouter ids: google/gemini-3.5-flash, google/gemini-3.5-flash-lite, google/gemini-3.1-flash-lite, google/gemini-3.1-flash-lite-preview, google/gemini-2.5-flash, openai/gpt-4.1-mini, openai/gpt-4o, google/gemma-3-27b-it, openai/gpt-oss-120b, perplexity/sonar-pro, deepseek/deepseek-r1, meta-llama/llama-3.3-70b-instruct, anthropic/claude-sonnet-4-5, anthropic/claude-haiku-4-5, moonshotai/kimi-k2.5, x-ai/grok-4.3, minimax/minimax-m2.5. Reviewed legacy LiteLLM ids remain accepted. Defaults to google/gemini-3.5-flash. |
| `use_link_placeholders` | boolean | No | Whether to use link/image placeholders to reduce the number of tokens in the prompt and hallucinations. However this is an experimental feature and might not work as expected. Default `false`. |
| `only_images` | boolean | No | Image scraping was removed; true returns 422. Default `false`. |

**Response**

| Field | Type | Description |
| - | - | - |
| `markdown` | string | Markdown representation of the extracted data |
| `structured` | object | Structured data extracted from the page in JSON format |

```bash tab=cURL
curl -X POST "https://api.notte.cc/sessions/$session_id/page/scrape" \
-H "Authorization: Bearer $NOTTE_API_KEY" \
-H "Content-Type: application/json" \
-d '{
"only_main_content": true
}'
```

```python tab=Python
from notte_sdk import NotteClient, actions
from pydantic import BaseModel


class BookInfo(BaseModel):
    title: str
    price: float | None = None


class Books(BaseModel):
    books: list[BookInfo]


notte = NotteClient()
with notte.Session() as session:
    _ = session.execute(actions.Goto(url="https://books.toscrape.com"))
    books = session.scrape(
        instructions="Extract the first 5 book titles and their prices",
        response_format=Books,
    )
```

```typescript tab=TypeScript
import { NotteClient } from "notte-sdk";
import { z } from "zod";

const BookInfo = z.object({
  title: z.string(),
  price: z.number().nullable(),
});

const Books = z.object({
  books: z.array(BookInfo),
});

const notte = new NotteClient();
await notte.Session().use(async (session) => {
  await session.execute({
    type: "goto",
    url: "https://books.toscrape.com",
  });
  const books = await session.scrape({
    instructions:
      "Extract the first 5 book titles and their prices",
    response_format: Books,
  });
});
```

**Example response**

```json tab=200
{
  "markdown": "<string>",
  "structured": null
}
```

```json tab=422
{
  "detail": [
    {
      "loc": [
        "body",
        "selector"
      ],
      "msg": "Invalid input",
      "type": "value_error"
    }
  ]
}
```

## Page act

`POST /sessions/{session_id}/page/act`

**Path parameters**

| Name | Type | Required | Description |
| - | - | - | - |
| `session_id` | string | Yes |  |

**Query parameters**

| Name | Type | Required | Description |
| - | - | - | - |
| `update_metadata` | boolean | No | Default `true`. |

**Request body**

| Name | Type | Required | Description |
| - | - | - | - |
| `instruction` | string | Yes | What to do, e.g. "accept the cookies". |
| `variables` | object | No | Values for `{{name}}` placeholders in typed text, substituted after the model call: they never reach a model. |
| `dry_run` | boolean | No | Choose the action without running it (`status="proposed"`). Default `false`. |
| `min_confidence` | number | No | Below this decider confidence nothing runs (`status="blocked"`). Default `0.0`. |

**Response**

| Field | Type | Description |
| - | - | - |
| `instruction` | string |  |
| `status` | string | One of `executed`, `proposed`, `done`, `blocked`, `stale`. |
| `action` | object |  |
| `execution` | object |  |
| `operation` | string |  |
| `target` | string |  |
| `value` | string |  |
| `confidence` | number |  |
| `probabilities` | object |  |
| `operation_probabilities` | object |  |
| `model` | string |  |
| `message` | string |  |
| `fingerprint` | string |  |
| `timings` | object |  |

```bash tab=cURL
curl -X POST "https://api.notte.cc/sessions/$SESSION_ID/page/act" \
  -H "Authorization: Bearer $NOTTE_API_KEY" \
  -H "Content-Type: application/json" \
  -d '{"instruction": "Click the search button"}'
```

```python tab=Python
import os
import requests

url = f"https://api.notte.cc/sessions/{os.environ['SESSION_ID']}/page/act"
headers = {
    "Authorization": f"Bearer {os.environ['NOTTE_API_KEY']}",
    "Content-Type": "application/json",
}
body = {'instruction': 'Click the search button'}
response = requests.post(url, headers=headers, json=body)
response.raise_for_status()
print(response.text)
```

```typescript tab=TypeScript
const url = `https://api.notte.cc/sessions/${process.env.SESSION_ID}/page/act`;
const response = await fetch(url, {
  method: "POST",
  headers: {
    "Authorization": `Bearer ${process.env.NOTTE_API_KEY}`,
    "Content-Type": "application/json",
  },
  body: JSON.stringify({"instruction": "Click the search button"}),
});
if (!response.ok) throw new Error(await response.text());
console.log(await response.text());
```

**Example response**

```json tab=200
{
  "instruction": "<string>",
  "status": "executed",
  "action": null,
  "execution": null,
  "operation": null,
  "target": null,
  "value": null,
  "confidence": null,
  "probabilities": {},
  "operation_probabilities": {},
  "model": null,
  "message": null,
  "fingerprint": null,
  "timings": {
    "observe_ms": 0.0,
    "decide_ms": 0.0,
    "write_ms": 0.0,
    "fresh_ms": 0.0,
    "execute_ms": 0.0,
    "total_ms": 0.0
  }
}
```

```json tab=422
{
  "detail": [
    {
      "loc": [
        "body",
        "instruction"
      ],
      "msg": "Invalid input",
      "type": "value_error"
    }
  ]
}
```

## Page choose

`POST /sessions/{session_id}/page/choose`

**Path parameters**

| Name | Type | Required | Description |
| - | - | - | - |
| `session_id` | string | Yes |  |

**Query parameters**

| Name | Type | Required | Description |
| - | - | - | - |
| `update_metadata` | boolean | No | Default `true`. |

**Request body**

| Name | Type | Required | Description |
| - | - | - | - |
| `question` | string | Yes |  |
| `options` | string[] or object | Yes | The options, or a mapping from option key to a description of the option. |

**Response**

| Field | Type | Description |
| - | - | - |
| `choice` | string |  |
| `probabilities` | object |  |
| `confidence` | number |  |
| `model` | string |  |

```bash tab=cURL
curl -X POST "https://api.notte.cc/sessions/$SESSION_ID/page/choose" \
  -H "Authorization: Bearer $NOTTE_API_KEY" \
  -H "Content-Type: application/json" \
  -d '{"question": "What page is this?", "options": ["login", "home"]}'
```

```python tab=Python
import os
import requests

url = f"https://api.notte.cc/sessions/{os.environ['SESSION_ID']}/page/choose"
headers = {
    "Authorization": f"Bearer {os.environ['NOTTE_API_KEY']}",
    "Content-Type": "application/json",
}
body = {'question': 'What page is this?', 'options': ['login', 'home']}
response = requests.post(url, headers=headers, json=body)
response.raise_for_status()
print(response.text)
```

```typescript tab=TypeScript
const url = `https://api.notte.cc/sessions/${process.env.SESSION_ID}/page/choose`;
const response = await fetch(url, {
  method: "POST",
  headers: {
    "Authorization": `Bearer ${process.env.NOTTE_API_KEY}`,
    "Content-Type": "application/json",
  },
  body: JSON.stringify({"question": "What page is this?", "options": ["login", "home"]}),
});
if (!response.ok) throw new Error(await response.text());
console.log(await response.text());
```

**Example response**

```json tab=200
{
  "choice": "<string>",
  "probabilities": {},
  "confidence": 1,
  "model": null
}
```

```json tab=422
{
  "detail": [
    {
      "loc": [
        "body",
        "question"
      ],
      "msg": "Invalid input",
      "type": "value_error"
    }
  ]
}
```

## Check page

`POST /sessions/{session_id}/page/check`

**Path parameters**

| Name | Type | Required | Description |
| - | - | - | - |
| `session_id` | string | Yes |  |

**Query parameters**

| Name | Type | Required | Description |
| - | - | - | - |
| `update_metadata` | boolean | No | Default `true`. |

**Request body**

| Name | Type | Required | Description |
| - | - | - | - |
| `question` | string | Yes |  |

**Response**

| Field | Type | Description |
| - | - | - |
| `probability` | number | The probability (0 to 1) that the statement or question holds. |

```bash tab=cURL
curl -X POST "https://api.notte.cc/sessions/$SESSION_ID/page/check" \
  -H "Authorization: Bearer $NOTTE_API_KEY" \
  -H "Content-Type: application/json" \
  -d '{"question": "Is the search box visible?"}'
```

```python tab=Python
import os
import requests

url = f"https://api.notte.cc/sessions/{os.environ['SESSION_ID']}/page/check"
headers = {
    "Authorization": f"Bearer {os.environ['NOTTE_API_KEY']}",
    "Content-Type": "application/json",
}
body = {'question': 'Is the search box visible?'}
response = requests.post(url, headers=headers, json=body)
response.raise_for_status()
print(response.text)
```

```typescript tab=TypeScript
const url = `https://api.notte.cc/sessions/${process.env.SESSION_ID}/page/check`;
const response = await fetch(url, {
  method: "POST",
  headers: {
    "Authorization": `Bearer ${process.env.NOTTE_API_KEY}`,
    "Content-Type": "application/json",
  },
  body: JSON.stringify({"question": "Is the search box visible?"}),
});
if (!response.ok) throw new Error(await response.text());
console.log(await response.text());
```

**Example response**

```json tab=200
{
  "probability": 1
}
```

```json tab=422
{
  "detail": [
    {
      "loc": [
        "body",
        "question"
      ],
      "msg": "Invalid input",
      "type": "value_error"
    }
  ]
}
```

## Read page document

`POST /sessions/{session_id}/page/document`

**Path parameters**

| Name | Type | Required | Description |
| - | - | - | - |
| `session_id` | string | Yes |  |

**Query parameters**

| Name | Type | Required | Description |
| - | - | - | - |
| `update_metadata` | boolean | No | Default `true`. |

**Request body**

| Name | Type | Required | Description |
| - | - | - | - |
| `url` | string | Yes |  |
| `timeout_ms` | integer | No | Default `60000`. |
| `timeout_behavior` | string | No | One of `fail`, `return-partial`. Default `fail`. |
| `script` | string | No |  |
| `color_scheme` | string | No | One of `light`, `dark`. Default `light`. |
| `actions` | object[] | No |  |
| `options` | object | No |  |

**Response**

| Field | Type | Description |
| - | - | - |
| `url` | string |  |
| `title` | string |  |
| `html` | string |  |
| `text` | string |  |
| `markdown` | string |  |
| `links` | string[] |  |
| `data` | object |  |
| `status_code` | integer | Default `200`. |
| `ready_state` | string | Default `complete`. |
| `timings` | object |  |

```bash tab=cURL
curl -X POST "https://api.notte.cc/sessions/$SESSION_ID/page/document" \
  -H "Authorization: Bearer $NOTTE_API_KEY" \
  -H "Content-Type: application/json" \
  -d '{"url": "..."}'
```

```python tab=Python
import os
import requests

url = f"https://api.notte.cc/sessions/{os.environ['SESSION_ID']}/page/document"
headers = {
    "Authorization": f"Bearer {os.environ['NOTTE_API_KEY']}",
    "Content-Type": "application/json",
}
body = {'url': '...'}
response = requests.post(url, headers=headers, json=body)
response.raise_for_status()
print(response.text)
```

```typescript tab=TypeScript
const url = `https://api.notte.cc/sessions/${process.env.SESSION_ID}/page/document`;
const response = await fetch(url, {
  method: "POST",
  headers: {
    "Authorization": `Bearer ${process.env.NOTTE_API_KEY}`,
    "Content-Type": "application/json",
  },
  body: JSON.stringify({"url": "..."}),
});
if (!response.ok) throw new Error(await response.text());
console.log(await response.text());
```

**Example response**

```json tab=200
{
  "url": "<string>",
  "title": "",
  "html": "",
  "text": "",
  "markdown": "",
  "links": [],
  "data": {},
  "status_code": 200,
  "ready_state": "complete",
  "timings": {}
}
```

```json tab=422
{
  "detail": [
    {
      "loc": [
        "body",
        "url"
      ],
      "msg": "Invalid input",
      "type": "value_error"
    }
  ]
}
```

## Execute session file

`POST /sessions/{session_id}/page/execute/file`

**Path parameters**

| Name | Type | Required | Description |
| - | - | - | - |
| `session_id` | string | Yes |  |

**Query parameters**

| Name | Type | Required | Description |
| - | - | - | - |
| `update_metadata` | boolean | No | Default `true`. |

**Request body**

| Name | Type | Required | Description |
| - | - | - | - |
| `action` | object | Yes |  |
| `target_id` | string | Yes |  |
| `record` | boolean | No | Default `true`. |

**Response**

| Field | Type | Description |
| - | - | - |
| `started_at` | string |  |
| `ended_at` | string |  |
| `action` | object |  |
| `success` | boolean |  |
| `message` | string |  |
| `data` | object |  |
| `exception` | string |  |
| `exception_detail` | object |  |
| `captcha` | object |  |
| `action_executed` | boolean |  |
| `code` | string |  |
| `failed_navigation_url` | string |  |

```bash tab=cURL
curl -X POST "https://api.notte.cc/sessions/$SESSION_ID/page/execute/file" \
  -H "Authorization: Bearer $NOTTE_API_KEY" \
  -H "Content-Type: application/json" \
  -d '{"action": "...", "target_id": "..."}'
```

```python tab=Python
import os
import requests

url = f"https://api.notte.cc/sessions/{os.environ['SESSION_ID']}/page/execute/file"
headers = {
    "Authorization": f"Bearer {os.environ['NOTTE_API_KEY']}",
    "Content-Type": "application/json",
}
body = {'action': '...', 'target_id': '...'}
response = requests.post(url, headers=headers, json=body)
response.raise_for_status()
print(response.text)
```

```typescript tab=TypeScript
const url = `https://api.notte.cc/sessions/${process.env.SESSION_ID}/page/execute/file`;
const response = await fetch(url, {
  method: "POST",
  headers: {
    "Authorization": `Bearer ${process.env.NOTTE_API_KEY}`,
    "Content-Type": "application/json",
  },
  body: JSON.stringify({"action": "...", "target_id": "..."}),
});
if (!response.ok) throw new Error(await response.text());
console.log(await response.text());
```

**Example response**

```json tab=200
{
  "started_at": "2026-01-01T00:00:00Z",
  "ended_at": "2026-01-01T00:00:00Z",
  "action": {
    "type": "download_file",
    "id": "B1"
  },
  "success": true,
  "message": "<string>",
  "data": null,
  "exception": null,
  "exception_detail": null,
  "captcha": null,
  "action_executed": null,
  "code": null,
  "failed_navigation_url": null
}
```

```json tab=422
{
  "detail": [
    {
      "loc": [
        "body",
        "action"
      ],
      "msg": "Invalid input",
      "type": "value_error"
    }
  ]
}
```
