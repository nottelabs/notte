---
title: Merchant resolution
description: Turn a raw card or bank statement descriptor into the merchant behind it, with logos, colors and company details.
type: guide
reviewed: 2026-12-08
readFirst:
  - data
related:
  - data/company-enrichment
  - reference/api/data
---

`POST /data/brand/retrieve` with `"type": "by_transaction"` takes the messy text from a card or bank statement and returns the merchant behind it. The profile is the same as in [Company enrichment](/docs/data/company-enrichment). Try it in the [Console playground](https://console.notte.cc/data-apis/merchants).

## Before you begin

Put your API key in `NOTTE_API_KEY`. Results are cached for 24 hours by default. See [Caching](/docs/data#caching).

## Resolve a descriptor

```bash
curl -X POST https://api.notte.cc/data/brand/retrieve \
  -H "Authorization: Bearer $NOTTE_API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
    "type": "by_transaction",
    "transaction_info": "STARBUCKS STORE 12345 SEATTLE WA",
    "country_gl": "us"
  }'
```

```json
{
  "status": "ok",
  "code": 200,
  "brand": {
    "domain": "starbucks.com",
    "title": "Starbucks Coffee Company",
    "colors": [{ "hex": "#00754a", "source": "site" }],
    "logos": [{ "url": "https://www.starbucks.com/assets/icons/siren.svg", "type": "logo" }]
  }
}
```

## Parameters

| Parameter | Type | Default | Description |
| - | - | - | - |
| `type` | string, required | | Always `by_transaction` |
| `transaction_info` | string, required | | The descriptor text, 3 to 500 characters |
| `country_gl` | string | | Country code to narrow the match, for example `us` |
| `city` | string | | City from the transaction |
| `mcc` | string | | Merchant category code |
| `phone` | string | | Merchant phone number from the transaction |
| `high_confidence_only` | boolean | `false` | Only return a match when the API is confident |
| `maxSpeed` | boolean | `false` | Prioritize speed |
| `timeoutOpts` | object | | `milliseconds` and `behavior`: `fail` or `return-partial` |
| `tags` | string[] | | Free-form labels attached to the request |

## Check that it worked

`status` is `ok` and `brand.domain` is the merchant's website.

## Troubleshooting

### `NOT_FOUND`

The descriptor could not be resolved reliably:

```json
{
  "error_code": "NOT_FOUND",
  "message": "The merchant could not be identified reliably.",
  "request_id": "..."
}
```

Add `city`, `mcc` or `phone` from the transaction and retry.

### `400` `INPUT_VALIDATION_ERROR`

`transaction_info` is missing, shorter than 3 characters or longer than 500.
