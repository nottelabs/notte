---
title: Deploying reliable Functions
description: "Test a Function, control which version runs and recover from a bad deployment."
type: guide
reviewed: 2026-12-13
related:
  - functions/deploy
  - functions/errors
  - functions/manage
  - functions/schedules
---

A useful deployment test covers both a successful result and a case where the Function should refuse to continue. For an invoice exporter, test a valid invoice, a missing invoice and a login for the wrong account.

## Define the contract

Give a [coding agent](/docs/functions#build-with-a-coding-agent) the sample inputs and expected JSON for each case. Review the generated code and [test it locally](/docs/functions/deploy#test-it-locally). Check that every session closes even when a step raises an exception.

## Keep deliberate checks intact

- Raise a subclass of `ExpectedFunctionError` for a refusal such as a mismatched account. The run is rejected and self-healing will leave the check intact.
- Raise a subclass of `RetryableFunctionError` for a temporary condition such as a report that is still being generated. The caller must start another run to retry. Notte does not automatically rerun this failure.
- Treat an unexpected page change separately. If self-healing is enabled, inspect the resulting code and rerun your tests.

See [Expected failures](/docs/functions/errors) for the exception definitions.

## Release and roll back

Record the working version before uploading changes. A normal code update changes the latest version. [Pin existing callers](/docs/functions/manage#run-a-specific-version) before the upload if they must stay on the old code. Run the new version on a test account and verify both the returned JSON and any changes on the site.

If the test fails, switch callers back to the working version. Review any scheduled runs that fired during the rollout. Rolling back code cannot undo actions already taken on a website.
