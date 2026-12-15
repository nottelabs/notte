---
title: "Secrets"
description: "Manage secrets from TypeScript."
type: reference
reviewed: 2026-12-08
related:
  - reference/typescript
  - reference/api
  - get-started/code
---
Workspace secrets store, the counterpart of the `/secrets` endpoints.
Secrets are scoped by namespace: `llm_provider` keys are used by agents and
scraping, `function_env` values are injected into function runs.

```typescript
await client.secrets.store({ namespace: 'function_env', name: 'MY_TOKEN', value: 'xyz' });
const secrets = await client.secrets.list({ namespace: 'function_env' });
```

```typescript
import { NotteSecrets } from 'notte-sdk';
```

```typescript
new NotteSecrets(client: NotteClient): NotteSecrets;
```

- **`client`** (`NotteClient`, required)

## Usage

* [list](/docs/reference/typescript/secrets#list): List secret metadata (never the values), optionally filtered by namespace.
* [store](/docs/reference/typescript/secrets#store): Store (or overwrite) a secret and return its metadata.
* [get](/docs/reference/typescript/secrets#get): Read the value of a secret by name within a namespace.
* [delete](/docs/reference/typescript/secrets#delete): Delete a secret by id (the `id` field of `SecretMetadata`).

## delete

Delete a secret by id (the `id` field of `SecretMetadata`).

```typescript
const meta = await client.secrets.store({ namespace: 'function_env', name: 'TMP', value: 'x' });
await client.secrets.delete(meta.id);
```

```typescript
NotteSecrets.delete(secretId: string): Promise<void>;
```

### Parameters

- **`secretId`** (`string`, required)

### Returns

```typescript
Promise<void>
```

## get

Read the value of a secret by name within a namespace.

```typescript
const { value } = await client.secrets.get('API_TOKEN', 'function_env');
```

```typescript
NotteSecrets.get(name: string, namespace: SecretNamespace): Promise<SecretValueResponse>;
```

### Parameters

- **`name`** (`string`, required)
- **`namespace`** (`SecretNamespace`, required)

### Returns

```typescript
Promise<SecretValueResponse>
```

### Related types

* [SecretNamespace](/docs/reference/typescript/types#secretnamespace)
* [SecretValueResponse](/docs/reference/typescript/types#secretvalueresponse)

## list

List secret metadata (never the values), optionally filtered by namespace.

```typescript
const secrets = await client.secrets.list({ namespace: 'llm_provider' });
secrets.forEach(s => console.log(s.name, s.key_hint));
```

```typescript
NotteSecrets.list(options?: SecretListOptions): Promise<SecretMetadata[]>;
```

### Parameters

- **`options`** (`SecretListOptions`): Default:

```typescript
{}
```

### Returns

```typescript
Promise<SecretMetadata[]>
```

### Related types

* [SecretListOptions](/docs/reference/typescript/types#secretlistoptions)
* [SecretMetadata](/docs/reference/typescript/types#secretmetadata)

## store

Store (or overwrite) a secret and return its metadata.

```typescript
const meta = await client.secrets.store({ namespace: 'function_env', name: 'API_TOKEN', value: 'xyz' });
console.log(meta.id, meta.key_hint);
```

```typescript
NotteSecrets.store(body: SecretStoreOptions): Promise<SecretMetadata>;
```

### Parameters

- **`body`** (`SecretStoreOptions`, required)

### Returns

```typescript
Promise<SecretMetadata>
```

### Related types

* [SecretMetadata](/docs/reference/typescript/types#secretmetadata)
* [SecretStoreOptions](/docs/reference/typescript/types#secretstoreoptions)
