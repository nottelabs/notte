---
title: MCP tools
description: Look up the arguments, action types and results of Notte Browser MCP tools.
type: reference
reviewed: 2026-12-13
related:
  - mcp
  - logins/profiles
  - logins/managed-auth
  - sessions/files
---

[Connect your client](/docs/mcp#connect-your-client) to `https://api.notte.cc/mcp`. This reference covers the browser server. The [other MCP endpoints](/docs/mcp#use-the-other-notte-mcp-endpoints) expose different tools.

| Tool | Hint | Use it to |
| - | - | - |
| [`manage_browsers`](#manage_browsers) | Write | Start, inspect or stop a browser and save its state |
| [`browser_action`](#browser_action) | Write | Navigate, click, type or interact with files |
| [`browser_observe`](#browser_observe) | Read | Find tabs, element IDs and selectors |
| [`browser_scrape`](#browser_scrape) | Read | Extract Markdown or structured data |
| [`browser_screenshot`](#browser_screenshot) | Read | Capture the visible page |
| [`manage_files`](#manage_files) | Write | Upload files and retrieve downloads |
| [`manage_profiles`](#manage_profiles) | Write | Create, inspect or duplicate saved browser state |
| [`manage_auth`](#manage_auth) | Write | Check a saved login or reconnect it |
| [`request_website_access`](#request_website_access) | Write | Ask for access to a site outside the workspace list |

Read and write hints apply to the whole tool. Your client may ask for confirmation even when you only list profiles. Check your client’s tool list for the capabilities available on your connection.

Each example shows the **arguments** for one tool call. Replace `<browser_id>` with the value returned by `start`. After the task, call `stop` even if a step failed. Active sessions use credits.

## `manage_browsers`

Choose one `action`. Start a browser before calling a page tool.

```json tab=Start
{ "action": "start", "max_duration_minutes": 10 }
```

```json tab=Status
{ "action": "status", "browser_id": "<browser_id>" }
```

```json tab="Save profile"
{
  "action": "save_profile",
  "browser_id": "<browser_id>",
  "profile_name": "Reports"
}
```

```json tab=Pause
{ "action": "pause", "browser_id": "<browser_id>" }
```

```json tab=Resume
{ "action": "resume", "browser_id": "<browser_id>" }
```

```json tab=Stop
{ "action": "stop", "browser_id": "<browser_id>" }
```

| Action | Arguments | Returns |
| - | - | - |
| `start` | Optional settings below | Browser details including `browser_id` and `status` |
| `list` | `page` (1), `page_size` (10) | A page of browsers in `items` |
| `status` | `browser_id` | Current state, timestamps and `pausable` |
| `pause` | `browser_id` | Browser details with `status` `paused`. Check `pausable` first. |
| `resume` | `browser_id` | Browser details with `status` `active` |
| `save_profile` | `browser_id`, optionally `profile_name` or `profile_id` | Saved `profile_id` and `persisted_domains` |
| `stop` | `browser_id` | Browser details after stopping |

A paused browser is not billed and keeps its pages, but page tools fail until you resume it. A browser that your workspace limits to a list of websites cannot pause. See [Pause and resume](/docs/sessions/lifecycle#pause-and-resume).

**Start settings**

| Argument | Behavior |
| - | - |
| `idle_timeout_minutes`, `max_duration_minutes` | Integers. Defaults are 3 idle and 15 total, subject to [plan limits](/docs/platform/limits). |
| `browser_type` | `chromium` by default. Also accepts `chrome`. |
| `viewport_width`, `viewport_height` | Set both dimensions in pixels. |
| `use_proxy`, `proxy_country` | Proxy use defaults to true. Supplying a country such as `us` selects a Notte proxy even if `use_proxy` is false. |
| `profile_id`, `persist_profile` | Restore a profile. Set `persist_profile` to true to save changes on stop. Default false. |
| `auth_ids`, `wait_for_authentication` | List of Managed Auth connection IDs. Waits for sign-in by default. |
| `allowed_hosts` | List of exact hosts, subdomain patterns such as `*.example.com`, or `@defaults` for the workspace list. Workspace restrictions still apply. |
| `advanced_stealth`, `solve_captchas` | Boolean flags. Defaults are false and true respectively. |
| `use_file_storage` | Deprecated and ignored. |

Saving a profile during a run leaves the browser open. Use `profile_name` to create a profile or `profile_id` to overwrite one. Never send both. A save on stop finishes asynchronously. Check [persisted domains](#manage_profiles) before reusing the profile.

## `browser_action`

Pass a `browser_id` and one `action` object. Its `type` determines the remaining fields.

```json tab=Navigate
{
  "browser_id": "<browser_id>",
  "action": { "type": "goto", "url": "https://example.com" }
}
```

```json tab=Click
{
  "browser_id": "<browser_id>",
  "action": { "type": "click", "selector": "a" }
}
```

```json tab=Fill
{
  "browser_id": "<browser_id>",
  "action": {
    "type": "fill",
    "id": "<observed_input_id>",
    "value": "Ada Lovelace",
    "press_enter": true
  }
}
```

**Returns** `success` and a message about the action. The result can also include `action`, `data`, `code` and `exception`. Use [browser_observe](#browser_observe) to see what changed.

**Navigation and input**

| Type | Fields inside `action` |
| - | - |
| `goto`, `goto_new_tab` | `url` |
| `switch_tab` | Zero-based `tab_index` |
| `close_tab`, `go_back`, `go_forward`, `reload` | No additional fields |
| `wait` | `time_ms` from 0 to 30,000 |
| `scroll_up`, `scroll_down` | Optional integer `amount` |
| `press_key` | `key` such as `Enter`, `Tab`, `Shift+Tab`, `Escape`, `Backspace`, `Delete`, `ArrowUp`, `ArrowDown`, `ArrowLeft`, `ArrowRight`, `Home`, `End`, `PageUp` or `PageDown` |
| `mouse_click` | `x`, `y` |
| `mouse_move` | `x`, `y` and optional `from_x`, `from_y` |
| `mouse_drag` | `from_x`, `from_y`, `to_x`, `to_y` and optional `steps` (1–200, default 25) |
| `form_fill` | `value` object with contact or address fields such as `full_name`, `email`, `city` and `postal_code` |
| `captcha_solve` | Optional `captcha_type` |

**Element actions**

Each action below requires an `id` from the latest observation or an executable `selector`. Optional fields include `press_enter` and `timeout` in milliseconds (0–60,000, default 15,000).

| Type | Additional fields |
| - | - |
| `click`, `download_file` | None |
| `fill` | String `value`. `clear_before_fill` defaults to true. |
| `check` | Boolean `value` |
| `select_dropdown_option` | String `value` |
| `upload_file` | `file_path` containing a session filename or a public HTTP or HTTPS file URL |

Keep passwords, verification codes, API keys and payment details out of action arguments. Use [Managed Auth](#manage_auth) for saved logins. Get confirmation before submitting a consequential change.

## `browser_observe`

Read the current page and find elements to target. Pass `browser_id` and optionally `max_nb_actions` (1–100, default 100). Omit the deprecated `instructions` and `perception_type` options.

```json
{ "browser_id": "<browser_id>", "max_nb_actions": 20 }
```

**Returns** page metadata including title, URL and tabs, plus `space.interaction_actions`. Each entry can include `id`, `selector`, `type` and `text_label`. Use the ID or selector as the target. Observe again after navigation or a page change.

## `browser_scrape`

Pass `browser_id` to read the page. Narrow the result with an optional `selector`. For structured extraction, provide `instructions` and optionally a JSON Schema in `response_schema`.

```json tab=Markdown
{ "browser_id": "<browser_id>", "only_main_content": true }
```

```json tab=Structured
{
  "browser_id": "<browser_id>",
  "instructions": "Extract the main heading",
  "response_schema": {
    "type": "object",
    "properties": { "heading": { "type": "string" } },
    "required": ["heading"]
  }
}
```

**Returns** page content in `markdown` or extracted data in `structured`. By default `only_main_content` is false and `scrape_links` is true. Pass a list of tag names in `ignored_tags` to skip those elements.

## `browser_screenshot`

Capture the current viewport. The only argument is `browser_id`.

```json
{ "browser_id": "<browser_id>" }
```

**Returns** MCP image content with base64 data and a MIME type. Use [browser_scrape](#browser_scrape) when you need text.

## `manage_files`

Pass `browser_id` and an `action` on every call. File operations are scoped to that browser.

```json tab=Upload
{
  "action": "upload",
  "browser_id": "<browser_id>",
  "filename": "hello.txt",
  "content_base64": "SGVsbG8=",
  "mime_type": "text/plain"
}
```

```json tab=Downloads
{ "action": "list_downloads", "browser_id": "<browser_id>" }
```

| Action | Additional arguments | Returns |
| - | - | - |
| `upload` | `filename`, `content_base64`, optional `mime_type` | Uploaded file metadata |
| `list_uploads`, `list_downloads` | None | Files for the selected source |
| `get_upload`, `get_download` | Exact `filename`, optional `mime_type` | Metadata and a temporary download link |

Uploading stores a file in the session. To attach it to a form, pass the filename as `file_path` to the `upload_file` action in [browser_action](#browser_action).

## `manage_profiles`

Use `action` to manage [saved browser state](/docs/logins/profiles). To apply a profile, pass its ID when you [start a browser](#manage_browsers).

```json
{ "action": "get", "profile_id": "<profile_id>" }
```

| Action | Arguments | Returns |
| - | - | - |
| `create` | Optional `name` | New profile |
| `list` | Optional `name` filter, `page` (1), `page_size` (10), `only_active` (true) | Profiles in `items` |
| `get` | `profile_id` | Profile details including `persisted_domains` |
| `duplicate` | `profile_id`, optional new `name` | Profile copy |
| `delete` | `profile_id` | Deletion result |

## `manage_auth`

Inspect or refresh [Managed Auth connections](/docs/logins/managed-auth). Pass an `action` and the corresponding ID.

```json tab=Check
{ "action": "check", "connection_id": "<connection_id>" }
```

```json tab="Poll operation"
{ "action": "operation", "operation_id": "<operation_id>" }
```

| Action | Arguments | Returns |
| - | - | - |
| `list` | `page` (1), `page_size` (20) | Connections in `items` |
| `get` | `connection_id` | Connection details |
| `check`, `reauthenticate` | `connection_id` | Sign-in result or an accepted operation |
| `operation` | `operation_id` | Status, phase and final verdict when available |

If a check or refresh starts an operation, pass its ID to `operation` until the status is `succeeded`, `failed` or `cancelled`. Inspect `authenticated` and any `failure_code` or `error` before continuing.

## `request_website_access`

When a workspace limits browsing to approved sites, pass the required `url` and a short `reason` explaining the task to the user.

```json
{
  "url": "https://example.com",
  "reason": "Read the page heading for the requested site check."
}
```

**Returns** the host and a status. If the site is `allowed`, retry the original operation. For `pending_approval`, show the user the `approval_url` and wait for their decision. Avoid sending repeated requests while approval is pending.
