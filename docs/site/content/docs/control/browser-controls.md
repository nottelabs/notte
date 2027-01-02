---
title: Browser controls
description: Navigate, click, fill forms, scroll, transfer files and chain actions with session.execute().
type: guide
reviewed: 2026-12-12
readFirst:
  - get-started/code
related:
  - sessions/configuration
  - sessions/lifecycle
  - reference/python/actions
  - sessions/files
---

Use `session.execute()` to run one browser action at a time. Start with [your first session](/docs/get-started/code), then use the examples below with your own URLs, selectors and files. The example sites illustrate the syntax and may lack the controls shown.

## Navigation Actions

### Goto

Navigate to a URL.

```python tab=Python file=goto.py
from notte_sdk import NotteClient

client = NotteClient()

with client.Session() as session:
    session.execute(type="goto", url="https://example.com")
```

```typescript tab=TypeScript file=goto.ts
import { NotteClient } from 'notte-sdk';

const client = new NotteClient();

const session = client.Session();
await session.use(async () => {
  await session.execute({ type: "goto", url: "https://example.com" });
});
```

**Parameters:**
- `url` (str): The URL to navigate to
- `wait_until` (str, optional): Navigation event to wait for: `load` (default), `domcontentloaded`, `commit` or `networkidle`. `commit` and `domcontentloaded` skip the post-load settle wait, which makes them the cheap choice when the page is only needed as an origin for `session.fetch()`

**Use for:** Opening pages, navigating between pages

### GotoNewTab

Open a URL in a new browser tab.

```python file=goto_new_tab.py
from notte_sdk import NotteClient

client = NotteClient()

with client.Session() as session:
    session.execute(type="goto_new_tab", url="https://example.com/products")
```

**Parameters:**
- `url` (str): The URL to open in a new tab

**Use for:** Opening multiple pages simultaneously, preserving context

### SwitchTab

Switch to a different browser tab.

```python file=switch_tab.py
from notte_sdk import NotteClient

client = NotteClient()

with client.Session() as session:
    # Open multiple tabs
    session.execute(type="goto", url="https://example.com")
    session.execute(type="goto_new_tab", url="https://example.com/products")

    # Switch back to first tab
    session.execute(type="switch_tab", tab_index=0)
```

**Parameters:**
- `tab_index` (int): Zero-based index of the tab to switch to

**Use for:** Managing multiple tabs, comparing content across pages

### GoBack

Navigate back to the previous page.

```python file=go_back.py
from notte_sdk import NotteClient

client = NotteClient()

with client.Session() as session:
    session.execute(type="goto", url="https://example.com")
    session.execute(type="goto", url="https://example.com/products")

    # Go back to homepage
    session.execute(type="go_back")
```

**Use for:** Browser back button functionality, returning to previous pages

### GoForward

Navigate forward in browser history.

```python file=go_forward.py
from notte_sdk import NotteClient

client = NotteClient()

with client.Session() as session:
    session.execute(type="goto", url="https://example.com")
    session.execute(type="goto", url="https://example.com/products")
    session.execute(type="go_back")
    # Now go forward again
    session.execute(type="go_forward")
```

**Use for:** Browser forward button functionality

### Reload

Reload the current page.

```python tab=Python file=reload.py
from notte_sdk import NotteClient

client = NotteClient()

with client.Session() as session:
    session.execute(type="goto", url="https://example.com")
    session.execute(type="reload")
```

```typescript tab=TypeScript file=reload.ts
import { NotteClient } from 'notte-sdk';

const client = new NotteClient();

const session = client.Session();
await session.use(async () => {
  await session.execute({ type: "goto", url: "https://example.com" });
  await session.execute({ type: "reload" });
});
```

**Use for:** Refreshing page content, retrying after errors

## Interaction Actions

### Click

Click on an element.

```python file=click.py
from notte_sdk import NotteClient

client = NotteClient()

with client.Session() as session:
    session.execute(type="goto", url="https://example.com")

    # Click by CSS selector
    session.execute(type="click", selector="button#submit")

    # Pseudo observe output: [B1] button "Submit"
    # Only use IDs that appear in your live observe() output.
    session.execute(type="click", id="B1")

    # Click by text selector
    session.execute(type="click", selector="button:has-text('Submit')")
```

**Parameters:**
- `selector` (str): Selector for the element (CSS, XPath, or Playwright selector such as `button:has-text('Submit')`)
- `id` (str): Element ID from the latest `observe()` output (for example `B1`)
- `timeout` (int, optional): Action timeout in milliseconds

**Use for:** Clicking buttons, links, checkboxes, any clickable element

### Fill

Fill a text input or textarea.

```python file=fill.py
from notte_sdk import NotteClient

client = NotteClient()

with client.Session() as session:
    session.execute(type="goto", url="https://example.com")

    # Fill by selector
    session.execute(type="fill", selector="input[name='email']", value="user@example.com")

    # Pseudo observe output: [I1] input "Email"
    # Only use IDs that appear in your live observe() output.
    session.execute(type="fill", id="I1", value="user@example.com")

    # Fill by placeholder selector
    session.execute(type="fill", selector="input[placeholder='Enter your email']", value="user@example.com")
```

**Parameters:**
- `selector` (str): Selector for the input
- `id` (str): Element ID from the latest `observe()` output (for example `I1`)
- `value` (str): The text to fill
- `clear_before_fill` (bool, optional): Clear the field first (default: True)
- `press_enter` (bool, optional): Press Enter after filling

**Use for:** Filling forms, search boxes, text inputs

### Check

Check or uncheck a checkbox.

```python file=check.py
from notte_sdk import NotteClient

client = NotteClient()

with client.Session() as session:
    session.execute(type="goto", url="https://example.com")

    # Check a checkbox
    session.execute(type="check", selector="input[type='checkbox']#terms", value=True)

    # Uncheck a checkbox
    session.execute(type="check", selector="input[type='checkbox']#newsletter", value=False)
```

**Parameters:**
- `selector` (str): Selector for the checkbox
- `id` (str): Element ID from the latest `observe()` output
- `value` (bool): True to check, False to uncheck

**Use for:** Toggling checkboxes, accepting terms, selecting options

### SelectDropdownOption

Select an option from a dropdown.

```python file=select_dropdown_option.py
from notte_sdk import NotteClient

client = NotteClient()

with client.Session() as session:
    session.execute(type="goto", url="https://example.com")

    # Select by visible text
    session.execute(type="select_dropdown_option", selector="select#country", value="United States")

    # Select by value attribute
    session.execute(type="select_dropdown_option", selector="select#country", value="us")
```

**Parameters:**
- `selector` (str): Selector for the select element
- `id` (str): Element ID from the latest `observe()` output
- `value` (str): Visible text or value attribute of the option to select

**Use for:** Selecting from dropdowns, choosing options

### PressKey

Press a keyboard key.

```python tab=Python file=press_key.py
from notte_sdk import NotteClient

client = NotteClient()

with client.Session() as session:
    session.execute(type="goto", url="https://example.com")

    # Press Enter
    session.execute(type="press_key", key="Enter")

    # Press Escape
    session.execute(type="press_key", key="Escape")

    # Press Tab
    session.execute(type="press_key", key="Tab")
```

```typescript tab=TypeScript file=press_key.ts
import { NotteClient } from 'notte-sdk';

const client = new NotteClient();

const session = client.Session();
await session.use(async () => {
  await session.execute({ type: "goto", url: "https://example.com" });

  // Press Enter
  await session.execute({ type: "press_key", key: "Enter" });

  // Press Escape
  await session.execute({ type: "press_key", key: "Escape" });

  // Press Tab
  await session.execute({ type: "press_key", key: "Tab" });
});
```

**Parameters:**
- `key` (str): Key name (e.g., "Enter", "Escape", "Tab", "ArrowDown")

**Use for:** Keyboard navigation, submitting forms, triggering shortcuts

**Common keys:** Enter, Escape, Tab, ArrowUp, ArrowDown, ArrowLeft, ArrowRight, Backspace, Delete

### EvaluateJs

Evaluate JavaScript code on the current page and return the result. `session.evaluate_js(code)` returns the evaluated string directly (objects and arrays as JSON); a failing script raises with the actual JavaScript error.

```python tab=Python file=eval_js.py
import json

from notte_sdk import NotteClient

client = NotteClient()

with client.Session() as session:
    session.execute(type="goto", url="https://notte.cc/")
    # evaluate_js returns the evaluated string; failures raise with the JS error
    title = session.evaluate_js("document.title")
    # objects and arrays come back as JSON
    links = json.loads(session.evaluate_js("Array.from(document.querySelectorAll('a')).map(a => a.href)"))
```

```typescript tab=TypeScript file=eval_js.ts
import { NotteClient } from 'notte-sdk';

const client = new NotteClient();

const session = client.Session();
await session.use(async () => {
  await session.execute({ type: 'goto', url: 'https://notte.cc/' });
  // evaluateJs returns the evaluated string; failures raise with the JS error
  const title = await session.evaluateJs('document.title');
  // objects and arrays come back as JSON
  const links = JSON.parse(await session.evaluateJs("Array.from(document.querySelectorAll('a')).map(a => a.href)"));
});
```

**Parameters:**
- `code` (str): The JavaScript code to evaluate on the page

**Use for:** Evaluating JavaScript code, extracting data from the page

### Fetch

Issue an HTTP request from the page the session is on. `session.fetch(url)` runs the browser's own `fetch()` inside the current page, so the request carries the page's cookies, the session's proxy and the browser's network fingerprint. A relative URL resolves against the page's base URL, as in any browser tab: the page's own URL, unless a `<base href>` names another, possibly cross-origin, one. A cross-origin URL is subject to CORS as in any browser tab, so `goto` the target origin first. The result is a standard `requests.Response`: `status_code`, `ok`, `headers`, `text`, `url`, `json()` and `raise_for_status()` work as usual.

```python file=fetch.py
from notte_sdk import NotteClient

client = NotteClient()

with client.Session() as session:
    session.execute(type="goto", url="https://en.wikipedia.org/wiki/Main_Page")
    # fetch runs inside the page: same cookies, proxy and fingerprint as the browser
    response = session.fetch("/api/rest_v1/page/summary/Main_Page")
    response.raise_for_status()
    summary = response.json()
```

**Parameters:**
- `url` (str): The URL to request, absolute or relative to the page's base URL
- `method` (str): HTTP method, `GET` by default
- `headers` (dict): Extra request headers
- `params` (dict): Query parameters appended to the URL
- `json` (Any): Body serialised as JSON with an `application/json` content type
- `data` (str | dict): Body sent verbatim, or form-encoded when a dict
- `timeout` (float): Seconds before the request is aborted
- `allow_insecure` (bool): Allow plain `http:` URLs and follow redirects. Off by default: the request carries the page's cookies, headers and body, so an `http:` URL is refused and a redirect raises instead of being followed (a followed redirect could downgrade the request to `http:` before it can be checked). Fetch the final URL directly

**Use for:** Calling a site's own JSON endpoints with the session's cookies and IP, without leaving the browser

## Scrolling Actions

Both scroll actions accept an optional `selector` for a scroll container, including iframe selectors.
For example, pass `selector="#results"` to scroll a results panel. The action calls `scrollBy`
on that container directly, emitting scroll events without sending a wheel event or moving the
pointer. If `amount` is omitted, the action scrolls by 70% of the container's height. Reaching the requested boundary succeeds without moving or scrolling the parent page.
A missing target or a blocked scroll before the boundary still fails.

Without a selector, the action sends a wheel event at the current pointer position and fails
if neither the page nor a container moves.

On touch pages, such as Android sessions, scrolls are swipes instead of wheel events. A scroll without a selector swipes from the middle of the viewport. A scroll with a selector swipes at a point where the container takes the swipe, and calls `scrollBy` on the container when no such point exists or the swipe does not move it.

### ScrollUp

Scroll up on the page.

```python tab=Python file=scroll_up.py
from notte_sdk import NotteClient

client = NotteClient()

with client.Session() as session:
    # Create a page tall enough to scroll.
    session.evaluate_js(
        """(() => {
            document.open();
            document.write('<!doctype html><main>Scroll demo</main>');
            document.close();
            document.body.style.margin = '0';
            document.querySelector('main').style.height = '300vh';
            return document.documentElement.scrollHeight;
        })()"""
    )
    session.execute(type="scroll_down")
    print("Moved down: " + session.evaluate_js("String(window.scrollY > 0)"))
    session.execute(type="scroll_up")
    print("Returned to top: " + session.evaluate_js("String(window.scrollY === 0)"))
```

```typescript tab=TypeScript file=scroll_up.ts
import { NotteClient } from 'notte-sdk';

const client = new NotteClient();

const session = client.Session();
await session.use(async () => {
  // Create a page tall enough to scroll.
  await session.evaluateJs(`(() => {
    document.open();
    document.write('<!doctype html><main>Scroll demo</main>');
    document.close();
    document.body.style.margin = '0';
    document.querySelector('main').style.height = '300vh';
    return document.documentElement.scrollHeight;
  })()`);
  await session.execute({ type: "scroll_down" });
  console.log("Moved down: " + await session.evaluateJs("String(window.scrollY > 0)"));
  await session.execute({ type: "scroll_up" });
  console.log("Returned to top: " + await session.evaluateJs("String(window.scrollY === 0)"));
});
```

**Use for:** Scrolling to top of page, revealing content above

### ScrollDown

Scroll down on the page.

```python tab=Python file=scroll_down.py
from notte_sdk import NotteClient

client = NotteClient()

with client.Session() as session:
    # Create a page tall enough to scroll.
    session.evaluate_js(
        """(() => {
            document.open();
            document.write('<!doctype html><main>Scroll demo</main>');
            document.close();
            document.body.style.margin = '0';
            document.querySelector('main').style.height = '300vh';
            return document.documentElement.scrollHeight;
        })()"""
    )
    session.execute(type="scroll_down")
    print("Moved down: " + session.evaluate_js("String(window.scrollY > 0)"))
```

```typescript tab=TypeScript file=scroll_down.ts
import { NotteClient } from 'notte-sdk';

const client = new NotteClient();

const session = client.Session();
await session.use(async () => {
  // Create a page tall enough to scroll.
  await session.evaluateJs(`(() => {
    document.open();
    document.write('<!doctype html><main>Scroll demo</main>');
    document.close();
    document.body.style.margin = '0';
    document.querySelector('main').style.height = '300vh';
    return document.documentElement.scrollHeight;
  })()`);
  await session.execute({ type: "scroll_down" });
  console.log("Moved down: " + await session.evaluateJs("String(window.scrollY > 0)"));
});
```

**Use for:** Loading lazy content, revealing content below, pagination

## File Actions

### UploadFile

Upload a file to a file input.

```python file=upload_file.py
from notte_sdk import NotteClient

client = NotteClient()

with client.Session() as session:
    session.execute(type="goto", url="https://example.com/upload")

    # Upload a local file to the cloud session, then attach it by filename.
    uploaded = session.storage.upload("/path/to/document.pdf")
    session.execute(type="upload_file", selector="input[type='file']", file_path=uploaded.filename)

    # Or attach a public HTTP(S) file URL directly. Signed URLs also work.
    session.execute(
        type="upload_file",
        selector="input[type='file']",
        file_path="https://example.com/document.pdf",
    )
```

**Parameters:**
- `selector` (str): Selector for the file input
- `id` (str): Element ID from the latest `observe()` output
- `file_path` (str): In cloud sessions, a stored filename or a public HTTP(S) file URL, including signed URLs.

URL files download on the API server without navigating away from the form. They do
not use browser cookies, browser proxy settings, or custom authentication headers,
and are not added to the persistent session file catalog. The cloud backend must
support URL uploads; no SDK update is required. Standalone local sessions keep
their existing storage/path behavior.

**Use for:** Uploading documents, images, any file input

### DownloadFile

Download a file from a link.

```python file=download_file.py
from notte_sdk import NotteClient

client = NotteClient()

with client.Session() as session:
    session.execute(type="goto", url="https://example.com")
    result = session.execute(type="download_file", selector="a.download-link")
    print(f"Downloaded: {result}")
```

**Parameters:**
- `selector` (str): Selector for the download link
- `id` (str): Element ID from the latest `observe()` output

**Use for:** Downloading files, reports, documents

## Wait Action

### Wait

Pause execution for a specified duration.

```python tab=Python file=wait.py
from notte_sdk import NotteClient

client = NotteClient()

with client.Session() as session:
    session.execute(type="goto", url="https://example.com")

    # Wait 2 seconds
    session.execute(type="wait", time_ms=2000)

    # Wait 5 seconds for page to load
    session.execute(type="wait", time_ms=5000)
```

```typescript tab=TypeScript file=wait.ts
import { NotteClient } from 'notte-sdk';

const client = new NotteClient();

const session = client.Session();
await session.use(async () => {
  await session.execute({ type: "goto", url: "https://example.com" });

  // Wait 2 seconds
  await session.execute({ type: "wait", time_ms: 2000 });

  // Wait 5 seconds for page to load
  await session.execute({ type: "wait", time_ms: 5000 });
});
```

**Parameters:**
- `time_ms` (int): Time to wait in milliseconds

**Use for:** Waiting for page loads, animations, dynamic content

**Tip:** Use sparingly. Notte automatically waits for page loads and element visibility. Only use Wait for specific timing requirements.

## Data Extraction

### Scrape

Extract data from the current page.

```python file=scrape.py
from notte_sdk import NotteClient
from pydantic import BaseModel

client = NotteClient()

class Product(BaseModel):
    name: str
    price: float

with client.Session() as session:
    session.execute(type="goto", url="https://example.com")

    # Get page markdown
    markdown = session.scrape()

    # Extract with instructions
    data = session.scrape(instructions="Extract all product names and prices")

    # Structured extraction (wrap list in a model)
    products = session.scrape(response_format=Product, instructions="Extract all products")
```

**Parameters:**
- `instructions` (str): Natural language extraction instructions
- `response_format` (type[BaseModel]): Pydantic model for structured output
- `only_main_content` (bool): Extract only main content, ignore headers/footers

**Use for:** Data extraction, web scraping, content analysis

See [Scraping](/docs/data/fetch) for detailed documentation.

## Reading Emails and SMS

Reading a persona inbox doesn't act on the browser, so it isn't a session action: call the persona directly while the session drives the page.

### SMS

```python file=sms_read.py
from collections.abc import Sequence

from notte_sdk import NotteClient
from notte_sdk.types import SMSResponse

client = NotteClient()

def extract_code(messages: Sequence[SMSResponse]) -> str:
    # Extract verification code from messages
    for msg in messages:
        if msg.body and "code" in msg.body.lower():
            return msg.body
    return ""

# Create persona with phone number
persona = client.Persona(create_phone_number=True)
phone_number = persona.info.phone_number

# Use in session
with client.Session() as session:
    # Trigger SMS (e.g., 2FA code)
    if phone_number:
        session.execute(type="fill", selector="input[name='phone']", value=phone_number)
        session.execute(type="click", selector="button.send-code")

        # Read SMS from persona
        messages = persona.sms()

        # Extract verification code
        code = extract_code(messages)
```

- `persona.sms(limit=..., timedelta=..., only_unread=...)`: list recent SMS
- `persona.wait_for_sms(timeout=120, only_unread=True)`: poll until an SMS arrives

**Use for:** Reading 2FA codes, SMS verification, phone-based authentication

### Emails

```python file=email_read.py
from collections.abc import Sequence

from notte_sdk import NotteClient
from notte_sdk.types import EmailResponse

client = NotteClient()

def extract_link(messages: Sequence[EmailResponse]) -> str:
    # Extract verification link from messages
    for msg in messages:
        if msg.text_content and "verify" in msg.text_content.lower():
            return msg.text_content
    return ""

# Create persona with email
persona = client.Persona()

# Use in session
with client.Session() as session:
    # Trigger email (e.g., verification email)
    session.execute(type="fill", selector="input[name='email']", value=persona.info.email)
    session.execute(type="click", selector="button.send-verification")

    # Read emails from persona
    messages = persona.emails()

    # Extract verification link
    link = extract_link(messages)
```

- `persona.emails(limit=..., timedelta=..., only_unread=...)`: list recent emails
- `persona.wait_for_emails(timeout=120, only_unread=True)`: poll until an email arrives

**Use for:** Reading verification emails, email-based authentication

Listed messages are marked as read. See [Personas](/docs/logins/personas) for details.

## Action Patterns

### Chaining Actions

Execute multiple actions in sequence:

```python file=action_chaining.py
from notte_sdk import NotteClient

client = NotteClient()

with client.Session() as session:
    # Navigation
    session.execute(type="goto", url="https://example.com/login")

    # Form filling
    session.execute(type="fill", selector="input[name='email']", value="user@example.com")
    session.execute(type="fill", selector="input[name='password']", value="password123")

    # Submission
    session.execute(type="click", selector="button[type='submit']")

    # Wait for redirect
    session.execute(type="wait", time_ms=2000)

    # Verify success
    content = session.scrape()
    print(content)
```

### Error Handling

Handle action failures:

```python file=error_handling.py
from notte_sdk import NotteClient

client = NotteClient()

with client.Session() as session:
    session.execute(type="goto", url="https://example.com")

    # Don't raise on failure
    result = session.execute(type="click", selector="button.maybe-exists", raise_on_failure=False)

    if result.success:
        print("Button clicked successfully")
        session.execute(type="click", selector="button.next")
    else:
        print(f"Click failed: {result.message}")
        # Try alternative approach
        session.execute(type="click", selector="button.alternative")
```

### Conditional Actions

Execute actions based on conditions:

```python tab=Python file=conditional_actions.py
from notte_sdk import NotteClient

client = NotteClient()

with client.Session() as session:
    session.execute(type="goto", url="https://example.com")

    # Check if element exists
    result = session.execute(type="click", selector="button.optional", raise_on_failure=False)

    if result.success:
        # Element was there and clicked
        session.execute(type="click", selector="button.next")
    else:
        # Element wasn't there, skip
        print("Optional button not found, continuing...")
```

```typescript tab=TypeScript file=conditional_actions.ts
import { NotteClient } from 'notte-sdk';

const client = new NotteClient();

const session = client.Session();
await session.use(async () => {
  await session.execute({ type: 'goto', url: 'https://example.com' });

  // Check if element exists
  const result = await session.execute({ type: 'click', selector: 'button.optional' }, { raiseOnFailure: false });

  if (result.success) {
    // Element was there and clicked
    await session.execute({ type: 'click', selector: 'button.next' });
  } else {
    // Element wasn't there, skip
    console.log('Optional button not found, continuing...');
  }
});
```

## Selector Strategies

### CSS Selectors

Most flexible and commonly used:

```python file=css_selectors.py
from notte_sdk import NotteClient

client = NotteClient()

with client.Session() as session:
    session.execute(type="goto", url="https://example.com")

    # By ID
    session.execute(type="click", selector="#submit-button")

    # By class
    session.execute(type="click", selector=".btn-primary")

    # By attribute
    session.execute(type="click", selector="button[type='submit']")

    # By combination
    session.execute(type="click", selector="form#login button.submit")

    # By nth-child
    session.execute(type="click", selector="ul li:nth-child(2)")
```

### Direct Attributes

Use direct attribute parameters when available:

```python file=direct_attributes.py
from notte_sdk import NotteClient

client = NotteClient()

with client.Session() as session:
    session.execute(type="goto", url="https://example.com")

    # Pseudo observe output: [B1] button "Submit"
    # Only use IDs that appear in your live observe() output.
    session.execute(type="click", id="B1")

    # By selector
    session.execute(type="click", selector="button[type='submit']")

    # By placeholder selector
    session.execute(type="fill", selector="input[placeholder='Enter email']", value="user@example.com")

    # By ARIA label selector
    session.execute(type="click", selector="button[aria-label='Close dialog']")
```

### Best Practices

**Prefer stable selectors:**

```python file=stable_selectors.py
from notte_sdk import NotteClient

client = NotteClient()

with client.Session() as session:
    session.execute(type="goto", url="https://example.com")

    # Good - uses the element's id attribute
    session.execute(type="click", selector="#submit-btn")

    # Good - uses data attribute
    session.execute(type="click", selector="button[data-testid='submit']")

    # Avoid - fragile position-based
    session.execute(type="click", selector="div > div > button:nth-child(3)")
```

**Use specific selectors:**

```python file=specific_selectors.py
from notte_sdk import NotteClient

client = NotteClient()

with client.Session() as session:
    session.execute(type="goto", url="https://example.com")

    # Good - specific
    session.execute(type="fill", selector="form#login input[name='email']", value="user@example.com")

    # Less specific - might match wrong element
    session.execute(type="fill", selector="input", value="user@example.com")
```

## Common Workflows

### Form Submission

```python file=form_submission.py
from notte_sdk import NotteClient

client = NotteClient()

with client.Session() as session:
    session.execute(type="goto", url="https://example.com/contact")
    session.execute(type="fill", selector="#name", value="John Doe")
    session.execute(type="fill", selector="#email", value="john@example.com")
    session.execute(type="fill", selector="#message", value="Hello!")
    session.execute(type="click", selector="button[type='submit']")
```

### Search and Extract

```python file=search_extract.py
from notte_sdk import NotteClient

client = NotteClient()

with client.Session() as session:
    session.execute(type="goto", url="https://example.com")
    session.execute(type="fill", selector="input[name='search']", value="laptop")
    session.execute(type="press_key", key="Enter")
    session.execute(type="wait", time_ms=2000)

    results = session.scrape(instructions="Extract search results")
    print(results)
```

### Multi-Tab Workflow

```python file=multi_tab.py
from notte_sdk import NotteClient

client = NotteClient()

def process_data(data):
    print(f"Processed: {data[:100]}...")

with client.Session() as session:
    # Open multiple tabs
    session.execute(type="goto", url="https://site1.com")
    session.execute(type="goto_new_tab", url="https://site2.com")
    session.execute(type="goto_new_tab", url="https://site3.com")

    # Extract from each tab
    for tab_index in range(3):
        session.execute(type="switch_tab", tab_index=tab_index)
        data = session.scrape()
        process_data(data)
```

### File Upload and Download

```python file=file_upload_download.py
from notte_sdk import NotteClient

client = NotteClient()

with client.Session() as session:
    session.execute(type="goto", url="https://example.com/upload")

    # Upload file
    session.execute(type="upload_file", selector="input[type='file']", file_path="/path/to/document.pdf")
    session.execute(type="click", selector="button.submit")

    # Wait for processing
    session.execute(type="wait", time_ms=3000)

    # Download result
    result = session.execute(type="download_file", selector="a.download")
    print(f"Downloaded: {result}")
```

## Check that it worked

After navigation, check the URL and page contents in [Live view](/docs/observability/live-view). After a click or form submission, verify the expected page change before running the next action.

## Troubleshooting

- If a selector matches the wrong element, [scope it to the relevant form or container](#selector-strategies).
- If the page changed after you observed it, observe again before using an element ID.
- If a step is optional, [check the result before continuing](#conditional-actions).
