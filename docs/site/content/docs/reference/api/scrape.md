---
title: "Scrape API"
description: "Scrape a page or raw HTML without managing a session."
type: reference
reviewed: 2026-12-08
readFirst:
  - reference/api
related:
  - reference/api
  - data/fetch
  - reference/errors
---
Scrape a page or raw HTML without managing a session. For the base URL, authentication and pagination, see [Conventions and auth](/docs/reference/api). For error codes, see [Errors](/docs/reference/errors).

## Endpoints

| Method | Path | Description |
| - | - | - |
| POST | `/scrape` | [Scrape webpage](#scrape-webpage) |
| POST | `/scrape_from_html` | [Scrape from html](#scrape-from-html) |

## Scrape webpage

`POST /scrape`

**Request body**

| Name | Type | Required | Description |
| - | - | - | - |
| `solve_captchas` | boolean | No | Whether to try to automatically solve captchas Default `true`. |
| `max_duration_minutes` | integer | No | Maximum session lifetime in minutes (absolute maximum, not affected by activity). Default `15`. |
| `idle_timeout_minutes` | integer | No | Idle timeout in minutes. Session closes after this period of inactivity (resets on each operation). Default `3`. |
| `proxies` | object[] or boolean | No | List of custom proxies to use for the session. If True, the default proxies will be used. Default `true`. |
| `browser_type` | string | No | The browser type to use. Supported values are chromium and chrome. chrome-nightly and chrome-turbo are legacy aliases for chrome. One of `chromium`, `chrome`, `chrome-nightly`, `chrome-turbo`. Default `chromium`. |
| `user_agent` | string | No | The user agent to use for the session |
| `chrome_args` | string[] | No | Overwrite the chrome instance arguments |
| `viewport_width` | integer | No | Viewport width in pixels (minimum 320). Set together with viewport_height. |
| `viewport_height` | integer | No | Viewport height in pixels (minimum 500). Set together with viewport_width. |
| `aspect_ratio` | string | No | Viewport shape preset. When set, the backend fits the largest rectangle of this aspect ratio inside the sampled available screen area. Cannot be combined with explicit viewport_width/viewport_height. One of `5:4`, `16:9`. |
| `profile` | object | No | Browser profile configuration for state persistence |
| `web_bot_auth` | boolean | No | Whether to use web bot authentication. Default `false`. |
| `extra_http_headers` | object | No | Extra HTTP headers to be sent with every request. |
| `vault_id` | string | No | The vault to use for the session |
| `auth_ids` | string[] | No | Managed Auth connection IDs to verify and, when necessary, authenticate inside this session before it is returned. |
| `wait_for_authentication` | boolean | No | Whether to wait for Managed Auth before returning the session. Defaults to true. When true, authentication failure or timeout fails session creation; when false, authentication continues in the background after the browser is ready. Default `true`. |
| `record_session` | boolean | No | Save session replay. False permanently disables saved replay; Live View remains available. Default `true`. |
| `log_session` | boolean | No | Save browser session logs. False permanently disables saved logs, without disabling metering. Default `true`. |
| `auth_retry` | integer | No | Default `0`. |
| `block_ads` | boolean | No | Block ads and trackers in managed browsers using Basic filtering. Set false to disable. Does not configure externally supplied CDP browsers. Default `true`. |
| `dialog_policy` | string | No | Who answers JavaScript dialogs (alert, confirm, prompt, beforeunload). `auto` (default): Notte answers them, dismissing alert, confirm and prompt and accepting beforeunload. `client`: Notte leaves them for your CDP client to accept or dismiss, and dismisses one nobody answers within 10 seconds. One of `auto`, `client`. Default `auto`. |
| `advanced_stealth` | boolean | No | Enable Notte's highest-fidelity browser environment for sites with sophisticated bot detection. Available to approved workspaces. Default `false`. |
| `os` | string | No | The operating system the session's browser presents: windows, macos or android. When unset, each session gets one at random among those the environment offers. An android session is a phone with a mobile viewport and touch input; its viewport comes from the device, so it cannot be combined with viewport_width, viewport_height or aspect_ratio. One of `windows`, `macos`, `android`. |
| `screenshot_type` | string | No | Ignored since notte 1.10: screenshots are returned without highlighting. One of `raw`, `full`, `last_action`. Default `last_action`. |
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
| `url` | string | Yes |  |

**Response**

| Field | Type | Description |
| - | - | - |
| `markdown` | string | Markdown representation of the extracted data |
| `structured` | object | Structured data extracted from the page in JSON format |

```bash tab=cURL
curl -X POST "https://api.notte.cc/scrape" \
  -H "Authorization: Bearer $NOTTE_API_KEY" \
  -H "Content-Type: application/json" \
  -d '{"url": "https://www.notte.cc/", "only_main_content": true}'
```

```python tab=Python
from notte_sdk import NotteClient
from pydantic import BaseModel


class CompanyInfo(BaseModel):
    name: str
    foundation_year: int
    location: str


notte = NotteClient()
company_info = notte.scrape(
    url="https://www.ycombinator.com/companies/nottelabs",
    instructions="Extract the company info from the webpage",
    response_format=CompanyInfo,
    only_main_content=False,
)
```

```typescript tab=TypeScript
import { NotteClient } from "notte-sdk";
import { z } from "zod";

const CompanyInfo = z.object({
  name: z.string(),
  foundation_year: z.number(),
  location: z.string(),
});

const notte = new NotteClient();
const companyInfo = await notte.scrape(
  "https://www.ycombinator.com/companies/nottelabs",
  {
    instructions: "Extract the company info from the webpage",
    response_format: CompanyInfo,
    only_main_content: false,
  }
);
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
        "solve_captchas"
      ],
      "msg": "Invalid input",
      "type": "value_error"
    }
  ]
}
```

## Scrape from html

`POST /scrape_from_html`

**Request body**

| Name | Type | Required | Description |
| - | - | - | - |
| `selector` | string | No | Playwright selector to scope the scrape to. Only content inside this selector will be scraped. |
| `scrape_links` | boolean | No | Whether to scrape links from the page. Links are scraped by default. Default `true`. |
| `scrape_images` | boolean | No | Image scraping was removed; true returns 422. Default `false`. |
| `ignored_tags` | string[] | No | HTML tags to ignore from the page |
| `only_main_content` | boolean | No | Whether to only scrape the main content of the page. If True, navbars, footers, etc. are excluded. Default `false`. |
| `response_format` | any | No | The response format to use for the scrape. You can use a Pydantic model or a JSON Schema dict (cf. https://docs.pydantic.dev/latest/concepts/json_schema/#generating-json-schema.) |
| `instructions` | string | No | User description as to what needs to be scraped |
| `model` | string | No | Model used for structured extraction. Canonical OpenRouter ids: google/gemini-3.5-flash, google/gemini-3.5-flash-lite, google/gemini-3.1-flash-lite, google/gemini-3.1-flash-lite-preview, google/gemini-2.5-flash, openai/gpt-4.1-mini, openai/gpt-4o, google/gemma-3-27b-it, openai/gpt-oss-120b, perplexity/sonar-pro, deepseek/deepseek-r1, meta-llama/llama-3.3-70b-instruct, anthropic/claude-sonnet-4-5, anthropic/claude-haiku-4-5, moonshotai/kimi-k2.5, x-ai/grok-4.3, minimax/minimax-m2.5. Reviewed legacy LiteLLM ids remain accepted. Defaults to google/gemini-3.5-flash. |
| `use_link_placeholders` | boolean | No | Whether to use link/image placeholders to reduce the number of tokens in the prompt and hallucinations. However this is an experimental feature and might not work as expected. Default `false`. |
| `only_images` | boolean | No | Image scraping was removed; true returns 422. Default `false`. |
| `frames` | object[] | No | Frame data for all frames found in the page. The main frame has to be the first one |

**Response**

| Field | Type | Description |
| - | - | - |
| `model_schema` | object |  |
| `scrape` | object | Output from the scrape, validated upon the model schema |

```bash tab=cURL
curl -X POST "https://api.notte.cc/scrape_from_html" \
  -H "Authorization: Bearer $NOTTE_API_KEY" \
  -H "Content-Type: application/json" \
  -d '{}'
```

```python tab=Python
import os
import requests

url = "https://api.notte.cc/scrape_from_html"
headers = {
    "Authorization": f"Bearer {os.environ['NOTTE_API_KEY']}",
    "Content-Type": "application/json",
}
body = {}
response = requests.post(url, headers=headers, json=body)
response.raise_for_status()
print(response.text)
```

```typescript tab=TypeScript
const url = "https://api.notte.cc/scrape_from_html";
const response = await fetch(url, {
  method: "POST",
  headers: {
    "Authorization": `Bearer ${process.env.NOTTE_API_KEY}`,
    "Content-Type": "application/json",
  },
  body: JSON.stringify({}),
});
if (!response.ok) throw new Error(await response.text());
console.log(await response.text());
```

**Example response**

```json tab=200
{
  "model_schema": {
    "success": true,
    "model_schema": null,
    "error": null
  },
  "scrape": null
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
