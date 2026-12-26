---
title: Control interfaces
description: Compare the ways to drive a Notte session, from SDK actions and AI actions to Playwright over CDP, the CLI and the MCP server.
type: concept
reviewed: 2026-12-08
related:
  - control/cdp
  - control/ai-actions
  - control/playwright-vs-notte
  - reference/python/actions
---

Every interface drives the same kind of session. They differ in who sends the commands and where the browser logic runs. You can mix them: Playwright and Notte's session actions can drive one session at the same time.

| Interface | Who it's for | Page |
| - | - | - |
| SDK session actions (`execute`, `scrape`) | Scripts that know the page: go to a URL, click a selector, fill a field, extract data. | [Browser controls](/docs/control/browser-controls) |
| AI actions (`act`, `choose`, `check`) | Scripts that describe a step in words, or ask a typed question about the page. | [AI actions](/docs/control/ai-actions) |
| CDP with Playwright or Puppeteer | Existing Playwright or Puppeteer code, network interception, events, PDFs. | [CDP and Playwright](/docs/control/cdp), [Puppeteer](/docs/control/puppeteer) |
| CLI (`notte`) | Coding agents and people working in a terminal. | [Agent setup](/docs/get-started/agent-setup) |
| MCP server | Chat clients and agent frameworks that call tools instead of shell commands. | [Agent setup](/docs/get-started/agent-setup#use-the-mcp-server-instead) |

## SDK session actions

`session.execute()` sends one action to the API: `goto`, `click`, `fill`, `select_dropdown_option`, `press_key`, `upload_file`, `scroll_down` and others. A target is a CSS or Playwright selector, or an element ID such as `B1` from `session.observe()`. `session.scrape()` returns the page as Markdown, or as structured data when you pass `instructions` and a response format. The logic runs next to the browser, so each action is one API call.

```python tab=Python file=actions.py
from notte_sdk import NotteClient

client = NotteClient()

with client.Session() as session:
    session.execute(type="goto", url="https://example.com/login")
    session.execute(type="fill", selector="input[name='email']", value="user@example.com")
    session.execute(type="fill", selector="input[name='password']", value="password123")
    session.execute(type="click", selector="button[type='submit']")
    session.execute(type="wait", time_ms=2000)
    print(session.scrape())
```

```typescript tab=TypeScript file=actions.mts
import { NotteClient } from "notte-sdk";

const client = new NotteClient();

await client.Session().use(async (session) => {
  await session.execute({ type: "goto", url: "https://example.com/login" });
  await session.execute({ type: "fill", selector: "input[name='email']", value: "user@example.com" });
  await session.execute({ type: "fill", selector: "input[name='password']", value: "password123" });
  await session.execute({ type: "click", selector: "button[type='submit']" });
  await session.execute({ type: "wait", time_ms: 2000 });
  console.log(await session.scrape());
});
```

### Actions

Every action is a `type` plus its parameters. Element actions take a `selector` (CSS, XPath, or a Playwright selector such as `button:has-text('Submit')`) or an `id` from the latest `observe()` output, such as `B1` or `I1`. Only use IDs that appear in your live `observe()` output.

| `type` | Parameters | What it does |
| - | - | - |
| `goto` | `url`, `wait_until` | Opens a URL. `wait_until` is `load` (default), `domcontentloaded`, `commit` or `networkidle`. `commit` and `domcontentloaded` skip the post-load settle wait, the cheap choice when the page is only an origin for `session.fetch()`. |
| `goto_new_tab` | `url` | Opens a URL in a new tab. |
| `switch_tab` | `tab_index` | Switches to a tab by zero-based index. |
| `go_back`, `go_forward`, `reload` | none | Browser back, forward and reload. |
| `click` | `selector` or `id`, `timeout` | Clicks an element. `timeout` is in milliseconds. |
| `fill` | `selector` or `id`, `value`, `clear_before_fill`, `press_enter` | Fills a text input or textarea. `clear_before_fill` defaults to `true`. |
| `check` | `selector` or `id`, `value` | Checks (`true`) or unchecks (`false`) a checkbox. |
| `select_dropdown_option` | `selector` or `id`, `value` | Selects an option by its visible text or `value` attribute. |
| `press_key` | `key` | Presses a key: `Enter`, `Escape`, `Tab`, `ArrowUp`, `ArrowDown`, `ArrowLeft`, `ArrowRight`, `Backspace`, `Delete` and others. |
| `scroll_down`, `scroll_up` | `selector`, `amount` | Scrolls the page or a container (see below). |
| `upload_file` | `selector` or `id`, `file_path` | Attaches a file to a file input. See [Files](/docs/sessions/files). |
| `download_file` | `selector` or `id` | Downloads a file from a link into the session's [file storage](/docs/sessions/files). |
| `wait` | `time_ms` | Pauses. Notte already waits for page loads and visible elements, so use it only for specific timing. |

Scrolling without a `selector` sends a wheel event at the current pointer position, and fails if neither the page nor a container moves. With a `selector` for a scroll container, including an iframe selector such as `#results`, the action calls `scrollBy` on that container: it emits scroll events without a wheel event or a pointer move. Without `amount`, it scrolls by 70% of the container's height. Reaching the boundary succeeds without scrolling the parent page; a missing target, or a scroll blocked before the boundary, fails.

In a cloud session, `upload_file` takes a stored file name or a public HTTP(S) URL, including a signed URL. Notte downloads URL files on its servers without leaving the form, without the browser's cookies, proxy or authentication headers, and does not add them to the session's file list. Local sessions of the open-source package keep their path behavior.

The [actions reference](/docs/reference/python/actions) lists every action and field.

### Scrape, JavaScript and requests

- `session.scrape()` extracts the page. Pass `instructions` and a Pydantic `response_format` for structured output, and `only_main_content` to leave out headers and footers.
- `session.evaluate_js(code)` runs JavaScript on the page and returns the result as a string, with objects and arrays as JSON. A failing script raises with the JavaScript error.
- `session.fetch(url)` runs the browser's own `fetch()` inside the current page, so the request carries the page's cookies, the session's proxy and the browser's network fingerprint. It takes `method` (`GET` by default), `headers`, `params`, `json`, `data` (sent as is, or form-encoded when a dict) and `timeout` in seconds, and returns a standard `requests.Response`. A relative URL resolves against the page's base URL: the page's own URL, unless a `<base href>` names another. A cross-origin URL is subject to CORS, so `goto` the target origin first. A plain `http:` URL is refused and a redirect raises instead of being followed, so the request never goes over plaintext; `allow_insecure=True` allows both.

```python tab=Python
import json

from notte_sdk import NotteClient

client = NotteClient()

with client.Session() as session:
    session.execute(type="goto", url="https://en.wikipedia.org/wiki/Main_Page")
    title = session.evaluate_js("document.title")
    links = json.loads(session.evaluate_js("Array.from(document.querySelectorAll('a')).map(a => a.href)"))

    # fetch runs inside the page: same cookies, proxy and fingerprint as the browser
    response = session.fetch("/api/rest_v1/page/summary/Main_Page")
    response.raise_for_status()
    print(title, len(links), response.json()["title"])
```

```typescript tab=TypeScript
import { NotteClient } from "notte-sdk";

const client = new NotteClient();

await client.Session().use(async (session) => {
  await session.execute({ type: "goto", url: "https://notte.cc/" });
  const title = await session.evaluateJs("document.title");
  const links = JSON.parse(await session.evaluateJs("Array.from(document.querySelectorAll('a')).map(a => a.href)"));
  console.log(title, links.length);
});
```

Reading a [persona](/docs/logins/personas)'s inbox is not a session action: call `persona.emails()`, `persona.sms()`, `persona.wait_for_emails(timeout=120, only_unread=True)` or `persona.wait_for_sms(...)` while the session drives the page. Listed messages are marked as read.

### Handle a failed action

By default a failed action raises. Pass `raise_on_failure=False` (Python) or `{ raiseOnFailure: false }` (TypeScript) to get a result and branch on `success`, for example for an optional button.

```python tab=Python
from notte_sdk import NotteClient

client = NotteClient()

with client.Session() as session:
    session.execute(type="goto", url="https://example.com")
    result = session.execute(type="click", selector="button.optional", raise_on_failure=False)
    if result.success:
        session.execute(type="click", selector="button.next")
    else:
        print(f"Optional button not found: {result.message}")
```

```typescript tab=TypeScript
import { NotteClient } from "notte-sdk";

const client = new NotteClient();

await client.Session().use(async (session) => {
  await session.execute({ type: "goto", url: "https://example.com" });
  const result = await session.execute({ type: "click", selector: "button.optional" }, { raiseOnFailure: false });
  if (result.success) {
    await session.execute({ type: "click", selector: "button.next" });
  } else {
    console.log("Optional button not found, continuing...");
  }
});
```

Prefer stable, specific selectors: an element's `id` (`#submit-btn`), a data attribute (`button[data-testid='submit']`), an ARIA label (`button[aria-label='Close dialog']`) or a scoped path (`form#login input[name='email']`). Avoid position-based selectors such as `div > div > button:nth-child(3)`, and bare ones such as `input` that can match the wrong element.

## AI actions

`act("accept the cookies")` observes the page, lets a model pick one operation and its target, and runs it. `choose()` returns one of the options you give, and `check()` returns the probability that a yes/no question holds. The model never writes selectors: Notte offers it a fixed set of choices and rejects any answer outside them. Use AI actions for steps where the page changes too often for a fixed selector.

## CDP with Playwright or Puppeteer

Each session exposes a Chrome DevTools Protocol URL, `cdp_url`. Connect any CDP client to it. With CDP, Playwright runs its action logic on your machine and exchanges commands with the remote browser, so each action costs a network round trip. You get the whole Playwright or Puppeteer API, including request interception and events. In Python, `session.page` is already a Playwright page connected over CDP. [Playwright vs Notte actions](/docs/control/playwright-vs-notte) compares the two in detail, and [External providers](/docs/control/external-providers) covers other CDP tools such as Browser Use.

## CLI

The `notte` CLI wraps the API in commands: `notte sessions start`, `notte page goto`, `notte page observe`, `notte page click "@B1"`, `notte page scrape`, `notte sessions stop`. Coding agents use it through the [Notte skill](https://notte.cc/skill.md), and it is the fastest way to explore a site by hand before you write code. Run `notte --help` for every command.

## MCP server

The hosted MCP server at `https://api.notte.cc/mcp` exposes sessions as tools: `manage_browsers`, `browser_action`, `browser_observe`, `browser_scrape`, `browser_screenshot`, and tools for profiles, files and Managed Auth. Use it when your client cannot run shell commands. Prefer the CLI when it can.

## Which one to use

- You already have Playwright or Puppeteer code: use [CDP](/docs/control/cdp). Only the connect line changes.
- You write a new script for a known site: use SDK session actions, and add AI actions for the fragile steps.
- An agent explores a site or runs a one-off task: give it the [CLI or MCP server](/docs/get-started/agent-setup).
- The script works and must run on a schedule or behind an endpoint: deploy it as a [Function](/docs/functions).
