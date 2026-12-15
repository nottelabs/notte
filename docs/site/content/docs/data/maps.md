---
title: Maps businesses
description: Find local businesses on Google Maps with ratings, hours, address and contact details.
type: guide
reviewed: 2026-12-08
readFirst:
  - data
related:
  - data/raw-fetch
  - data/company-enrichment
  - reference/api/data
---

`POST /data/maps/search` returns businesses from a Google Maps search, or from a Google Maps URL you already have. To parse a single place page as part of a page fetch, see [Raw fetch](/docs/data/raw-fetch#choose-the-formats). Try it in the [Console playground](https://console.notte.cc/data-apis/maps).

## Before you begin

Put your API key in `NOTTE_API_KEY`. Results are cached for 1 hour by default. Maps takes no `timeoutOpts`, `zdr` or `tags`.

## Search for businesses

```bash
curl -X POST https://api.notte.cc/data/maps/search \
  -H "Authorization: Bearer $NOTTE_API_KEY" \
  -H "Content-Type: application/json" \
  -d '{"search": "coffee shops in Brooklyn, NY"}'
```

```json
{
  "results": [
    {
      "place_id": "ChIJ2wEUJhtbwokRIm0YqqLWk7o",
      "name": "Casita of Brooklyn",
      "rating": 4.8,
      "number_of_reviews": 0,
      "website": null,
      "google_maps_url": "https://www.google.com/maps/place/...",
      "google_category": ["Coffee shop"],
      "latitude": 40.668,
      "longitude": -73.9878,
      "claimed": true
    }
  ]
}
```

Send either of these:

| Parameter | Type | Description |
| - | - | - |
| `search` | string | What to look for, for example `coffee shops in Brooklyn, NY` |
| `url` | string | A Google Maps URL to read instead of running a search |

## Response fields

Each item in `results` can include:

| Field | Description |
| - | - |
| `place_id`, `cid` | Google identifiers |
| `name`, `about`, `google_description` | Name and descriptions |
| `google_category` | Categories, for example `["Coffee shop"]` |
| `rating`, `number_of_reviews`, `google_reviews_url` | Reviews |
| `website`, `google_phone`, `google_maps_url` | Contact and links |
| `google_hours` | Opening hours |
| `google_price_range_dollar_sign` | Price level, for example `$$` |
| `claimed` | Whether the owner claimed the listing |
| `latitude`, `longitude` | Coordinates |
| `street_addr`, `city`, `state`, `postal_code`, `country` | Address |
| `order_online_url`, `google_orders_urls` | Ordering links |

## Check that it worked

`results` is a non-empty array, and each item has a `place_id` and a `google_maps_url`.

## Troubleshooting

### `results` is empty

The search matched nothing. Add a place to the query, such as a city and state, or pass a Google Maps `url`.

### The request is rejected as invalid

Send either `search` or `url`.
