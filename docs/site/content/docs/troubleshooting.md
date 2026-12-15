---
title: Troubleshooting
description: Find the error or the problem you see, grouped by what you are doing, with its cause, its fix and the page that explains it.
type: help
reviewed: 2026-12-07
related:
  - faq
  - reference/errors
  - sessions/lifecycle
---

Each entry starts with the error when Notte returns one: an HTTP status, an `X-Error-Class`, an action `code` or an SDK exception. Otherwise it starts with what you see. Then comes the cause, the fix, and a link to the page with the details. For the full list of API errors, see [Errors](/docs/reference/errors).

- [A session does not start](#a-session-does-not-start)
- [CDP and Playwright](#cdp-and-playwright)
- [A session ends early](#a-session-ends-early)
- [Bot detection and CAPTCHAs](#bot-detection-and-captchas)
- [Proxies](#proxies)
- [Logins and profiles](#logins-and-profiles)
- [Live view and recordings](#live-view-and-recordings)
- [Functions](#functions)
- [Rate limits and billing](#rate-limits-and-billing)
- [If nothing matches](#if-nothing-matches)

## A session does not start

- **`401` with `NotteApiInvalidApiKeyError`**, or `AuthenticationError` in the SDK: the API key is missing, mistyped or deleted. Check that `NOTTE_API_KEY` is set in the shell that runs your code, or pass the key to `NotteClient`. [API conventions](/docs/reference/api#authentication)
- **`401` with `NotteApiAccessTokenExpiredError` or `NotteApiAccessTokenInvalidError`**: the access token expired (tokens last at most an hour) or was revoked. Mint a new token from your API key. [Errors](/docs/reference/errors)
- **`422` validation error**: a field is missing or has a wrong value, and `message` names it. Fix that field. [Errors](/docs/reference/errors#response-format)
- **`extra inputs not permitted`**: your SDK sends fields in an older or newer shape than the API expects. Upgrade with `pip install --upgrade notte-sdk` or `npm install notte-sdk@latest`. [API conventions](/docs/reference/api#sdks)
- **`529` and `Cluster is under heavy load`**: no browser capacity is free right now. Wait for the seconds in the `Retry-After` header, then retry. The SDKs retry this for you. [Errors](/docs/reference/errors#cluster-overloaded)
- **`429` with `NotteApiMaxActiveResourcesError`**: you already run as many sessions as your plan allows, for example `Max active sessions limit exceeded (limit: 5, current: 5)`. Stop sessions you no longer need. [Sessions](/docs/sessions)
- **A Tailscale session does not start**: the OAuth client has a tag other than `tag:notte`, or the `exit_node` is offline, not approved or ambiguous. Fix the client's tags or pass the exit node's stable node ID. [Proxies](/docs/stealth/proxies#reach-private-services-through-tailscale)

## CDP and Playwright

- **`socket hang up` or `ECONNRESET` when Playwright connects**: the connection dropped before the browser answered. Connect again once after a short delay. Do not retry a `403`, `410` or `503` answer. [CDP and Playwright](/docs/control/cdp#handle-dropped-connections)
- **`403` with an empty body on the single connection URL**: the connection was rejected because of a bad API key, an invalid value or a refused option such as `profile`. Start with only `token` and add parameters one at a time. [CDP and Playwright](/docs/control/cdp#connect-with-a-single-url)
- **A misspelled option on the single URL has no effect**: unknown query parameters are ignored, so the option keeps its default. Check the session's settings with its ID, which the `X-Session-Id` handshake header returns. [CDP and Playwright](/docs/control/cdp#connect-with-a-single-url)
- **`browser.new_context()` fails**: each session has a single browser context. Use `browser.contexts[0]`, or start another session for different settings. [CDP and Playwright](/docs/control/cdp)
- **The session closes while Playwright is still connected**: an open connection with no traffic is not activity, so the idle timeout closes the session. Raise `idle_timeout_minutes`, or send a CDP command during long waits. [Session lifecycle](/docs/sessions/lifecycle#timeouts)
- **Proxies, viewport or user agent are ignored with an external `cdp_url`**: Notte leaves them unset on another provider's browser. Configure them with that provider. [CDP and Playwright](/docs/control/cdp)

## A session ends early

- **`SessionClosedError: Session ... is closed: it timed out after 3 minutes without activity`**: the session hit its idle timeout (3 minutes by default). Raise `idle_timeout_minutes`, up to 30, when you start the next session. [Session lifecycle](/docs/sessions/lifecycle#timeouts)
- **`it reached its maximum duration`**: the session ran for `max_duration_minutes` (15 by default). Raise it, up to 1440, before you raise the idle timeout. [Session lifecycle](/docs/sessions/lifecycle#timeouts)
- **`status` is `error` or `close_reason` is `error`**: the browser or an operation failed. Read `error` in the session's status, and watch its recording to see the last page. [Recordings](/docs/observability/recordings)
- **Sessions keep running after your script crashed**: without `with` or `use()`, a crash skips the stop, and the session runs until its idle timeout. Use `with`, `use()` or `try`/`finally`, and keep `idle_timeout_minutes` short. [Sessions](/docs/sessions)
- **`400` when you stop a session**: the session is already stopped, so you can ignore it. Pass `wait=true` to get the stored session instead of an error. [Sessions API](/docs/reference/api/sessions#stop-a-session)
- **The session ends while a CAPTCHA is solving**: waiting for a solve does not extend the session. Raise `idle_timeout_minutes` and `max_duration_minutes` for pages with slow challenges. [CAPTCHA solving](/docs/stealth/captcha-solving)

## Bot detection and CAPTCHAs

- **`captcha_rejected`, or `CaptchaRejectedError`**: the site rejected the answer and showed the CAPTCHA again. A new answer in the same session is usually rejected too, so start a new session. [CAPTCHA solving](/docs/stealth/captcha-solving)
- **`captcha_check_timeout`**: an action waited for a CAPTCHA check that did not finish in time. With `action_executed: false`, the action did not run: send it again. [Errors](/docs/reference/errors)
- **CAPTCHAs are not solved**: `solve_captchas` is off, the challenge type is not supported, or the site has other bot detection. Turn solving on, keep proxies on, and watch the run in the live view. [CAPTCHA solving](/docs/stealth/captcha-solving)
- **A site still blocks the session**: the site checks more than the IP and the fingerprint. Exit from the site's country, act at a human pace, and ask for `advanced_stealth` if your workspace needs it. [Proxies](/docs/stealth/proxies)
- **A site flags the browser after you set `user_agent`**: a custom user agent replaces one part of Notte's fingerprint and can make it inconsistent. Remove the override, or test the complete fingerprint first. [Configuration](/docs/sessions/configuration)

## Proxies

- **`ERR_TUNNEL_CONNECTION_FAILED`**: the proxy had a temporary failure, or the site is not supported by Notte's proxies. Try again in a new session, and email [support@notte.cc](mailto:support@notte.cc) if one site keeps failing. [Proxies](/docs/stealth/proxies)
- **`PROXY_UNAVAILABLE_NO_PROXY_FALLBACK` in `warnings`**, or `started_without_proxy` is `true`: no managed proxy was available, so the session started on Notte's own IP addresses. Start a new session or pick another country. [Proxies](/docs/stealth/proxies#check-that-it-worked)
- **`PROXY_FALLBACK_USED` in `warnings`**: the first proxy in your list could not be used, so the session started on a later one. Check the first entry's settings. [Configuration](/docs/sessions/configuration)
- **A custom proxy does not connect**: the server is not reachable from the internet, the credentials are wrong, or `chrome-nitro` is used with a SOCKS5 proxy. Test the proxy elsewhere, and use `http://` or `https://` with `chrome-nitro`. [Proxies](/docs/stealth/proxies#bring-your-own-proxy)
- **Proxy charges are higher than expected**: bandwidth is billed on every session with a proxy, request plus response bytes, rounded up per session. Check `network_request_bytes` and `network_response_bytes`, and turn proxies off where you do not need them. [Proxies](/docs/stealth/proxies#proxy-billing)

## Logins and profiles

- **A profile does not keep the login**: the session used the profile with `persist: false`, so nothing was saved back. Start the sign-in session with `persist: true`, or call `save_profile()` while the session runs. [Profiles](/docs/logins/profiles)
- **A site asks you to sign in again with a profile**: the site may keep its login in an IndexedDB database the profile does not save by default. Name the database in `indexed_db` when the session saves into the profile. A login that depends on a non-extractable key or a passkey cannot be saved: sign in again in each session, or store the login in a [vault](/docs/logins/vaults). [Profiles](/docs/logins/profiles#save-a-sites-indexeddb)
- **A validation error when you import browser state**: Playwright's raw `storage_state()` lists local storage as name and value pairs. Convert it to `{origin: {key: value}}` first. [Browser state](/docs/logins/browser-state)
- **Cookies you set do not sign you in**: the cookie's `domain` or `path` does not match the site, or the cookie expired. Read the cookies of a signed-in session with `get_cookies()` and reuse them as they are. [Sessions API](/docs/reference/api/sessions#set-session-cookies)

## Live view and recordings

- **The live view shows nothing**: the session ended, so there is nothing to stream. Check `status` and `close_reason`, and watch the recording instead. [Live view](/docs/observability/live-view)
- **A shared `viewer_url` stopped working**: the link is valid for 12 hours after it is issued, and streams only while the session is active. Read a new one from the status. [Live view](/docs/observability/live-view#share-the-view-link)
- **`replay()` says the session is still active**: recordings are finalized after the session closes. Stop the session first. [Recordings](/docs/observability/recordings)
- **`replay()` times out, or the API answers `404` with `replay_status: processing`**: the replay is still being built. Call it again, or raise the wait timeout. [Recordings](/docs/observability/recordings)
- **No replay, with `replay_status: disabled`**: the session started with `record_session=False`. Keep recording on for sessions you may need to review. [Errors](/docs/reference/errors#replay-errors)
- **A replay URL stopped working**: presigned URLs expire one hour after they are issued. Check `expires_at` and call `replay()` again. [Recordings](/docs/observability/recordings)

## Functions

- **The upload is rejected because of an import**: modules with process, filesystem or socket access, and packages missing from the runtime, are refused. Remove the import, or upload with `restricted=False` if you need `os` to read secrets. [Deploy a function](/docs/functions/deploy)
- **`FailedToRunCloudFunctionError`**: the run failed and the SDK raised. Pass `raise_on_failure=False` (Python) or `{ raiseOnFailure: false }` (TypeScript) to get the run back and read `result.result`. [Call a function](/docs/functions/run)
- **`FunctionRunRejectedError`, or `status` is `rejected`**: the run raised an expected error on purpose. Read `kind`, `code` and `message` in the exception's `error`. [Expected failures](/docs/functions/errors)
- **`401` or `403` from `runs/start` over HTTP**: the API key is missing or invalid, or a restricted access token was used. Send an API key in both `Authorization: Bearer` and `x-notte-api-key`. [Call a function](/docs/functions/run)
- **The cron expression is rejected**: Notte uses six-field AWS EventBridge cron, not five-field crontab. Use `0 9 ? * * *`, with `?` in day-of-month or day-of-week. [Schedules](/docs/functions/schedules)
- **Scheduled runs stopped, `state` is `paused`**: `paused_reason` is `credit_exhausted`, `function_inactive` or `managed_auth_failure`. Fix the cause, then call `client.functions.resume_schedules(function_id)`. [Schedules](/docs/functions/schedules)
- **Schedule variables are rejected**: they must supply every `run()` parameter without a default, and nothing `run()` does not declare. Match the variables to the signature. [Schedules](/docs/functions/schedules)

## Rate limits and billing

- **`429` with `NotteApiRateLimitExceededError`**: you started sessions faster than your plan allows, for example `Rate limit exceeded: 50 per 1 minute`. Follow `Retry-After` if present, otherwise use exponential backoff and jitter. [API conventions](/docs/reference/api#rate-limits)
- **`429` with `NotteApiMaxActiveResourcesError`**: too many active sessions, vaults or personas for your plan. Stop the ones you no longer need. Retrying does not help until you do. [API conventions](/docs/reference/api#rate-limits)
- **`429` when running someone else's function**: shared functions are limited to 10 runs per minute and 100 per hour per caller. Space out the runs, or fork the function. [Call a function](/docs/functions/run)
- **`402` with `NotteApiPlanLimitExceededError`**: your workspace has no credits left. Buy credits or upgrade on the [Billing](https://console.notte.cc/billing) page. [Errors](/docs/reference/errors#http-status-codes)
- **Sessions cost more than expected**: browser time is billed from start until the session ends, and an unstopped session runs until its idle timeout. Stop sessions as soon as the work is done. [Session lifecycle](/docs/sessions/lifecycle)

## If nothing matches

Look up the status code or `X-Error-Class` in [Errors](/docs/reference/errors), and watch the session's [recording](/docs/observability/recordings) to see what the browser showed. Then email [support@notte.cc](mailto:support@notte.cc) with the `session_id`, the error and the time it happened.
