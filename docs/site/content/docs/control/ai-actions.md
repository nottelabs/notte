---
title: AI actions
description: Run one natural-language step with act, ask typed questions about the page with choose and check, and fall back to exact browser actions with execute.
type: guide
reviewed: 2026-12-08
readFirst:
  - control
related:
  - control/cdp
  - logins/vaults
  - control/observe-migration
---

`act("accept the cookies")` observes the page, lets a model pick one operation and its target element, and runs it. `choose()` and `check()` ask the same model a typed question about the page. The model never writes selectors or code: Notte turns the page into multiple-choice questions, rejects any answer that is not one of the options, and maps the chosen option to a Notte action. Use AI actions for steps where the page changes too often for a fixed selector, and [`execute()`](#run-an-exact-action) for everything else. [Control interfaces](/docs/control) compares all the ways to drive a session.

## Before you begin

Put your API key in `NOTTE_API_KEY`, and install the SDK:

```bash tab=Python
pip install notte-sdk
```

```bash tab=TypeScript
npm install notte-sdk
```

On a cloud session, the API runs the step next to the browser and makes the model calls itself. You need no model key and no `notte[llm]`, and the calls are billed as LLM usage. The decider is TypeSafe's Jev model through OpenRouter, and text for fields is written by `google/gemini-3.1-flash-lite`. To run `act()` on a local browser with your own model keys, see [Run on a local session](#run-on-a-local-session). In Python, `act()`, `choose()` and `check()` are methods of the session. In TypeScript, call them through `client.sessions` with the session ID.

## Run one step

`act()` runs exactly one step: one click, one typed value, one selection, one scroll, one key press. It returns an `ActResult` whose `status` says what happened.

```python tab=Python file=act.py
from notte_sdk import NotteClient

client = NotteClient()

with client.Session() as session:
    session.execute(type="goto", url="https://en.wikipedia.org/wiki/Main_Page")
    result = session.act("type Ada Lovelace in the search box")
    print(result.status, result.action, result.confidence)
```

```typescript tab=TypeScript file=act.mts
import { NotteClient } from "notte-sdk";

const client = new NotteClient();

await client.Session().use(async (session) => {
  await session.execute({ type: "goto", url: "https://en.wikipedia.org/wiki/Main_Page" });
  const result = await client.sessions.act(session.getId()!, {
    instruction: "type Ada Lovelace in the search box",
  });
  console.log(result.status, result.action, result.confidence);
});
```

```bash tab=cURL
curl -X POST "https://api.notte.cc/sessions/$SESSION_ID/page/act" \
  -H "Authorization: Bearer $NOTTE_API_KEY" \
  -H "Content-Type: application/json" \
  -d '{"instruction": "type Ada Lovelace in the search box"}'
```

`status` is one of:

| `status` | Meaning |
| - | - |
| `executed` | The action ran. `execution` has its result. |
| `proposed` | `dry_run` was set. The action was chosen but did not run. |
| `done` | The instruction is already satisfied. Nothing ran. |
| `blocked` | No operation can make progress, or the confidence was below `min_confidence`. Nothing ran. |
| `stale` | The page kept changing between the decision and the action. Nothing ran. |

The result also has:

| Field | Meaning |
| - | - |
| `action`, `execution` | The Notte action and its `ExecutionResult`. |
| `operation`, `target` | The chosen operation (`CLICK`, `TYPE_TEXT`, `SELECT`, `CLOSE_DIALOG`, `SCROLL_DOWN`, ...) and element ID (`B1`, or `I3:2` for the second option of a select). |
| `value` | The text typed, as the model wrote it, with `{{variables}}` not substituted. |
| `confidence`, `probabilities` | The decider's confidence and the probability of each candidate target. |
| `timings` | Milliseconds spent observing, deciding, writing text, re-checking the page and executing. |
| `fingerprint` | A hash of the page the decision was taken on. |

The operations `act()` can pick are: click, type, select an option, close a dialog that covers the page, close an open suggestion list, scroll, press Enter, go back and wait. In Python, `blocked` raises `NoActionFoundError` unless you pass `raise_on_failure=False`; the default follows the session's `raise_on_failure`. An action that fails to run raises as `session.execute()` does.

With `solve_captchas=True`, the default, a CAPTCHA on the page is solved before the step and after its action, as for `execute()`.

When neither the instruction, the page nor the history gives a value for the field the model picked, nothing is typed: the model chooses again without that field, and the skipped field is recorded in the history.

## Keep values away from the model

Write `{{name}}` in the instruction and pass the value in `variables`. Notte substitutes it after the model call, so the value never reaches a model. `value` in the result keeps the template.

```python tab=Python
from notte_sdk import NotteClient

client = NotteClient()

with client.Session() as session:
    session.execute(type="goto", url="https://www.saucedemo.com/")
    session.act("type {{user}} in the username field", variables={"user": "standard_user"})
```

```typescript tab=TypeScript
import { NotteClient } from "notte-sdk";

const client = new NotteClient();

await client.Session().use(async (session) => {
  await session.execute({ type: "goto", url: "https://www.saucedemo.com/" });
  await client.sessions.act(session.getId()!, {
    instruction: "type {{user}} in the username field",
    variables: { user: "standard_user" },
  });
});
```

For passwords and 2FA codes, attach a [vault](/docs/logins/vaults) instead. Credential fields then get vault placeholders, which Notte swaps for the real secrets when the action runs. Values the vault typed are masked again in later model requests.

## Review a step before it runs

Pass `dry_run` to get the chosen action without running it, and `min_confidence` to refuse uncertain decisions. Run a proposed action yourself with `execute()`.

```python tab=Python
from notte_sdk import NotteClient

client = NotteClient()

with client.Session() as session:
    session.execute(type="goto", url="https://www.saucedemo.com/")
    proposal = session.act("click the login button", dry_run=True)
    if proposal.action is not None and (proposal.confidence or 0) > 0.8:
        session.execute(proposal.action)

    result = session.act("open the shopping cart", min_confidence=0.7, raise_on_failure=False)
    print(result.status)
```

```typescript tab=TypeScript
import { NotteClient } from "notte-sdk";

const client = new NotteClient();

await client.Session().use(async (session) => {
  await session.execute({ type: "goto", url: "https://www.saucedemo.com/" });
  const proposal = await client.sessions.act(session.getId()!, {
    instruction: "click the login button",
    dry_run: true,
  });
  console.log(proposal.status, proposal.action, proposal.confidence);

  const result = await client.sessions.act(session.getId()!, {
    instruction: "open the shopping cart",
    min_confidence: 0.7,
  });
  console.log(result.status);
});
```

## Ask about the page

`choose()` picks one of your options and returns a `Choice` with `choice`, `probabilities` and `confidence`. Options can be a list, or a mapping from key to description, such as `{"link": "a login link is visible", "none": "no way to sign in"}`. `check()` returns the probability that a yes/no question holds. Both read the whole page text and run nothing. With an LLM decider on a local session, probabilities are not calibrated: the chosen option gets 1.0, so `check()` returns 0.0 or 1.0.

```python tab=Python
from notte_sdk import NotteClient

client = NotteClient()

with client.Session() as session:
    session.execute(type="goto", url="https://news.ycombinator.com")
    choice = session.choose("What kind of page is this?", ["news aggregator", "online shop", "login page"])
    print(choice.choice, choice.confidence)
    if session.check("Is there a login link?") > 0.8:
        print("login link found")
```

```typescript tab=TypeScript
import { NotteClient } from "notte-sdk";

const client = new NotteClient();

await client.Session().use(async (session) => {
  await session.execute({ type: "goto", url: "https://news.ycombinator.com" });
  const id = session.getId()!;
  const choice = await client.sessions.choose(id, {
    question: "What kind of page is this?",
    options: ["news aggregator", "online shop", "login page"],
  });
  console.log(choice.choice, choice.confidence);
  const { probability } = await client.sessions.check(id, { question: "Is there a login link?" });
  if (probability > 0.8) console.log("login link found");
});
```

## Repeat a step until it is done

`act()` runs one step. For a multi-step instruction, call it again until `status` is no longer `executed`, with a step budget. Notte sends the last 10 `act()` actions of the session to the model, with whether each changed the page and, for an action that failed, its error class (never the error message), so repeating the instruction makes progress instead of retrying a failed action. When an action leaves a page, its history entry also carries the page text observed before leaving, so the model can reuse facts from it, such as a verification code read in another tab, after it returns to a form. Variables and vault values stay masked in this history.

A `WAIT` returns as soon as the page changes and settles, or after 3 seconds. Other actions return once the page has reacted: the requests they started have finished and the page has been quiet for a moment, at most 3 seconds. So the next call sees, for example, the suggestions a search box loads after typing.

```python tab=Python
from notte_sdk import NotteClient

client = NotteClient()

with client.Session() as session:
    session.execute(type="goto", url="https://en.wikipedia.org/wiki/Main_Page")
    for _ in range(10):
        result = session.act("search for Ada Lovelace and open her article", raise_on_failure=False)
        print(result.status, result.operation)
        if result.status != "executed":
            break
```

```typescript tab=TypeScript
import { NotteClient } from "notte-sdk";

const client = new NotteClient();

await client.Session().use(async (session) => {
  await session.execute({ type: "goto", url: "https://en.wikipedia.org/wiki/Main_Page" });
  for (let step = 0; step < 10; step++) {
    const result = await client.sessions.act(session.getId()!, {
      instruction: "search for Ada Lovelace and open her article",
    });
    console.log(result.status, result.operation);
    if (result.status !== "executed") break;
  }
});
```

Also stop when actions stop changing the page. `fingerprint` has no scroll position, so ignore waits and scrolls: if the last four results have the same `fingerprint` and the first three were not `WAIT`, `SCROLL_DOWN` or `SCROLL_UP`, the loop is stuck. The open-source package ships a fuller version that also stops on actions alternating on one element: `from notte_core.act import act_until_done`.

## Understand what the model sees

Each element is named by its accessible name, the name a screen reader announces: its `<label>`, `aria-labelledby`, `aria-label`, a button's text, then `alt`, `title` or `placeholder`. The page is sent as its visible text, with each element shown in place as `[I1] Full name`. A label whose text is the field's name is not repeated as its own line or offered as a separate element.

- Only the elements in the viewport are offered. On a taller page, `act()` decides on the text in the viewport, with a line saying there is more above or below, so the model scrolls to reach the rest.
- `choose()` and `check()` read the whole page text, marked with the part above, in and below the viewport. Past 12,000 characters, it is cut around the current scroll position, not at the top of the page.
- `act()` reads the live state of form controls: the current value of inputs, the checked state and the options of a `<select>`. Long option lists are cut to their first 50 options; such a list is set by typing the label of any of its options, listed or not. A `<select multiple>` takes one option per `act()`, and each selection replaces the previous one.

Three guards keep a decision from doing the wrong thing:

- **Strict answers.** The chosen option must be one of the offered keys, and the probabilities must cover exactly the offered options, sum to 1 and favor the choice. An invalid answer or field value is asked again once. A second one raises `InvalidDecisionError`, or returns `blocked` with `raise_on_failure=False`, and nothing runs.
- **Fresh page.** Right before acting, Notte checks that the page still matches the decision: same URL and same target element (text, value, checked state). This costs a few milliseconds. If the page changed, Notte decides again once, reusing text already written for the same field, then returns `stale`.
- **One decision, one action.** A decision is never reused after the page changed. A `dry_run` proposal runs only if you call `session.execute(result.action)`.

## Run an exact action

When you know the target, `execute()` runs one action with no model involved. Target an element with a CSS or Playwright selector, or with an element ID such as `B1` from the latest `session.observe()`. Use only IDs that the live page returned.

```python tab=Python
from notte_sdk import NotteClient

client = NotteClient()

with client.Session() as session:
    session.execute(type="goto", url="https://www.saucedemo.com/")
    session.execute(type="fill", selector="#user-name", value="standard_user")
    session.execute(type="fill", selector="#password", value="secret_sauce", press_enter=True)
    result = session.execute(type="click", selector="#shopping_cart_container a", raise_on_failure=False)
    print(result.success, result.message)
```

```typescript tab=TypeScript
import { NotteClient } from "notte-sdk";

const client = new NotteClient();

await client.Session().use(async (session) => {
  await session.execute({ type: "goto", url: "https://www.saucedemo.com/" });
  await session.execute({ type: "fill", selector: "#user-name", value: "standard_user" });
  await session.execute({ type: "fill", selector: "#password", value: "secret_sauce", press_enter: true });
  const result = await session.execute(
    { type: "click", selector: "#shopping_cart_container a" },
    { raiseOnFailure: false },
  );
  console.log(result.success, result.message);
});
```

The main action types:

| `type` | Parameters | Does |
| - | - | - |
| `goto` | `url`, `wait_until` | Opens a URL in the current tab. |
| `goto_new_tab` | `url` | Opens a URL in a new tab. |
| `switch_tab` | `tab_index` | Switches to a tab by its zero-based index. |
| `go_back`, `go_forward`, `reload` | | Moves through history, or reloads. |
| `click` | `selector` or `id`, `timeout` | Clicks an element. |
| `fill` | `selector` or `id`, `value`, `clear_before_fill`, `press_enter` | Types into an input or textarea. |
| `check` | `selector` or `id`, `value` | Checks (`true`) or unchecks (`false`) a checkbox. |
| `select_dropdown_option` | `selector` or `id`, `value` | Selects an option by visible text or value. |
| `press_key` | `key` | Presses a key such as `Enter`, `Escape` or `Tab`. |
| `scroll_down`, `scroll_up` | | Scrolls the page. |
| `wait` | `time_ms` | Waits for a number of milliseconds. |
| `upload_file` | `selector` or `id`, `file_path` | Attaches a stored file or a public URL to a file input. `act()` cannot upload files. |
| `download_file` | `selector` or `id` | Downloads the file a link points to. |
| `evaluate_js` | `code` | Runs JavaScript. `session.evaluate_js()` (`evaluateJs()` in TypeScript) returns the result as a string. |

`session.scrape()` reads the page: Markdown by default, or structured data with `instructions` and a response format.

## Run on a local session

The open-source `notte` package runs `act()`, `choose()` and `check()` on a local browser (`notte.Session`) with your own model keys. The methods take the same arguments as on a cloud session, plus `observation`, to decide on an observation you already have, and `decider`, to pass a decider explicitly. Install the deciders with `pip install "notte[llm]"`, or `pip install notte-llm` next to `notte-sdk`, and configure one of:

| Decider | Environment | What decides |
| - | - | - |
| Jev through OpenRouter | `OPENROUTER_API_KEY` (model `~typesafe/jev-latest`) | TypeSafe's Jev classification model, with a calibrated probability per option. |
| Jev on TypeSafe | `TYPESAFE_API_KEY` (optional `TYPESAFE_MODEL`, default `jev-latest`) | The same model, on TypeSafe's API. |
| LLM | `NOTTE_ACT_DECIDER=llm` with `OPENROUTER_API_KEY`, or any OpenAI-compatible endpoint (`NOTTE_LLM_BASE_URL`, `NOTTE_LLM_API_KEY`, `NOTTE_LLM_MODEL`). Model: `NOTTE_ACT_MODEL`, default `google/gemini-3.1-flash-lite`. | Any model on the endpoint, one call per decision with the options as JSON-schema enums. |

`act()` picks the first available: `TYPESAFE_API_KEY`, then an OpenRouter key, then an LLM on another `NOTTE_LLM_*` endpoint. `NOTTE_ACT_DECIDER=jev` or `llm` forces one. With nothing configured, `act()` raises `DeciderNotAvailableError` listing the options. Jev through OpenRouter uses OpenRouter's decisions endpoint (`/api/alpha/decisions`), which is in alpha; if it is unavailable, set `NOTTE_ACT_DECIDER=llm` to use an LLM with the same key.

Jev cannot write text. Text typed into fields is written by a small LLM on the `NOTTE_LLM_*` endpoint (OpenRouter with `OPENROUTER_API_KEY`): `NOTTE_ACT_TEXT_MODEL`, default `google/gemini-3.8-flash` on OpenRouter, else the decision model. With `TYPESAFE_API_KEY` alone, `act()` can click and select but not type. If the writer's provider refuses a value on content-policy grounds, or stays unavailable after retries (rate limit, server error or timeout; not insufficient credits), the decision model (`NOTTE_ACT_MODEL`, else `NOTTE_LLM_MODEL`, default `google/gemini-3.1-flash-lite`) writes it instead. There is no fallback when the writer already is the decision model, as on a custom endpoint without `NOTTE_ACT_TEXT_MODEL`. If the fallback also refuses, the step is `blocked` with the reason.

```bash
export OPENROUTER_API_KEY=...     # Jev through OpenRouter, and the text writer
# optional
export TYPESAFE_API_KEY=...       # Jev on TypeSafe directly
export NOTTE_ACT_DECIDER=llm      # an LLM decides instead of Jev
export NOTTE_ACT_LABELS=html      # show elements as rendered HTML instead of accessible names
```

`NOTTE_ACT_LABELS=html` sends each element's rendered HTML (`<input name="name">`) and the rendered page instead of accessible names. Prefer the default on pages where elements differ only by their label text, such as two checkboxes with the same `name`. With a server whose observations carry no `accessible_name`, names are approximated from the rendered page.

```python file=act_local.py
from notte_llm import JevDecider, LlmDecider, LlmWriter

import notte

# the writer asks `fallback_model` once when its own provider refuses or is unavailable
writer = LlmWriter("google/gemini-3.8-flash", fallback_model="google/gemini-3.1-flash-lite")
jev = JevDecider(route="openrouter", writer=writer)  # OPENROUTER_API_KEY (route="typesafe": TYPESAFE_API_KEY)
llm = LlmDecider("google/gemini-3.1-flash-lite")  # OPENROUTER_API_KEY

with notte.Session() as session:
    session.execute(type="goto", url="https://en.wikipedia.org/wiki/Main_Page")
    typed = session.act("type Ada Lovelace in the search box", decider=jev)
    submitted = session.act("submit the search", decider=llm)
    print(typed.status, submitted.status, typed.timings)
```

Without `decider`, the session uses the environment-based default. A decider is any object with two async methods (`notte_core.act.Decider`): `choose(state, questions) -> Answers` and `write(context) -> str | None`. The question set, prompts and guards are adapted from [jev-ultrafast](https://github.com/browser-use/jev-ultrafast) (MIT License, Copyright (c) 2026 Browser Use).

## Check that it worked

The first example prints `executed`, the action and a confidence between 0 and 1. Open the session in [Sessions](https://console.notte.cc/sessions) in the Console: the recording shows "Ada Lovelace" typed into the search box, and the session's steps list each action.

## Troubleshooting

### `DeciderNotAvailableError` on a local session

No decider is configured. Set `OPENROUTER_API_KEY` or `TYPESAFE_API_KEY`, and install `notte[llm]`.

### `InvalidDecisionError`

The model gave an invalid answer twice. Nothing ran. Rephrase the instruction, or pass `raise_on_failure=False` to get `blocked` instead.

### `NoActionFoundError`, or `status` is `blocked`

No offered operation matched the instruction, or the confidence was below `min_confidence`. Make the instruction more specific, scroll the target into view first (only elements in the viewport are offered), or use `execute()` with a selector.

### `status` is `stale`

The page kept changing between the decision and the action, so nothing ran. Wait for the page to settle, for example with `execute(type="wait", time_ms=2000)`, and call `act()` again.

### `409` from `act()`

A CAPTCHA on the page was still unsolved after a minute, or the session has a vault or payment card that `act()` does not support yet (some such sessions answer `409` for now). Nothing ran. Solve the page state first, or use `execute()` for that step.

### `act()` does not upload a file

File inputs offer no operation to the model, so it answers `BLOCKED` and the message says so. Use `execute(type="upload_file", ...)`. See [Files](/docs/sessions/files).
