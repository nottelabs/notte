---
title: "Function"
description: "Deploy, run, update, fork and delete functions from Python."
type: reference
reviewed: 2026-12-08
related:
  - reference/python
  - reference/api
  - get-started/code
---
Create, manage, and execute Notte functions

Functions are serverless deployments of your browser automations that can be invoked via API, scheduled to run automatically, or triggered by events.

Write a Python file that exposes a `run` handler. Its parameters become the function's variables:

```python file=handler_function.py
def run(param1: str, param2: int = 10):
    """
    Function docstring explains what it does.

    Args:
        param1: Description of param1
        param2: Description of param2 (optional)

    Returns:
        Description of return value
    """
    # Your automation code
    result = perform_automation(param1, param2)
    return result
```

Deploy the file to get a function ID:

```python file=deploy_function.py
from notte_sdk import NotteClient

client = NotteClient()

# Deploy function
function = client.Function(
    path="my_automation.py", name="Search Automation", description="Searches a website and extracts results"
)

print(f"Function deployed: {function.function_id}")
print(f"Version: {function.response.latest_version}")
```

Invoke the deployed function from the SDK. Runs always execute on Notte's cloud:

```python file=invoke_sdk.py
import os

from notte_sdk import NotteClient

client = NotteClient()
function = client.Function(function_id=os.environ["NOTTE_FUNCTION_ID"])

# Via SDK
result = function.run(url="https://example.com", search_query="laptop")

print(result.result)
```

## Create or load a Function

To deploy code, pass `path` to your Python file. To load an existing Function, pass its `function_id` and omit `path`. See [Creating Functions](/docs/functions/deploy) and [Function Invocations](/docs/functions/run) for complete examples.

## Parameters

- **`function_id`** (`str | None`, default `None`)
- **`decryption_key`** (`str | None`, default `None`)
- **`path`** (`str`): The path to the function to upload.
- **`name`** (`str | None`)
- **`description`** (`str | None`)
- **`shared`** (`bool`)
- **`sdk_generation`** (`'v19' | 'v110' | None`): The Notte SDK release the code runs with: `v19` (notte 1.9) or `v110` (notte 1.10). Python only. Without it, the uploading client's SDK version decides. `v110` code is checked for APIs notte 1.10 removed.

## create_run

Create a run record without starting execution

Returns the run ID before execution begins. Pass it explicitly to
`run(function_run_id=...)` to execute this run; `run()` without an ID
creates a new run. Pass `version` to run a saved version of the
function instead of the latest one.

```python
function = notte.Function("<your-function-id>")
created = function.create_run()
result = function.run(function_run_id=created.function_run_id, url="https://example.com")
```

`run()` still waits for completion. Creating a run does not launch a
background job or change which run `run()` uses by default

### Parameters

- **`version`** (`str | None`, default `None`)

### Returns

[`CreateFunctionRunResponse`](/docs/reference/python/types#createfunctionrunresponse)

## delete

Delete the function permanently

This cannot be undone, so it must be confirmed.

```python
function = notte.Function("<your-function-id>")
function.delete(confirm=True)
```

A function with deletion protection on cannot be deleted until it is turned off

### Parameters

- **`confirm`** (`bool`, default `False`)

### Returns

`None`

## download

Download the function source from the Notte Console.

For non-Python functions, omit `path`. The method returns the source and raises `ValueError` if you pass a destination path.

```python
function = notte.Function("<your-function-id>")
function.download(path="<path-to-your-function.py>", decryption_key="<your-key>")
```

### Parameters

- **`path`** (`str | None`, default `None`)
- **`version`** (`str | None`, default `None`)
- **`decryption_key`** (`str | None`, default `None`)

### Returns

`str`

## fork

Fork a shared function into your own private function

```python
function = notte.Function("<user-shared-function-id>")
forked_function = function.fork()
forked_function.run()
```

The forked function is only accessible to you and you can update it as you want

### Returns

[`NotteFunction`](/docs/reference/python/function)

## get_curl

Convert the function run to a curl request

### Parameters

- **`variables`** (`Any`, required)

### Returns

`str`

## run

Run the function on the Notte cloud using the specified variables

This call waits for completion; streaming controls live log delivery.
Optionally call `create_run()` only if you need the run ID before
execution, then pass it as `function_run_id`. When `function_run_id`
is omitted, `run()` automatically creates a new run.
Omit runtime to use the saved function default. Pass runtime="extended"
for longer cloud execution, or runtime="standard" to override that default.
Use `input_variables={"runtime": value}` for script inputs whose names match
SDK options; these are merged with keyword inputs, rejecting duplicates.
Pass `version` to run a saved version of the function instead of the latest
one; for a run made with `create_run()`, pass `version` there instead.
With `raise_on_failure` (the default), a `failed` run raises
`FailedToRunCloudFunctionError` and a `rejected` run, where the function raised an
`ExpectedFunctionError`, raises its subclass `FunctionRunRejectedError`.

```python
function = notte.Function("<your-function-id>")
function.run(variable1="value1", variable2="value2")
```

> Make sure that the correct variables are provided based on the python file previously uploaded. Otherwise, the function will fail

### Parameters

- **`version`** (`str | None`, default `None`)
- **`timeout`** (`int | None`, default `None`)
- **`stream`** (`bool`, default `True`)
- **`raise_on_failure`** (`bool`, default `True`)
- **`function_run_id`** (`str | None`, default `None`)
- **`runtime`** (`'standard' | 'extended' | None`, default `None`)
- **`input_variables`** (`Dict[str, Any] | None`, default `None`)
- **`variables`** (`Any`, required)

### Returns

[`FunctionRunResponse`](/docs/reference/python/types#functionrunresponse)

## set_deletion_protection

Turn deletion protection on or off

While it is on, the function cannot be deleted.

```python
function = notte.Function("<your-function-id>")
function.set_deletion_protection(True)
print(function.response.deletion_protected)
```

Any workspace member's key can turn it on. Turning it off takes the key of a
workspace admin or owner

### Parameters

- **`enabled`** (`bool`, required)

### Returns

`None`

## update

Update the function with a new code version

```python
function = notte.Function("<your-function-id>")
function.update(path="<path-to-your-function.py>")
```

If you set a version, only that version will be updated. `restricted` controls how
strictly the uploaded code is validated by the Notte API

### Parameters

- **`path`** (`str`, required)
- **`version`** (`str | None`, default `None`)
- **`restricted`** (`bool`, default `True`)

### Returns

`None`
