---
title: "Actions"
description: "Every action type that session.execute() accepts, with its fields."
type: reference
reviewed: 2026-12-08
related:
  - reference/python
  - reference/api
  - get-started/code
---
## CaptchaSolveAction

Solve a CAPTCHA challenge on the current page

CRITICAL: Use this action as soon as you notice a captcha.

**Example:**

```python
session.execute(type="captcha_solve", captcha_type="recaptcha")
session.execute(type="captcha_solve")  # Auto-detect captcha type
```

### Fields

- **`type`** (`'captcha_solve'`, default `captcha\_solve`)
- **`category`** (`str`, default `Special Browser Actions`)
- **`description`** (`str`, default `Solve a CAPTCHA challenge on the current page. CRITICAL: Use this action as soon as you notice a captcha`)
- **`captcha_type`** (`'recaptcha' | 'hcaptcha' | 'image' | 'text' | 'auth0' | 'cloudflare' | 'datadome' | 'arkose labs' | 'geetest' | 'press&hold' | 'unknown' | None`)

### Module

`notte_core.actions.actions`

## CheckAction

Check a checkbox

Use `True` to check, `False` to uncheck.

**Example:**

```python
session.execute(type="check", id="terms-checkbox", value=True)
session.execute(type="check", id="newsletter-checkbox", value=False)
```

### Fields

- **`type`** (`'check'`, default `check`)
- **`category`** (`str`, default `Interaction Actions`)
- **`description`** (`str`, default ``Check a checkbox. Use `True` to check, `False` to uncheck``)
- **`id`** (`str`)
- **`selector`** (`str | NodeSelectors | None`)
- **`press_enter`** (`bool | None`)
- **`text_label`** (`str | None`)
- **`accessible_name`** (`str | None`)
- **`param`** (`ActionParameter | None`, default `name='value' type='bool' default=None values=\[]`)
- **`timeout`** (`int`, default `15000`): Action timeout in milliseconds
- **`value`** (`bool`, required)

### Module

`notte_core.actions.actions`

## ClickAction

Click on an element of the current page

**Example:**

```python
session.execute(type="click", id="submit-button")
```

### Fields

- **`type`** (`'click'`, default `click`)
- **`category`** (`str`, default `Interaction Actions`)
- **`description`** (`str`, default `Click on an element of the current page`)
- **`id`** (`str`)
- **`selector`** (`str | NodeSelectors | None`)
- **`press_enter`** (`bool | None`)
- **`text_label`** (`str | None`)
- **`accessible_name`** (`str | None`)
- **`param`** (`ActionParameter | None`)
- **`timeout`** (`int`, default `15000`): Action timeout in milliseconds

### Module

`notte_core.actions.actions`

## DownloadFileAction

Download files from interactive elements

Use with any clickable download file element, including button, a, span, div. CRITICAL: Use only this for file download, do not use click.

**Example:**

```python
session.execute(type="download_file", id="download-button")
session.execute(type="download_file", id="report-link")
# Use the following selection if you want to download a raw PDF, DOCX, file.
session.execute(type="download_file", id="html")
```

### Fields

- **`type`** (`'download_file'`, default `download\_file`)
- **`category`** (`str`, default `Interaction Actions`)

**description** `str` (default: Download files from interactive elements. Use with any clickable element which triggers a download, including button, a, div. This action can also be used to download pages which are raw files (ex. PDF viewer). CRITICAL: Use only this for file download, DO NOT use click.)

- **`id`** (`str`)
- **`selector`** (`str | NodeSelectors | None`)
- **`press_enter`** (`bool | None`)
- **`text_label`** (`str | None`)
- **`accessible_name`** (`str | None`)
- **`param`** (`ActionParameter | None`)
- **`timeout`** (`int`, default `15000`): Action timeout in milliseconds

### Module

`notte_core.actions.actions`

## EmailReadAction

Read recent emails from the mailbox

Not a browser action: read the persona inbox directly instead.

**Example:**

```python
import datetime as dt

emails = persona.emails(limit=5, only_unread=True)
emails = persona.wait_for_emails(timedelta=dt.timedelta(minutes=5), timeout=120)
```

### Fields

- **`type`** (`'email_read'`, default `email\_read`)
- **`category`** (`str`, default `Special Browser Actions`)
- **`description`** (`str`, default `Read recent emails from the mailbox.`)
- **`limit`** (`int`, default `10`): Max number of emails to return
- **`timedelta`** (`timedelta | None`, default `0:05:00`): Return only emails that are not older than `timedelta`
- **`only_unread`** (`bool`, default `True`): Return only previously unread emails

### Module

`notte_core.actions.actions`

## EmailVerificationReadAction

Read a recent verification code or link from a workspace mailbox

**Example:**

```python
session.execute(type="email_verification_read", mailbox_id="mbx_123", sender_domain="example.com")
```

### Fields

- **`type`** (`'email_verification_read'`, default `email\_verification\_read`)
- **`category`** (`str`, default `Special Browser Actions`)
- **`description`** (`str`, default `Read a recent verification code or link from an approved sender domain.`)
- **`mailbox_id`** (`str`, required): Workspace mailbox connection to read the verification email from
- **`sender_domain`** (`str`, required): Sender domain to search, such as example.com
- **`max_age_seconds`** (`int`, default `300`): Maximum age of the verification email in seconds

### Module

`notte_core.actions.actions`

## EvaluateJsAction

Evaluate JavaScript code on the current page and return the result

Useful for extracting structured data from a page without LLM processing.

The code is evaluated as a JavaScript expression. For simple cases use a single expression.
For multi-statement logic, use an IIFE (Immediately Invoked Function Expression):
`(() => { /* statements */ return result; })()`

You will not get any output from console.log(), so simply use the return value if your goal is to gather information

**Example:**

```python
title = session.evaluate_js("document.title")
links = session.evaluate_js("Array.from(document.querySelectorAll('a')).map(a => a.href)")
count = session.evaluate_js("(() => { const els = document.querySelectorAll('a'); return els.length; })()")
```

`session.evaluate_js(code)` returns the evaluated string directly (objects and
arrays as JSON, a JS `null` as the string `"null"`) and raises on failure with
the actual JavaScript error. The action form
`session.execute(type="evaluate_js", code=...)` returns the `ExecutionResult`
envelope instead

### Fields

- **`type`** (`'evaluate_js'`, default `evaluate\_js`)
- **`category`** (`str`, default `Special Browser Actions`)

**description** `str` (default: Evaluate JavaScript code on the current page and return the result. For simple cases, provide a single expression (e.g. `document.title`). For multi-statement code, wrap in an IIFE: `(() =\> \{ ...; return result; \})()`)

- **`code`** (`str`, required): The JavaScript code to evaluate on the page. Use a single expression or an IIFE for multi-statement code.

### Module

`notte_core.actions.actions`

## FillAction

Fill an input field with a value

**Example:**

```python
session.execute(type="fill", id="email-input", value="user@example.com")
session.execute(type="fill", id="name-input", value="John Doe", clear_before_fill=False)
```

### Fields

- **`type`** (`'fill'`, default `fill`)
- **`category`** (`str`, default `Interaction Actions`)
- **`description`** (`str`, default `Fill an input field with a value`)
- **`id`** (`str`)
- **`selector`** (`str | NodeSelectors | None`)
- **`press_enter`** (`bool | None`)
- **`text_label`** (`str | None`)
- **`accessible_name`** (`str | None`)
- **`param`** (`ActionParameter | None`, default `name='value' type='str' default=None values=\[]`)
- **`timeout`** (`int`, default `15000`): Action timeout in milliseconds
- **`value`** (`str | ValueWithPlaceholder`, required)
- **`clear_before_fill`** (`bool`, default `True`)

### Module

`notte_core.actions.actions`

## FormFillAction

Fill a form with multiple values

Critical: If you detect a form on a page, try to use this action at first, and otherwise use the regular fill action.

The `form_fill` action requires field keys that match the page's actual field mapping.
Do not guess keys from labels or HTML alone; use live observation or generated function
code to confirm the field mapping first.

**Example:**

```python
# Field keys must come from the observed form mapping, not guesses.
session.execute(type="form_fill", value={"email": "user@example.com", "first_name": "John", "last_name": "Doe"})
```

### Fields

- **`type`** (`'form_fill'`, default `form\_fill`)
- **`category`** (`str`, default `Special Browser Actions`)
- **`description`** (`str`, default `Fill a form with multiple values. Important: If you detect a form requesting personal information, try to use this action at first, and otherwise use the regular fill action. CRITICAL: If this action fails once, use the regular form fill instead.`)
- **`value`** (`Dict['title' | 'first_name' | 'middle_name' | 'last_name' | 'full_name' | 'email' | 'company' | 'address1' | 'address2' | 'address3' | 'city' | 'state' | 'postal_code' | 'country' | 'phone' | 'cc_name' | 'cc_number' | 'cc_exp_month' | 'cc_exp_year' | 'cc_exp' | 'cc_cvv' | 'username' | 'password' | 'current_password' | 'new_password' | 'totp', str | ValueWithPlaceholder]`, required)

### Module

`notte_core.actions.actions`

## GoBackAction

Go back to the previous page (in current tab)

**Example:**

```python
session.execute(type="go_back")
```

### Fields

- **`type`** (`'go_back'`, default `go\_back`)
- **`category`** (`str`, default `Special Browser Actions`)

**description** `str` (default: Go back to the previous page (in current tab))

### Module

`notte_core.actions.actions`

## GoForwardAction

Go forward to the next page (in current tab)

**Example:**

```python
session.execute(type="go_forward")
```

### Fields

- **`type`** (`'go_forward'`, default `go\_forward`)
- **`category`** (`str`, default `Special Browser Actions`)

**description** `str` (default: Go forward to the next page (in current tab))

### Module

`notte_core.actions.actions`

## GotoAction

Goto to a URL (in current tab)

`wait_until` picks the navigation event to wait for, as in Playwright: `load`
(the default) waits for the page and its subresources, `domcontentloaded` for
the HTML to be parsed, `commit` for the first response bytes, `networkidle`
for the network to go quiet. `commit` and `domcontentloaded` also skip the
settle wait that follows a load, which makes them the cheap choice when the
page is only needed as an origin for `session.fetch()`.

**Example:**

```python
session.execute(type="goto", url="https://www.google.com")
session.execute(type="goto", url="https://www.google.com", wait_until="commit")
```

### Fields

- **`type`** (`'goto'`, default `goto`)
- **`category`** (`str`, default `Special Browser Actions`)

**description** `str` (default: Goto to a URL (in current tab))

- **`url`** (`str`, required)
- **`wait_until`** (`'commit' | 'domcontentloaded' | 'load' | 'networkidle' | None`)

### Module

`notte_core.actions.actions`

## GotoNewTabAction

Goto to a URL (in new tab)

**Example:**

```python
session.execute(type="goto_new_tab", url="https://www.example.com")
```

### Fields

- **`type`** (`'goto_new_tab'`, default `goto\_new\_tab`)
- **`category`** (`str`, default `Special Browser Actions`)

**description** `str` (default: Goto to a URL (in new tab))

- **`url`** (`str`, required)

### Module

`notte_core.actions.actions`

## MouseClickAction

Click at a point of the viewport, for content without element ids: canvas, WebGL or 3D scenes, maps

**Example:**

```python
session.execute(type="mouse_click", x=640, y=360)
session.execute(type="mouse_click", x=640, y=360, click_count=2)  # double click
```

### Fields

- **`type`** (`'mouse_click'`, default `mouse\_click`)
- **`category`** (`str`, default `Special Browser Actions`)

**description** `str` (default: Click at viewport coordinates (x, y), read from a screenshot. Use it for canvas, WebGL or 3D content that has no element id)

- **`x`** (`float`, required): Horizontal coordinate in CSS pixels from the top-left corner of the viewport, as in a screenshot at device scale 1
- **`y`** (`float`, required): Vertical coordinate in CSS pixels from the top-left corner of the viewport, as in a screenshot at device scale 1
- **`button`** (`'left' | 'right' | 'middle'`, default `left`)
- **`click_count`** (`int`, default `1`): 1 for a click, 2 for a double click

### Module

`notte_core.actions.actions`

## MouseDragAction

Press at (from_x, from_y), move to (to_x, to_y) in `steps` moves, and release: drag, swipe or rotate

canvas, WebGL or 3D objects, sliders and drag-and-drop targets.

**Example:**

```python
session.execute(type="mouse_drag", from_x=300, from_y=400, to_x=900, to_y=400)  # swipe right
session.execute(type="mouse_drag", from_x=640, from_y=500, to_x=640, to_y=200, steps=50, hold_ms=200)
```

### Fields

- **`type`** (`'mouse_drag'`, default `mouse\_drag`)
- **`category`** (`str`, default `Special Browser Actions`)

**description** `str` (default: Press at viewport coordinates (from\_x, from\_y), move to (to\_x, to\_y) and release: swipe, drag or rotate canvas, WebGL or 3D objects and sliders)

- **`from_x`** (`float`, required): Horizontal start coordinate in CSS pixels from the top-left corner of the viewport, as in a screenshot at device scale 1
- **`from_y`** (`float`, required): Vertical start coordinate in CSS pixels from the top-left corner of the viewport, as in a screenshot at device scale 1
- **`to_x`** (`float`, required): Horizontal end coordinate in CSS pixels from the top-left corner of the viewport, as in a screenshot at device scale 1
- **`to_y`** (`float`, required): Vertical end coordinate in CSS pixels from the top-left corner of the viewport, as in a screenshot at device scale 1
- **`steps`** (`int`, default `25`): Number of intermediate pointer moves: more steps make a smoother, slower gesture
- **`button`** (`'left' | 'right' | 'middle'`, default `left`)
- **`hold_ms`** (`int`, default `0`): Time to hold the button down before moving, in milliseconds

### Module

`notte_core.actions.actions`

## MouseMoveAction

Move the pointer without pressing a button, to trigger hover effects

With `from_x`/`from_y`, the pointer
first jumps to that point, then sweeps to (x, y): a hover trail across canvas or WebGL objects.

**Example:**

```python
session.execute(type="mouse_move", x=640, y=360)  # hover a point
session.execute(type="mouse_move", from_x=200, from_y=360, x=1000, y=360, steps=40)  # sweep across
```

### Fields

- **`type`** (`'mouse_move'`, default `mouse\_move`)
- **`category`** (`str`, default `Special Browser Actions`)

**description** `str` (default: Move the pointer to viewport coordinates (x, y) without pressing, optionally sweeping from (from\_x, from\_y): hover effects on canvas, WebGL or 3D content)

- **`x`** (`float`, required): Horizontal coordinate in CSS pixels from the top-left corner of the viewport, as in a screenshot at device scale 1
- **`y`** (`float`, required): Vertical coordinate in CSS pixels from the top-left corner of the viewport, as in a screenshot at device scale 1
- **`from_x`** (`float | None`): Start of the sweep (horizontal); omit to move from the current pointer position
- **`from_y`** (`float | None`): Start of the sweep (vertical); omit to move from the current pointer position
- **`steps`** (`int`, default `25`): Number of intermediate pointer moves: more steps make a smoother, slower gesture

### Module

`notte_core.actions.actions`

## PressKeyAction

Press a keyboard key: e

g. 'Enter', 'Backspace', 'Insert', 'Delete', etc.

**Example:**

```python
session.execute(type="press_key", key="Enter")
```

### Fields

- **`type`** (`'press_key'`, default `press\_key`)
- **`category`** (`str`, default `Special Browser Actions`)
- **`description`** (`str`, default `Press a keyboard key: e.g. 'Enter', 'Backspace', 'Insert', 'Delete', etc.`)
- **`key`** (`str`, required)

### Module

`notte_core.actions.actions`

## ReloadAction

Reload the current page

**Example:**

```python
session.execute(type="reload")
```

### Fields

- **`type`** (`'reload'`, default `reload`)
- **`category`** (`str`, default `Special Browser Actions`)
- **`description`** (`str`, default `Reload the current page`)

### Module

`notte_core.actions.actions`

## ScrapeAction

Record of a `session

scrape()\` call in the session trajectory. Not executable: scrape with the method.

**Example:**

```python
markdown = session.scrape()
markdown = session.scrape(only_main_content=True)
data = session.scrape(instructions="Extract product title and price")
```

### Fields

- **`type`** (`'scrape'`, default `scrape`)
- **`category`** (`str`, default `Special Browser Actions`)
- **`description`** (`str`, default ``Scrape the current page data in text format. If `instructions` is null then the whole page will be scraped. Otherwise, only the data that matches the instructions will be scraped. Instructions should be given as natural language, e.g. 'Extract the title and the price of the product'``)
- **`instructions`** (`str | None`)
- **`only_main_content`** (`bool`, default `False`): Whether to only scrape the main content of the page. If True, navbars, footers, etc. are excluded.
- **`selector`** (`str | None`): Playwright selector to scope the scrape to. Only content inside this selector will be scraped.
- **`scrape_links`** (`bool`, default `True`): Whether to scrape links from the page. Links are scraped by default.
- **`scrape_images`** (`bool`, default `False`): Whether to scrape images from the page.
- **`ignored_tags`** (`list[str] | None`): HTML tags to ignore from the page.
- **`response_format`** (`Dict[str, Any] | None`): JSON schema dict for structured output. Agent can provide a schema to extract structured data.

### Module

`notte_core.actions.actions`

## ScrollDownAction

Scroll down by a given amount of pixels

Use `null` for scrolling down one page.

**Example:**

```python
session.execute(type="scroll_down", amount=500)  # Scroll down 500 pixels
session.execute(type="scroll_down")  # Scroll down one page
session.execute(type="scroll_down", selector="#results", amount=500)  # Scroll a container
```

### Fields

- **`type`** (`'scroll_down'`, default `scroll\_down`)
- **`category`** (`str`, default `Special Browser Actions`)
- **`description`** (`str`, default ``Scroll down by a given amount of pixels. Use `null` for scrolling down one page``)
- **`amount`** (`int | None`)
- **`selector`** (`str | None`): Optional selector for the scroll container, including iframe paths.

### Module

`notte_core.actions.actions`

## ScrollUpAction

Scroll up by a given amount of pixels

Use `None` for scrolling up one page.

**Example:**

```python
session.execute(type="scroll_up", amount=500)  # Scroll up 500 pixels
session.execute(type="scroll_up")  # Scroll up one page
session.execute(type="scroll_up", selector="#results", amount=500)  # Scroll a container
```

### Fields

- **`type`** (`'scroll_up'`, default `scroll\_up`)
- **`category`** (`str`, default `Special Browser Actions`)
- **`description`** (`str`, default ``Scroll up by a given amount of pixels. Use `null` for scrolling up one page``)
- **`amount`** (`int | None`)
- **`selector`** (`str | None`): Optional selector for the scroll container, including iframe paths.

### Module

`notte_core.actions.actions`

## SelectDropdownOptionAction

Select an option from a dropdown

The `id` field should be set to the select element's id. Then you can either set the `value` field to the option's text or the `option_id` field to the option's `id`.

**Example:**

```python
session.execute(type="select_dropdown_option", id="country-select", value="United States")
session.execute(type="select_dropdown_option", id="size-select", value="Large")
```

### Fields

- **`type`** (`'select_dropdown_option'`, default `select\_dropdown\_option`)
- **`category`** (`str`, default `Interaction Actions`)
- **`description`** (`str`, default ``Select an option from a dropdown. The `id` field should be set to the select element's id. Then you can either set the `value` field to the option's text or the `option_id` field to the option's `id`.``)
- **`id`** (`str`)
- **`selector`** (`str | NodeSelectors | None`)
- **`press_enter`** (`bool | None`)
- **`text_label`** (`str | None`)
- **`accessible_name`** (`str | None`)
- **`param`** (`ActionParameter | None`, default `name='value' type='str' default=None values=\[]`)
- **`timeout`** (`int`, default `15000`): Action timeout in milliseconds
- **`value`** (`str | ValueWithPlaceholder`, required)

### Module

`notte_core.actions.actions`

## SmsReadAction

Read sms messages received recently

Not a browser action: read the persona inbox directly instead.

**Example:**

```python
import datetime as dt

sms = persona.sms(limit=10, only_unread=True)
sms = persona.wait_for_sms(timedelta=dt.timedelta(minutes=5), timeout=120)
```

### Fields

- **`type`** (`'sms_read'`, default `sms\_read`)
- **`category`** (`str`, default `Special Browser Actions`)
- **`description`** (`str`, default `Read sms messages received recently.`)
- **`limit`** (`int`, default `10`): Max number of sms to return
- **`timedelta`** (`timedelta | None`, default `0:05:00`): Return only sms that are not older than `timedelta`
- **`only_unread`** (`bool`, default `True`): Return only previously unread sms

### Module

`notte_core.actions.actions`

## SwitchTabAction

Switch to a tab (identified by its index)

**Example:**

```python
session.execute(type="switch_tab", tab_index=1)
```

### Fields

- **`type`** (`'switch_tab'`, default `switch\_tab`)
- **`category`** (`str`, default `Special Browser Actions`)

**description** `str` (default: Switch to a tab (identified by its index))

- **`tab_index`** (`int`, required)

### Module

`notte_core.actions.actions`

## UploadFileAction

Upload file to interactive element with file path

Use with any upload file element, including button, input, a, span, div. CRITICAL: Use only this for file upload, do not use click.

In cloud sessions, `file_path` accepts a session file's filename or a public HTTP(S)
file URL, including signed URLs. URL files are downloaded on the API server and
attached without navigating away from the form. Downloads do not use browser
cookies, browser proxy settings, or custom authentication headers. They are
temporary and are not added to the session's persistent file catalog.

URL support requires the cloud backend feature; it does not require an SDK update.
Standalone local sessions retain their existing storage/path behavior and do not
gain URL downloading. To use a local file with a cloud session, first upload it
with `session.storage.upload()` and pass the returned filename.

**Example:**

```python
# Cloud session: attach an existing session file by filename.
session.execute(type="upload_file", selector='input[type="file"]', file_path="document.pdf")
# Cloud session: download and attach a public or signed HTTP(S) URL.
session.execute(
    type="upload_file",
    selector='input[type="file"]',
    file_path="https://example.com/document.pdf",
)
```

### Fields

- **`type`** (`'upload_file'`, default `upload\_file`)
- **`category`** (`str`, default `Interaction Actions`)
- **`description`** (`str`, default `Upload file to interactive element with file path. Use with any upload file element, including button, input, a, span, div. CRITICAL: Use only this for file upload, do not use click.`)
- **`id`** (`str`)
- **`selector`** (`str | NodeSelectors | None`)
- **`press_enter`** (`bool | None`)
- **`text_label`** (`str | None`)
- **`accessible_name`** (`str | None`)
- **`param`** (`ActionParameter | None`, default `name='file\_path' type='str' default=None values=\[]`)
- **`timeout`** (`int`, default `15000`): Action timeout in milliseconds
- **`file_path`** (`str`, required)

### Module

`notte_core.actions.actions`

## WaitAction

Wait for a given amount of time (in milliseconds)

**Example:**

```python
session.execute(type="wait", time_ms=2000)
```

### Fields

- **`type`** (`'wait'`, default `wait`)
- **`category`** (`str`, default `Special Browser Actions`)

**description** `str` (default: Wait for a given amount of time (in milliseconds))

- **`time_ms`** (`int`, required): The amount of time to wait in milliseconds (max 30 seconds)

### Module

`notte_core.actions.actions`
