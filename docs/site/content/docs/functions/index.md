---
title: Functions
description: Deploy a browser automation as an API endpoint that Notte hosts, and call it from code, cURL, a webhook or a cron schedule.
type: overview
reviewed: 2026-12-08
readFirst:
  - get-started/code
related:
  - functions/deploy
  - functions/run
  - functions/schedules
  - functions/manage
---

A Notte Function turns a browser task into an API you can call from Python, TypeScript or HTTP. Describe the task to a [coding agent](#build-with-a-coding-agent) and it can explore the site, write the Python script and test it for you. Once deployed, the script runs on demand or on a [schedule](/docs/functions/schedules) without the coding agent.

## Build with a coding agent

Start with a task you do by hand. Give the agent an example URL and the result you want. It can work out which steps to automate, which values should become inputs and how to check the output.

[Set up Notte](/docs/get-started/agent-setup) in Claude Code, Codex or Cursor, then try this prompt.

```text tab="Coding agent"
I want to check page titles across a list of websites.
Open https://example.com in a Notte browser and inspect the page.
Write page_title.py as a Notte Function with run(url: str).
Find the page title and return it as JSON with a title field.

Test it locally on https://example.com and https://www.iana.org.
Show me the code and both results before deploying.
```

Check that the first result is `{"title": "Example Domain"}` and that the second matches the other page’s title. If a site shows a login screen, ask the agent to detect it and [report the failure](/docs/functions/errors) instead of returning the login page’s title.

## How it works

Here’s one implementation of the prompt. Each call opens a [cloud browser](/docs/sessions), reads the title and closes the session when the `with` block ends.

```python file=page_title.py
from notte_sdk import NotteClient


def run(url: str) -> dict[str, str]:
    """Return the title of the page at the supplied URL."""
    client = NotteClient()
    with client.Session(idle_timeout_minutes=5, max_duration_minutes=15) as session:
        session.execute(type="goto", url=url)
        return {"title": session.evaluate_js("document.title")}
```

1. **[Deploy the file](/docs/functions/deploy).** Notte gives you a function ID. Uploading changes creates a new version under the same ID.
2. **[Call the function](/docs/functions/run).** Pass `{"url": "https://example.com"}` as `variables`. Each key maps to a parameter of `run()`.
3. **[Inspect the run](/docs/functions/manage).** Read the JSON result, check the logs or replay the browser session in the [Console](https://console.notte.cc).

## When to use a function

Use a function when you want to run the same automation with different inputs, share it with your team or let another service trigger it. For a one-off task, you can run the same Python code locally against a [session](/docs/sessions).

## Common uses

| Use | How |
| - | - |
| Scheduled scraping, such as a daily price check | Deploy, then add a schedule like `0 9 ? * * *` (9:00 UTC every day) |
| An API endpoint for another service | `POST /functions/{function_id}/runs/start` with `variables` |
| A webhook receiver | Point the external service at the same URL with your API key headers |
| Batch processing | Open several sessions inside `run()`, for example with a `ThreadPoolExecutor` |

## Guides

[Watch the Functions walkthrough](https://www.youtube.com/watch?v=jzbsfX-2qzY) or learn how to [handle expected failures](/docs/functions/errors).
