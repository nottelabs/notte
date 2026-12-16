---
title: Search the web
description: Search the public web and get ranked links, a sourced answer, or structured output from one REST call.
type: guide
reviewed: 2026-12-08
readFirst:
  - data
related:
  - data/fetch
  - reference/api/search
---

Search looks up the public web and returns ranked results, a written answer with its sources, or structured output. Use it when you need links and context before you [fetch a page](/docs/data/fetch). The endpoint is `POST /search`.

## Before you begin

Put your API key in `NOTTE_API_KEY`. The Python example uses `requests` (`pip install requests`).

## Search

```python tab=Python file=search.py
import os

import requests

response = requests.post(
    "https://api.notte.cc/search",
    headers={"Authorization": f"Bearer {os.environ['NOTTE_API_KEY']}"},
    json={
        "q": "notte browser automation",
        "depth": "standard",
        "outputType": "searchResults",
    },
)
response.raise_for_status()
print(response.json())
```

```typescript tab=TypeScript file=search.ts
const response = await fetch("https://api.notte.cc/search", {
  method: "POST",
  headers: {
    Authorization: `Bearer ${process.env.NOTTE_API_KEY}`,
    "Content-Type": "application/json",
  },
  body: JSON.stringify({
    q: "notte browser automation",
    depth: "standard",
    outputType: "searchResults",
  }),
});
if (!response.ok) throw new Error(await response.text());
console.log(await response.json());
```

```bash tab=cURL
curl -X POST https://api.notte.cc/search \
  -H "Authorization: Bearer $NOTTE_API_KEY" \
  -H "Content-Type: application/json" \
  -d '{"q": "notte browser automation", "depth": "standard", "outputType": "searchResults"}'
```

| Parameter | Type | Default | Description |
| - | - | - | - |
| `q` | string, required | | The search query |
| `depth` | string | `standard` | How thorough the search is: `standard`, `fast` or `deep` |
| `outputType` | string | `searchResults` | What to return: `searchResults`, `sourcedAnswer` or `structured` |

Extra fields are forwarded to the search, for example `maxResults` or `includeDomains`.

## Choose the output

- `searchResults`: a `results` array of ranked links. Each item has `url`, `name` and `content` (a snippet).
- `sourcedAnswer`: an `answer` string and `sources`, the list of URLs that support it.
- `structured`: structured output, when you also pass a schema.

## Check that it worked

With `searchResults`, the response has a non-empty `results` array. Pass one of the `url` values to [Fetch a page](/docs/data/fetch) to read it in full.

## Troubleshooting

### `422` validation error

`q` is missing, or a field has the wrong type. Send `q` as a string.

### `401`

The API key is missing or invalid. Send it as `Authorization: Bearer $NOTTE_API_KEY`.
