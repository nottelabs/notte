# refreshConnection

Verify first, logging in only when required and automatic recovery is allowed.

```typescript
NotteManagedAuth.refreshConnection(connectionId: string, options?: ManagedAuthRunOptions): Promise<ManagedAuthOperation>;
```

## Parameters
- **`connectionId`** (`string`, required)
- **`options`** (`ManagedAuthRunOptions`), defaults to `{}`

## Returns

```typescript
Promise<ManagedAuthOperation>
```

## Related types

- `ManagedAuthOperation`
- `ManagedAuthRunOptions`
