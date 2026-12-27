# Changelog

## Unreleased: only a string is an ID

A call whose ID path parameter is not a string (an object, an array, a number, a boolean) is now refused
with `InvalidRequestError` before any request is sent, in generated and hand-written calls alike. It throws
when the call throws on errors (`NotteClient`, or `throwOnError: true`); otherwise the call returns it as its
`error`, as it returns API errors. A streamed call ends with it instead of retrying. A value the generated
client cannot write as text at all still fails with the error that raised, unsent (a `TypeError` for a
symbol). The generated
client wrote an object's keys into the URL without encoding them and joined an array's items, so such a
value, for example a field of a parsed JSON body passed on as an ID, could send the request to another
endpoint. The legacy `createClient()` and the exported generated `client` now make the same ID checks as
`NotteClient`, the string checks included. A missing optional ID (`undefined` or `null`) is unchanged.
Python's SDK raises `TypeError` for such IDs.

## Unreleased: pause and resume a session

`session.pause()` stops a session's browser where it is and `session.resume()` continues from there, with the
same tabs, page state, cookies and logins; `client.sessions.pause(id)` and `client.sessions.resume(id)` do the
same by session ID. The CDP URL changes on resume, so `session.page()` opens a new connection. Not every
session can pause: `(await session.status()).pausable` tells whether one can. A refused pause throws a
`NotteAPIError`, whose new `errorClass` names the kind of error, for example `SessionNotPausableError`.
`session.page()` now also reconnects when its connection dropped, for example because another client paused and
resumed the session. `(await session.status()).cdp_url` is the current CDP URL.
Python's SDK has the same methods, and `error_class` on its `NotteAPIError`.

## Unreleased: one redirect rule for every client

Every way the SDK sends API requests now follows redirects under the same rule: `NotteClient`, the proxy
(`handleProxyRequest` and the Next.js route), the legacy `createClient()` and the exported generated
`client` that the generated operations use by default. A redirect to another origin (another host, port or
scheme) no longer carries `Authorization`, `Proxy-Authorization`, `Cookie`, `x-db-preview`,
`x-notte-auth-capability` or `x-notte-api-key`, whatever the case of their names, and once dropped they stay
dropped for the rest of the chain, as in Python's SDK. The function-run handoff still passes the runtime key
on its first hop only.

`createClient()` and `client` used to let `fetch` follow redirects: they now refuse a redirect from HTTPS to
plain HTTP, a redirect with URL credentials and an eleventh hop, as `NotteClient` does, and still follow
301, 302, 303, 307 and 308 (a 303, or a 301 or 302 after a POST, as a GET without the body). The rule
applies to streamed calls (`anythingStart`) too, which `NotteClient` used to retry on a redirect instead of
following it; a redirect the rule refuses ends the stream with the error instead of being retried. A call's
`redirect` option is honored: `manual` returns the redirect response as it is, `error` rejects it, and
`follow` (the default) follows it under the rule, so no option bypasses it. `createClient()` also
refuses a base URL that is neither HTTPS, plain HTTP on loopback nor a same-origin path, with
`InvalidRequestError`.

## Unreleased: console messages without terminal escape sequences

The SDK's console messages quote text from the API, web pages and function output: a function run's
streamed log lines (when no `onLog` is given), a failed action's message, error text in retry warnings.
They are now written without the escape sequences a terminal would act on (clear the screen, set the title,
write the clipboard, show a link to another URL), in their 7-bit and 8-bit forms, and without other control
characters; newlines and tabs stay. An `onLog` callback still receives each line as it is, and returned
values and errors are unchanged. Python's SDK does the same for its log messages.

## Unreleased: the proxy follows the client's redirect rule

`handleProxyRequest` (and the Next.js route built on it) now refuses an API redirect from HTTPS to plain
HTTP, even to `localhost`, `127.0.0.1` or `[::1]`, and answers 502, as the client already did. The rule is
checked at every hop against the URL that answered, so a chain cannot step down later. Plain HTTP is still
followed from one loopback HTTP server to another for local development.

## Unreleased: cookie files are private to their owner on Linux and macOS

The file a session saves its cookies to (`cookie_file`, `createOrAppendCookiesToFile`) is now written with
mode `0600` on Linux and macOS, readable and writable by its owner only, whatever the umask, and without the
ACL entries a shared folder passes to new files on macOS. An existing file becomes private the next time
cookies are saved to it. On Windows the file gets its folder's permissions, as any new file there does, so
keep it in a folder only you can read, such as your user profile. The SDK writes a new file (on Linux and
macOS, inside a private folder) next to it and moves it into place, so saving needs write access to that
folder, and a symlink at that path is never followed: saving cookies to a path that is a symlink throws
`InvalidRequestError`. Python's SDK writes cookie files the same way.

## Unreleased: no HTTPS-to-HTTP redirect, even to loopback

An API redirect from HTTPS to plain HTTP now throws `InvalidRequestError` even when it points at
`localhost`, `127.0.0.1` or `[::1]`: a 307 or 308 would resend the request body in plaintext. Plain HTTP
is still followed from one loopback HTTP server to another for local development. Python's SDK follows
the same rule.

## Unreleased: IDs must be one URL path segment

A call whose ID path parameter is empty, `.` or `..`, or contains a control character, now throws
`InvalidRequestError` before any request is sent. `new URL` resolved `.` and `..`, so such an ID sent
the request to another endpoint. Other IDs are escaped as before. Python's SDK applies the same check.

## Unreleased: `session.fetch` takes a credentials mode

`session.fetch(url, { credentials })` takes `'include' | 'same-origin' | 'omit'` (type
`PageFetchCredentials`). The default is still `'include'`, which sends the cookies the browser holds for
the request's target, cross-origin too. A cross-origin API that answers `Access-Control-Allow-Origin: *`
does not let a credentialed request read its response: the browser blocks it and the call fails with
`TypeError: Failed to fetch`, although a request that needs no preflight may already have taken effect.
Call such public APIs with `credentials: 'omit'`. Python's SDK takes the same `credentials` argument.

## Unreleased: sessions no longer take a `cdp_url`

`new Session(client, { cdp_url })` is gone from `SessionOptions`: a session
always runs on a Notte browser, and the API refuses a start that names another
browser with a 422. Connect your own client to the session's browser with
`await session.cdpUrl()` instead.

## Unreleased: typed function errors

`FunctionError`, `ExpectedFunctionError` and `RetryableFunctionError` are
exported from `notte-sdk`, like `notte_sdk.errors` in Python. A Function throws
an `ExpectedFunctionError` subclass for a deliberate refusal (the run ends as
`rejected` and is not self-healed) or a `RetryableFunctionError` subclass for a
temporary problem (the run fails, is not self-healed, and `retry` tells the
caller it may try again). Subclasses override `heal`, `retry`, `status_code` and
`code` as class fields, with the Python names and defaults: 422 for expected
errors, 503 for retryable ones. The classes keep their names when a bundler
minifies them. They extend `Error`, not `NotteError`, and are separate from
`FunctionRunRejectedError`, which the SDK throws when it reads a rejected run.

## Unreleased: a worker-timeout 529 no longer repeats a POST

The API gateway answers 529 with `X-Error-Class: WorkerRequestTimeout` when an
API worker did not answer in time. The worker may already have done the work, so
this 529 is now retried like a 504: only for GET, HEAD, OPTIONS, PUT and DELETE.
`session.start()` no longer retries it either, so it cannot start a second
session while the first keeps running. Other 503 and 529 answers are still
retried for every method. Python's SDK does the same.

The proxy handler (`handleProxyRequest`, `notte-sdk/proxy`) now passes the API's
`X-Error-Class` and `Retry-After` response headers through, so a client behind
it gets the same retry decisions and waits as one calling the API directly.

## Unreleased: session.page() sends the SDK's User-Agent

`session.page()` now sends the SDK's User-Agent, including the GitHub Actions job
when there is one, on the CDP WebSocket connection to the Notte API, in place of
Playwright's default. A browser passed with the `cdp_url` option still gets no
extra headers. Python's `session.page` does the same.

## Unreleased: the SDK names itself in its User-Agent

Requests to the Notte API now send `User-Agent: notte-sdk-node/<version> (node
<version>; <platform>)` instead of Node's default. Inside a GitHub Actions job it
also names the job: `github-actions (repo=<owner/name>; run=<id>/<attempt>;
job=<id>)`, so a failing session can be traced back to the workflow run that
started it. Python's SDK sends the same, as `notte-sdk-python/<version>`. Browsers
keep their own User-Agent.

## Unreleased: session.page() retries a dropped CDP connection

When `session.page()` connects over CDP and the connection fails on the
network before the server answers the WebSocket upgrade (`socket hang up`,
`ECONNRESET`, `ECONNREFUSED` or `ETIMEDOUT`), it waits 300 ms and connects once
more, with a `console.warn`. An HTTP answer, such as 403 for an expired URL,
410 for a closed session or 503, is not retried, nor is Playwright's own
connection timeout. Python's `session.page` does the same, logging a warning.

## Unreleased: closed sessions in session.page()

When `session.page()` cannot connect because the session is no longer running
(it timed out without activity, reached its maximum duration, or was stopped),
it throws the new `SessionClosedError`, with the session's `status` and
`closeReason`, instead of a generic connection error. The message says why the
session closed, for example `Session <id> is closed: it timed out after 6
minutes without activity. Start a new session.` The original error is its
`cause`. Other connection failures throw the same error as before. Python's
`session.page` raises `notte_sdk.errors.SessionClosedError` in the same case, a
`RuntimeError` like its other connection failures.

## Unreleased: sessions started without a proxy

`SessionResponse` has two new fields. `started_without_proxy` is `true` when a
session asked for the default managed proxy, none was available, and it started
without a proxy instead. `warnings` lists such conditions as `SessionWarning`
objects with a stable `code` (here `PROXY_UNAVAILABLE_NO_PROXY_FALLBACK`) and a
`message`. A workspace can turn this fallback off in Settings > Proxies; its
starts then fail instead.

## Unreleased: session steps page by page

`client.sessions.steps(sessionId, { cursor, limit })` returns one page of a
session's steps (`SessionStepsResponse`: `steps` and `next_cursor`), from
`GET /sessions/{session_id}/steps`. `client.sessions.iterSteps(sessionId, { limit })`
is an async iterator over every step, following `next_cursor`. Session objects
have both as `session.steps(...)` and `session.iterSteps(...)`, like the Python
SDK. Steps have the shape of `status().steps`, which is unchanged. The cursor is
opaque; a 400 `NotteAPIError` means it is no longer valid, and reading restarts
from the first page (`iterSteps` throws rather than yield the first steps
again). This needs an API that serves the route.

## Unreleased: rejected CAPTCHAs

When the site rejects a CAPTCHA answer and shows the CAPTCHA again,
`session.execute()` reports `code: 'captcha_rejected'` instead of
`captcha_failed` and throws the new `CaptchaRejectedError`, a subclass of
`ActionExecutionError`, so existing handlers still catch it. The API marks such
a solve with `captcha.failure_reason: 'rejected'`; other or unknown reasons keep
`captcha_failed`.

## Unreleased: the `rejected` function run status

Function requests opt in to the `rejected` run status with the
`x-notte-accept-run-statuses: rejected` header, like the Python SDK, and
`handleProxyRequest()` forwards that header, also alongside a custom
`forwardHeaders` list. A run is `rejected` when the function raised an
`ExpectedFunctionError`, a deliberate refusal. `NotteFunction.run()` throws the
new `FunctionRunRejectedError`, a subclass of `FailedToRunCloudFunctionError`
carrying `code` and `error`, so existing handlers still catch it; with
`raiseOnFailure: false` the run is returned with `status: 'rejected'`. A
rejected run is never returned as a success. Run results keep the API's `error`
payload when it reports one. `FailedToRunCloudFunctionError` accepts an optional
message. APIs that predate the status ignore the header and keep reporting such
runs as `failed`.

## 1.10.0

- **Breaking:** the agent API is removed: `client.Agent()`, `client.agents`,
  `prepareAgentRequest`, `parseAgentStatusMessage` and the `AgentConstructor`,
  `AgentRunRequest` and `AgentUpdateHandler` types.
- **Breaking:** `client.sessions.profileSave(sessionId, body)` is renamed
  `client.sessions.saveProfile(sessionId, body)`.
- Add `client.files` (`upload`, `download`, `list`, `delete` and `execute` for
  session files), `client.sessions.mouseReplay()` and `client.profiles.stateSet()`.
- `observe({ instructions })` and `perception_type: 'deep'` (per call or as the
  session default) are deprecated and will be removed from the API on December 1,
  2026. `session.observe()` warns once per session for each; requests are
  unchanged. Use `perception_type: 'fast'` (the default) instead of `'deep'`. For
  `instructions`: the Python SDK's local sessions replace it with `session.act()`; here, call `observe()` without it and pick from the returned actions. Migration guide: https://docs.notte.cc/features/sessions/observe-migration
- **Breaking:** image scraping is removed. The generated SDK no longer exports
  `ImageCategory` or `ImageData`, and `DataSpace.images` is removed. Remove uses
  of those types and the response field; omit `scrape_images` and `only_images`
  or set them to `false` when sending scraping requests.

## 1.9.7 and earlier

- `session.fetch()` refuses plaintext `http:` targets and redirects by default
  because the request carries the page's cookies; pass `allowInsecure: true`
  to override. Relative URLs resolve against the page.
- Manual 307/308 redirects preserve `x-notte-api-key` only for the configured
  API's first function-execution runtime handoff. Cross-origin bearer tokens
  and keys on unrelated or subsequent runtime redirects are stripped; insecure
  destinations are refused (loopback excepted).
- Request deadlines cover response-body reads as well as waiting for headers.
  Explicit streams retain their caller-owned deadline and cancellation signal.
- Replay polling tolerates a temporary “still active” response after a
  successful `stop()`, while retaining the replay deadline.
- CI measures handwritten SDK coverage and enforces minimum thresholds;
  `npm run test:coverage` generates local HTML and JSON summary reports.
- A caller's own `AbortSignal` is no longer reported as `NotteTimeoutError`;
  only the SDK deadline is. Composite signals use `AbortSignal.any` when available.
- Captcha actions that time out on every retry rethrow the last `NotteAPIError`
  (408) instead of a generic message.
- Cookie files are updated under a per-path lock so sessions stopped
  concurrently do not overwrite each other's cookies.
- `RemoteFileStorage.download()` without `force` links the temporary file into
  place, so a file created after the existence check is never replaced.
- Vault credential URLs are keyed by the Public Suffix List (`tldts`, ICANN
  section, matching `tldextract` in the Python SDK) instead of a suffix heuristic.
- `agent.isRunning()` keeps its synchronous contract but is deprecated: use
  `hasStarted()` for the local check or the new `isActive()` for the live status.
- `npm test` no longer picks up `*.integration.test.ts`; use `npm run test:integration`.

- **Breaking:** remove credit card storage from vaults (`setCreditCard`,
  `getCreditCard`, `deleteCreditCard`) and every mention of it from the
  documentation and examples.
- **Breaking:** remove the deprecated persona phone number management
  (`createNumber`, `deleteNumber`) from the documentation and examples; the
  methods never existed in this SDK.
- Add a typed error hierarchy (`NotteError`, `NotteAPIError`,
  `NotteAPIExecutionError`, `AuthenticationError`, `InvalidRequestError`,
  `NotteTimeoutError`, `FailedToRunCloudFunctionError`, `ScrapeFailedError`,
  `ActionExecutionError`, ...). Every generated call now rejects with a
  `NotteAPIError` carrying `statusCode`, `path` and the parsed body.
- Add `retry()` mirroring `notte_sdk.errors.retry`, and a per-request
  `timeoutMs` client option (default 60 s) that rejects with `NotteTimeoutError`.
- Check the npm registry once per process when a `NotteClient` is constructed
  and warn when a newer release exists. Disable with
  `NOTTE_SDK_DISABLE_VERSION_CHECK=1`.
- Add `client.sessions.list()`, `client.agents.list()`, `client.vaults.list()`
  and `client.functions.list()`.
- Add `client.healthCheck()`.
- Read the database preview branch from `NOTTE_DB_PREVIEW_BRANCH` (or the
  `dbPreview` option) and send it with every request and websocket handshake.
- Add `client.search()` (`POST /search`), `client.anything.start()`
  (`POST /anything/start`), `client.secrets` (`list`, `store`, `get`, `delete`)
  and `client.usage` (`get`, `logs`).
- Fix the examples to import from `notte-sdk` and read the persona id from
  `NOTTE_PERSONA_ID` instead of a hardcoded UUID.
- Fix the README to document the real `agent.run({ task, updateHandler })`
  form, `agent.agentId`, and the `idle_timeout_minutes` /
  `max_duration_minutes` session options.
- Sessions: typed `execute()` with the `actions` builders (`actions.click({ id })`,
  `actions.goto({ url })`, ...); failed actions throw `ActionExecutionError`
  rehydrated from the API's `exception_detail`; `start()` retries 5xx errors and
  cluster overload like Python; captcha actions get a 100 s timeout and retry on 408.
- Sessions: add `evaluateJs()`, `fetch()` (in-page HTTP requests), `cdpUrl()`,
  `page()` (Playwright over CDP, `playwright-core` is an optional peer dependency),
  `debugInfo()`, `debugTabInfo()`, `getScript()`, the `cookie_file`, `storage`,
  `raiseOnFailure` and `perception_type` options, `replay()` polling until the
  recording is ready (also after `stop()`) and `downloadReplay()`.
- Scraping: `client.scrape()` and `session.scrape()` no longer invent
  `instructions` from the schema; structured extractions throw
  `ScrapeFailedError` on failure and return the extracted data directly, or the
  `StructuredData` wrapper with `raiseOnFailure: false`.
- Functions: create from a local script with `notte.NotteFunction({ path })`,
  `get()`, `update()`, `updateMetadata()`, `delete()`, `setSchedule()`,
  `deleteSchedule()`, `rollback()`; `run()` creates the run then executes it like
  Python, accepts `timeoutMs`, no longer requires a raw API key (proxy mode works),
  and throws `FailedToRunCloudFunctionError` on failed runs.
- Vaults: `getCredentials()` now throws instead of returning `null`; add
  `hasCredential()`; credentials are validated client-side like Python.
- File storage: add `RemoteFileStorage` (`notte.FileStorage()`) with upload from
  path, `metadata()`, `download()` to disk with `force`, `FileExistsError` and
  `FileNotFoundError`; `SessionFiles` now uses the generated file operations.
- Add `NotteFunction.createRun()` to obtain a cloud run ID before execution, and
  `run(variables, { functionRunId })` to execute that record. Add `getRun()`;
  `retrieve()` remains a compatible alias.

- **Breaking:** `NotteFunction.run()` now streams logs and waits for completion
  by default, matching Python. Add `{ stream: false }` as the second argument
  to preserve the previous JSON response without live logs. Standard-runtime
  calls still wait for completion with streaming disabled.
- Streaming calls return a typed `FunctionRunResult`. Calls reject failed executions
  by default. Use `raiseOnFailure: false` to receive the failed response, and
  `onLog` to customize or silence log output.
## Review hardening

- Isolate configuration and credentials per client instance.
- Require caller authentication for server-side proxies (missing callbacks return 401).
- Poll agents to completion after log transport failures, with an explicit timeout.
- Reuse persona initialization and only automatically delete personas owned by the wrapper.
- Isolate legacy client factories and preserve resolved configuration defaults.
- Send session files as multipart data through the generated HTTP client.
- Use session-scoped expiring viewer tokens for agent logs instead of account keys.
