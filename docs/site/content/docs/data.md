---
title: Data APIs
description: Turn a URL, a company, a person or a search into structured JSON with one REST call, and control caching, timeouts and usage.
type: overview
reviewed: 2026-12-08
readFirst:
  - get-started/access-tokens
related:
  - data/fetch
  - data/raw-fetch
  - data/company-enrichment
  - reference/api/data
---

Data APIs are single-call REST endpoints. You send a URL, a domain, a name or a query, and you get structured JSON back, with no browser session to manage. Try each one in the [Console playground](https://console.notte.cc/data-apis), and create an API key under [API keys](https://console.notte.cc/apikeys).

To extract your own schema from any page with an LLM, use [Fetch a page](/docs/data/fetch). To find pages first, use [Search the web](/docs/data/search). To build an endpoint for a site that has none, use the [Anything API](https://anything.notte.cc/docs).

## Quick start

```bash
curl -X POST https://api.notte.cc/data/brand/retrieve \
  -H "Authorization: Bearer $NOTTE_API_KEY" \
  -H "Content-Type: application/json" \
  -d '{"type": "by_domain", "domain": "stripe.com"}'
```

Every request needs your API key as a bearer token: `-H "Authorization: Bearer $NOTTE_API_KEY"`.

## Available Data APIs

| API | Endpoint | Use it to |
| - | - | - |
| [Raw fetch](/docs/data/raw-fetch) | `POST /data/web/fetch` | Get a page as HTML, markdown or product data |
| [Styleguide](/docs/data/styleguide) | `GET /data/web/styleguide` | Extract a website's colors, fonts and components |
| [Products](/docs/data/products) | `POST /data/products/extract` | Extract price, variants and images from a product page |
| [Company enrichment](/docs/data/company-enrichment) | `POST /data/brand/retrieve` | Get logos, colors, socials and company details |
| [Merchant resolution](/docs/data/merchants) | `POST /data/brand/retrieve` | Turn a raw card-statement line into a merchant |
| [Maps businesses](/docs/data/maps) | `POST /data/maps/search` | Find local businesses on Google Maps |
| [People enrichment](/docs/data/people) | `POST /data/people/enrich` | Enrich a person from a name, email or social profile |
| [Company news](/docs/data/news) | `POST /data/news/search` | Search news articles about a company |
| [Monitors](/docs/data/monitors) | `POST /data/monitors` | Watch a page on a schedule and get a webhook when it changes |

List them at any time with `GET /data`.

## YouTube retirement

Standalone YouTube extraction is being retired. After retirement, authenticated calls to `POST /data/youtube/extract`, including calls from older SDKs, return HTTP `410 Gone` with `error_code` set to `YOUTUBE_EXTRACT_RETIRED`. Remove these calls and stop retrying them.

If you only need page text, [Web Fetch](/docs/data/raw-fetch) can request Markdown with `"formats": {"markdown": true}`. Availability depends on the page. Fetch does not provide equivalent structured transcripts, video metadata or channel listings.

## Caching

Results are cached on the server. The default cache time depends on the API:

| API | Default cache |
| - | - |
| Company enrichment | 7 days |
| Styleguide, People, Merchants | 24 hours |
| Maps | 1 hour |
| Fetch, Products | 15 minutes |
| News | 5 minutes |
| Monitors | Never cached (always live) |

Control it per request with these headers:

| Header | Type | Effect |
| - | - | - |
| `X-Notte-Cache-Mode` | string | `default` uses the cache (the default), `refresh` fetches again and updates the cache, `bypass` skips it |
| `X-Notte-Cache-Max-Age-Ms` | integer | The oldest cached result you accept, in milliseconds. `0` forces a fresh result |
| `X-Notte-Cache-Ttl-Seconds` | integer | Store the result for less time than the default. `0` means do not store it |

Fetch, Styleguide and Company enrichment (including Merchant resolution) responses include `cache_metadata` with `status` (`hit` or `miss`) and `age_ms`. Read your current policy with `GET /data/cache`, and clear cached results with `DELETE /data/cache`.

## Common parameters

Some APIs accept these optional fields. Unsupported fields are rejected, so check the last column before you send them.

| Field | What it does | Accepted by |
| - | - | - |
| `timeoutOpts` | `milliseconds` (integer) and `behavior`: `fail` returns an error on timeout, `return-partial` returns what was collected so far | Fetch, Styleguide, Company enrichment, Merchant resolution, People |
| `zdr` | `enabled` turns on zero data retention for the request. `disabled` is the default | Fetch, Styleguide, People |
| `tags` | Free-form labels attached to the request | Fetch, Styleguide, Company enrichment, Merchant resolution, People, News, Monitors |

Products and Maps take none of them. Styleguide is a `GET`, so they are query parameters there (`timeoutOpts[milliseconds]`, `timeoutOpts[behavior]`, `zdr`, `tags`). For the others they go in the JSON body.

## Errors

Errors return a JSON body with an `error_code`, a `message` and a `request_id`:

```json
{
  "error_code": "UNAUTHORIZED",
  "message": "Not authenticated",
  "request_id": "6bc00896-30e1-490d-8de8-16756eb7c95f"
}
```

| Status | `error_code` | Meaning |
| - | - | - |
| `400` | `INPUT_VALIDATION_ERROR` | A field is missing or invalid. The `message` names it |
| `401` | `UNAUTHORIZED` | Missing or invalid API key |
| `408` | `TIMEOUT` | The page did not finish loading in time |
| | `NOT_FOUND` | The API could not resolve what you asked for, for example an unknown merchant |

Some endpoints can also return `422` with a `detail` array for validation errors. Handle both `400` and `422` as invalid input. Include the `request_id` when you contact support.

## Usage

`GET /data/analytics` returns your request counts, successes, partial results and p50/p95 latency per API. It takes optional `since` and `until` query parameters (ISO 8601) and defaults to the last 7 days. You can also see usage in the [Console](https://console.notte.cc/data-apis/usage).

```bash
curl https://api.notte.cc/data/analytics \
  -H "Authorization: Bearer $NOTTE_API_KEY"
```

```json
{
  "data": [
    {
      "operation": "products",
      "capability": "products",
      "requests": 37,
      "successes": 25,
      "partial_results": 0,
      "server_errors": 0,
      "p50_ms": 6093.5,
      "p95_ms": 25712.3
    }
  ],
  "since": "2026-11-04T20:10:09Z",
  "until": "2026-11-11T20:10:09Z"
}
```

To inspect individual requests, use `GET /data/analytics/requests` and `GET /data/analytics/requests/{request_id}`.
