---
title: Multi-tenant browser automations
description: "Keep customer logins, live viewers and job results separate in a shared application."
type: guide
reviewed: 2026-12-13
related:
  - embed/personal-agents
  - logins/profiles
  - logins/vaults
  - account/api-keys
---

When two customers use your app to connect to the same website, keep a separate connection record for each customer and website account. Your backend should resolve the connection from the signed-in user on every request.

## Keep browser state separate

1. Store the customer ID, website account ID and Notte profile ID together. Associate any vault and active session with the same connection.
2. Check the caller’s access before loading the connection. Resolve profile and session IDs on the server. A user-supplied ID is never proof of ownership.
3. Start a fresh session for each job. Load only the matching [profile](/docs/logins/profiles). Serialize jobs that save changes to the same profile to avoid competing writes.
4. Check the signed-in identity on the website before reading private data or submitting a change.

## Share capacity fairly

Set a [session tag](/docs/sessions/tags) from the customer ID on each job. A per-customer limit keeps one batch from using the whole pool. Continue checking ownership on every request.

## Hand control to the right user

Authorize each [viewer request](/docs/embed/personal-agents) against the active session. Treat the signed URL as sensitive. Use view-only mode for observation and enable interaction only when the user needs control. Enforce access in your backend even when the viewer is read-only. A signed link can remain valid after a user disconnects their account in your app. Stop the associated browser session to end live access.

## Test separation

With two test customers, request the second customer’s job, recording and file while signed in as the first. Your app should deny all three requests before returning any data or viewer URL. Repeat after disconnecting an account to check that old links in your application no longer grant access.
