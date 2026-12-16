---
title: Company enrichment
description: Get a company's logos, colors, socials and details from its domain, name, email, ticker or a page URL.
type: guide
reviewed: 2026-12-08
readFirst:
  - data
related:
  - data/merchants
  - data/styleguide
  - data/news
  - reference/api/data
---

`POST /data/brand/retrieve` returns a company profile. The `type` field says how you identify the company. To resolve a card-statement line instead, see [Merchant resolution](/docs/data/merchants). Try it in the [Console playground](https://console.notte.cc/data-apis/brands).

## Before you begin

Put your API key in `NOTTE_API_KEY`. Results are cached for 7 days by default. See [Caching](/docs/data#caching).

## Look up a company

```bash
curl -X POST https://api.notte.cc/data/brand/retrieve \
  -H "Authorization: Bearer $NOTTE_API_KEY" \
  -H "Content-Type: application/json" \
  -d '{"type": "by_domain", "domain": "stripe.com"}'
```

```json
{
  "status": "ok",
  "code": 200,
  "brand": {
    "domain": "stripe.com",
    "title": "Stripe",
    "description": "Stripe is a financial services platform that helps all types of businesses accept payments...",
    "colors": [{ "hex": "#533afd", "source": "site" }],
    "logos": [{ "url": "https://images.stripeassets.com/.../favicon.svg", "type": "icon" }],
    "socials": [{ "type": "...", "url": "..." }],
    "links": { "careers": "...", "privacy": "...", "contact": "...", "blog": "...", "pricing": "..." },
    "primary_language": "english"
  },
  "cache_metadata": { "status": "miss", "age_ms": 0 },
  "request_id": "...",
  "partial": false
}
```

## Choose how to identify the company

| `type` | Required field | Notes |
| - | - | - |
| `by_domain` | `domain` | For example `stripe.com` |
| `by_name` | `name` | Optional `country_gl` to narrow the match |
| `by_email` | `email` | For example `hello@stripe.com` |
| `by_ticker` | `ticker` | Optional `ticker_exchange`, default `NASDAQ` |
| `by_direct_url` | `direct_url` | A specific page to profile |

## Optional parameters

| Parameter | Type | Default | Description |
| - | - | - | - |
| `maxAgeMs` | integer | `7776000000` (90 days) | The oldest cached profile you accept. Not on `by_direct_url` |
| `maxSpeed` | boolean | `false` | Prioritize speed. Not on `by_direct_url` |
| `force_language` | string | | Return text fields in this language, for example `english` or `french`. Not on `by_direct_url` |
| `timeoutOpts` | object | | `milliseconds` and `behavior`: `fail` or `return-partial` |
| `tags` | string[] | | Free-form labels attached to the request |

## Response fields

`brand` can contain `domain`, `title`, `description`, `slogan`, `colors`, `logos`, `backdrops`, `socials`, `address`, `stock`, `employees`, `industries`, `links`, `email`, `phone`, `is_nsfw` and `primary_language`. Fields that were not found are `null` or empty.

## Check that it worked

`status` is `ok` and `partial` is `false`.

## Troubleshooting

### `partial` is `true`

The profile is incomplete, often after a `return-partial` timeout. Retry with a longer `timeoutOpts.milliseconds`, or without `maxSpeed`.

### `by_name` returns the wrong company

Names are ambiguous. Add `country_gl`, or look the company up `by_domain`.

### `maxAgeMs`, `maxSpeed` or `force_language` is rejected

These fields are not available with `by_direct_url`. Remove them, or use another `type`.
