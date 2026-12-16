---
title: Configuration
description: Every option you can set when you start a Notte session, with its type, default and effect.
type: reference
reviewed: 2026-12-08
readFirst:
  - sessions
related:
  - sessions/lifecycle
  - stealth/proxies
  - logins/profiles
  - reference/api/sessions
---

You set session options when you start the session: as keyword arguments of `client.Session()` in Python, as an object in `client.Session({...})` in TypeScript, or as the JSON body of `POST /sessions/start`. The names are the same everywhere. A running session's options cannot change. Active sessions are listed in [Sessions](https://console.notte.cc/sessions) in the Console.

```python tab=Python
from notte_sdk import NotteClient

client = NotteClient()

with client.Session(
    idle_timeout_minutes=10,
    max_duration_minutes=60,
    proxies=True,
    solve_captchas=True,
    viewport_width=1920,
    viewport_height=1080,
) as session:
    session.execute(type="goto", url="https://example.com")
```

```typescript tab=TypeScript
import { NotteClient } from "notte-sdk";

const client = new NotteClient();

await client
  .Session({
    idle_timeout_minutes: 10,
    max_duration_minutes: 60,
    proxies: true,
    solve_captchas: true,
    viewport_width: 1920,
    viewport_height: 1080,
  })
  .use(async (session) => {
    await session.execute({ type: "goto", url: "https://example.com" });
  });
```

```bash tab=cURL
curl -X POST https://api.notte.cc/sessions/start \
  -H "Authorization: Bearer $NOTTE_API_KEY" \
  -H "Content-Type: application/json" \
  -d '{"idle_timeout_minutes": 10, "max_duration_minutes": 60, "proxies": true, "viewport_width": 1920, "viewport_height": 1080}'
```

## Lifetime

| Option | Type | Default | Description |
| - | - | - | - |
| `idle_timeout_minutes` | integer | `3` | Closes the session after this long without any operation. 1 to 30, and no larger than `max_duration_minutes`. `timeout_minutes` is a legacy alias. See [Timeouts](/docs/sessions/lifecycle#timeouts). |
| `max_duration_minutes` | integer | `15` | Closes the session after this long in total. 1 to 1440, subject to the [plan limit](/docs/platform/limits). |
| [`tags`](/docs/sessions/tags) | object | `{}` | Up to 20 key-value strings, such as the end user the session runs for. Keys are 1 to 40 letters, digits, `_`, `.` or `-`; values are 1 to 256 characters. Filter the session list with `tags[<key>]=<value>`. |

## Browser

| Option | Type | Default | Description |
| - | - | - | - |
| `browser_type` | string | `"chromium"` | `chromium`, `chrome`, or `chrome-nitro` for a managed Chrome Nitro session. `chrome-nightly` and `chrome-turbo` are legacy aliases for `chrome`. |
| `os` | string | random | The operating system the browser presents: `windows`, `macos` or `android`. Unset, each session gets one at random among those the environment offers. `android` is a phone with a mobile viewport and touch input. Its [mobile viewport](/docs/embed/mobile) comes from the device, so it cannot be combined with `viewport_width`, `viewport_height` or `aspect_ratio`: the SDK raises a validation error. |
| `viewport_width` | integer | about 1280 | Viewport width in pixels, at least 320. Set it together with `viewport_height`. When neither is set, Notte picks a viewport around 1280x1080, except for Android sessions. |
| `viewport_height` | integer | about 1080 | Viewport height in pixels, at least 500. Set it together with `viewport_width`. |
| `aspect_ratio` | string | none | `"5:4"` or `"16:9"`. Notte fits the largest viewport of this shape in the screen. Cannot be combined with `viewport_width` or `viewport_height`. |
| `user_agent` | string | none | A custom user agent string. |
| `chrome_args` | list of strings | none | Replaces the Chrome launch arguments. For advanced use only. |
| `extra_http_headers` | object | none | Headers sent with every request, as `{name: value}`. |
| `block_ads` | boolean | `true` | Blocks ads and trackers in managed browsers with basic filtering, without cosmetic filtering or injected scriptlets. Does not configure local browsers or externally connected CDP browsers. Turn it off with `block_ads=False` (`block_ads: false` in TypeScript). |
| `dialog_policy` | string | `"auto"` | Who answers JavaScript dialogs. `auto`: Notte dismisses `alert`, `confirm` and `prompt` and accepts `beforeunload`. `client`: your CDP client answers them, and Notte dismisses one nobody answers within 10 seconds. See [CDP and Playwright](/docs/control/cdp#answer-javascript-dialogs-yourself). |

When you leave `block_ads` or `dialog_policy` out, the SDK leaves them to the API default. Explicit values need an API version that supports them.

## Stealth

| Option | Type | Default | Description |
| - | - | - | - |
| `proxies` | boolean, string or list | `true` | `true` uses Notte's residential proxies, following your workspace's proxy priority list (Settings > Proxies). `false` turns them off. In the SDKs, a two-letter country code such as `"us"` picks the exit country. A list of proxy objects sets custom or external proxies, tried in order. See [Proxies](/docs/stealth/proxies). |
| `solve_captchas` | boolean | `true` | Detects and solves CAPTCHAs such as reCAPTCHA and hCaptcha. Set it on the session request: the retired global `solve_captchas` TOML key is ignored with a warning. See [CAPTCHA solving](/docs/stealth/captcha-solving). |
| `advanced_stealth` | boolean | `false` | Runs the session in Notte's highest-fidelity browser environment, for sites with strict bot detection. Available to approved workspaces; ask [hello@notte.cc](mailto:hello@notte.cc). |
| `web_bot_auth` | boolean | `false` | Signs requests with Web Bot Auth. See [Cloudflare Web Bot Auth](/docs/stealth/cloudflare-web-bot-auth). |

## Logins

| Option | Type | Default | Description |
| - | - | - | - |
| `profile` | object | none | `{"id": "<profile_id>", "persist": false}`. Loads a saved [profile](/docs/logins/profiles). With `persist: true`, saves the browser state back to it when the session ends. |
| `vault_id` | string | none | The [vault](/docs/logins/vaults) whose credentials the session can fill. |
| `auth_ids` | list of strings | `[]` | Up to 10 Managed Auth connection IDs to verify, and log in when needed, inside the session. While the login runs, the status is `authenticating`. |
| `wait_for_authentication` | boolean | `true` | SDK option. Waits until `auth_ids` are ready before the start returns. With `false`, call `session.wait_for_auth()` (`waitForAuth()` in TypeScript) before browser actions. |
| `auth_retry` | integer | `0` | Extra attempts, 0 to 2, for transient Managed Auth login failures. |

## Recording and logs

| Option | Type | Default | Description |
| - | - | - | - |
| `record_session` | boolean | `true` | Saves the session replay. `false` turns off the saved recording, including the cursor track. Live view and browser controls still work. |
| `log_session` | boolean | `true` | Saves the steps, raw CDP messages, network logs and API request and response content. `false` turns them off. Usage and billing are still metered, and files, profiles, screenshots and function histories you request separately are still kept. |

Set both at creation; they cannot change afterwards. They are independent: turning one off does not turn off the other. Both need an API version that supports session capture controls, and when you leave them out, the server defaults apply.

## SDK-only options

These options change what the SDK does on your side. They are not part of `POST /sessions/start`.

| Option | Type | Default | Description |
| - | - | - | - |
| `open_viewer` | boolean | `false` | Python. Opens the live viewer in your browser when the session starts. Works with any other option, such as `advanced_stealth`. |
| `cookie_file` | string or path | none | Loads cookies from a JSON file at the start and saves them to it at the end. See [Cookies](/docs/sessions/cookies). |
| `storage` | file storage | auto in Python | Attaches file storage for uploads and downloads. Python creates `session.storage` when you leave it out. In TypeScript, create `client.FileStorage()` and pass it here before using files. See [Files](/docs/sessions/files). |
| `raise_on_failure` | boolean | `true` | Raises when an action fails, instead of returning a result with `success` set to `false`. `raiseOnFailure` in TypeScript. |
| `perception_type` | string | `"fast"` | Python. The default perception for `observe()`: `"fast"` or `"deep"` (LLM-powered). `"deep"` is deprecated and removed on December 1, 2026. See [Observe migration](/docs/control/observe-migration). |

## Response

The start call returns the session, with these fields among others:

| Field | Description |
| - | - |
| `session_id` | The session's ID. Pass it to every later call. |
| `status` | `active`, or `authenticating` while a Managed Auth login runs. See [States](/docs/sessions/lifecycle#states). |
| `cdp_url` | The WebSocket URL for Playwright, Puppeteer and other CDP clients. |
| `viewer_url` | The live viewer for the session. |
| `idle_timeout_minutes`, `max_duration_minutes` | The limits the session runs with. |
| `proxies` | Whether a proxy was applied. |
| `started_without_proxy` | `true` when the session asked for Notte's proxy, none was available, and it started without one. |
| `warnings` | Conditions the session started with, such as `PROXY_UNAVAILABLE_NO_PROXY_FALLBACK`. |

[Sessions API](/docs/reference/api/sessions) lists every field.

In Python, the started session object also gives you these properties and methods:

```python file=session_methods.py
from notte_sdk import NotteClient

client = NotteClient()

session = client.Session()
session.start()

session_id = session.session_id  # unique identifier
cdp_url = session.cdp_url()  # Chrome DevTools Protocol URL
page = session.page  # Playwright page
status = session.status()  # current status

session.viewer()  # open the live viewer in your browser
session.viewer_cdp()  # open the CDP debugger
session.viewer_notebook()  # show the viewer in a Jupyter notebook

cookies = session.get_cookies()
session.set_cookies(cookies=cookies)

session.stop()

replay = session.replay()  # after the session ends
replay.download("session.mp4")
```
