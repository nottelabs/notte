---
title: "Python SDK"
description: "Install the Python SDK, create a client, authenticate, and handle rate limits and errors."
type: reference
reviewed: 2026-12-08
related:
  - reference/python/session
  - reference/api
  - get-started/code
---
## Installation

Install the Python SDK with pip.

```bash
pip install notte-sdk
```

## Create a client

Set `NOTTE_API_KEY` in your environment, then create a `NotteClient`.

```python file=client.py
from notte_sdk import NotteClient

client = NotteClient()
```

Set `NotteClient(max_retries=0)` to disable automatic retries. The default is six retries for eligible transient failures. See [Retries and failure recovery](/docs/production/retries) before adding retries around a write.

## Migrating from the legacy agent APIs

The hosted agent APIs are deprecated. The SDK's `notte.Agent`, `client.Agent`, `client.agents` and `AgentFallback` interfaces were removed in 1.10.

Use [browser sessions](/docs/sessions) for scripted browser work, or the [CLI](/docs/cli) and [MCP server](/docs/mcp) to give your coding agent a browser. On local Python sessions (`notte.Session`), use [session.act()](/docs/control/ai-actions) for individual natural-language browser actions. Deploy reusable automations with [Functions](/docs/functions).

## Available Operations

- [Sessions](/docs/reference/python/session): List and manage browser sessions

- [Functions](/docs/reference/python/function): Create and manage functions for your automations

## Available Tooling for your agents

- [File Storage](/docs/reference/python/file-storage): Upload and download files to and from your agents

- [Personas](/docs/reference/python/persona): Create and manage personas

- [Vaults](/docs/reference/python/vault): Create and manage secure credential vaults for your agents

## Async client

For asyncio code, use [`AsyncNotteClient`](/docs/reference/python/async), where the methods that call the API are coroutines with the same names and arguments (a few helpers that make no request stay plain methods).

## Authentication

Authenticate with the Notte SDK

The SDK handles authentication automatically using your API key.

### Get your API key

1. Sign in to the [Notte Console](https://console.notte.cc)
2. Navigate to your account settings
3. Generate or copy your API key

### Environment variable (recommended)

Set the `NOTTE_API_KEY` environment variable:

```bash
export NOTTE_API_KEY=your_api_key_here
```

Then initialize the client:

```python
from notte_sdk import NotteClient

client = NotteClient()
```

### Direct initialization

Pass the API key directly:

```python
from notte_sdk import NotteClient

client = NotteClient(api_key="your_api_key_here")
```

## Rate Limits

Handle rate limits in the Notte SDK

The API uses HTTP `429` both for rate-window exhaustion and for maximum-active-resource limits. See the [API rate-limit reference](/docs/reference/rate-limits) for the `X-Error-Class` values that distinguish them.

### Identify the limit

A Python `NotteAPIError` exposes `status_code` and the parsed response body in `error`. It does not expose the response headers. If your integration needs `X-Error-Class`, use an HTTP client that preserves the response headers instead of parsing message text.

For `NotteApiMaxActiveResourcesError`, stop resources you no longer need or reduce concurrency. Retrying without releasing resources does not address the limit.

For `NotteApiRateLimitExceededError`, use a bounded number of retries with exponential backoff and jitter. When the server returns `Retry-After`, wait at least that many seconds.

### Retry only the rejected operation

Do not wrap an entire automation in a retry loop. Repeating navigation, form submission, or a Function invocation can duplicate work that already succeeded. Retry only when you know the rejected operation is safe to repeat, and let the final exception reach your caller after the retry budget is exhausted.

The SDK already retries selected transient transport and capacity failures. See [NotteClient configuration](/docs/reference/python#create-a-client) for `max_retries`; avoid stacking another unrestricted retry loop around it.

### Reduce request volume

Limit concurrent sessions, avoid polling unchanged state, and reuse results when your application can safely do so.

[Contact us](https://cal.com/team/notte/demo) to discuss higher limits.

## Error Handling

Handle errors in the Notte SDK

The SDK raises specific exceptions for different error types.

### Exception types

```python
from notte_sdk.errors import (
    AuthenticationError,
    NotteAPIError,
    NotteAPIExecutionError,
    InvalidRequestError,
)
```

| Exception | When raised |
| - | - |
| `AuthenticationError` | API key is missing or invalid |
| `InvalidRequestError` | Request parameters are invalid |
| `NotteAPIExecutionError` | Operation failed during execution |
| `NotteAPIError` | General API error (base class) |

### Handling errors

```python
from notte_sdk import NotteClient
from notte_sdk.errors import (
    AuthenticationError,
    NotteAPIError,
    NotteAPIExecutionError,
    InvalidRequestError,
)

client = NotteClient()

try:
    with client.Session() as session:
        session.execute(type="goto", url="https://example.com")
except AuthenticationError as e:
    print(f"Auth error: {e}")
except InvalidRequestError as e:
    print(f"Invalid request: {e}")
except NotteAPIExecutionError as e:
    print(f"Execution error: {e}")
except NotteAPIError as e:
    print(f"API error (status {e.status_code}): {e.error}")
```

### SDK version mismatch

If you see validation errors about "extra inputs not permitted," upgrade your SDK:

```bash
pip install --upgrade notte-sdk
```

The SDK warns you when updates are available:

```
You are using notte-sdk version 1.7.3, but version 1.7.4 is available.
Run 'pip install notte-sdk==1.7.4' to avoid any interruptions.
```

## health_check

Health check the Notte API

### Returns

`None`

## scrape

Scrape the current page data

This endpoint is a wrapper around the `session.scrape` method that automatically starts a new session, goes to the given URL, and scrapes the page.

**Example:**

```python
from notte_sdk import NotteClient

client = NotteClient()
markdown = client.scrape("https://www.google.com", only_main_content=False)
```

With structured data:

```python
from notte_sdk import NotteClient
from pydantic import BaseModel

# Define your Pydantic model
...

client = NotteClient()
data = client.scrape(
    "https://www.notte.cc",
    response_format=Product,
    instructions="Extract the products names and prices"
)
```

### Parameters

- **`url`** (`str`, required): The URL to scrape.
- **`raise_on_failure`** (`bool`, default `True`): If True (default), raises ScrapeFailedError when structured data         extraction fails and returns the extracted data directly. If False, returns         the StructuredData wrapper so user can check .success.
- **`proxies`** (`list[NotteProxy | ExternalProxy | TailnetProxy | SecretProxy] | list[NotteProxyDict | ExternalProxyDict | TailnetProxyDict | SecretProxyDict] | bool | ProxyGeolocationCountry | 'ad' | 'ae' | 'af' | 'ag' | 'ai' | 'al' | 'am' | 'ao' | 'ar' | 'at' | 'au' | 'aw' | 'az' | 'ba' | 'bb' | 'bd' | 'be' | 'bf' | 'bg' | 'bh' | 'bi' | 'bj' | 'bm' | 'bn' | 'bo' | 'bq' | 'br' | 'bs' | 'bt' | 'bw' | 'by' | 'bz' | 'ca' | 'cd' | 'cg' | 'ch' | 'ci' | 'cl' | 'cm' | 'cn' | 'co' | 'cr' | 'cu' | 'cv' | 'cw' | 'cy' | 'cz' | 'de' | 'dj' | 'dk' | 'dm' | 'do' | 'dz' | 'ec' | 'ee' | 'eg' | 'es' | 'et' | 'fi' | 'fj' | 'fr' | 'ga' | 'gb' | 'gd' | 'ge' | 'gf' | 'gg' | 'gh' | 'gi' | 'gm' | 'gn' | 'gp' | 'gq' | 'gr' | 'gt' | 'gu' | 'gw' | 'gy' | 'hk' | 'hn' | 'hr' | 'ht' | 'hu' | 'id' | 'ie' | 'il' | 'im' | 'in' | 'iq' | 'ir' | 'is' | 'it' | 'je' | 'jm' | 'jo' | 'jp' | 'ke' | 'kg' | 'kh' | 'kn' | 'kr' | 'kw' | 'ky' | 'kz' | 'la' | 'lb' | 'lc' | 'lk' | 'lr' | 'ls' | 'lt' | 'lu' | 'lv' | 'ly' | 'ma' | 'md' | 'me' | 'mf' | 'mg' | 'mk' | 'ml' | 'mm' | 'mn' | 'mo' | 'mq' | 'mr' | 'mt' | 'mu' | 'mv' | 'mw' | 'mx' | 'my' | 'mz' | 'na' | 'nc' | 'ne' | 'ng' | 'ni' | 'nl' | 'no' | 'np' | 'nz' | 'om' | 'pa' | 'pe' | 'pf' | 'pg' | 'ph' | 'pk' | 'pl' | 'pr' | 'ps' | 'pt' | 'py' | 'qa' | 're' | 'ro' | 'rs' | 'ru' | 'rw' | 'sa' | 'sc' | 'sd' | 'se' | 'sg' | 'si' | 'sk' | 'sl' | 'sm' | 'sn' | 'so' | 'sr' | 'ss' | 'st' | 'sv' | 'sx' | 'sy' | 'sz' | 'tc' | 'tg' | 'th' | 'tj' | 'tm' | 'tn' | 'tr' | 'tt' | 'tw' | 'tz' | 'ua' | 'ug' | 'us' | 'uy' | 'uz' | 'vc' | 've' | 'vg' | 'vi' | 'vn' | 'ye' | 'za' | 'zm' | 'zw' | None`, default `None`): Proxies for the session the scrape opens, with the same values as         `Session(proxies=...)`. Defaults to the session default.
- **`selector`** (`str | None`)
- **`scrape_links`** (`bool`)
- **`scrape_images`** (`bool`)
- **`only_main_content`** (`bool`)
- **`use_link_placeholders`** (`bool`)
- **`model`** (`str | None`)
- **`ignored_tags`** (`list`)
- **`response_format`** (`type[pydantic.main.BaseModel] | None`)
- **`instructions`** (`str | None`)

### Returns

[`StructuredData[BaseModel]`](/docs/reference/python/types#structureddata) | [`BaseModel`](https://docs.pydantic.dev/latest/api/base_model/) | `Dict`\[`str`, `Any`] | `str`: returns the extracted data directly.     When raise\_on\_failure=False: returns StructuredData wrapper so user can check .success.     For markdown scraping: returns str.
