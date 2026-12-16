---
title: "Usage"
description: "Read usage from TypeScript."
type: reference
reviewed: 2026-12-08
related:
  - reference/typescript
  - reference/api
  - get-started/code
---
Usage and billing, the counterpart of `GET /usage` and `GET /usage/logs`.

```typescript
const usage = await client.usage.get();
console.log(usage.total_cost, usage.balance_amount);
```

```typescript
import { NotteUsage } from 'notte-sdk';
```

```typescript
new NotteUsage(client: NotteClient): NotteUsage;
```

- **`client`** (`NotteClient`, required)

## Usage

* [get](/docs/reference/typescript/usage#get): Usage summary for a monthly period (current month by default).
* [logs](/docs/reference/typescript/usage#logs): Paginated per-request usage logs, optionally filtered by endpoint.

## get

Usage summary for a monthly period (current month by default).

```typescript
const usage = await client.usage.get({ period: 'May 2025' });
console.log(`$&#123;usage.session_count&#125; sessions, $$&#123;usage.total_cost&#125;`);
```

```typescript
NotteUsage.get(options?: UsageOptions): Promise<UsageResponse>;
```

### Parameters

- **`options`** (`UsageOptions`): Default:

```typescript
{}
```

### Returns

```typescript
Promise<UsageResponse>
```

### Related types

* [UsageOptions](/docs/reference/typescript/types#usageoptions)
* [UsageResponse](/docs/reference/typescript/types#usageresponse)

## logs

Paginated per-request usage logs, optionally filtered by endpoint.

```typescript
const page = await client.usage.logs({ endpoint: 'sessions.start', page: 1, page_size: 50 });
page.items.forEach(log => console.log(log.created_at, log.endpoint, log.duration_ms));
```

```typescript
NotteUsage.logs(options?: UsageLogsOptions): Promise<PaginatedResponseUsageLog>;
```

### Parameters

- **`options`** (`UsageLogsOptions`): Default:

```typescript
{}
```

### Returns

```typescript
Promise<PaginatedResponseUsageLog>
```

### Related types

* [PaginatedResponseUsageLog](/docs/reference/typescript/types#paginatedresponseusagelog)
* [UsageLogsOptions](/docs/reference/typescript/types#usagelogsoptions)
