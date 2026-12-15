---
title: Session tags
description: Label sessions by customer or job, find matching runs and cap concurrent browsers per customer.
type: guide
reviewed: 2026-12-13
readFirst:
  - sessions
related:
  - production/multi-tenant
  - production/scale
  - reference/api/sessions
---

If one customer runs a large batch, you can limit how many browsers they use at once. Set a `customer` tag when each session starts, then use the same key to find the customer's runs or enforce a concurrency limit.

## Tag a session

Pass up to 20 string pairs in `tags` when you [start a session](/docs/reference/api/sessions#start-a-session). Keys accept 1–40 ASCII letters, digits, dots, underscores or hyphens. Values accept 1–256 characters. Tags stay fixed for the life of the session.

Use an internal ID like `cust_42`. Keep secrets and personal details out of tags. Your backend should derive the ID from the signed-in account and check access separately.

These examples use the REST API with `NOTTE_API_KEY`. They start one billable browser, find it by both tags, then stop it. Install `requests` for Python or use Node.js with built-in `fetch`.

```python tab=Python file=tags.py
import os
import requests

api = "https://api.notte.cc/sessions"
tags = {"customer": "cust_42", "job": "invoices"}
with requests.Session() as http:
    http.headers["Authorization"] = "Bearer " + os.environ["NOTTE_API_KEY"]
    start = http.post(f"{api}/start", json={"tags": tags}, timeout=60)
    start.raise_for_status()
    session_id = start.json()["session_id"]
    try:
        filters = {f"tags[{k}]": v for k, v in tags.items()}
        page = http.get(api, params=filters, timeout=30)
        page.raise_for_status()
        print([item["session_id"] for item in page.json()["items"]])
    finally:
        http.delete(f"{api}/{session_id}/stop", timeout=30).raise_for_status()
```

```typescript tab=TypeScript file=tags.mts
const api = "https://api.notte.cc/sessions";
const tags = { customer: "cust_42", job: "invoices" };
async function request(path: string, options: RequestInit = {}) {
  const response = await fetch(api + path, {
    ...options,
    headers: {
      Authorization: `Bearer ${process.env.NOTTE_API_KEY}`,
      "Content-Type": "application/json",
    },
  });
  if (!response.ok) throw new Error(`HTTP ${response.status}`);
  return response;
}

const start = await request("/start", {
  method: "POST", body: JSON.stringify({ tags }),
});
const { session_id } = await start.json();
try {
  const filters = new URLSearchParams();
  for (const [k, v] of Object.entries(tags)) filters.set(`tags[${k}]`, v);
  const page = await (await request(`?${filters}`)).json();
  for (const item of page.items) console.log(item.session_id);
} finally {
  await request(`/${session_id}/stop`, { method: "DELETE" });
}
```

## Find past runs

[List sessions](/docs/reference/api/sessions#list-sessions) matches every supplied pair exactly. Set `only_active=false` to include closed sessions. For example, this query returns the first page of invoice runs for one customer.

```bash
curl -G "https://api.notte.cc/sessions" \
  -H "Authorization: Bearer $NOTTE_API_KEY" \
  --data-urlencode "tags[customer]=cust_42" \
  --data-urlencode "tags[job]=invoices" \
  --data-urlencode "only_active=false"
```

## Limit browsers per customer

[Create a tag limit](/docs/reference/api/sessions#create-a-session-tag-limit) once for the workspace. This request changes the limit for every value of the `customer` key.

```bash
curl -X POST "https://api.notte.cc/session-tag-limits" \
  -H "Authorization: Bearer $NOTTE_API_KEY" \
  -H "Content-Type: application/json" \
  -d '{"key":"customer","max_active_sessions":2}'
```

Each customer can now hold two active or authenticating sessions. A third start for `cust_42` returns HTTP 429 even if `cust_73` has no sessions. Queue that job until capacity frees up. Workspace limits still apply.

To allow five browsers for just one customer, create another rule with `"value":"cust_42"` and `"max_active_sessions":5`. The specific rule takes precedence. A session without the key falls outside this rule, so set the tag on every start.

[List rules](/docs/reference/api/sessions#list-session-tag-limits) to find the rule ID, then [update](/docs/reference/api/sessions#update-a-session-tag-limit) or [delete](/docs/reference/api/sessions#delete-a-session-tag-limit) it.
