---
title: Raw fetch
description: Load a URL in a cloud browser and get its HTML, markdown, product data or parsed Google Maps data in one call.
type: guide
reviewed: 2026-12-08
readFirst:
  - data
related:
  - data/fetch
  - data/products
  - data/maps
  - reference/api/data
---

`POST /data/web/fetch` loads a URL in a cloud browser and returns the formats you ask for: HTML, markdown, product data or parsed Google Maps data. No LLM runs on your schema. To extract your own schema with an LLM, use [Fetch a page](/docs/data/fetch). Try it in the [Console playground](https://console.notte.cc/data-apis/fetch).

## Before you begin

Put your API key in `NOTTE_API_KEY`. [Data APIs](/docs/data) covers caching, common parameters and errors for every Data API.

## Fetch a page

```bash
curl -X POST https://api.notte.cc/data/web/fetch \
  -H "Authorization: Bearer $NOTTE_API_KEY" \
  -H "Content-Type: application/json" \
  -d '{"url": "https://example.com", "formats": {"markdown": true}}'
```

```json
{
  "url": "https://example.com/",
  "markdown": {
    "requested": true,
    "success": true,
    "data": "Example Domain\n\nThis domain is for use in documentation examples..."
  },
  "metadata": { "title": "Example Domain", "language": "en" },
  "cache_metadata": { "status": "miss", "age_ms": 0 },
  "isPartial": false,
  "request_id": "9efce509-100a-4bac-9afe-c38323c84303"
}
```

Each format you request comes back as `{ requested, success, data }`. Formats you did not request have `requested: false`.

## Choose the formats

`url` (string) and `formats` (object) are required. Set any of these to `true` in `formats`:

- `html`: the page HTML.
- `markdown`: the page as markdown.
- `product`: [product data](/docs/data/products).
- `parse`: parsed Google Maps data. Also set `parseParams`.

To get parsed Google Maps data, request `parse` and set the parser. The result comes back in the response's `parsed` field.

```json
{
  "url": "https://www.google.com/maps/place/...",
  "formats": {"parse": true},
  "parseParams": {"type": "prebuilt", "parser": "google-maps"}
}
```

Fine-tune each format:

- `markdownParams`: `includeLinks` (default `true`), `includeImages` (default `false`), `inlineImages` (`placeholder` or `preserve`).
- `productParams`: `dedupeImages` (default `false`).

## Control how the page loads

`sharedParams` sets how the page loads before extraction:

| Field | Default | Description |
| - | - | - |
| `waitFor` | `500` | How long to wait after load, in milliseconds |
| `actions` | none | Steps to run before extracting, in order |
| `mainContentOnly` | `false` | Keep only the main content |
| `includeSelectors`, `excludeSelectors` | none | CSS selectors to keep or drop |
| `theme` | `light` | `light` or `dark` |

Each action is one of:

```json
{"do": "wait", "timeMs": 1000}
{"do": "scroll", "direction": "down", "amount": "viewport", "maxScrolls": 3}
{"do": "perform", "action": "click the Load more button"}
```

`maxAgeMs` (integer) sets the oldest cached result you accept. Omit it for the default policy, or send `0` to force a fresh load. Raw fetch also takes `timeoutOpts`, `zdr` and `tags`. See [Common parameters](/docs/data#common-parameters) and [Caching](/docs/data#caching).

## Check that it worked

The requested format has `success: true` and its content in `data`. `cache_metadata.status` is `miss` for a fresh load and `hit` for a cached one.

## Troubleshooting

### `408` `TIMEOUT`

The page did not finish loading in time. Raise `timeoutOpts.milliseconds`, or set `timeoutOpts.behavior` to `return-partial` to get what loaded.

### `isPartial` is `true`

The result is incomplete, usually after a `return-partial` timeout. Retry with a longer timeout.

### A format has `success: false`

The page did not yield that format, for example `product` on a page that is not a product page. Check the other formats, or use [Products](/docs/data/products) to see `isProductPage`.

### Content loads only after scrolling or a click

Add `actions` in `sharedParams`, such as a `scroll` or a `perform` step, and raise `waitFor`.
