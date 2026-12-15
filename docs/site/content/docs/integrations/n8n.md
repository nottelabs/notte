---
title: n8n
description: Add Notte scraping, functions and persona inbox triggers to n8n workflows with the n8n-nodes-notte community node.
type: guide
reviewed: 2026-12-08
readFirst:
  - functions
related:
  - functions/run
  - logins/personas
  - data/fetch
---

[n8n](https://n8n.io/) is a workflow automation tool. The `n8n-nodes-notte` community node adds Notte scraping and [functions](/docs/functions) as steps between your triggers, branches and other integrations, without code. Its trigger node starts a workflow when a [persona](/docs/logins/personas) receives an email or SMS.

## Before you begin

You need an n8n instance and a Notte API key, from the [API keys page](https://console.notte.cc/apikeys).

## Install the node

In your n8n instance, go to **Settings → Community Nodes → Install** and enter:

```text
n8n-nodes-notte
```

On a self-hosted instance you can also install it with npm:

```bash
npm install n8n-nodes-notte
```

## Add your credentials

Create a **Notte API** credential with your API key. The credential also takes a base URL. Change it only if you use a Notte deployment other than the default.

## Scrape a page or run a function

For new workflows, use the **Notte Agent Browser** node in one of these modes:

| Mode | What it does |
| - | - |
| **Scrape** | Extracts structured data from a URL |
| **Function** | Runs a deployed [Notte function](/docs/functions) by its ID |

Use Scrape for data from a known URL. Use Function for repeatable browser work: write the function once, [deploy it](/docs/functions/deploy), and call it from your workflows.

The node's legacy **Agent** mode uses the deprecated hosted agent APIs. For interactive browser work, use [browser sessions](/docs/sessions), the [CLI](/docs/cli) or [MCP](/docs/mcp), and deploy repeatable scripts as functions.

## Trigger a workflow from a persona's inbox

The **Notte Trigger** node starts a workflow when a persona receives a new email or SMS. Use it to finish signup and verification flows: an agent creates an account, the confirmation email lands in the persona's inbox, and the trigger runs the next branch of your workflow.

## Check that it worked

Run the workflow once with **Execute workflow**. The Notte node's output shows the scraped data or the function's result. A function run also shows in the function's run history in the [Notte Console](https://console.notte.cc).
