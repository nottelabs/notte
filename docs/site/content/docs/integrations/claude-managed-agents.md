---
title: Claude Managed Agents
description: Give Anthropic's hosted Managed Agents a Notte browser through the notte CLI, with your Notte API key held in a vault.
type: guide
reviewed: 2026-12-08
related:
  - integrations/claude-code
  - mcp
  - cli
  - logins/vaults
---

Claude Managed Agents run in Anthropic-hosted sandboxes. Those sandboxes have a shell but no browser. Install the [notte CLI](https://github.com/nottelabs/notte-cli) in the sandbox image and the agent can drive real browsers, several at once, one per subagent. Your Notte API key stays in an Anthropic vault, so the model never reads it. To connect over MCP instead of the CLI, see [MCP](/docs/mcp).

## Before you begin

You need:

- An `ANTHROPIC_API_KEY` with Managed Agents access.
- A Notte API key in `NOTTE_API_KEY`, from the [API keys page](https://console.notte.cc/apikeys).
- Node.js 22 or later.

Install the Anthropic SDK:

```bash
npm install @anthropic-ai/sdk
```

## Create the environment and vault

The environment is the sandbox image, with the notte CLI installed through Go. The vault holds your Notte key and substitutes it into outbound requests, so the key never appears in the model's context.

```typescript file=setup.ts
import Anthropic from "@anthropic-ai/sdk";

const client = new Anthropic();

// 1. An environment with the notte CLI baked into the image.
//    allow_package_managers covers npm and PyPI but NOT the Go module proxy,
//    so the Go toolchain hosts have to be allowed explicitly or the install
//    silently produces no binary.
const env = await client.beta.environments.create({
  name: "notte-browser-env",
  config: {
    type: "cloud",
    packages: { go: ["github.com/nottelabs/notte-cli/cmd/notte@latest"] },
    networking: {
      type: "limited",
      allow_package_managers: true,
      allowed_hosts: [
        "api.notte.cc",
        "*.notte.cc",
        "proxy.golang.org",
        "sum.golang.org",
        "storage.googleapis.com",
      ],
    },
  },
});

// 2. A vault holding NOTTE_API_KEY. The sandbox env var carries an opaque
//    placeholder; the real value is substituted into outbound requests only
//    when they are addressed to allowed_hosts, so the model never sees it.
const vault = await client.beta.vaults.create({ display_name: "Notte vault" });

const credential = await client.beta.vaults.credentials.create(vault.id, {
  display_name: "Notte API key",
  auth: {
    type: "environment_variable",
    secret_name: "NOTTE_API_KEY",
    secret_value: process.env.NOTTE_API_KEY!,
    networking: { type: "limited", allowed_hosts: ["api.notte.cc", "*.notte.cc"] },
  },
});

console.log(env.id, vault.id, credential.id);
```

## Run an agent

Create the agent, open a session that binds it to the environment and the vault, send it a task and stream the reply. This code continues the script above and uses its `client`, `env` and `vault`.

```typescript
// packages.go drops the binary in $(go env GOROOT)/bin, which is not on PATH.
// Every shell command that calls notte must prepend this.
const PATH_FIX = 'export PATH="$PATH:$(go env GOROOT)/bin:$(go env GOPATH)/bin"';

// 3. The agent: model, system prompt and tools. web_fetch and web_search are
//    disabled so the agent can only see pages through a real Notte browser.
const agent = await client.beta.agents.create({
  name: "browser-operator",
  model: "claude-haiku-5-5",
  system:
    `You drive real browsers with the notte CLI. ` +
    `Prefix every shell command with: ${PATH_FIX}`,
  tools: [
    {
      type: "agent_toolset_20260401",
      configs: [
        { name: "web_fetch", enabled: false },
        { name: "web_search", enabled: false },
      ],
    },
  ],
});

// 4. A session binds the agent to the environment and the vault.
const session = await client.beta.sessions.create({
  agent: agent.id,
  environment_id: env.id,
  vault_ids: [vault.id],
  title: "Notte browser task",
});

// 5. Open the event stream, send the task, and print the reply until idle.
const stream = await client.beta.sessions.events.stream(session.id);

await client.beta.sessions.events.send(session.id, {
  events: [
    {
      type: "user.message",
      content: [{ type: "text", text: "Open https://example.com and report its main heading." }],
    },
  ],
});

for await (const event of stream) {
  if (event.type === "agent.message") {
    for (const block of event.content) {
      if (block.type === "text") process.stdout.write(block.text);
    }
  } else if (event.type === "session.status_idle") {
    break;
  }
}

await client.beta.sessions.delete(session.id);
```

## Set up the two networking planes

The environment and the credential each have their own `networking`, and they do different jobs.

- **Environment networking** is a firewall on the container. It decides which hosts the sandbox can reach at all, at build time and at run time. The Go module proxy belongs here: `allow_package_managers` covers npm and PyPI but not `proxy.golang.org`.
- **Credential networking** decides where the secret may be substituted. Scope it to the hosts that use the key, `api.notte.cc` and `*.notte.cc`, so a prompt injection cannot send it to another domain.

## Check that it worked

The script streams the agent's answer: the main heading of `https://example.com`, `Example Domain`. The browser session the agent started appears in [Sessions](https://console.notte.cc/sessions) in the Notte Console.

## Troubleshooting

### The image builds, but there is no `notte` binary

The environment cannot reach the Go module proxy. Add `proxy.golang.org`, `sum.golang.org` and `storage.googleapis.com` to the environment's `allowed_hosts`. `allow_package_managers` does not cover them.

### The agent reports `notte: command not found`

`packages.go` installs the binary in `$(go env GOROOT)/bin`, which is not on `PATH`: `PATH` holds `/usr/local/go/bin`, while `GOROOT` is a versioned directory. Every shell command that calls `notte` must start with the `PATH_FIX` export, as the system prompt above asks.
