---
title: Monitoring and debugging
description: "Trace a failed job through its Function run, browser session and last successful action."
type: guide
reviewed: 2026-12-13
related:
  - observability/recordings
  - troubleshooting
  - platform/security
---

Give each job a stable ID and each attempt its own record. Save the Function run ID if applicable, the session IDs it opened, elapsed time and the last verified step. Keep credentials and raw page content out of these records.

## Find the first failed step

1. Look up the run in [Functions](/docs/functions/manage). Check the deployed version and the first error in the logs.
2. Open the corresponding session in [Sessions](https://console.notte.cc/sessions). Check its status and [close reason](/docs/sessions/lifecycle).
3. For an active browser, use [Live view](/docs/observability/live-view). For an ended session, inspect the [recording](/docs/observability/recordings) and steps if enabled.
4. Compare the last successful step with a known good run. If the first difference is a login screen, check the profile before changing selectors.

## Alert on outcomes

Track successful results per job, retries per job, oldest queued job and time to completion. Split failures by site and Function version. A spike on one site suggests a page or sign-in change. Failures across unrelated sites warrant checking [service status](https://status.notte.cc), credits and concurrency.

If you need help, send [support](mailto:support@notte.cc) the UTC timestamp, session ID, run ID and a redacted error message.
