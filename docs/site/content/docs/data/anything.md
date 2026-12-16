---
title: Anything API
description: Use or build a typed API endpoint for a website that has none, hosted as a Notte function.
type: overview
reviewed: 2026-12-08
readFirst:
  - functions
related:
  - functions/run
  - logins/profiles
  - reference/api/anything
  - reference/typescript/anything
---

[Anything API](https://anything.notte.cc) turns a website into a typed endpoint you call over HTTPS. Use a prebuilt endpoint from the [marketplace](https://anything.notte.cc/marketplace) for a site that has no API, or describe the one you need and an agent builds it. Endpoints can read (search, list, fetch structured data) and act (sign in, submit forms, run multi-step flows).

## When to use it

- The site has no API and none of the [Data APIs](/docs/data) covers it.
- You want an endpoint without writing and maintaining the automation yourself.
- You want an AI agent to find and call site APIs over MCP.

To write the automation yourself, deploy your own [function](/docs/functions).

## How it works

Every Anything API endpoint is a [Notte function](/docs/functions). Its browser work runs in Notte sessions, with residential proxies and CAPTCHA solving when the site needs them.

- **Build.** Describe what you need in the [app](https://anything.notte.cc), over the API or over MCP. The agent settles the inputs and outputs, explores the site, works out how it serves its data, and deploys an endpoint. You can rename a parameter, add a field or change a type as you go. A build takes 2 to 10 minutes.
- **Self-healing.** When a call fails, an agent fixes the endpoint, re-maps the site and ships a new version within minutes, so the next call works.
- **Signed-in sites.** Endpoints for sites behind a login take a Notte [profile](/docs/logins/profiles) ID as an input variable. Sign in once in a Notte session, save the profile, and later runs start signed in.

## Call an endpoint

Each endpoint has a `function_id`. Call it like any function, with a Notte API key:

```bash
curl --location "https://api.notte.cc/functions/$FUNCTION_ID/runs/start" \
  --header "Authorization: Bearer $NOTTE_API_KEY" \
  --header "Content-Type: application/json" \
  --data '{"function_id": "'"$FUNCTION_ID"'", "variables": {}}'
```

```json
{
  "status": "closed",
  "result": {}
}
```

Your data is in `result`, in the schema shown on the endpoint's page. Each endpoint page shows this snippet with your real ID, parameters and defaults filled in, so copy it from there. The Python and TypeScript SDKs make the same call in one line. See [Call a function](/docs/functions/run).

## Use it from an AI agent

The Anything API app is also an MCP server with five tools:

| Tool | Auth | What it does |
| - | - | - |
| `search` | public | Find APIs by description, site or category |
| `spec` | public | Get one API's full parameter and response schema |
| `run` | signed in | Run an API and return its JSON result |
| `build` | signed in | Describe a new API and get it back in 2 to 10 minutes |
| `publish` | signed in | List one of your own APIs on the marketplace |

## Start a build over the Notte API

`POST /anything/start` with a `task` starts an Anything turn and streams the answer back as an AI SDK UI message stream over server-sent events. The stream is not bounded by the API's 60-second request timeout: it ends when Anything ends it. See [Anything](/docs/reference/api/anything) in the API reference.

```bash
curl -N -X POST https://api.notte.cc/anything/start \
  -H "Authorization: Bearer $NOTTE_API_KEY" \
  -H "Content-Type: application/json" \
  -d '{"task": "An API that returns the open roles on a company careers page"}'
```

For setup, schedules, state, secrets and billing, read the [Anything API docs](https://anything.notte.cc/docs). For help, email support@notte.cc.
