---
title: Deploy a function
description: Write a Python run() function, test it locally, upload it to Notte, and give it secrets.
type: guide
reviewed: 2026-12-08
readFirst:
  - functions
related:
  - functions/run
  - functions/schedules
  - functions/errors
  - functions/manage
---

Upload a Python file with a `run()` function, and Notte gives it an ID that you can call over HTTP, from the SDKs, or on a schedule. Each upload of new code becomes a new version. [Functions](/docs/functions) explains when a function fits better than a script you run yourself.

## Before you begin

Put your Notte API key in the `NOTTE_API_KEY` environment variable, then install the SDK.

```bash tab=Python
pip install notte-sdk
```

```bash tab=TypeScript
npm install notte-sdk
```

The function code itself is always Python. You can deploy and call it from either SDK. The TypeScript SDK uploads `.py` files only.

## Write the function

You can [ask a coding agent to write and test the function](/docs/functions#build-with-a-coding-agent) or start from the example below.

Create a Python file with a `run()` function. Its parameters are the variables that callers pass, and its return value must be JSON-serializable.

```python file=scraper_function.py
from notte_sdk import NotteClient


def run(url: str, instructions: str = "Extract the page title and main heading"):
    """Open a page and extract data from it.

    Args:
        url: The page to open.
        instructions: What to extract (default: title and main heading).
    """
    client = NotteClient()

    # Bound the browser session so a stuck page does not keep the run alive
    with client.Session(idle_timeout_minutes=5, max_duration_minutes=15) as session:
        session.execute(type="goto", url=url)
        data = session.scrape(instructions=instructions)

    return {"url": url, "data": data}
```

Rules for the file:

- The entry point must be a function named `run`. A function with another name, or code at module level with no `run()`, does not work.
- `run()` can take no parameters, or any mix of required parameters and parameters with defaults. Callers pass them as `variables`.
- Write a docstring that says what the function does and what each parameter means.
- Set `idle_timeout_minutes` and `max_duration_minutes` on each session, so a stuck page does not keep the run alive.

## Choose parameter types

Parameters can be `str`, `int`, `float`, `bool`, `list`, `dict`, optional (`str | None = None`) or have a default value. Type hints document what each parameter expects, but they are not enforced: variables arrive as plain JSON values. Convert or validate them yourself.

```python file=typed_params.py
from pydantic import BaseModel


class SearchParams(BaseModel):
    url: str
    query: str
    max_results: int = 10


def run(params: dict, count: int = 1):
    # Variables arrive as plain JSON values: convert and validate them yourself
    count = int(count)
    if count < 1 or count > 100:
        return {"error": "count must be between 1 and 100"}

    search = SearchParams.model_validate(params)
    return {"url": search.url, "query": search.query, "count": count}
```

## Return JSON-serializable data

`run()` can return a string, a number, a dict, a list or `None`. A `datetime`, a function or a Pydantic model cannot be serialized as is: convert it first, for example with `.isoformat()` or `.model_dump()`.

```python file=structured_extraction.py
from datetime import datetime, timezone

from notte_sdk import NotteClient
from pydantic import BaseModel


class Product(BaseModel):
    name: str
    price: float
    in_stock: bool


def run(product_url: str):
    """Extract structured product data."""
    client = NotteClient()

    with client.Session() as session:
        session.execute(type="goto", url=product_url)
        product = session.scrape(response_format=Product, instructions="Extract product details")

    return {
        "success": True,
        "data": product.model_dump(),
        "timestamp": datetime.now(timezone.utc).isoformat(),
    }
```

## Use allowed imports

You can import the standard library, the Notte SDK and common third-party packages such as `requests` and `pydantic`. Imports are checked when you upload the code. Standard library modules with process, filesystem or network-socket access (for example `os`, `subprocess`, `pathlib` and `socket`) are rejected by default, as are packages that are not in the runtime. The upload error lists what is allowed.

Logs your code writes, for example with `loguru`, appear in the run's logs:

```python file=add_logging.py
from loguru import logger
from notte_sdk import NotteClient


def run(url: str):
    logger.info(f"Starting scrape of {url}")

    client = NotteClient()
    with client.Session() as session:
        session.execute(type="goto", url=url)
        logger.info("Page loaded")
        data = session.scrape()
        logger.info(f"Extracted {len(data)} characters of markdown")

    return data
```

## Test it locally

Before you deploy, import the file and call `run()` directly with sample values:

```python file=test_locally.py
from scraper_function import run

result = run(url="https://example.com")
print(result)
```

## Deploy the function

Upload the file. Notte returns the function's ID and tracks a new version each time you upload code.

```python tab=Python file=deploy.py
from notte_sdk import NotteClient

client = NotteClient()

function = client.Function(
    path="scraper_function.py",
    name="Page scraper",
    description="Opens a page and extracts data from it",
    shared=False,
)

print(f"Function ID: {function.function_id}")
print(f"Version: {function.response.latest_version}")
```

```typescript tab=TypeScript file=deploy.ts
import { NotteClient } from "notte-sdk";

const client = new NotteClient();

const fn = client.NotteFunction({
  path: "scraper_function.py",
  name: "Page scraper",
  description: "Opens a page and extracts data from it",
  shared: false,
});

const response = await fn.get(); // uploads the file first
console.log(`Function ID: ${response.function_id}`);
console.log(`Version: ${response.latest_version}`);
```

| Option | Type | Description |
| - | - | - |
| `path` | string, required | Path to the Python file |
| `name` | string, optional | Display name |
| `description` | string, optional | What the function does |
| `shared` | bool, default `False` | Whether others can view and fork the code. See [Share a function](/docs/functions/manage#share-a-function). |

To upload a new version later, call `function.update(path="scraper_function.py")` in Python or `fn.update({ path: "./scraper_function.py" })` in TypeScript. See [Manage functions](/docs/functions/manage).

## Use secrets in a function

Store API keys and tokens as function secrets, in the [Notte Console](https://console.notte.cc) under **Settings > Function Secrets**, or with `POST /secrets` in the `function_env` namespace (`client.secrets.store(...)` in TypeScript). Every run of your functions receives them as environment variables.

```python file=read_secrets.py
import os


def run(url: str):
    # Function secrets are environment variables during the run
    api_key = os.environ.get("MY_API_KEY")
    webhook_url = os.environ.get("WEBHOOK_URL")

    if not api_key:
        return {"error": "MY_API_KEY is not configured"}

    return {"url": url, "webhook_configured": webhook_url is not None}
```

Reading environment variables needs `os`, which the default import check rejects. Upload code that reads secrets with the check relaxed:

```python tab=Python
function.update(path="read_secrets.py", restricted=False)
```

```typescript tab=TypeScript
await fn.update({ path: "./read_secrets.py", restricted: false });
```

## Handle errors

An exception in `run()` fails the run. You can also catch errors and return them as data, so the caller always gets a result:

```python file=graceful_errors.py
from notte_sdk import NotteClient


def run(url: str):
    if not url.startswith("https://"):
        raise ValueError("URL must use HTTPS")

    try:
        client = NotteClient()
        with client.Session() as session:
            session.execute(type="goto", url=url)
            data = session.scrape()
        return {"success": True, "data": data}
    except Exception as e:
        return {"success": False, "error": str(e), "error_type": type(e).__name__}
```

To end a run as `rejected` for a deliberate refusal, or to tell the caller a retry may help, raise a typed error. See [Expected failures](/docs/functions/errors).

## Check that it worked

The deploy script prints a function ID and version. The function appears in the [Notte Console](https://console.notte.cc) under **Functions**. [Call it](/docs/functions/run) once to confirm it returns what you expect.

## Troubleshooting

### The upload is rejected because of an import

The import check refuses modules with process, filesystem or socket access, and packages that are not in the runtime. The error lists what is allowed. Remove the import, or upload with `restricted=False` if you need `os` to read secrets.

### A secret is missing during the run

Check the secret's name under **Settings > Function Secrets**, and check for it at the start of `run()`, for example with `[v for v in ["API_KEY", "WEBHOOK_URL"] if not os.environ.get(v)]`, and return an error that names the missing ones.

### The run fails when `run()` returns

`run()` may have returned a value that is not JSON-serializable, such as a `datetime` or a Pydantic model. Convert it with `.isoformat()` or `.model_dump()`.
