---
title: CAPTCHA solving
description: Let Notte detect and solve reCAPTCHA, hCaptcha, Cloudflare Turnstile, press-and-hold and text CAPTCHAs, or trigger a solve yourself and handle a failure.
type: guide
reviewed: 2026-12-08
readFirst:
  - stealth/proxies
related:
  - stealth/proxies
  - observability/live-view
  - sessions/configuration
  - troubleshooting
---

Notte detects CAPTCHAs on the page and solves them in the background while your code runs. Solving is on by default (`solve_captchas=True`), so most automations need no extra code. When you know a page has a challenge, you can also trigger a solve with the `captcha_solve` action and check the result.

Solving works best together with [proxies](/docs/stealth/proxies) and Notte's built-in fingerprint, which are also on by default.

## Before you begin

Put your Notte API key in the `NOTTE_API_KEY` environment variable, then install the SDK.

```bash tab=Python
pip install notte-sdk
```

```bash tab=TypeScript
npm install notte-sdk
```

Notte solves these challenges:

- reCAPTCHA v2, checkbox and image challenges
- hCaptcha, checkbox and image challenges
- Cloudflare Turnstile
- Press-and-hold challenges
- Text CAPTCHAs, where you read distorted characters and type them

It does not solve every challenge, custom or proprietary CAPTCHA systems, or heavily distorted text.

## Solve CAPTCHAs automatically

Keep `solve_captchas` on and drive the page as usual. When an action triggers a challenge, Notte solves it before the next action runs.

```python tab=Python file=auto_solve.py
from notte_sdk import NotteClient

client = NotteClient()

with client.Session(solve_captchas=True, open_viewer=True) as session:
    session.execute(type="goto", url="https://www.google.com/recaptcha/api2/demo")
    # Any challenge on the page is solved in the background
    session.execute(type="wait", time_ms=5000)
```

```typescript tab=TypeScript file=auto_solve.ts
import { NotteClient } from "notte-sdk";

const client = new NotteClient();

await client.Session({ solve_captchas: true, open_viewer: true }).use(async (session) => {
  await session.execute({ type: "goto", url: "https://www.google.com/recaptcha/api2/demo" });
  // Any challenge on the page is solved in the background
  await session.execute({ type: "wait", time_ms: 5000 });
});
```

Python SDK actions that a challenge blocks wait for the solve and then run. If an action already ran and triggered a challenge, the SDK waits without running it again. Direct Playwright or CDP calls do not take part in this waiting, so add your own waits when you drive the page over CDP. This needs a backend version that supports CAPTCHA polling.

Short, human-like pauses before and after a protected action also help:

```python file=realistic_delays.py
import time

from notte_sdk import NotteClient

client = NotteClient()

with client.Session(solve_captchas=True) as session:
    page = session.page
    page.goto("https://example.com/protected")
    time.sleep(2)

    page.fill('input[name="email"]', "user@example.com")
    time.sleep(1)

    # A challenge triggered here is solved before the flow continues
    page.click('button[type="submit"]')
```

When you drive the page with Playwright, wait for the page the flow should reach, and treat a timeout as a possible failed solve:

```python file=monitor_failures.py
from notte_sdk import NotteClient

client = NotteClient()

with client.Session(solve_captchas=True) as session:
    page = session.page
    page.goto("https://example.com/protected")

    try:
        page.click('button[type="submit"]')
        page.wait_for_url("**/success", timeout=30000)  # 30 seconds
    except Exception as e:
        print(f"Captcha solving may have failed: {e}")
```

## Trigger a solve and check the result

Use the `captcha_solve` action with a `captcha_type` such as `recaptcha` or `text`. Set `raise_on_failure` to `False` to read the result instead of catching an exception.

```python tab=Python file=recaptcha_solve.py
from notte_sdk import NotteClient

client = NotteClient()

with client.Session(solve_captchas=True, open_viewer=True) as session:
    session.execute(type="goto", url="https://nopecha.com/captcha/recaptcha#easy")

    result = session.execute(
        type="captcha_solve",
        captcha_type="recaptcha",
        raise_on_failure=False,
    )
    if not result.success:
        raise RuntimeError(f"reCAPTCHA solve failed: {result.message}")

    print("Solved")
```

```typescript tab=TypeScript file=recaptcha_solve.ts
import { NotteClient } from "notte-sdk";

const client = new NotteClient();

await client.Session({ solve_captchas: true, open_viewer: true }).use(async (session) => {
  await session.execute({ type: "goto", url: "https://nopecha.com/captcha/recaptcha#easy" });

  const result = await session.execute(
    { type: "captcha_solve", captcha_type: "recaptcha" },
    { raiseOnFailure: false },
  );
  if (!result.success) {
    throw new Error(`reCAPTCHA solve failed: ${result.message}`);
  }

  console.log("Solved");
});
```

A text CAPTCHA shows distorted letters, numbers or a short phrase and asks you to type them into a field. Pass `captcha_type="text"`, then submit the form:

```python file=text_captcha_solve.py
from notte_sdk import NotteClient

DEMO_URL = "https://captcha.com/demos/features/captcha-demo.aspx#"
VALIDATE_SELECTOR = 'internal:role=button[name="Validate"i]'
client = NotteClient()

with client.Session(solve_captchas=True, proxies=True, open_viewer=True) as session:
    session.execute(type="goto", url=DEMO_URL)

    result = session.execute(
        type="captcha_solve",
        captcha_type="text",
        raise_on_failure=False,
    )
    if not result.success:
        raise RuntimeError(f"Text CAPTCHA solve failed: {result.message}")

    session.execute(type="click", selector=VALIDATE_SELECTOR)
```

The examples come from the [reCAPTCHA](https://www.notte.cc/templates/captcha-bot-handling/basic-recaptcha) and [text CAPTCHA](https://www.notte.cc/templates/captcha-bot-handling/basic-text-captcha) templates.

## Set how long to wait for a solve

A solve can take a while. The SDK polls one ongoing solve with short requests, and repeated `captcha_solve` calls join that solve instead of starting a new one. The total wait defaults to three minutes and is separate from ordinary request timeouts.

```python tab=Python
from notte_sdk import NotteClient

client = NotteClient(captcha_timeout_seconds=300)
```

```typescript tab=TypeScript
import { NotteClient } from "notte-sdk";

const client = new NotteClient({ captchaTimeoutSeconds: 300 });
```

A terminal solver failure, a page change or the end of the wait budget follows the usual `raise_on_failure` behavior. Polling does not restart the solve, so call `captcha_solve` again instead of restarting the session to wait for the same challenge. Waiting does not extend the session's maximum lifetime. For CAPTCHA-heavy runs, also raise `idle_timeout_minutes` and `max_duration_minutes` (see [Configuration](/docs/sessions/configuration)).

## Check that it worked

Watch the session in the [live view](/docs/observability/live-view) with `open_viewer=True`: the challenge is checked and the page moves on. In code, `result.success` is `True` after `captcha_solve`, or the next step of your flow (a URL change, a success message) happens. Afterward, the session's [recording](/docs/observability/recordings) shows the solve. Test against the challenge type your target site uses: a solve on a demo page does not guarantee one on your site.

## Troubleshooting

### `captcha_rejected`

The site rejected the answer and showed the CAPTCHA again. The result has `code="captcha_rejected"`, and `session.execute()` raises `CaptchaRejectedError` (from `notte_sdk.errors` in Python, `notte-sdk` in TypeScript), a subclass of the error other CAPTCHA failures raise. Start a new session instead of retrying on the same page.

### `captcha_check_timeout`

An action waited for a CAPTCHA check that did not finish within the request's time. When the result has `action_executed: false`, the action did not run, so send it again.

### CAPTCHAs are not solved

`solve_captchas` is `False`, the challenge type is not supported, or the site has other bot detection. Turn solving on, keep proxies on, and watch the run in the live view to see which challenge appears.

### The session ends while a CAPTCHA is solving

The session hit its idle timeout or maximum duration. Raise `idle_timeout_minutes` and `max_duration_minutes` for pages with slow challenges.
