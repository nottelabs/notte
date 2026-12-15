---
title: "Anything"
description: "Run the Anything API from TypeScript."
type: reference
reviewed: 2026-12-08
related:
  - reference/typescript
  - reference/api
  - get-started/code
---
Anything API, the counterpart of `POST /anything/start`: turn a plain-English
description of a web task into a running automation.

```typescript
const { threadId, chunks } = await client.anything.start({ task: 'fetch the top 3 hacker news posts' });
console.log('Thread ID:', threadId);
for await (const chunk of chunks) {
  console.log(chunk.type, chunk);
}
```

```typescript
import { NotteAnything } from 'notte-sdk';
```

```typescript
new NotteAnything(client: NotteClient): NotteAnything;
```

- **`client`** (`NotteClient`, required)

## Usage

* [start](/docs/reference/typescript/anything#start): Start a run for `task` and stream the agent's progress back.

## start

Start a run for `task` and stream the agent's progress back.

Running is slow (minutes) and billable; prefer the marketplace
(`client.functions.list()`) when a ready-made function already fits.

The returned `chunks` generator holds the connection open — iterate it to
completion, or `return`/`break` out of the loop to cancel and release the
stream.

```typescript
const run = await client.anything.start({ task: 'get the weather in Paris' });
for await (const chunk of run.chunks) {
  if (chunk.type === 'text-delta') process.stdout.write(String(chunk.delta ?? ''));
}
```

Rejects with a `NotteAPIError` when the API answers with a non-2xx status.

```typescript
NotteAnything.start(body: AnythingStartOptions): Promise<AnythingStartResult>;
```

### Parameters

- **`body`** (`AnythingStartOptions`, required)

### Returns

```typescript
Promise<AnythingStartResult>
```

### Related types

* [AnythingStartOptions](/docs/reference/typescript/types#anythingstartoptions)
* [AnythingStartResult](/docs/reference/typescript/types#anythingstartresult)
