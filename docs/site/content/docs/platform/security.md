---
title: Security and data retention
description: "Choose which browser artifacts to save and control access to recordings, files and profiles."
type: guide
reviewed: 2026-12-13
related:
  - sessions/configuration
  - sessions/files
  - get-started/access-tokens
---

Before opening a browser on private data, decide who can view it live and what should remain after the job. A saved replay, a browser profile and a downloaded file each have separate controls.

## Choose what to capture

Both capture settings default to `true`. Set them when [starting the session](/docs/sessions/configuration). For example, use these fields in the session start request to disable saved replay and session logging.

```json
{
  "record_session": false,
  "log_session": false
}
```

- `record_session` controls the saved replay, including cursor movement. Live view still works when recording is off. If you enable the demonstration recorder with `demonstrate: true`, both recording and logging must stay on.
- `log_session` controls saved steps, CDP messages, network logs and API request and response content. Usage and billing are still metered.

## Review what remains

Stopping a session ends live access. Its status and timestamps remain. Separately saved screenshots, [files](/docs/sessions/files), [profiles](/docs/logins/profiles) and Function histories have their own lifecycles. For session files, check the `expires_at` field returned by the API. Remove unneeded copies from your own storage separately.

A signed replay link can outlive the [access token](/docs/get-started/access-tokens#know-what-outlives-a-token) that requested it. Keep signed URLs out of logs and authorize each viewer request on your backend.

For specific retention commitments, review your agreement or [contact Notte](mailto:support@notte.cc) with the artifact type and workspace. See the [Trust Center](https://trust.notte.cc) for compliance documentation.
