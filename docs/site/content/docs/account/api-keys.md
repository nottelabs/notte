---
title: API keys and access tokens
description: "Create a workspace key, choose a short-lived token for delegated work and rotate credentials."
type: guide
reviewed: 2026-12-13
related:
  - get-started/access-tokens
  - reference/api
  - account/roles
---

Use an API key for a trusted backend. For a coding agent or temporary worker, mint a short-lived [access token](/docs/get-started/access-tokens) with the smallest scope that supports its task.

## Create and test a key

1. Select the intended workspace in the [Console](https://console.notte.cc) and open [API keys](https://console.notte.cc/apikeys).
2. Create a named key and store it in your secret manager. Inject it as `NOTTE_API_KEY` in the server process.
3. Run `notte usage` with that credential and check the quotas against the intended workspace before starting a browser.

## Choose a credential

The Console offers two scopes for user-created access tokens. The lifetimes below apply to those tokens.

| Credential | Use it for | Lifetime |
| - | - | - |
| API key | Backend services and issuing tokens | Until revoked or rotated |
| Restricted token | Supported browser operations in a temporary worker | 1 minute to 1 hour |
| Full token | Trusted tasks that require broader route access | 1 minute to 1 hour |

For reporting, the API also accepts [read-only tokens](/docs/get-started/access-tokens#read-only-tokens) for listing and inspecting sessions, Functions and runs.

Tokens default to **full** scope and 15 minutes. Request `restricted` explicitly when appropriate. A restricted token limits routes. Enforce customer ownership separately in your application.

## Rotate a key

**Default keys.** The Console lets the creator rotate a default key. Rotation immediately replaces the old key. An organization’s default key cannot be copied. Create a named key for your integration.

**Named keys.** Create a replacement, update your deployment secrets and restart workers that read credentials at startup. Verify a request with the new key before deleting the old one. If a key leaks, revoke it promptly and review [usage logs](/docs/cli/usage). Check active sessions and [links that outlive a token](/docs/get-started/access-tokens#know-what-outlives-a-token).
