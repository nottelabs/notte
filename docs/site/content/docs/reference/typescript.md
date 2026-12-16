---
title: "TypeScript SDK"
description: "Install the TypeScript SDK, create a client, authenticate, and handle rate limits and errors."
type: reference
reviewed: 2026-12-08
related:
  - reference/typescript/session
  - reference/api
  - get-started/code
---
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

The constructor accepts an optional [configuration object](#client-configuration). Omitting it is equivalent to passing `{}`.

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

## Authentication

### Get your API key

Get an API key from the [Notte Console](https://console.notte.cc). Keep it on your server; do not expose it in browser bundles or commit it to source control.

### Environment variable

Set `NOTTE_API_KEY` in your server environment. `NotteClient` reads it automatically when no API key is provided in its configuration.

### Client configuration

Pass `apiKey` in the client configuration to override the environment variable. See [NotteClientConfig](/docs/reference/typescript/types#notteclientconfig) for the generated options.

The API URL defaults to `https://api.notte.cc`. Override it with `NOTTE_API_URL` or the client’s `baseUrl` option. An explicit non-empty option takes precedence over the environment variable.

### Authentication errors

A missing key throws during client construction, except when using a relative proxy URL. Invalid keys are rejected by the API when a request is made. See [Error Handling](#error-handling).

## Rate Limits

The API returns HTTP `429` both when a rate window is exhausted and when you already have the maximum number of active resources for your plan. See the [API rate-limit reference](/docs/reference/rate-limits) for the `X-Error-Class` values that tell them apart.

### Handling rate limits

Check `error instanceof NotteAPIError` and `error.statusCode === 429` to identify rate limiting. Read response headers from `error.response?.headers`.

For a rate-window `429`, retry with bounded exponential backoff and jitter. When the server returns `Retry-After`, wait at least that many seconds. Set a retry limit and retry only operations that are safe to repeat. Automatic rate-limit retries are not provided by the high-level client.

### Reduce request volume

Limit concurrent requests, avoid repeatedly polling unchanged state, and reuse results when your application can safely do so.

### Increasing limits

[Contact us](https://cal.com/team/notte/demo) to discuss higher limits.

## Error Handling

Handle asynchronous SDK operations with `await` inside `try/catch`.

```typescript file=errors.ts
import { NotteClient, NotteAPIError } from "notte-sdk";

try {
  const client = new NotteClient();
  await client.healthCheck();
} catch (error: unknown) {
  if (error instanceof NotteAPIError) {
    console.error(error.statusCode, error.message);
  } else {
    throw error;
  }
}
```

### Configuration errors

`NotteClient` throws `AuthenticationError` for a missing API key and `InvalidRequestError` for an unsupported API URL. HTTPS is required for remote servers; HTTP is allowed on loopback for local development.

### API and execution errors

HTTP failures throw [NotteAPIError](/docs/reference/typescript#error-handling), with `statusCode`, `path`, the parsed error body, and the response when available. Request deadlines throw [NotteTimeoutError](/docs/reference/typescript#error-handling). Failed actions throw `ActionExecutionError`; failed cloud function runs throw `FailedToRunCloudFunctionError` unless `raiseOnFailure: false` is set.

Treat caught values as `unknown`: check `error instanceof Error` before reading `error.message`. Do not depend on parsing error messages to identify HTTP status codes.

### Session cleanup

Use [Session.use](/docs/reference/typescript/session#use) for managed sessions. It starts the session before your callback and stops it when the callback finishes, including when it throws. Catch errors around the awaited `use()` call so failures reach your error handler.

### Retrying failures

Do not retry every exception: configuration errors require a fix, and repeating a state-changing operation may duplicate work. See [Rate Limits](#rate-limits) for retry considerations.

## healthCheck

`client.healthCheck()` resolves when the API returns HTTP 200. Otherwise it rejects with a `NotteAPIError` or a network error.

```typescript
NotteClient.healthCheck(): Promise<void>;
```

## getClient

Get the configured HTTP client.

```typescript
NotteClient.getClient(): Client;
```

### Returns

```typescript
Client
```

## getConfig

Read the current client configuration.

```typescript
NotteClient.getConfig(): NotteClientConfig;
```

### Returns

```typescript
NotteClientConfig
```

### Related types

* [NotteClientConfig](/docs/reference/typescript/types#notteclientconfig)

## scrape

Scrape a webpage directly (without session).

```typescript
const markdown = await client.scrape('https://www.notte.cc', { only_main_content: true });
const product = await client.scrape('https://www.notte.cc', { response_format: Product, instructions: 'Extract the product' });
```

With `response_format` or `instructions`, the extracted data is returned
directly and a failed extraction throws `ScrapeFailedError`. Pass
`raiseOnFailure: false` to receive the `StructuredData` wrapper instead.

```typescript
NotteClient.scrape(url: string, options?: GlobalScrapeOptions<unknown> & { response_format?: undefined; instructions?: undefined | null; }): Promise<string>;
NotteClient.scrape<T>(url: string, options: GlobalScrapeOptions<T> & { response_format: ZodLikeSchema<T>; raiseOnFailure?: true; }): Promise<T>;
NotteClient.scrape<T>(url: string, options: GlobalScrapeOptions<T> & { response_format: ZodLikeSchema<T>; raiseOnFailure: false; }): Promise<StructuredData<T>>;
NotteClient.scrape(url: string, options: GlobalScrapeOptions<unknown>): Promise<ScrapeResult<unknown>>;
```

### Parameters (overload 1)

- **`url`** (`string`, required)
- **`options`** (`GlobalScrapeOptions\<unknown\> & \{ response_format?: undefined; instructions?: undefined | null \}`)

### Returns (overload 1)

```typescript
Promise<string>
```

### Parameters (overload 2)

- **`url`** (`string`, required)
- **`options`** (`GlobalScrapeOptions\<T\> & \{ response_format: ZodLikeSchema\<T\>; raiseOnFailure?: true \}`, required)

### Returns (overload 2)

```typescript
Promise<T>
```

### Parameters (overload 3)

- **`url`** (`string`, required)
- **`options`** (`GlobalScrapeOptions\<T\> & \{ response_format: ZodLikeSchema\<T\>; raiseOnFailure: false \}`, required)

### Returns (overload 3)

```typescript
Promise<StructuredData<T>>
```

### Parameters (overload 4)

- **`url`** (`string`, required)
- **`options`** (`GlobalScrapeOptions\<unknown\>`, required)

### Returns (overload 4)

```typescript
Promise<ScrapeResult<unknown>>
```

### Related types

* [GlobalScrapeOptions](/docs/reference/typescript/types#globalscrapeoptions)
* [ScrapeResult](/docs/reference/typescript/types#scraperesult)
* [StructuredData](/docs/reference/typescript/types#structureddata)
* [ZodLikeSchema](/docs/reference/typescript/types#zodlikeschema)

## search

Search the public web (`POST /search`). Returns ranked results by default,
an answer with sources with `outputType: 'sourcedAnswer'`, or structured
output with `outputType: 'structured'`.

```typescript
import { NotteClient } from 'notte-sdk';

const client = new NotteClient();
const { results } = await client.search('notte browser agents');
const { answer } = await client.search('what is notte?', { outputType: 'sourcedAnswer' });
```

```typescript
NotteClient.search(query: string, options?: SearchOptions & { outputType?: "searchResults"; }): Promise<SearchResultsResponse>;
NotteClient.search(query: string, options: SearchOptions & { outputType: "sourcedAnswer"; }): Promise<SearchSourcedAnswerResponse>;
NotteClient.search(query: string, options: SearchOptions & { outputType: "structured"; }): Promise<SearchStructuredResponse>;
NotteClient.search(query: string, options: SearchOptions): Promise<SearchResponse>;
```

### Parameters (overload 1)

- **`query`** (`string`, required)
- **`options`** (`SearchOptions & \{ outputType?: 'searchResults' \}`)

### Returns (overload 1)

```typescript
Promise<SearchResultsResponse>
```

### Parameters (overload 2)

- **`query`** (`string`, required)
- **`options`** (`SearchOptions & \{ outputType: 'sourcedAnswer' \}`, required)

### Returns (overload 2)

```typescript
Promise<SearchSourcedAnswerResponse>
```

### Parameters (overload 3)

- **`query`** (`string`, required)
- **`options`** (`SearchOptions & \{ outputType: 'structured' \}`, required)

### Returns (overload 3)

```typescript
Promise<SearchStructuredResponse>
```

### Parameters (overload 4)

- **`query`** (`string`, required)
- **`options`** (`SearchOptions`, required)

### Returns (overload 4)

```typescript
Promise<SearchResponse>
```

### Related types

* [SearchOptions](/docs/reference/typescript/types#searchoptions)
* [SearchResponse](/docs/reference/typescript/types#searchresponse)
* [SearchResultsResponse](/docs/reference/typescript/types#searchresultsresponse)
* [SearchSourcedAnswerResponse](/docs/reference/typescript/types#searchsourcedanswerresponse)
* [SearchStructuredResponse](/docs/reference/typescript/types#searchstructuredresponse)
