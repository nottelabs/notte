---
title: "Managed auth"
description: "Create connect links and manage connections from TypeScript."
type: reference
reviewed: 2026-12-08
related:
  - reference/typescript
  - reference/api
  - get-started/code
---
Connection verification and recovery through `client.managedAuth`.

```typescript
const operation = await client.managedAuth.refreshConnection("<connection-id>", { wait: false });
await client.managedAuth.waitForAuth(operation);
```

```typescript
import { NotteManagedAuth } from 'notte-sdk';
```

```typescript
new NotteManagedAuth(client: NotteClient): NotteManagedAuth;
```

- **`client`** (`NotteClient`, required)

## Usage

* [checkConnection](/docs/reference/typescript/managed-auth#checkconnection): Run only the verifier; this does not submit login credentials.
* [getOperation](/docs/reference/typescript/managed-auth#getoperation)
* [waitForAuth](/docs/reference/typescript/managed-auth#waitforauth): Wait for an accepted operation. Aborting this wait does not cancel the server operation.
* [refreshConnection](/docs/reference/typescript/managed-auth#refreshconnection): Verify first, logging in only when required and automatic recovery is allowed.
* [reauthenticateConnection](/docs/reference/typescript/managed-auth#reauthenticateconnection): Explicitly request a new login. Conflicting operations remain HTTP 409 errors.

## checkConnection

Run only the verifier; this does not submit login credentials.

```typescript
NotteManagedAuth.checkConnection(connectionId: string): Promise<ManagedAuthRunResponse>;
```

### Parameters
- **`connectionId`** (`string`, required)

### Returns

```typescript
Promise<ManagedAuthRunResponse>
```

### Related types

- `ManagedAuthRunResponse`

## getOperation

```typescript
NotteManagedAuth.getOperation(operationId: string, options?: Pick<AuthWaitOptions, "signal">): Promise<ManagedAuthOperation>;
```

### Parameters
- **`operationId`** (`string`, required)
- **`options`** (`Pick<AuthWaitOptions, 'signal'>`), defaults to `{}`

### Returns

```typescript
Promise<ManagedAuthOperation>
```

### Related types

- `AuthWaitOptions`
- `ManagedAuthOperation`

## reauthenticateConnection

Explicitly request a new login. Conflicting operations remain HTTP 409 errors.

```typescript
NotteManagedAuth.reauthenticateConnection(connectionId: string, options?: ManagedAuthRunOptions): Promise<ManagedAuthOperation>;
```

### Parameters
- **`connectionId`** (`string`, required)
- **`options`** (`ManagedAuthRunOptions`), defaults to `{}`

### Returns

```typescript
Promise<ManagedAuthOperation>
```

### Related types

- `ManagedAuthOperation`
- `ManagedAuthRunOptions`

## refreshConnection

Verify first, logging in only when required and automatic recovery is allowed.

```typescript
NotteManagedAuth.refreshConnection(connectionId: string, options?: ManagedAuthRunOptions): Promise<ManagedAuthOperation>;
```

### Parameters
- **`connectionId`** (`string`, required)
- **`options`** (`ManagedAuthRunOptions`), defaults to `{}`

### Returns

```typescript
Promise<ManagedAuthOperation>
```

### Related types

- `ManagedAuthOperation`
- `ManagedAuthRunOptions`

## waitForAuth

Wait for an accepted operation. Aborting this wait does not cancel the server operation.

```typescript
NotteManagedAuth.waitForAuth(operation: ManagedAuthOperation, options?: AuthWaitOptions): Promise<ManagedAuthOperation>;
```

### Parameters
- **`operation`** (`ManagedAuthOperation`, required)
- **`options`** (`AuthWaitOptions`), defaults to `{}`

### Returns

```typescript
Promise<ManagedAuthOperation>
```

### Related types

- `AuthWaitOptions`
- `ManagedAuthOperation`
