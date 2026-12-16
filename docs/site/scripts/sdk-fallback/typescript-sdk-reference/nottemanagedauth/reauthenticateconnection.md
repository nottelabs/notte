# reauthenticateConnection

Explicitly request a new login. Conflicting operations remain HTTP 409 errors.

```typescript
NotteManagedAuth.reauthenticateConnection(connectionId: string, options?: ManagedAuthRunOptions): Promise<ManagedAuthOperation>;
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
