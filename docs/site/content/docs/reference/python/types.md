---
title: Types
description: Fields and return values for Python session actions, recordings, files, Functions and personas.
type: reference
reviewed: 2026-12-13
related:
  - reference/python/session
  - reference/python/actions
  - reference/python/function
---

Use the type returned by a method to look up its fields. A field typed as `T | None` can hold either a value of type `T` or `None`.

## ActResult

- **`instruction`** (`str`)
- **`status`** (`Literal['executed', 'proposed', 'done', 'blocked', 'stale']`)
- **`action`** (`ActionUnion | None`)
- **`execution`** (`ExecutionResult | None`)
- **`operation`** (`str | None`)
- **`target`** (`str | None`)
- **`value`** (`str | None`)
- **`confidence`** (`float | None`)
- **`probabilities`** (`Dict[str, float]`)
- **`operation_probabilities`** (`Dict[str, float]`)
- **`model`** (`str | None`)
- **`message`** (`str | None`)
- **`fingerprint`** (`str | None`)
- **`timings`** (`ActTimings`)

## ActTimings

- **`observe_ms`** (`float`)
- **`decide_ms`** (`float`)
- **`write_ms`** (`float`)
- **`fresh_ms`** (`float`)
- **`execute_ms`** (`float`)
- **`total_ms`** (`float`)

## Choice

- **`choice`** (`str`)
- **`probabilities`** (`Dict[str, float]`)
- **`confidence`** (`float`)
- **`model`** (`str | None`)

## CookieDict

A Python dictionary returned by `get_cookies()`. Read the cookie name and value with `cookie["name"]` and `cookie["value"]`.

## CreateFunctionRunResponse

- **`function_id`** (`str`) — The ID of the function
- **`function_run_id`** (`str`) — The ID of the function run
- **`created_at`** (`datetime`)
- **`status`** (`Literal['created']`)

## CreatePhoneNumberResponse

- **`phone_number`** (`str`) — The phone number that was created
- **`status`** (`str`) — Status of the created virtual number

## DeletePhoneNumberResponse

- **`status`** (`Literal['success', 'failure']`) — Status of the deletion
- **`message`** (`str`) — Message of the deletion

## EmailResponse

- **`subject`** (`str`) — Subject of the email
- **`email_id`** (`str`) — Email UUID
- **`created_at`** (`datetime`) — Creation date
- **`sender_email`** (`str | None`) — Email address of the sender
- **`sender_name`** (`str | None`) — Name (if available) of the sender
- **`text_content`** (`str | None`) — Raw textual body, can be uncorrelated with html content
- **`html_content`** (`str | None`) — HTML body, can be uncorrelated with raw content
- **`attachments`** (`list[EmailAttachment]`) — Files attached to the email, with short-lived download URLs
- **`read`** (`bool`) — Whether the email was read before this request

## ExecutionResult

- **`started_at`** (`datetime`)
- **`ended_at`** (`datetime`)
- **`action`** (`ActionUnion`)
- **`success`** (`bool`)
- **`message`** (`str`)
- **`data`** (`DataSpace | None`)
- **`exception`** (`NotteBaseError | Exception | None`)
- **`exception_detail`** (`SerializedError | None`)

## FallbackFillAction

- **`type`** (`Literal['fallback_fill']`)
- **`category`** (`str`)
- **`description`** (`str`)
- **`id`** (`str`)
- **`selector`** (`str | NodeSelectors | None`)
- **`press_enter`** (`bool | None`)
- **`text_label`** (`str | None`)
- **`accessible_name`** (`str | None`)
- **`param`** (`ActionParameter | None`)
- **`timeout`** (`int`) — Action timeout in milliseconds
- **`value`** (`str | ValueWithPlaceholder`)
- **`clear_before_fill`** (`bool`)

## FunctionRunResponse

- **`function_id`** (`str`) — The ID of the function
- **`function_run_id`** (`str`) — The ID of the function run
- **`session_id`** (`str | None`) — The ID of the session
- **`result`** (`Any`) — The result of the function run
- **`status`** (`Literal['closed', 'active', 'failed', 'rejected']`) — The status of the function run (closed, active, failed, rejected)
- **`error`** (`Dict[str, Any] | None`) — How the function's exception was classified, for failed and rejected runs

## MultiFactorFillAction

- **`type`** (`Literal['multi_factor_fill']`)
- **`category`** (`str`)
- **`description`** (`str`)
- **`id`** (`str`)
- **`selector`** (`str | NodeSelectors | None`)
- **`press_enter`** (`bool | None`)
- **`text_label`** (`str | None`)
- **`accessible_name`** (`str | None`)
- **`param`** (`ActionParameter | None`)
- **`timeout`** (`int`) — Action timeout in milliseconds
- **`value`** (`str | ValueWithPlaceholder`)
- **`clear_before_fill`** (`bool`)

## Observation

- **`started_at`** (`datetime`)
- **`ended_at`** (`datetime`)
- **`metadata`** (`SnapshotMetadata`) — Metadata of the current page, i.e url, page title, snapshot timestamp.
- **`screenshot`** (`Screenshot`) — Base64 encoded screenshot of the current page
- **`space`** (`ActionSpace`) — Available actions in the current state
- **`element_states`** (`Dict[str, ElementState] | None`) — Live state of the interactive elements that have one (current value, checked state, select options, aria state), by action id. Not rendered into the action descriptions.
- **`fingerprint`** (`str | None`) — Hash of the page URL and of the id, label and live state of every interactive element: it changes when the page offers other actions or a field value changes.

## ReplayResponse

- **`playlist_content`** (`str | None`) — HLS playlist content with presigned segment URLs
- **`mp4_url`** (`str | None`) — Presigned URL for MP4 download
- **`expires_at`** (`str | None`) — Expiration time of the presigned URLs
- **`mouse_manifest_url`** (`str | None`) — Presigned mouse replay manifest URL
- **`mouse_chunk_urls`** (`list[str] | None`) — Presigned mouse replay chunk URLs
- **`mouse_next_offset`** (`int | None`) — Next mouse replay pagination offset
- **`video_start_ms`** (`int | None`) — Video start offset in milliseconds
- **`video_duration_ms`** (`int | None`) — Video duration in milliseconds

## Response

An HTTP response. Call `raise_for_status()` to check for HTTP errors and `json()` to decode a JSON body. Use `iter_content()` or `iter_lines()` for streamed data and `close()` to release the connection.

## SessionDebugResponse

- **`debug_url`** (`str`)
- **`ws`** (`WebSocketUrls`)
- **`tabs`** (`list[TabSessionDebugResponse]`)

## SessionFile

- **`id`** (`str`)
- **`session_id`** (`str`)
- **`filename`** (`str`)
- **`mime_type`** (`str`)
- **`size`** (`int`)
- **`checksum`** (`str`)
- **`created_at`** (`datetime`)
- **`expires_at`** (`datetime`)
- **`source`** (`FileSource`)
- **`browser_download_id`** (`str | None`)

## SessionResponse

- **`record_session`** (`bool`) — Whether saved session replay is enabled. Defaults to true.
- **`log_session`** (`bool`) — Whether saved browser session logs are enabled. Defaults to true.
- **`session_id`** (`str`) — The ID of the session (created or existing). Use this ID to interact with the session for the next operation.
- **`idle_timeout_minutes`** (`int`) — Session idle timeout in minutes. Will timeout if now() > last access time + idle_timeout_minutes
- **`max_duration_minutes`** (`int`) — Session max duration in minutes. Will timeout if now() > creation time + max_duration_minutes
- **`created_at`** (`datetime`) — Session creation time
- **`closed_at`** (`datetime | None`) — Session closing time
- **`last_accessed_at`** (`datetime`) — Last access time
- **`duration`** (`timedelta`) — Session duration
- **`status`** (`Literal['active', 'authenticating', 'closed', 'error', 'timed_out']`) — Session status
- **`close_reason`** (`Literal['manual', 'idle_timeout', 'max_duration', 'error', 'unknown'] | None`) — Reason the session closed, if it is no longer active
- **`steps`** (`list[Dict[str, Any]]`) — Steps of the session
- **`error`** (`str | None`) — Error message if the operation failed to complete
- **`proxies`** (`bool`) — Whether proxies were used for the session. True if any proxy was applied during session creation.
- **`secret_proxy`** (`SecretProxySummary | None`) — The session's secret proxy, when one was configured. Credentials are never returned.
- **`browser_type`** (`Literal['chromium', 'chrome', 'firefox', 'chrome-nightly', 'chrome-turbo']`)
- **`network_request_bytes`** (`int`) — Total byte usage for network requests.
- **`network_response_bytes`** (`int`) — Total byte usage for network responses.
- **`user_agent`** (`str | None`) — The user agent to use for the session
- **`viewport_width`** (`int | None`) — The width of the viewport
- **`viewport_height`** (`int | None`) — The height of the viewport
- **`solve_captchas`** (`bool | None`) — Whether to solve captchas.
- **`cdp_url`** (`str | None`) — The URL to connect to the CDP server.
- **`playwright_url`** (`str | None`) — The WebSocket URL for Playwright's chromium.connect(), when supported by the server. Requires a matching Playwright client version. This is a live browser connection, not a replay URL.
- **`viewer_url`** (`str | None`) — The remote session viewer URL.
- **`web_bot_auth`** (`bool`) — Whether to use web bot authentication.
- **`auth_ids`** (`list[str]`) — Managed Auth connection IDs attached to this session.
- **`system_hidden`** (`bool`) — Whether this session is an internal system run. Internal system runs are omitted from session.list() unless include_system=True is requested.
- **`pausable`** (`bool`) — Whether the session can be paused now (POST /sessions/{session_id}/pause). Only in a status read.
- **`started_without_proxy`** (`bool`) — True when the session asked for the default managed proxy, none was available, and it started without a proxy instead (its traffic leaves from Notte's own IP addresses). A workspace turns this fallback off in Settings > Proxies; its starts then fail instead.
- **`warnings`** (`list[SessionWarning]`)
- **`tags`** (`Dict[str, str]`) — [Session tags](/docs/sessions/tags) set at creation.

## SetCookiesResponse

- **`success`** (`bool`)
- **`message`** (`str`)

## SMSResponse

- **`body`** (`str`) — SMS message body
- **`sms_id`** (`str`) — SMS UUID
- **`created_at`** (`datetime`) — Creation date
- **`sender`** (`str | None`) — SMS sender phone number
- **`read`** (`bool`) — Whether the message was read before this request

## StructuredData

- **`success`** (`bool`) — Whether the data was extracted successfully
- **`error`** (`str | None`) — Error message if the data was not extracted successfully
- **`data`** (`BaseModel | RootModel[Any] | None`) — Structured data extracted from the page in JSON format
