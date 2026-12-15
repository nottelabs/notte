---
title: Company news
description: Search news articles about a company by name, domain, ticker or ISIN, with filters and cursor pagination.
type: guide
reviewed: 2026-12-08
readFirst:
  - data
related:
  - data/company-enrichment
  - data/search
  - reference/api/data
---

`POST /data/news/search` returns recent articles about a company. You can filter by publisher, country, language and article type, and page through results with a cursor. Try it in the [Console playground](https://console.notte.cc/data-apis/news).

## Before you begin

Put your API key in `NOTTE_API_KEY`. Results are cached for 5 minutes by default. See [Caching](/docs/data#caching).

## Search news about a company

```bash
curl -X POST https://api.notte.cc/data/news/search \
  -H "Authorization: Bearer $NOTTE_API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
    "searchBy": {"type": "entity", "entity": {"type": "name", "name": "Stripe"}},
    "limit": 2
  }'
```

```json
{
  "data": [
    {
      "id": "59a2a2b022898353547631c59f6eb09f",
      "story_id": "88d3b5ceb2ca4b0cea76c3af4ec4a38c",
      "url": "https://finance.yahoo.com/...",
      "title": "Stripe Just Built the Full-Stack Agent Commerce Infrastructure in One Day",
      "description": "...",
      "language": "en",
      "authors": ["Tessa Vaughn"],
      "published_at": "2026-09-23T11:17:02Z",
      "type": "editorial",
      "source": { "name": "Yahoo! Finance", "domain": "finance.yahoo.com" }
    }
  ],
  "has_more": true,
  "next_cursor": "MjowNmM4...",
  "meta": { "count": 2 },
  "request_id": "..."
}
```

Each article also has a `match` object that describes how it matched your entity.

## Identify the company

`searchBy` is required: `{"type": "entity", "entity": {...}}`. The entity is one of:

```json
{"type": "name", "name": "Stripe"}
{"type": "domain", "domain": "stripe.com"}
{"type": "ticker", "ticker": "AAPL", "exchange": "NASDAQ"}
{"type": "isin", "isin": "US0378331005"}
```

## Filter, sort and page

| Parameter | Type | Default | Description |
| - | - | - | - |
| `filterBy` | object | | Narrow the results. See below |
| `sortBy` | object | `{"type": "newest"}` | `{"type": "newest"}` or `{"type": "relevance"}` |
| `limit` | integer | `10` | Articles per page |
| `cursor` | string | | `next_cursor` from the previous response, to get the next page |
| `tags` | string[] | | Free-form labels attached to the request |

`filterBy` fields:

- `sourceDomain`: only these publishers, for example `["reuters.com"]`.
- `sourceCountry`: publisher countries, for example `["us", "gb"]`.
- `articleLanguage`: for example `["en", "fr"]`.
- `articleType`: a list of `editorial`, `press_release`, `regulatory_filing` or `advisory`, for example `["editorial"]`.

To read every page, send each response's `next_cursor` as `cursor` and stop when `has_more` is `false`.

## Check that it worked

`data` holds articles, and `meta.count` matches their number.

## Troubleshooting

### Articles are about another company with the same name

Search by `domain`, `ticker` or `isin` instead of `name`.

### `data` is empty

No recent article matched the entity and filters. Remove filters, or widen `articleType` and `articleLanguage`.
