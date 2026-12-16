## Installation

Install the TypeScript SDK in your Node.js project.

```bash
npm install notte-sdk
```

## Create a client

Set `NOTTE_API_KEY` in your server environment, then create a `NotteClient`. Reuse the client across requests.

```typescript file=client.ts
import { NotteClient } from 'notte-sdk';

const client = new NotteClient();
```

The constructor accepts an optional [configuration object](/docs/reference/typescript/types#notteclientconfig). Omitting it is equivalent to passing `{}`.

```typescript
new NotteClient(config?: NotteClientConfig): NotteClient;
```

## Available operations

- [Sessions](/docs/reference/typescript/session) — start and manage a cloud browser with `client.Session()`.
- [Functions](/docs/reference/typescript/function) — deploy or run an automation with `client.NotteFunction()`. `client.Function()` is an alias.
- [Search](#search) and [scrape](#scrape) — search the web or extract a page without creating a session.
- [Health check](#healthcheck) — check whether the API is reachable.

## Available tooling

- [File storage](/docs/reference/typescript/file-storage) — attach `client.FileStorage()` to a session or use `client.Files(sessionId)` to access files even after it closes.
- [Personas](/docs/reference/typescript/persona) — create or load an identity with `client.Persona()`.
- [Vaults](/docs/reference/typescript/vault) — create or load a credential vault with `client.Vault()`.

### Usage

Use the [resource clients](/docs/reference/typescript/resources) for direct API calls. The `list()` methods on sessions, vaults and functions return arrays.

| Property | Operations |
| - | - |
| [`client.files`](/docs/reference/typescript/resources#clientfiles) | Upload and download files. |
| [`client.sessions`](/docs/reference/typescript/resources#clientsessions) | List and manage browser sessions. |
| [`client.vaults`](/docs/reference/typescript/resources#clientvaults) | Manage vaults and credentials. |
| [`client.functions`](/docs/reference/typescript/resources#clientfunctions) | Manage deployments and runs. |
| [`client.personas`](/docs/reference/typescript/resources#clientpersonas) | List and manage personas. |
| [`client.profiles`](/docs/reference/typescript/resources#clientprofiles) | Manage browser profiles. |
| [`client.anything`](/docs/reference/typescript/anything) | Start an Anything API task. |
| [`client.secrets`](/docs/reference/typescript/secrets) | Manage workspace secrets. |
| [`client.managedAuth`](/docs/reference/typescript/managed-auth) | Verify connections, request login and wait for readiness. |
| [`client.usage`](/docs/reference/typescript/usage) | Read usage and billing logs. |
