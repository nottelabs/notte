# waitForAuth

Wait for an accepted operation. Aborting this wait does not cancel the server operation.

```typescript
NotteManagedAuth.waitForAuth(operation: ManagedAuthOperation, options?: AuthWaitOptions): Promise<ManagedAuthOperation>;
```

## Parameters
- **`operation`** (`ManagedAuthOperation`, required)
- **`options`** (`AuthWaitOptions`), defaults to `{}`

## Returns

```typescript
Promise<ManagedAuthOperation>
```

## Related types

- `AuthWaitOptions`
- `ManagedAuthOperation`
