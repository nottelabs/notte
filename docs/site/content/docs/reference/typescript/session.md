---
title: "Sessions"
description: "Create a remote browser session and every method on it."
type: reference
reviewed: 2026-12-08
related:
  - reference/typescript
  - reference/api
  - get-started/code
---
Sessions provide a managed browser lifecycle for automation. The `use()` callback starts the session and stops it when the callback finishes, including when it throws.

```typescript
import { NotteClient } from 'notte-sdk';

const client = new NotteClient();

// The session is automatically stopped when the callback exits.
await client.Session({ idle_timeout_minutes: 2 }).use(async (session) => {
  const status = await session.status();
  console.log(status);
});
```

## Usage

See more operations on sessions:

- [Scrape](/docs/reference/typescript/session#scrape): Scrape the current page.
>
> With `response_format` or `instructions`, the extracted data is returned
> directly and a failed extraction throws `ScrapeFailedError`. Pass
> `raiseOnFailure: false` to receive the `StructuredData` wrapper instead.

- [Observe](/docs/reference/typescript/session#observe): Observe the current page: the list of actions that can be taken, a
> screenshot and page metadata.
>
> The `perception_type` defaults to the session option (`fast`). A bare
> string argument is accepted as the perception type.
>
> Deprecated: `perception_type: 'deep'` and `instructions` are removed on
> December 1, 2026, and each warns once per session. Use `perception_type:
>     'fast'` (the default) instead of `'deep'`. For `instructions`:
> call
> `observe()` without it and pick from the returned actions. See
> [https://docs.notte.cc/features/sessions/observe-migration](/docs/control/observe-migration)

- [Execute](/docs/reference/typescript/session#execute): Execute an action on the current page.
>
> When the action fails and `raiseOnFailure` is true (the default, see the
> session option), the structured `exception_detail` returned by the API is
> rehydrated into an `ActionExecutionError` whose `errorType` names the
> server-side error class. `captcha_solve` actions get a 100 s request
> timeout and are retried up to 3 times on HTTP 408.

## Parameters

Use the defaults or pass these options to `client.Session(options)`:

- **`wait_for_authentication`** (`boolean | undefined`): Wait in the SDK for managed authentication on start(). Defaults to true; use() always waits.
- **`auth_retry`** (`number | undefined`): Additional server-side login attempts, from 0 to 2. Only sent with auth\_ids.
- **`headless`** (`boolean | undefined`)

**deprecated:**

Remote sessions always use the supported browser launch mode.
Retained as a boolean so existing typed configuration still compiles.
`true` is discarded; `false` raises a migration error when starting.

- **`open_viewer`** (`boolean | undefined`): Open the live viewer in the local default browser after the session starts. This is a local SDK option and is not sent to the API.
- **`raiseOnFailure`** (`boolean | undefined`): Default for `execute()`: throw `ActionExecutionError` when an action fails. The counterpart of `raise_on_failure` on `RemoteSession`. Defaults to true.
- **`perception_type`** (`PerceptionType | undefined`): Default perception type for `observe()`. Defaults to `fast`. `'deep'` is deprecated and removed on December 1, 2026; use `'fast'`.
- **`cookie_file`** (`string | undefined`): JSON cookie file: loaded into the session on `start()` when it exists and appended with the session cookies on `stop()`.
- **`storage`** (`RemoteFileStorage | undefined`): File storage to attach to the session for uploads and downloads.
- **`record_session`** (`boolean | undefined`): Save session replay. False permanently disables saved replay; Live View remains available.
- **`log_session`** (`boolean | undefined`): Save browser session logs. False permanently disables saved logs, without disabling metering.
- **`idle_timeout_minutes`** (`number | undefined`): Idle timeout in minutes. Session closes after this period of inactivity (resets on each operation).
- **`max_duration_minutes`** (`number | undefined`): Maximum session lifetime in minutes (absolute maximum, not affected by activity).
- **`proxies`** (`boolean | (NotteProxy | ExternalProxy | TailnetProxy | SecretProxy)[] | undefined`): List of custom proxies to use for the session. If True, the default proxies will be used. The exit entries are an order. `true`, and a `notte` entry without an `id`, stand for the workspace's proxy priority list (Settings > Proxies) at that position, with that entry's country, city and sticky session, then Notte's default pool; without a list, for Notte's default pool. The session starts on the first entry that can be used (the response carries a `PROXY_FALLBACK_USED` warning when it is not the first entry). Where proxy failover is enabled for the workspace, the proxy gateway also moves each connection down the later Notte entries that ask for the same country, city and sticky session when the one it uses fails, at the start and mid-session; it never moves to an `external` or tailnet entry. When the session runs on a Notte entry without a sticky session, each later entry it cannot move to (an unknown or disabled proxy, an `external` entry, other targeting) gets a `PROXY_FALLBACK_ENTRY_DROPPED` warning naming the entry and why. A tailnet exit can only be the first entry and has no mid-session failover: when its exit node is offline at the start, the session starts on the entries after it. At most one `secret` entry routes its hosts through the caller's secret proxy; it is not part of the order.
- **`browser_type`** (`"chromium" | "chrome" | "chrome-nitro" | "chrome-nightly" | "chrome-turbo" | undefined`): The browser type to use. Supported values are chromium, chrome and chrome-nitro. chrome-nitro creates a managed Chrome Nitro session. chrome-nightly and chrome-turbo are legacy aliases for chrome.
- **`user_agent`** (`string | null | undefined`): The user agent to use for the session
- **`viewport_width`** (`number | null | undefined`): Viewport width in pixels (minimum 320). Set together with viewport\_height.
- **`viewport_height`** (`number | null | undefined`): Viewport height in pixels (minimum 500). Set together with viewport\_width.
- **`solve_captchas`** (`boolean | undefined`): Whether to try to automatically solve captchas
- **`web_bot_auth`** (`boolean | undefined`): Whether to use web bot authentication.
- **`auth_ids`** (`string[] | undefined`): Managed Auth connection IDs to verify and, when necessary, authenticate inside this session. Initial verification runs before returning; when login is needed, the session returns as authenticating. Poll /sessions/\{id}/auth for readiness.
- **`tags`** (`\{ [key: string]: string; \} | undefined`): Key-value pairs to attach to the session, such as the end user it runs for. At most 20 keys of 1 to 40 letters, digits, `_`, `.` or `-`, each with a string value of 1 to 256 characters. Tags cannot be changed once the session started. Filter the session list by them with `tags[<key>]=<value>`.
- **`vault_id`** (`string | null | undefined`): The vault to use for the session
- **`chrome_args`** (`string[] | null | undefined`): Overwrite the chrome instance arguments
- **`aspect_ratio`** (`"5:4" | "16:9" | null | undefined`): Viewport shape preset. When set, the backend fits the largest rectangle of this aspect ratio inside the sampled available screen area. Cannot be combined with explicit viewport\_width/viewport\_height.
- **`profile`** (`SessionProfile | null | undefined`): Browser profile configuration for state persistence
- **`extra_http_headers`** (`\{ [key: string]: string; \} | null | undefined`): Extra HTTP headers to be sent with every request.
- **`block_ads`** (`boolean | undefined`): Block ads and trackers in managed browsers using Basic filtering. Set false to disable. Does not configure externally supplied CDP browsers.
- **`dialog_policy`** (`"auto" | "client" | undefined`): Who answers JavaScript dialogs (alert, confirm, prompt, beforeunload). `auto` (default): Notte answers them, dismissing alert, confirm and prompt and accepting beforeunload. `client`: Notte leaves them for your CDP client to accept or dismiss, and dismisses one nobody answers within 10 seconds.
- **`advanced_stealth`** (`boolean | undefined`): Enable Notte's highest-fidelity browser environment for sites with sophisticated bot detection. Available to approved workspaces.
- **`os`** (`"windows" | "macos" | "android" | null | undefined`): The operating system the session's browser presents: windows, macos or android. `android` starts an Android phone session: mobile viewport, touch and Android user agent, with the viewport taken from the device. When unset, each session gets windows or macos at random among those the environment offers.
- **`screenshot_type`** (`"raw" | "full" | "last_action" | undefined`): Ignored since notte 1.10: screenshots are returned without highlighting.

**deprecated:**

- **`preset_id`** (`string | null | undefined`): Reusable launch preset revision from POST /launch-presets/recommend. Explicit request and saved profile settings take precedence. Does not navigate or restrict the session. During the pilot, starting with a preset returns 403 in production.
- **`demonstrate`** (`boolean | undefined`): Whether to enable the Notte recorder extension for this session. The extension is installed but remains inactive when this is false.

**Direct constructor reference**
>
> ```typescript
> new Session(client: NotteClient, options?: SessionOptions): Session;
> ```
>
> **client** `NotteClient` *required*
>
> **options** `SessionOptions`
>
> Default:
>
> ```typescript
> {}
> ```
>
> ## Related types
>
> * [SessionOptions](/docs/reference/typescript/types#sessionoptions)

## cdpUrl

Get the Chrome DevTools Protocol WebSocket URL for the session.

The URL, from the start response or the debug info, carries the database
preview branch when one is configured.

```typescript
Session.cdpUrl(): Promise<string>;
```

### Returns

```typescript
Promise<string>
```

The CDP WebSocket URL for connecting a browser automation client.

### Raises

* Error if no session ID or CDP URL is available.

### Example

```typescript file=cdp_playwright.ts
import { NotteClient } from "notte-sdk";
import { chromium } from "playwright-core";

const client = new NotteClient();
const session = client.Session({ proxies: false });
await session.use(async (session) => {
  // Get CDP URL
  const cdpUrl = await session.cdpUrl();
  const browser = await chromium.connectOverCDP(cdpUrl);
  try {
    const page = browser.contexts()[0].pages()[0];
    await page.goto("https://www.google.com", { waitUntil: "domcontentloaded" });
    const screenshot = await page.screenshot({ path: "screenshot.png" });
    if (!screenshot) throw new Error("Screenshot was not returned");
  } finally {
    await browser.close();
  }
});
```

## debugInfo

Detailed debug information for the session (debug URL, websocket URLs, tabs).

```typescript
Session.debugInfo(): Promise<SessionDebugResponse>;
```

### Returns

```typescript
Promise<SessionDebugResponse>
```

### Related types

* [SessionDebugResponse](/docs/reference/typescript/types#sessiondebugresponse)

## debugTabInfo

Debug information for one tab of the session. The API client has no
dedicated tab endpoint, so this reads the tab from `debugInfo().tabs`.

```typescript
Session.debugTabInfo(tabIdx?: number): Promise<TabSessionDebugResponse>;
```

### Parameters

- **`tabIdx`** (`number`): Default:

```typescript
0
```

### Returns

```typescript
Promise<TabSessionDebugResponse>
```

### Related types

* [TabSessionDebugResponse](/docs/reference/typescript/types#tabsessiondebugresponse)

## downloadReplay

Download the MP4 replay to a local file. Resolves with the absolute path of the written file and throws
when the replay has no `mp4_url`.

```typescript
Session.downloadReplay(path?: string, options?: ReplayOptions): Promise<string>;
```

### Parameters

- **`path`** (`string`): Default:

```typescript
'replay.mp4'
```

- **`options`** (`ReplayOptions`): Default:

```typescript
{}
```

### Returns

```typescript
Promise<string>
```

### Example

```typescript
await session.stop();
const file = await session.downloadReplay('session.mp4');
```

### Related types

* [ReplayOptions](/docs/reference/typescript/types#replayoptions)

## evaluateJs

Evaluate JavaScript on the current page and return its result as a string.

The result is stringified the way `evaluate_js` records it: objects and
arrays as JSON, a JS `null` as the string `"null"`. On failure the typed
`ActionExecutionError` is thrown with the actual JavaScript error; pass
`raiseOnFailure: false` to get the execution result envelope instead.

```typescript
Session.evaluateJs(code: string, options?: { raiseOnFailure?: true; }): Promise<string>;
Session.evaluateJs(code: string, options: { raiseOnFailure: false; }): Promise<ApiExecutionResponse>;
```

### Parameters (overload 1)

- **`code`** (`string`, required)
- **`options`** (`\{ raiseOnFailure?: true \}`)

### Returns (overload 1)

```typescript
Promise<string>
```

### Parameters (overload 2)

- **`code`** (`string`, required)
- **`options`** (`\{ raiseOnFailure: false \}`, required)

### Returns (overload 2)

```typescript
Promise<ApiExecutionResponse>
```

### Example

```typescript
const title = await session.evaluateJs('document.title');
const payload = JSON.parse(await session.evaluateJs('(async () => JSON.stringify(await (await fetch("/api")).json()))()'));
```

### Related types

* [ApiExecutionResponse](/docs/reference/typescript/types#apiexecutionresponse)

## execute

Execute an action on the current page.

When the action fails and `raiseOnFailure` is true (the default, see the
session option), the structured `exception_detail` returned by the API is
rehydrated into an `ActionExecutionError` whose `errorType` names the
server-side error class. `captcha_solve` actions get a 100 s request
timeout and are retried up to 3 times on HTTP 408.

```typescript
Session.execute(action: ExecuteAction, options?: boolean | ExecuteOptions): Promise<CaptchaExecutionResponse>;
```

### Parameters

- **`action`** (`ExecuteAction`, required): Action type, target, and action-specific arguments.
- **`options`** (`boolean | ExecuteOptions`): Override failure handling for this call; otherwise use the session setting. Default:

```typescript
{}
```

### Returns

```typescript
Promise<CaptchaExecutionResponse>
```

The execution response, including `success` and failure details when throwing is disabled.

### Raises

* ActionExecutionError if the action fails and failure throwing is enabled.
* NotteAPIError if the API request fails.

### Example

```typescript
import { actions } from 'notte-sdk';

await session.execute({ type: 'goto', url: 'https://www.notte.cc' });
await session.execute(actions.fill({ selector: "input[name='email']", value: 'user@example.com' }));
const result = await session.execute({ type: 'click', id: 'B1' }, { raiseOnFailure: false });
if (!result.success) console.log(result.message);
```

### Related types

* [CaptchaExecutionResponse](/docs/reference/typescript/types#captchaexecutionresponse)
* [ExecuteAction](/docs/reference/typescript/types#executeaction)
* [ExecuteOptions](/docs/reference/typescript/types#executeoptions)

## fetch

Issue an HTTP request from the page the session is on and return the response.

The request runs inside the browser through `fetch()`, so it carries the
page's cookies, the session's proxy and the browser's own network
fingerprint. A relative `url` resolves against the current page, which
also makes it same-origin; a cross-origin URL is subject to CORS exactly
as in a browser tab, so `goto` the target origin first. Redirects are
followed and the final URL is on `response.url`. A non-2xx status is
returned, not thrown; `response.raiseForStatus()` throws `PageFetchHTTPError`.

`json` is serialised as the body with an `application/json` content type,
`data` as a form body when it is an object or verbatim when it is a string.

```typescript
Session.fetch(url: string, options?: PageFetchOptions): Promise<PageFetchResponse>;
```

### Parameters

- **`url`** (`string`, required): Absolute URL or a path relative to the current page.
- **`options`** (`PageFetchOptions`): HTTP method, headers, and request body settings. Default:

```typescript
{}
```

### Returns

```typescript
Promise<PageFetchResponse>
```

A response with status, headers, and body readers. Non-2xx responses are not automatically thrown.

### Raises

* ActionExecutionError if browser-side execution fails.

### Example

```typescript
await session.execute({ type: 'goto', url: 'https://en.wikipedia.org/wiki/Main_Page' });
const summary = await (await session.fetch('/api/rest_v1/page/summary/Main_Page')).json();
```

### Related types

* [PageFetchOptions](/docs/reference/typescript/types#pagefetchoptions)

## getCookies

Get the cookies of the session.

```typescript
Session.getCookies(): Promise<Cookie[]>;
```

### Returns

```typescript
Promise<Cookie[]>
```

### Example

```typescript
const cookies = await session.getCookies();
await fs.writeFile('cookies.json', JSON.stringify(cookies));
```

### Related types

* [Cookie](/docs/reference/typescript/types#cookie)

## getResponse

The last `SessionResponse` received from the API (start, stop or status).

```typescript
Session.getResponse(): SessionResponse | null;
```

### Returns

```typescript
SessionResponse | null
```

### Related types

* [AuthSessionResponse](/docs/reference/typescript/types#authsessionresponse)

## getScript

Get the function code generated from the session steps
(`GET /sessions/{id}/workflow/code`).

```typescript
Session.getScript(options?: SessionScriptOptions): Promise<AgentFunctionCodeResponse>;
```

### Parameters

- **`options`** (`SessionScriptOptions`): Default:

```typescript
{}
```

### Returns

```typescript
Promise<AgentFunctionCodeResponse>
```

### Example

```typescript
const { python_script } = await session.getScript();
```

### Related types

* [AgentFunctionCodeResponse](/docs/reference/typescript/types#agentfunctioncoderesponse)
* [SessionScriptOptions](/docs/reference/typescript/types#sessionscriptoptions)

## isSessionActive

Whether the session has been started and not stopped yet.

```typescript
Session.isSessionActive(): boolean;
```

### Returns

```typescript
boolean
```

## iterSteps

Iterate over all of the session's steps, following `next_cursor` page by page.
A cursor that is no longer valid stops the iteration with a `NotteAPIError`
with status 400, after the steps already yielded; it is not restarted here,
since that would yield those steps again. To read the steps again, start a
new iteration. Works after `stop()`.

```typescript
Session.iterSteps(options?: SessionStepsIterOptions): AsyncGenerator<SessionStep, void, undefined>;
```

### Parameters

- **`options`** (`SessionStepsIterOptions`): Default:

```typescript
{}
```

### Returns

```typescript
AsyncGenerator<SessionStep, void, undefined>
```

### Example

```typescript
for await (const step of session.iterSteps({ limit: 50 })) {
  console.log(step);
}
```

### Related types

* [SessionStep](/docs/reference/typescript/types#sessionstep)
* [SessionStepsIterOptions](/docs/reference/typescript/types#sessionstepsiteroptions)

## observe

Observe the current page: the list of actions that can be taken, a
screenshot and page metadata.

The `perception_type` defaults to the session option (`fast`). A bare
string argument is accepted as the perception type.

Deprecated: `perception_type: 'deep'` and `instructions` are removed on
December 1, 2026, and each warns once per session. Use `perception_type:
'fast'` (the default) instead of `'deep'`. For `instructions`:
call
`observe()` without it and pick from the returned actions. See
[https://docs.notte.cc/features/sessions/observe-migration](/docs/control/observe-migration)

```typescript
Session.observe(options?: ObserveRequest | PerceptionType): Promise<Observation>;
```

### Parameters

- **`options`** (`ObserveRequest | PerceptionType`): Observation settings, including an optional URL, or a perception-mode string. Default:

```typescript
{}
```

### Returns

```typescript
Promise<Observation>
```

Structured page analysis, available actions, and page metadata.

### Raises

* NotteAPIError if observation fails.

### Example

```typescript
const obs = await session.observe();
console.log(obs.space.description);
const firstActions = await session.observe({ max_nb_actions: 50 });
```

### Related types

* [Observation](/docs/reference/typescript/types#observation)
* [ObserveRequest](/docs/reference/typescript/types#observerequest)
* [PerceptionType](/docs/reference/typescript/types#perceptiontype)

## page

Get a Playwright page connected to the session via CDP. The connection is
established lazily on first access, cached, and closed by `stop()`.
The SDK never answers native dialogs itself. With `dialog_policy: 'auto'`
(the default) the Notte backend answers them; with `dialog_policy: 'client'`
register `page.on('dialog', ...)` to accept or dismiss them.

Requires the optional `playwright-core` peer dependency
(`npm install playwright-core`).

```typescript
Session.page(): Promise<Page>;
```

### Returns

```typescript
Promise<Page>
```

### Example

```typescript
const page = await session.page();
await page.goto('https://www.google.com');
await page.screenshot({ path: 'screenshot.png' });
```

## replay

Get presigned URLs for the session replay. Recordings are finalized after
the session is closed, so by default this polls on 404 until the replay is
ready. It keeps working after `stop()`.

Throws an `Error` when the API reports the session is still active and a
`NotteTimeoutError` when the replay is not ready within `timeoutMs`.

```typescript
Session.replay(options?: ReplayOptions): Promise<ReplayResponse>;
```

### Parameters

- **`options`** (`ReplayOptions`): Default:

```typescript
{}
```

### Returns

```typescript
Promise<ReplayResponse>
```

### Example

```typescript
await session.stop();
const replay = await session.replay();
console.log(replay.mp4_url);
```

### Related types

* [ReplayOptions](/docs/reference/typescript/types#replayoptions)
* [ReplayResponse](/docs/reference/typescript/types#replayresponse)

## saveProfile

Save a running session's browser state into a profile.

Save the session's current browser state (cookies, localStorage, sessionStorage) into a
profile, without stopping the session.

Pass `profile_id` to overwrite an existing profile or `name` to create a new one. With
neither, the state is saved into the profile the session was started with. The session's
start-time profile settings are not changed, so a session started with `persist: true`
still saves again when it stops.

See [Browser Profiles](/docs/logins/profiles) for a TypeScript example.

```typescript
Session.saveProfile(options?: SaveProfileOptions): Promise<ProfileResponse>;
```

### Parameters

- **`options`** (`SaveProfileOptions`): Default:

```typescript
{}
```

### Returns

```typescript
Promise<ProfileResponse>
```

### Related types

* [ProfileResponse](/docs/reference/typescript/types#profileresponse)
* [SaveProfileOptions](/docs/reference/typescript/types#saveprofileoptions)

## scrape

Scrape the current page.

With `response_format` or `instructions`, the extracted data is returned
directly and a failed extraction throws `ScrapeFailedError`. Pass
`raiseOnFailure: false` to receive the `StructuredData` wrapper instead.

```typescript
Session.scrape(options?: SessionScrapeOptions<unknown> & { response_format?: undefined; instructions?: undefined | null; }): Promise<string>;
Session.scrape<T>(options: SessionScrapeOptions<T> & { response_format: ZodLikeSchema<T>; raiseOnFailure?: true; }): Promise<T>;
Session.scrape<T>(options: SessionScrapeOptions<T> & { response_format: ZodLikeSchema<T>; raiseOnFailure: false; }): Promise<StructuredData<T>>;
Session.scrape(options: SessionScrapeOptions<unknown>): Promise<ScrapeResult<unknown>>;
```

### Parameters (overload 1)

- **`options`** (`SessionScrapeOptions\<unknown\> & \{ response_format?: undefined; instructions?: undefined | null \}`)

### Returns (overload 1)

```typescript
Promise<string>
```

### Parameters (overload 2)

- **`options`** (`SessionScrapeOptions\<T\> & \{ response_format: ZodLikeSchema\<T\>; raiseOnFailure?: true \}`, required)

### Returns (overload 2)

```typescript
Promise<T>
```

### Parameters (overload 3)

- **`options`** (`SessionScrapeOptions\<T\> & \{ response_format: ZodLikeSchema\<T\>; raiseOnFailure: false \}`, required)

### Returns (overload 3)

```typescript
Promise<StructuredData<T>>
```

### Parameters (overload 4)

- **`options`** (`SessionScrapeOptions\<unknown\>`, required)

### Returns (overload 4)

```typescript
Promise<ScrapeResult<unknown>>
```

### Example

```typescript
const markdown = await session.scrape({ only_main_content: true });
const product = await session.scrape({ response_format: Product, instructions: 'Extract the product' });
const result = await session.scrape({ response_format: Product, raiseOnFailure: false });
if (result.success) console.log(result.data);
```

### Related types

* [ScrapeResult](/docs/reference/typescript/types#scraperesult)
* [SessionScrapeOptions](/docs/reference/typescript/types#sessionscrapeoptions)
* [StructuredData](/docs/reference/typescript/types#structureddata)
* [ZodLikeSchema](/docs/reference/typescript/types#zodlikeschema)

## setCookies

Upload cookies to the session.

```typescript
Session.setCookies(cookies: Cookie[]): Promise<ExecutionResponse>;
```

### Parameters

- **`cookies`** (`Cookie[]`, required)

### Returns

```typescript
Promise<ExecutionResponse>
```

### Example

```typescript
await session.setCookies([{ name: 'token', value: 'abc', domain: 'example.com', path: '/', httpOnly: false }]);
```

### Related types

* [Cookie](/docs/reference/typescript/types#cookie)
* [ExecutionResponse](/docs/reference/typescript/types#executionresponse)

## start

Start the session: creates a new session on the server.

503, 529, and refused connections follow the client's retry policy
(`NotteClientConfig.maxRetries`, honoring `Retry-After`). Other 5xx
errors are retried up to `SESSION_START_TRIES` times. With client
retries disabled, 529 waits `CLUSTER_OVERLOAD_RETRY_DELAY_MS` instead.
4xx errors are never retried, nor is a 529 marked
`X-Error-Class: WorkerRequestTimeout`: an API worker did not answer in
time and may already have created the session.

Managed-auth sessions wait for readiness by default. Pass
`{ wait_for_authentication: false }` for an explicit nonblocking start,
then call `waitForAuth()` before executing actions or connecting over CDP.
Cancellation during creation waits for its response so the new session can
be closed. Cancellation or failure during the startup wait also closes it.
Prefer `session.use(async session => { ... })`, which also stops the session.

```typescript
Session.start(options?: SessionStartOptions): Promise<void>;
```

### Parameters

- **`options`** (`SessionStartOptions`): Default:

```typescript
{}
```

### Returns

```typescript
Promise<void>
```

### Example

```typescript
const session = client.Session();
await session.start();
```

### Related types

* [SessionStartOptions](/docs/reference/typescript/types#sessionstartoptions)

## status

Get the current status of the session. This keeps working
after `stop()` (for example to read the recorded `steps`).

```typescript
Session.status(): Promise<SessionResponse>;
```

### Returns

```typescript
Promise<SessionResponse>
```

Current session metadata, including lifecycle status and recorded steps. Works after `stop()`.

### Raises

* Error if this session has never been started.
* NotteAPIError if the status request fails.

### Example

```typescript
const status = await session.status();
console.log(status.status); // 'active'
```

### Related types

* [AuthSessionResponse](/docs/reference/typescript/types#authsessionresponse)

## steps

Get one page of the session's steps. Each step has the shape of an item of
`status().steps`. Pass the page's `next_cursor` back as `cursor`, as is, to
get the next page; it is `null` on the last page. Works after `stop()`.

```typescript
Session.steps(options?: SessionStepsOptions): Promise<SessionStepsResponse>;
```

### Parameters

- **`options`** (`SessionStepsOptions`): Default:

```typescript
{}
```

### Returns

```typescript
Promise<SessionStepsResponse>
```

### Raises

* NotteAPIError with status 400 when `cursor` is no longer valid: restart from the first page (no `cursor`).

### Example

```typescript
let page = await session.steps({ limit: 50 });
while (page.next_cursor !== null) {
  page = await session.steps({ cursor: page.next_cursor, limit: 50 });
}
```

### Related types

* [SessionStepsOptions](/docs/reference/typescript/types#sessionstepsoptions)
* [SessionStepsResponse](/docs/reference/typescript/types#sessionstepsresponse)

## stop

Stop the session and clean up resources (including any Playwright
connection opened with `page()`). When a `cookie_file` was given, the
session cookies are appended to it first. A session the API reports as
already stopped is tolerated with a warning.

```typescript
Session.stop(closeReason?: SessionCloseReason): Promise<void>;
```

### Parameters

- **`closeReason`** (`SessionCloseReason`): Default:

```typescript
'manual'
```

### Returns

```typescript
Promise<void>
```

### Example

```typescript
await session.stop();
```

### Related types

* [SessionCloseReason](/docs/reference/typescript/types#sessionclosereason)

## viewer

Open the live viewer for this session in the local default browser.

```typescript
Session.viewer(): void;
```

### Returns

```typescript
void
```

### Raises

* If the session has not started or no viewer URL is available.

## use

```typescript
Session.use<T>(callback: (session: Session) => Promise<T>, options?: AuthWaitOptions): Promise<T>;
```

Starts the session and waits for Managed Auth readiness before calling your callback. Returns its result and stops the session. If the callback throws, the session stops with the close reason `error`.

```typescript
const id = await client.Session().use(async session => session.getId());
```

## waitForAuth

Wait for this session to become usable without creating a session or submitting another login.
A standalone wait leaves session ownership with the caller, including on timeout or cancellation.

```typescript
Session.waitForAuth(options?: AuthWaitOptions): Promise<void>;
```

### Parameters

- **`options`** (`AuthWaitOptions`): Default:

```typescript
{}
```

### Returns

```typescript
Promise<void>
```

### Related types

* [AuthWaitOptions](/docs/reference/typescript/types#authwaitoptions)
