---
title: "Sessions"
description: "Create a remote browser session and every method on it: execute, observe, scrape, cookies, replay and more."
type: reference
reviewed: 2026-12-08
related:
  - reference/python
  - reference/api
  - get-started/code
---
Creating and using a browsing session

Sessions provide a context manager for browser automation:

```python file=session.py
from notte_sdk import NotteClient

client = NotteClient()

# The session is automatically stopped when the context manager is exited
with client.Session(idle_timeout_minutes=2) as session:
    status = session.status()
    print(status)
```

## Usage

See more operations on sessions:

- [Scrape](/docs/reference/python/session#scrape): Get the relevant information from a page

- [Observe](/docs/reference/python/session#observe): Retrieve information and available actions on a page

- [Execute](/docs/reference/python/session#execute): Take action on a page

## Parameters

You can use the default parameters to create your session, or customize them:

- **`session_id`** (`str | None`, default `None`)
- **`storage`** (`RemoteFileStorage | None`, default `None`): File Storage to attach to the session
- **`perception_type`** (`'fast' | 'deep'`, default `fast`): Default perception type for `observe()`. Defaults to `'fast'`. `'deep'` is deprecated and removed on December 1, 2026; use `'fast'`.
- **`cookie_file`** (`str | Path | None`, default `None`)
- **`raise_on_failure`** (`bool`, default `True`)
- **`open_viewer`** (`bool`, default `False`): Whether to open the live viewer when the session starts (default: False). This controls only the viewer popup and is independent of the browser environment.
- **`advanced_stealth`** (`bool`)
- **`block_ads`** (`bool`)
- **`dialog_policy`** (`'auto' | 'client'`): Who answers JavaScript dialogs. "auto" (default): Notte dismisses alert, confirm and prompt and accepts beforeunload. "client": your CDP client accepts or dismisses them; Notte dismisses one nobody answers within 10 seconds.
- **`os`** (`'windows' | 'macos' | 'android' | None`): The operating system the session's browser presents: windows, macos or android. When unset, each session gets one at random among those the environment offers. An android session is a phone with a mobile viewport and touch input; its viewport comes from the device, so it cannot be combined with viewport\_width, viewport\_height or aspect\_ratio.
- **`record_session`** (`bool`, default `true`): Defaults to true. Set to false at session creation to disable saved replay for the entire session. Live View remains available.
- **`log_session`** (`bool`, default `true`): Defaults to true. Set to false at session creation to disable saved browser activity and network logs for the entire session. Usage metering remains available.
- **`solve_captchas`** (`bool`): Whether to try to automatically solve captchas
- **`max_duration_minutes`** (`int`): Maximum session lifetime in minutes (absolute maximum).
- **`idle_timeout_minutes`** (`int`): Idle timeout in minutes. Session closes after this period of inactivity.
- **`proxies`** (`list[NotteProxy | ExternalProxy | TailnetProxy | SecretProxy] | list[NotteProxyDict | ExternalProxyDict | TailnetProxyDict | SecretProxyDict] | bool | ProxyGeolocationCountry | 'ad' | 'ae' | 'af' | 'ag' | 'ai' | 'al' | 'am' | 'ao' | 'ar' | 'at' | 'au' | 'aw' | 'az' | 'ba' | 'bb' | 'bd' | 'be' | 'bf' | 'bg' | 'bh' | 'bi' | 'bj' | 'bm' | 'bn' | 'bo' | 'bq' | 'br' | 'bs' | 'bt' | 'bw' | 'by' | 'bz' | 'ca' | 'cd' | 'cg' | 'ch' | 'ci' | 'cl' | 'cm' | 'cn' | 'co' | 'cr' | 'cu' | 'cv' | 'cw' | 'cy' | 'cz' | 'de' | 'dj' | 'dk' | 'dm' | 'do' | 'dz' | 'ec' | 'ee' | 'eg' | 'es' | 'et' | 'fi' | 'fj' | 'fr' | 'ga' | 'gb' | 'gd' | 'ge' | 'gf' | 'gg' | 'gh' | 'gi' | 'gm' | 'gn' | 'gp' | 'gq' | 'gr' | 'gt' | 'gu' | 'gw' | 'gy' | 'hk' | 'hn' | 'hr' | 'ht' | 'hu' | 'id' | 'ie' | 'il' | 'im' | 'in' | 'iq' | 'ir' | 'is' | 'it' | 'je' | 'jm' | 'jo' | 'jp' | 'ke' | 'kg' | 'kh' | 'kn' | 'kr' | 'kw' | 'ky' | 'kz' | 'la' | 'lb' | 'lc' | 'lk' | 'lr' | 'ls' | 'lt' | 'lu' | 'lv' | 'ly' | 'ma' | 'md' | 'me' | 'mf' | 'mg' | 'mk' | 'ml' | 'mm' | 'mn' | 'mo' | 'mq' | 'mr' | 'mt' | 'mu' | 'mv' | 'mw' | 'mx' | 'my' | 'mz' | 'na' | 'nc' | 'ne' | 'ng' | 'ni' | 'nl' | 'no' | 'np' | 'nz' | 'om' | 'pa' | 'pe' | 'pf' | 'pg' | 'ph' | 'pk' | 'pl' | 'pr' | 'ps' | 'pt' | 'py' | 'qa' | 're' | 'ro' | 'rs' | 'ru' | 'rw' | 'sa' | 'sc' | 'sd' | 'se' | 'sg' | 'si' | 'sk' | 'sl' | 'sm' | 'sn' | 'so' | 'sr' | 'ss' | 'st' | 'sv' | 'sx' | 'sy' | 'sz' | 'tc' | 'tg' | 'th' | 'tj' | 'tm' | 'tn' | 'tr' | 'tt' | 'tw' | 'tz' | 'ua' | 'ug' | 'us' | 'uy' | 'uz' | 'vc' | 've' | 'vg' | 'vi' | 'vn' | 'ye' | 'za' | 'zm' | 'zw'`): List of custom proxies to use for the session. If True, the default proxies will be used.
- **`browser_type`** (`'chromium' | 'chrome' | 'firefox' | 'chrome-nightly' | 'chrome-turbo' | 'chrome-nitro'`): The browser type to use. chrome-nitro starts a managed Chrome Nitro session.
- **`user_agent`** (`str | None`): The user agent to use for the session
- **`chrome_args`** (`list`): Overwrite the chrome instance arguments
- **`viewport_width`** (`int | None`): The width of the viewport
- **`viewport_height`** (`int | None`): The height of the viewport
- **`aspect_ratio`** (`'5:4' | '16:9' | None`): Viewport shape preset ("5:4" or "16:9"). Cannot be combined with viewport\_width/viewport\_height.
- **`profile`** (`SessionProfileDict | SessionProfile | None`): Browser profile configuration for state persistence.
- **`web_bot_auth`** (`bool`)
- **`extra_http_headers`** (`dict[str, str] | None`)
- **`vault_id`** (`str | None`)
- **`auth_ids`** (`list`): Up to 10 unique Managed Auth connection IDs. The API verifies them inline and can return an authenticating session while login continues.
- **`wait_for_authentication`** (`bool`, default `True`): Defaults to True. The SDK waits for authentication readiness through short API calls before returning from start or entering a context manager. When False, start returns after inline verification; call wait\_for\_auth() before browser actions if login is pending.
- **`auth_retry`** (`int`, default `0`): Number of additional retries for transient managed-auth login failures, from 0 to 2. Each retry verifies the session again before submitting credentials. A blocked connection permits one explicit login attempt.

## act

```python
result = session.act("type {{query}} in the search box", variables={"query": "Ada"})
print(result.status, result.confidence)
```

Runs one [AI action](/docs/control/ai-actions) and returns an [ActResult](/docs/reference/python/types#actresult). Pass `dry_run=True` to preview the step. Use `min_confidence` to reject uncertain decisions. A blocked step raises `NoActionFoundError` when `raise_on_failure` is enabled.

## choose

```python
choice = session.choose("Which plan is selected?", ["free", "pro", "enterprise"])
print(choice.choice, choice.confidence)
```

Returns a [Choice](/docs/reference/python/types#choice) without interacting with the page. Pass a sequence of strings or a dictionary mapping each key to its description.

## check

```python
probability = session.check("Is the user signed in?")
```

Returns a `float` between 0 and 1 for a yes/no question about the page. Like `choose()`, this reads the page without taking an action. Cloud calls to all three methods incur model usage.

## cdp_url

Get the Chrome DevTools Protocol WebSocket URL for the session

This URL can be used to connect to the browser's debugging interface.

Here is an example how to connect to playwright using the notte session cdp url:

```python file=cdp_playwright.py
from notte_sdk import NotteClient
from patchright.sync_api import sync_playwright

client = NotteClient()
with client.Session(proxies=False) as session:
    # get cdp url
    cdp_url = session.cdp_url()
    with sync_playwright() as p:
        browser = p.chromium.connect_over_cdp(cdp_url)
        page = browser.contexts[0].pages[0]
        _ = page.goto("https://www.google.com", wait_until="domcontentloaded")
        screenshot = page.screenshot(path="screenshot.png")
        assert screenshot is not None
```

### Returns

`str`: The WebSocket URL for the Chrome DevTools Protocol.

### Raises

* `ValueError`: If the session hasn't been started yet (no session\_id available).

## debug_info

Get detailed debug information for the session

### Returns

[`SessionDebugResponse`](/docs/reference/python/types#sessiondebugresponse): Debug information for the session.

### Raises

* `ValueError`: If the session hasn't been started yet (no session\_id available).

## execute

Executes an action on the current session page

This method allows you to interact with web elements by performing various actions
like clicking, filling forms, navigating, scrolling, and more. You can provide
actions either as structured action objects or by specifying action parameters directly.

```python
from notte_sdk import actions

# Execute an action from observe() results
obs = session.observe()
action = obs.space.first()  # Get first available action
result = session.execute(action)

# Execute a click action by element ID.
# Pseudo observe output: [B1] button "Submit"
# Only use IDs that appear in your live observe() output.
result = session.execute(type="click", id="B1")

# Execute a fill action by element ID.
# Pseudo observe output: [I1] input "Email"
# Only use IDs that appear in your live observe() output.
result = session.execute(type="fill", id="I1", value="user@example.com")

# Execute browser navigation
result = session.execute(type="goto", url="https://example.com")
```

**Action Types:**

**Browser Actions** (always available):

* `goto`: Navigate to a URL
* `go_back`: Go back to previous page
* `go_forward`: Go forward to next page
* `reload`: Reload current page
* `scroll_up`/`scroll_down`: Scroll the page
* `wait`: Wait for specified milliseconds
* `press_key`: Press keyboard keys
* `mouse_click`/`mouse_move`/`mouse_drag`: Pointer input at viewport coordinates, for canvas, WebGL
  or 3D content without element IDs. Coordinates are CSS viewport pixels: a screenshot's
  pixels at device scale 1 (divide by the scale otherwise)

**Interaction Actions** (require element ID from observe):

* `click`: Click on an element
* `fill`: Fill input fields with text
* `upload_file`: upload files to file inputs
* etc.

Do not write interaction code with guessed element IDs, selectors, or field names.
Element IDs must come from a live `observe()` call, and selectors/field names should
be validated against the actual page before they are used in automation.

**Using Playwright Selectors:**

Instead of element IDs, you can use Playwright selectors to target elements:

```python
session.execute(type="fill", selector="internal:text="Email"", value="test@example.com")
```

This syntax also supports Xpath (e.g. `xpath=/html/body/div[3]/div/button[1]`) or CSS selectors (e.g. `css=button.submit`).

> Note that we strongly advice to use selectors over IDs for automations because IDs are dependent on the page structure and can change over time.

### Parameters

- **`action`** (`BaseAction | None`, default `None`)
- **`raise_on_failure`** (`bool | None`, default `None`): If true, will raise if we could not execute the action
- **`kwargs`** (`Any`, required)

### Returns

[`ExecutionResult`](/docs/reference/python/types#executionresult): Result containing execution details, any errors,         and the updated session state.

### Raises

* `Exception`: If raise\_on\_failure is True and the action execution fails.

## fetch

Issue an HTTP request from the page the session is on and return the response

The request runs inside the browser through `fetch()`, so it carries the
page's cookies, the session's proxy and the browser's own network
fingerprint. A relative `url` resolves against the current page, which
also makes it same-origin; a cross-origin URL is subject to CORS exactly
as in a browser tab, so `goto` the target origin first. Redirects are
followed and the final URL is on `response.url`. The result is a standard
`requests.Response`: a non-2xx status is returned, not raised, and
`response.raise_for_status()` raises `requests.HTTPError`. A network
failure surfaces as the JavaScript error.

`json` is serialised as the body with an `application/json` content type,
`data` as a form body when it is a mapping or verbatim when it is a string.

```python
session.execute(type="goto", url="https://en.wikipedia.org/wiki/Main_Page")
summary = session.fetch("/api/rest_v1/page/summary/Main_Page").json()
```

### Parameters

- **`url`** (`str`, required)
- **`method`** (`str`, default `GET`)
- **`headers`** (`Mapping[str, str] | None`, default `None`)
- **`params`** (`Mapping[str, Any] | None`, default `None`)
- **`json`** (`Any`, default `None`)
- **`data`** (`str | Mapping[str, Any] | None`, default `None`)
- **`timeout`** (`float | None`, default `None`)

### Returns

[`Response`](/docs/reference/python/types#response)

## get_cookies

Gets cookies from the session

```python
import json
cookies = session.get_cookies() # get the cookies from the session
with open("cookies.json", "w") as f:
    json.dump(cookies, f) # save the cookies to a json file
```

### Returns

`list`\[[`CookieDict`](/docs/reference/python/types#cookiedict)]: The response containing the list of cookies in the session.

### Raises

* `ValueError`: If the session hasn't been started yet (no session\_id available).

## observe

Observes the current session page

**Observation Response:**

* a list of actions that can be taken on the page (e.g. click on a button, scroll, etc.)
* a screenshot of the page (base64 encoded)
* some metadata about the page (title, url, etc.)

```python
# Observe the page
obs = session.observe()
# Select an action from the list of interactible elements on the page
actions = obs.space.interaction_actions
# display the action space as a string to be able to visualize it
print(obs.space.description)
# get the screenshot
screenshot = obs.screenshot.bytes()
# or the same screenshot with the interactive elements outlined and labelled with their ids
highlighted = obs.screenshot.highlighted()
```

Once you have selected an action (either manually or using an LLM), you can execute it with:

```python
session.execute(action)
```

Use [act](#act) to run a natural-language instruction. For the removal of deep perception and `instructions`, see [Observe migration](/docs/control/observe-migration).

### Parameters

- **`min_nb_actions`** (`int | None`) — Minimum number of actions to list before stopping.
- **`max_nb_actions`** (`int`) — Maximum number of actions to list.
- **`perception_type`** — Use the default, `"fast"`.

### Returns

[Observation](/docs/reference/python/types#observation) describes the current page. Read `observation.space.actions` to inspect available actions.

## offset

Get the trajectory offset of the session

This is useful to start an agent that remembers information about steps
that happened before it started.

**Example:**

```python
offset = session.offset()
```

### Returns

`int`: The session trajectory offset

### Raises

* `ValueError`: If the session hasn't been started yet (no session\_id available).

## replay

Get presigned URLs for the session replay

**Example:**

```python
replay = session.replay()
print(replay.mp4_url)  # Presigned URL for MP4 download
replay.download("session.mp4")
```

By default this polls until the replay is ready. Set `wait=False`
to fail immediately if the replay is not yet available.

### Parameters

- **`wait`** (`bool`, default `True`): If True (default), poll until the replay is ready.
- **`timeout`** (`float`, default `240.0`): Maximum seconds to wait (default 240).
- **`poll_interval`** (`float`, default `5.0`): Seconds between polling attempts (default 5).

### Returns

[`ReplayResponse`](/docs/reference/python/types#replayresponse): Presigned URLs for HLS playlist and MP4 download.

### Raises

* `ValueError`: If the session hasn't been started yet (no session\_id available).
* `TimeoutError`: If the replay does not become available within `timeout` seconds.

## scrape

Scrape the current page data

This endpoint is a wrapper around the `session.scrape` method that automatically starts a new session, goes to the given URL, and scrapes the page.

**Example:**

```python
from notte_sdk import NotteClient

client = NotteClient()
with client.Session() as session:
    session.execute(type="goto", url="https://www.google.com")
    markdown = session.scrape(only_main_content=False)
```

With structured data:

```python
from notte_sdk import NotteClient
from pydantic import BaseModel

# Define your Pydantic model
...

client = NotteClient()
with client.Session() as session:
    session.execute(type="goto", url="https://www.notte.cc")
    data = session.scrape(
        response_format=Product,
        instructions="Extract the products names and prices"
    )
```

### Parameters

- **`raise_on_failure`** (`bool`, default `True`)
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

[`StructuredData[BaseModel]`](/docs/reference/python/types#structureddata) | [`BaseModel`](https://docs.pydantic.dev/latest/api/base_model/) | `Dict`\[`str`, `Any`] | `str`:     Extracted data as structured data, markdown text, or a StructuredData wrapper when     `raise_on_failure=False`.

## set_cookies

Uploads cookies to the session

Accepts either cookies (list of dicts) or cookie\_file (json file path) as argument.

```python file=upload_cookies.py
from typing import Any

from notte_sdk import NotteClient

# Upload cookies for github.com to automatically login
cookies: list[dict[str, Any]] = [
    {
        "name": "sb-db-auth-token",
        "value": "base64-cookie-value",
        "domain": "github.com",
        "path": "/",
        "expires": 9778363203.913704,
        "httpOnly": False,
        "secure": False,
        "sameSite": "Lax",
    }
]

client = NotteClient()
with client.Session() as session:
    _ = session.set_cookies(cookies=cookies)  # type: ignore[arg-type]  # can also set cookie_file="path/to/cookies.json"
    session.execute(type="goto", url="https://github.com/nottelabs/notte")
```

### Parameters

- **`cookies`** (`list[CookieDict] | None`, default `None`): The list of cookies (can be obtained from session.get\_cookies)
- **`cookie_file`** (`str | Path | None`, default `None`): The path to the cookie file (json format)

### Returns

[`SetCookiesResponse`](/docs/reference/python/types#setcookiesresponse): The response from the upload cookies request.

### Raises

* `ValueError`: If both cookies and cookie\_file are provided, or if neither is provided.
* `ValueError`: If the session hasn't been started yet (no session\_id available).

## start

Start the session using the configured request

This method sends a start request to the API and logs the session ID
upon successful start.

**Example:**

```python
from notte_sdk import NotteClient

client = NotteClient()
session = client.Session()
session.start()
```

> Note that we strongly recommend using the `with` statement to start and stop the session to avoid any issues with session cleanup.

**Example:**

```python
from notte_sdk import NotteClient

client = NotteClient()
with client.Session() as session:
    session.execute(type="goto", url="https://www.notte.cc")
```

### Parameters

- **`tries`** (`int`, default `3`)
- **`wait_for_authentication`** (`bool | None`, default `None`)

### Returns

`None`

### Raises

* `ValueError`: If the session request is invalid.

## status

Get the current status of the session

This method is useful if you want to check if the current session is active or not (or when it has been started/stopped).

**Example:**

```python
status = session.status()
```

### Returns

[`SessionResponse`](/docs/reference/python/types#sessionresponse): The current status information of the session.

### Raises

* `ValueError`: If the session hasn't been started yet (no session\_id available).

## stop

Stop the session and clean up resources

This method sends a close request to the API and verifies that the session
was properly closed. It logs the session closure and raises an error if
the session fails to close.

**Example:**

```python
from notte_sdk import NotteClient

client = NotteClient()
session = client.Session()
session.start()
session.stop()
```

> Note that we strongly recommend using the `with` statement to start and stop the session to avoid any issues with session cleanup.

**Example:**

```python
from notte_sdk import NotteClient

client = NotteClient()
with client.Session() as session:
    session.execute(type="goto", url="https://www.notte.cc")
```

### Parameters

- **`close_reason`** (`'manual' | 'error'`, default `manual`)

### Returns

`None`

### Raises

* `ValueError`: If the session hasn't been started (no session\_id available).
* `RuntimeError`: If the session fails to close properly.

## viewer

Open the viewer for the session based on the viewer_type

### Returns

`None`

## viewer_browser

Opens live session replay in browser (frame by frame) in a new browser tab

**Example:**

```python
session.viewer_browser()
```

### Returns

`None`

## viewer_cdp

Open a browser tab with the debug URL for visualizing the session

This method opens the default web browser to display the session's debug interface.

### Returns

`None`

### Raises

* `ValueError`: If the session hasn't been started yet (no session\_id available).
