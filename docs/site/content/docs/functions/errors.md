---
title: Expected failures
description: Mark deliberate refusals and temporary problems so runs end as rejected or retryable instead of failed and self-healed.
type: guide
reviewed: 2026-12-08
readFirst:
  - functions/deploy
related:
  - functions/run
  - functions/manage
  - reference/errors
---

By default, an exception fails the run, and a function with self-healing on is rewritten by an agent to fix it. That is right for a selector that broke. It is wrong when your code refused on purpose, such as an account that is not uniquely authorized, an order that needs staff review, or an input you do not accept: rewriting the function there can remove the check you wrote. Typed errors tell Notte which failure is which.

## Before you begin

Deploy the function first. See [Deploy a function](/docs/functions/deploy).

## Raise a typed error

Raise a subclass of `ExpectedFunctionError` for a deliberate refusal, or of `RetryableFunctionError` for a temporary problem.

```python tab=Python file=typed_errors.py
class ExpectedFunctionError(Exception):
    """A deliberate refusal: the run ends as "rejected" and is never self-healed."""


class RetryableFunctionError(Exception):
    """A temporary problem: the run fails, is not self-healed, and the caller may retry."""


class AccountNotUnique(ValueError, ExpectedFunctionError):
    status_code = 409


class PortalUnavailable(RetryableFunctionError):
    pass


def run(email: str, account_ids: list[str], portal_up: bool = True):
    if not portal_up:
        raise PortalUnavailable("The portal is down, try again later")
    if len(account_ids) != 1:
        raise AccountNotUnique(f"{len(account_ids)} accounts match {email}")

    return {"account_id": account_ids[0]}
```

```typescript tab=TypeScript file=typed_errors.ts
import { ExpectedFunctionError, RetryableFunctionError } from "notte-sdk";

class AccountNotUnique extends ExpectedFunctionError {
  status_code = 409;
}

class PortalUnavailable extends RetryableFunctionError {}

interface Input {
  email: string;
  accountIds: string[];
  portalUp?: boolean;
}

export async function run({ email, accountIds, portalUp = true }: Input) {
  if (!portalUp) {
    throw new PortalUnavailable("The portal is down, try again later");
  }
  if (accountIds.length !== 1) {
    throw new AccountNotUnique(`${accountIds.length} accounts match ${email}`);
  }
  return { account_id: accountIds[0] };
}
```

Notte recognizes the two base classes by name, anywhere in your exception's class hierarchy. Define them in your function file as above: this works on every function runtime. notte-sdk 1.10.12 and later also export them from `notte_sdk.errors`, but not every function runtime has that SDK version yet, and a function that imports a name its runtime lacks fails on every run.

Mix them with a built-in exception, as `AccountNotUnique(ValueError, ExpectedFunctionError)` does, so `except ValueError` still catches it when you run the code locally.

In TypeScript, import `ExpectedFunctionError` and `RetryableFunctionError` from `notte-sdk` and extend them. Override the attributes below as class fields with the same snake_case names (`status_code = 409`). The TypeScript SDK does not deploy TypeScript functions yet (`createFunction()` uploads `.py` files only), so treat the TypeScript example as a local preview of the same classes.

| Base class | Run status | Self-heal | `retry` | Default `status_code` |
| - | - | - | - | - |
| `ExpectedFunctionError` | `rejected` | No | `false` | `422` |
| `RetryableFunctionError` | `failed` | No | `true` | `503` |
| Any other exception | `failed` | Yes, when self-healing is on | `false` | `500` |

`retry` tells the caller that running the function again may succeed. Notte never re-runs it for you, because a run may already have had side effects, such as a submitted form.

You can override `heal`, `retry`, `status_code` or `code` as class attributes (class fields in TypeScript), as `status_code = 409` does above. `code` defaults to the class name in snake_case (`account_not_unique`). The run itself still answers with HTTP `200`, so `status_code` is informational.

## Mark existing exceptions as expected

To treat exception classes as expected without changing the code, list their names in the function's `expected_errors`. A failed run whose exception has one of these names anywhere in its class hierarchy ends as `rejected` and is not self-healed, as if it subclassed `ExpectedFunctionError`.

```python tab=Python file=expected_errors.py
import os

from notte_sdk import NotteClient

client = NotteClient()
function_id = os.environ["NOTTE_FUNCTION_ID"]

# Runs that raise these classes, or a subclass of them, end as "rejected"
function = client.functions.metadata_update(
    function_id, expected_errors=["AccountNotUnique", "StaffReviewRequired"]
)
print(function.expected_errors)

# An empty list turns it off again
cleared = client.functions.metadata_update(function_id, expected_errors=[])
```

```typescript tab=TypeScript file=expected_errors.ts
import { NotteClient } from "notte-sdk";

const client = new NotteClient();
const fn = client.NotteFunction({ function_id: process.env.NOTTE_FUNCTION_ID! });

// Runs that raise these classes, or a subclass of them, end as "rejected"
const { expected_errors } = await fn.updateMetadata({
  expected_errors: ["AccountNotUnique", "StaffReviewRequired"],
});
console.log(expected_errors);

// An empty list turns it off again
const cleared = await fn.updateMetadata({ expected_errors: [] });
```

```bash tab=cURL
curl -X PATCH "https://api.notte.cc/functions/$NOTTE_FUNCTION_ID" \
  -H "Authorization: Bearer $NOTTE_API_KEY" \
  -H "Content-Type: application/json" \
  -d '{"expected_errors": ["AccountNotUnique"]}'
```

The list holds up to 50 Python class names. It belongs to the function, so it applies to every run, whoever starts it.

## Read a rejected run

The run's `error` field describes the exception:

| Field | Meaning |
| - | - |
| `kind` | `expected`, `retryable` or `unexpected` |
| `type` | The exception's class name |
| `mro` | The class names in its hierarchy |
| `code` | The machine-readable code |
| `message` | The exception's message |
| `heal`, `retry`, `status_code` | The values described above |
| `source` | `class` when the exception's class decided, `config` when `expected_errors` did, `default` otherwise |

In the Python SDK, `function.run()` raises `FunctionRunRejectedError` for a rejected run, with the payload in its `error` attribute and the code in `code`. It subclasses `FailedToRunCloudFunctionError`, so handlers you already have still catch it. The TypeScript SDK throws `FunctionRunRejectedError` too, or returns the run when you pass `raiseOnFailure: false`.

## Check that it worked

Call the example with two account IDs. The run ends with `status` set to `rejected`, the SDK raises `FunctionRunRejectedError`, and `error.code` is `account_not_unique` with `error.source` set to `class`.

## Troubleshooting

### `FunctionRunRejectedError`

The run raised an expected error and ended as `rejected`. Read the payload in the exception's `error` attribute: `kind`, `type`, `code` and `message` describe what your code refused.

### Every run fails right away after adding typed errors

The function imports `ExpectedFunctionError` or `RetryableFunctionError` from `notte_sdk.errors`, and its runtime has an SDK older than 1.10.12. Define the two base classes in the function file instead.

### A rejected run shows as `failed`

`rejected` is a newer run status. SDK releases before it see a rejected run as `failed`, which they already handle. The Python SDK from 1.10.12 and the TypeScript SDK from 1.10.13 ask for `rejected` with the `x-notte-accept-run-statuses: rejected` header. Other HTTP clients always see `rejected`. Upgrade the SDK.
