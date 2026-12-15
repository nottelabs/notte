---
title: Production checklist
description: "Walk through a dry run, a failure and a rollback before sending real traffic."
type: guide
reviewed: 2026-12-13
related:
  - production/scale
  - production/retries
  - production/monitoring
---

Pick one task that represents real traffic, such as downloading an invoice. Use a test account and a known invoice. Write down what a successful run should produce, including the account, invoice number and file type.

## Before the first run

- Keep the [API key](/docs/account/api-keys) on your server. Give each customer their own [browser state](/docs/production/multi-tenant).
- Set [idle and maximum timeouts](/docs/sessions/lifecycle#timeouts). Close the session on success, cancellation and exceptions.
- Decide whether the task can be [recorded or logged](/docs/platform/security). Keep passwords, cookies and signed viewer URLs out of application logs.

## Test the failure paths

| Simulate | Check |
| - | - |
| A login expires | The job asks for sign-in and never treats a login page as a successful download. |
| The worker loses its connection after submitting a form | A replacement worker checks the result before repeating the action. |
| More jobs arrive than you have browsers | Excess jobs wait in a queue. Other customers can still make progress. |
| A required field disappears | The run reports a clear error with a job ID and session ID. |

## Roll out gradually

Run a small batch. Compare completed jobs, time per job and [cost per success](/docs/production/optimize) with your test run. Stop increasing traffic if the queue grows or failures climb. For a deployed Function, keep the [previous version](/docs/production/functions) handy and test how to switch back.
