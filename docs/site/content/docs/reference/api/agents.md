---
title: "Agents API"
description: "Start, inspect and stop web agents."
type: reference
reviewed: 2026-12-08
readFirst:
  - reference/api
related:
  - reference/api
  - reference/errors
---
Start, inspect and stop web agents. For the base URL, authentication and pagination, see [Conventions and auth](/docs/reference/api). For error codes, see [Errors](/docs/reference/errors).

## Endpoints

| Method | Path | Description |
| - | - | - |
| POST | `/agents/start` | [Start agent](#start-agent) |
| DELETE | `/agents/{agent_id}/stop` | [Stop agent](#stop-agent) |
| GET | `/agents/{agent_id}` | [Agent status](#agent-status) |
| GET | `/agents/{agent_id}/workflow/code` | [Get script](#get-script) |
| GET | `/agents` | [List agents](#list-agents) |

## Start agent

`POST /agents/start`

> [!WARNING]
> This endpoint is deprecated.

**Request body**

| Name | Type | Required | Description |
| - | - | - | - |
| `task` | string | Yes | The task that the agent should perform |
| `url` | string | No | The URL that the agent should start on (optional) |
| `response_format` | any | No | The response format to use for the agent answer. You can use a Pydantic model or a JSON Schema dict (cf. https://docs.pydantic.dev/latest/concepts/json_schema/#generating-json-schema.) |
| `session_offset` | integer | No | [Experimental] The step from which the agent should gather information from in the session. If none, fresh memory |
| `reasoning_model` | string | No | The reasoning model to use |
| `use_vision` | boolean | No | Whether to use vision for the agent. Not all reasoning models support vision. Default `true`. |
| `max_steps` | integer | No | The maximum number of steps the agent should take Default `20`. |
| `vault_id` | string | No | The vault to use for the agent |
| `persona_id` | string | No | The persona to use for the agent |
| `notifier_config` | object | No | Config used for the notifier |
| `session_id` | string | Yes | The ID of the session to run the agent on |

**Response**

| Field | Type | Description |
| - | - | - |
| `agent_id` | string | The ID of the agent |
| `created_at` | string | The creation time of the agent |
| `session_id` | string | The ID of the session |
| `status` | string | One of `active`, `closed`. |
| `closed_at` | string | The closing time of the agent |
| `saved` | boolean | Whether the agent is saved as a workflow Default `false`. |

```bash tab=cURL
curl -X POST "https://api.notte.cc/agents/start" \
-H "Authorization: Bearer $NOTTE_API_KEY" \
-H "Content-Type: application/json" \
-d '{
"task": "find a cute dog on google images",
"max_steps": 5,
"session_id": "<session_id>"
}'
```

```python tab=Python
from notte_sdk import NotteClient

notte = NotteClient()
task = "find a cute dog on google images"

with notte.Session() as session:
    agent = notte.Agent(session=session, max_steps=5)
    # this runs the agent and waits for completion
    full_response = agent.run(task=task)
    print(f"{full_response.success=}, {full_response.answer=}")
```

```typescript tab=TypeScript
import { NotteClient } from "notte-sdk";

const notte = new NotteClient();
const task = "find a cute dog on google images";

await notte.Session().use(async (session) => {
  const agent = notte.Agent({ session, max_steps: 5 });
  // this runs the agent and waits for completion
  const response = await agent.run({ task });
  console.log(`success=${response.success}, answer=${response.answer}`);
});
```

**Example response**

```json tab=200
{
  "agent_id": "<string>",
  "created_at": "2026-01-01T00:00:00Z",
  "session_id": "<string>",
  "status": "active",
  "closed_at": null,
  "saved": false
}
```

```json tab=422
{
  "detail": [
    {
      "loc": [
        "body",
        "task"
      ],
      "msg": "Invalid input",
      "type": "value_error"
    }
  ]
}
```

## Stop agent

`DELETE /agents/{agent_id}/stop`

> [!WARNING]
> This endpoint is deprecated.

**Path parameters**

| Name | Type | Required | Description |
| - | - | - | - |
| `agent_id` | string | Yes |  |

**Query parameters**

| Name | Type | Required | Description |
| - | - | - | - |
| `session_id` | string | Yes |  |

**Response**

| Field | Type | Description |
| - | - | - |
| `agent_id` | string | The ID of the agent |
| `created_at` | string | The creation time of the agent |
| `session_id` | string | The ID of the session |
| `status` | string | One of `active`, `closed`. |
| `closed_at` | string | The closing time of the agent |
| `saved` | boolean | Whether the agent is saved as a workflow Default `false`. |
| `task` | string | The task that the agent is currently running |
| `url` | string | The URL that the agent started on |
| `success` | boolean | Whether the agent task was successful. None if the agent is still running |
| `answer` | string | The answer to the agent task. None if the agent is still running |
| `steps` | object[] | The steps that the agent has currently taken |

```bash tab=cURL
curl -X DELETE "https://api.notte.cc/agents/$agent_id/stop?session_id=${session_id}" \
-H "Authorization: Bearer $NOTTE_API_KEY" \
-H "Content-Type: application/json"
```

```python tab=Python
from notte_sdk import NotteClient

notte = NotteClient()

with notte.Session() as session:
    agent = notte.Agent(session=session)
    _ = agent.start(
        task="find a cute dog on google images"
    )

    # stops without waiting for the agent to finish
    _ = agent.stop()
```

```typescript tab=TypeScript
import { NotteClient } from "notte-sdk";

const notte = new NotteClient();

await notte.Session().use(async (session) => {
  const agent = notte.Agent({ session });
  await agent.start({
    task: "find a cute dog on google images",
  });

  // stops without waiting for the agent to finish
  await agent.stop();
});
```

**Example response**

```json tab=200
{
  "agent_id": "<string>",
  "created_at": "2026-01-01T00:00:00Z",
  "session_id": "<string>",
  "status": "active",
  "closed_at": null,
  "saved": false,
  "task": "<string>",
  "url": null,
  "success": null,
  "answer": null,
  "steps": [
    {}
  ]
}
```

```json tab=422
{
  "detail": [
    {
      "loc": [
        "path",
        "agent_id"
      ],
      "msg": "Invalid input",
      "type": "value_error"
    }
  ]
}
```

```text tab=503
The agent is stopping but its final state is not saved yet; check its status shortly.
```

## Agent status

`GET /agents/{agent_id}`

> [!WARNING]
> This endpoint is deprecated.

Retrieves the current status of a specific <agent_id>.

The most important fields are:
- success: Whether the agent task was successful (None if still running)
- answer: The answer to the agent task (None if still running)

Also you can check the `steps` field to better understand which actions where taken by the agent.

**Path parameters**

| Name | Type | Required | Description |
| - | - | - | - |
| `agent_id` | string | Yes |  |

**Response**

| Field | Type | Description |
| - | - | - |
| `agent_id` | string | The ID of the agent |
| `created_at` | string | The creation time of the agent |
| `session_id` | string | The ID of the session |
| `status` | string | One of `active`, `closed`. |
| `closed_at` | string | The closing time of the agent |
| `saved` | boolean | Whether the agent is saved as a workflow Default `false`. |
| `task` | string | The task that the agent is currently running |
| `url` | string | The URL that the agent started on |
| `success` | boolean | Whether the agent task was successful. None if the agent is still running |
| `answer` | string | The answer to the agent task. None if the agent is still running |
| `steps` | object[] |  |

```bash tab=cURL
curl -X GET "https://api.notte.cc/agents/$AGENT_ID" \
  -H "Authorization: Bearer $NOTTE_API_KEY"
```

```python tab=Python
import os
import requests

url = f"https://api.notte.cc/agents/{os.environ['AGENT_ID']}"
headers = {
    "Authorization": f"Bearer {os.environ['NOTTE_API_KEY']}",
}
response = requests.get(url, headers=headers)
response.raise_for_status()
print(response.text)
```

```typescript tab=TypeScript
const url = `https://api.notte.cc/agents/${process.env.AGENT_ID}`;
const response = await fetch(url, {
  method: "GET",
  headers: {
    "Authorization": `Bearer ${process.env.NOTTE_API_KEY}`,
  },
});
if (!response.ok) throw new Error(await response.text());
console.log(await response.text());
```

**Example response**

```json tab=200
{
  "agent_id": "<string>",
  "created_at": "2026-01-01T00:00:00Z",
  "session_id": "<string>",
  "status": "active",
  "closed_at": null,
  "saved": false,
  "task": "<string>",
  "url": null,
  "success": null,
  "answer": null,
  "steps": [
    {}
  ]
}
```

```json tab=422
{
  "detail": [
    {
      "loc": [
        "path",
        "agent_id"
      ],
      "msg": "Invalid input",
      "type": "value_error"
    }
  ]
}
```

## Get script

`GET /agents/{agent_id}/workflow/code`

> [!WARNING]
> This endpoint is deprecated.

Retrieves the current status of a specific <agent_id>.

The most important fields are:
- success: Whether the agent task was successful (None if still running)
- answer: The answer to the agent task (None if still running)

Also you can check the `steps` field to better understand which actions where taken by the agent.

**Path parameters**

| Name | Type | Required | Description |
| - | - | - | - |
| `agent_id` | string | Yes |  |

**Query parameters**

| Name | Type | Required | Description |
| - | - | - | - |
| `as_workflow` | boolean | Yes | Whether to return code as standalone workflow or just relevant instructions |
| `infer_response_format` | boolean | No | Whether to infer response_format schema for scrape calls that have instructions but no schema Default `false`. |

**Response**

| Field | Type | Description |
| - | - | - |
| `python_script` | string | Python script to replicate agent steps |
| `json_actions` | object[] | Json actions to replicate agent steps |

```bash tab=cURL
curl -X GET "https://api.notte.cc/agents/$agent_id/workflow/code?as_workflow=false" \
-H "Authorization: Bearer $NOTTE_API_KEY" \
-H "Content-Type: application/json"
```

```python tab=Python
from notte_sdk import NotteClient

notte = NotteClient()

agent = notte.Agent(agent_id="<agent_id>")
print(agent.workflow.code().python_script)
```

```typescript tab=TypeScript
const url = `https://api.notte.cc/agents/${process.env.AGENT_ID}/workflow/code?as_workflow=true`;
const response = await fetch(url, {
  method: "GET",
  headers: {
    "Authorization": `Bearer ${process.env.NOTTE_API_KEY}`,
  },
});
if (!response.ok) throw new Error(await response.text());
console.log(await response.text());
```

**Example response**

```json tab=200
{
  "python_script": "<string>",
  "json_actions": [
    {}
  ]
}
```

```json tab=422
{
  "detail": [
    {
      "loc": [
        "path",
        "agent_id"
      ],
      "msg": "Invalid input",
      "type": "value_error"
    }
  ]
}
```

## List agents

`GET /agents`

> [!WARNING]
> This endpoint is deprecated.

Retrieves a list of all agents associated with the authenticated user.

**Query parameters**

| Name | Type | Required | Description |
| - | - | - | - |
| `page` | integer | No | Page number Default `1`. |
| `page_size` | integer | No | Number of items per page Default `10`. |
| `only_active` | boolean | No | Whether to only return active sessions Default `true`. |
| `only_saved` | boolean | No | Whether to only return saved agents Default `false`. |
| `only_current_token` | boolean | No | Whether to only return agents for the current token (apikey) Default `false`. |

**Response**

| Field | Type | Description |
| - | - | - |
| `items` | object[] |  |
| `page` | integer |  |
| `page_size` | integer |  |
| `has_next` | boolean |  |
| `has_previous` | boolean |  |

```bash tab=cURL
curl -X GET "https://api.notte.cc/agents" \
  -H "Authorization: Bearer $NOTTE_API_KEY"
```

```python tab=Python
import os
import requests

url = "https://api.notte.cc/agents"
headers = {
    "Authorization": f"Bearer {os.environ['NOTTE_API_KEY']}",
}
response = requests.get(url, headers=headers)
response.raise_for_status()
print(response.text)
```

```typescript tab=TypeScript
const url = "https://api.notte.cc/agents";
const response = await fetch(url, {
  method: "GET",
  headers: {
    "Authorization": `Bearer ${process.env.NOTTE_API_KEY}`,
  },
});
if (!response.ok) throw new Error(await response.text());
console.log(await response.text());
```

**Example response**

```json tab=200
{
  "items": [
    {
      "agent_id": "<string>",
      "created_at": "2026-01-01T00:00:00Z",
      "session_id": "<string>",
      "status": "active",
      "closed_at": null,
      "saved": false
    }
  ],
  "page": 1,
  "page_size": 1,
  "has_next": true,
  "has_previous": true
}
```

```json tab=422
{
  "detail": [
    {
      "loc": [
        "query",
        "page"
      ],
      "msg": "Invalid input",
      "type": "value_error"
    }
  ]
}
```
