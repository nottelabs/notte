---
title: Integrations
description: See which agent frameworks, browser drivers, sandboxes and developer tools work with Notte, and how each one connects.
type: overview
reviewed: 2026-12-13
related:
  - mcp
  - control/cdp
  - integrations/browser-use
  - integrations/claude-code
---

Notte works with the tools you already use to build agents and automations. Choose a connection based on how your tool controls the browser.

- **CLI.** Coding agents with terminal access can run [Notte commands](/docs/cli) and use the [browser skill](/docs/cli/skill).
- **MCP.** Frameworks that speak the Model Context Protocol point at the [Notte MCP server](/docs/mcp) at `https://api.notte.cc/mcp` and get Notte's browser tools.
- **CDP.** Tools that drive a browser themselves take the session's `cdp_url()` and control the Notte browser over the Chrome DevTools Protocol. [Playwright](/docs/control/cdp) and [Puppeteer](/docs/control/puppeteer) connect this way.

In each case, the browser runs on Notte, so your agent gets [proxies](/docs/stealth/proxies), [CAPTCHA solving](/docs/stealth/captcha-solving), [live view](/docs/observability/live-view) and [recordings](/docs/observability/recordings) without code changes.

## Browser drivers

- [Playwright](/docs/control/cdp): connect to a Notte session with Playwright over CDP.
- [Puppeteer](/docs/control/puppeteer): connect Puppeteer to the session’s browser WebSocket.
- [Vercel agent-browser](/docs/integrations/agent-browser): run agent-browser CLI commands on a Notte session.
- [Selenium](/docs/integrations/selenium): run standard WebDriver commands on a hosted Notte browser.

## Browser agents

- [Browser Use](/docs/integrations/browser-use): run Browser Use agents on Notte browsers.
- [Stagehand](/docs/integrations/stagehand): drive a Notte browser with Stagehand v4, in Python or TypeScript.

## Coding agents

- [Claude Code](/docs/integrations/claude-code) — connect a local Claude Code project to Notte over MCP.
- [Codex](/docs/integrations/codex) — register Notte with the Codex CLI and sign in.
- [Cursor](/docs/integrations/cursor) — add browser tools to a Cursor workspace.
- [Windsurf](/docs/integrations/windsurf) — let Cascade drive a browser with the Notte CLI.
- [Replit Agent](/docs/integrations/replit) — give Replit Agent a cloud browser through MCP.

## Sandboxes

- [Docker Sandboxes](/docs/integrations/docker-sandboxes): give local sandboxed coding agents Notte's browser tools.
- [Agent37](/docs/integrations/agent37): run an agent in a sandbox that keeps its files, with a cloud browser.
- [boat](/docs/integrations/boat): test apps running in boat sandboxes with a cloud browser.
- [boxd](/docs/integrations/boxd): test apps running on boxd machines with a cloud browser.
- [Daytona](/docs/integrations/daytona): test apps running in Daytona sandboxes with a cloud browser.
- [E2B](/docs/integrations/e2b): test apps running in E2B sandboxes with a cloud browser.
- [smol machines](/docs/integrations/smolmachines): give agents on smol microVMs a cloud browser, with the API key kept out of the machine.

## Agent frameworks

- [LangChain](/docs/integrations/langchain): load Notte tools into LangChain and LangGraph agents.
- [Deep Agents](/docs/integrations/deepagents): give LangChain Deep Agents a Notte browser.
- [crewAI](/docs/integrations/crewai): give a crew a real browser.
- [Agno](/docs/integrations/agno): add Notte tools to an Agno agent.
- [OpenAI Agents SDK](/docs/integrations/openai-agents): give Python and TypeScript agents a Notte browser.
- [Google ADK](/docs/integrations/google-adk): attach Notte to an ADK agent.
- [Vercel AI SDK](/docs/integrations/vercel-ai-sdk): use Notte tools in `generateText` and `streamText`.
- [Mastra](/docs/integrations/mastra): wire Notte into a Mastra agent.
- [Inngest AgentKit](/docs/integrations/inngest-agentkit): give AgentKit agents browser tools.
- [OpenClaw](/docs/integrations/openclaw): run OpenClaw on Notte browsers.
- [Hermes Agent](/docs/integrations/hermes): point Hermes at a Notte session.
- [Prime Intellect](/docs/integrations/prime-intellect): evaluate browser tasks with Verifiers.
- [Claude Managed Agents](/docs/integrations/claude-managed-agents): give Anthropic's hosted agents a browser, with your key held in a vault.
- [Claude Agent SDK](/docs/integrations/claude-agents): give Claude agents a browser through Notte's MCP tools.
- [Vercel Eve](/docs/integrations/eve): add an owned browser to an Eve tool.
- [fx](/docs/integrations/fx): connect the native fx engine to Notte.

## Computer use

- [OpenAI computer use](/docs/integrations/openai-computer-use): run native screenshot and input actions on a Notte browser.
- [Anthropic computer use](/docs/integrations/claude-computer-use): let Claude use screenshots, mouse and keyboard on a Notte browser.
- [Gemini computer use](/docs/integrations/gemini-computer-use): let Gemini drive a cloud browser from screenshots.
- [OpenAGI Lux](/docs/integrations/openagi): run Lux agents on a Notte browser.
- [Tzafon Lightcone](/docs/integrations/tzafon): run Northstar computer-use actions in a browser.

## Workflow automation

- [Trigger.dev](/docs/integrations/trigger): schedule and retry browser tasks.
- [n8n](/docs/integrations/n8n): run scraping and [functions](/docs/functions) in n8n workflows.
- [GitHub Actions](/docs/integrations/github-actions): review live DOM selector repairs in a manual workflow.
- [Temporal](/docs/integrations/temporal): run browser tasks as durable Activities.
- [Val Town](/docs/integrations/val-town): run a Notte task from an HTTP trigger.
- [Pipedream](/docs/integrations/pipedream): combine browser tools with connected-app tools.

## Inference providers

- [RunAnywhere](/docs/integrations/runanywhere): run `act()` and extraction on open models.
- [IBM watsonx.ai](/docs/integrations/watsonx): describe browser screenshots with a vision model.

## Observability

- [Braintrust](/docs/integrations/braintrust): trace browser tasks and inspect their results.
- [Laminar](/docs/integrations/laminar): trace Notte browser tasks in Laminar.
- [traceroot](/docs/integrations/traceroot): trace browser agents, detect failures and verify fixes.

## Payments

- [Agentcard](/docs/integrations/agentcard): attach Vault checkout to a hosted browser.
- [Stripe Link](/docs/integrations/stripe-link): fill approved Link test credentials in a Notte browser.

## Storage, email and data

- [Box](/docs/integrations/box): store hosted browser captures in Box.
- [AgentMail](/docs/integrations/agentmail): give personas an AgentMail inbox.
- [MongoDB](/docs/integrations/mongodb): save browser scrapes to MongoDB.

## Testing and infrastructure

- [e2e](/docs/integrations/e2e): run e2e web tests on Notte browsers.
- [Terraform](/docs/integrations/terraform): manage durable Notte profiles with Terraform.

## Secrets

- [1Password](/docs/integrations/onepassword): sign in to websites with 1Password Agentic Autofill.
- [Bitwarden](/docs/integrations/bitwarden): fill sessions with logins from Bitwarden.
- [Notte Secret Proxy](/docs/integrations/secret-proxy): fill card numbers, passwords and 2FA codes through your tokenization proxy, with [Evervault](/docs/secret-proxies/evervault), [VGS](/docs/secret-proxies/vgs) or a [custom proxy](/docs/secret-proxies/custom-proxy).
