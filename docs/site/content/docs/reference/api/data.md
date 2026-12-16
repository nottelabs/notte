---
title: "Data APIs"
description: "Structured data endpoints: products, companies, people, maps, news, YouTube, monitors and more."
type: reference
reviewed: 2026-12-08
readFirst:
  - reference/api
related:
  - reference/api
  - data
  - reference/errors
---
Structured data endpoints: products, companies, people, maps, news, YouTube, monitors and more. For the base URL, authentication and pagination, see [Conventions and auth](/docs/reference/api). For error codes, see [Errors](/docs/reference/errors).

## Endpoints

| Method | Path | Description |
| - | - | - |
| GET | `/data/analytics` | [Analytics summary](#analytics-summary) |
| GET | `/data/analytics/requests` | [Requests history](#requests-history) |
| GET | `/data/analytics/requests/{request_id}` | [Requests detail](#requests-detail) |
| GET | `/data/cache` | [Get policy](#get-policy) |
| DELETE | `/data/cache` | [Invalidate cache](#invalidate-cache) |
| POST | `/data/brand/retrieve` | [Retrieve brand](#retrieve-brand) |
| POST | `/data/products/extract` | [Extract product endpoint](#extract-product-endpoint) |
| GET | `/data/web/styleguide` | [Extract a website styleguide](#extract-a-website-styleguide) |
| POST | `/data/maps/search` | [Search maps](#search-maps) |
| GET | `/data/monitors` | [List monitors](#list-monitors) |
| POST | `/data/monitors` | [Create monitors](#create-monitors) |
| GET | `/data/monitors/limits` | [Monitors limits](#monitors-limits) |
| GET | `/data/monitors/credit-usage` | [Credit usage](#credit-usage) |
| GET | `/data/monitors/runs` | [Account runs](#account-runs) |
| GET | `/data/monitors/changes` | [Account changes](#account-changes) |
| GET | `/data/monitors/{monitor_id}` | [Retrieve monitors](#retrieve-monitors) |
| PATCH | `/data/monitors/{monitor_id}` | [Update monitors](#update-monitors) |
| DELETE | `/data/monitors/{monitor_id}` | [Delete monitors](#delete-monitors) |
| POST | `/data/monitors/{monitor_id}/run` | [Run now](#run-now) |
| GET | `/data/monitors/{monitor_id}/runs` | [Monitors runs](#monitors-runs) |
| GET | `/data/monitors/{monitor_id}/changes` | [Monitors changes](#monitors-changes) |
| GET | `/data/monitors/{monitor_id}/runs/{run_id}` | [Retrieve run](#retrieve-run) |
| GET | `/data/monitors/{monitor_id}/changes/{change_id}` | [Retrieve change](#retrieve-change) |
| POST | `/data/monitors/{monitor_id}/webhook/rotate-secret` | [Rotate secret](#rotate-secret) |
| POST | `/data/webhooks/deliveries` | [Webhooks deliveries](#webhooks-deliveries) |
| GET | `/data/webhooks/deliveries/{delivery_id}` | [Retrieve delivery](#retrieve-delivery) |
| GET | `/data/webhooks/deliveries/{delivery_id}/attempts` | [Deliveries attempts](#deliveries-attempts) |
| POST | `/data/webhooks/deliveries/{delivery_id}/retry` | [Deliveries retry](#deliveries-retry) |
| POST | `/data/people/enrich` | [People enrich](#people-enrich) |
| POST | `/data/news/search` | [Search news](#search-news) |
| POST | `/data/web/fetch` | [Fetch specialized data](#fetch-specialized-data) |
| POST | `/data/youtube/extract` | [Youtube endpoint](#youtube-endpoint) |
| GET | `/data` | [List data apis](#list-data-apis) |

## Analytics summary

`GET /data/analytics`

**Query parameters**

| Name | Type | Required | Description |
| - | - | - | - |
| `since` | string | No |  |
| `until` | string | No |  |

**Headers**

| Name | Type | Required | Description |
| - | - | - | - |
| `X-Notte-Cache-Mode` | string | No | Extraction cache: default, refresh, or bypass. |
| `X-Notte-Cache-Max-Age-Ms` | string | No | Maximum cached result age in milliseconds; zero forces refresh. |
| `X-Notte-Cache-Ttl-Seconds` | string | No | Shorten the server storage TTL; zero bypasses caching. |

**Response**: object

```bash tab=cURL
curl --fail-with-body --max-time 15 --request GET https://api.notte.cc/data/analytics \
  --header "Authorization: Bearer $NOTTE_API_KEY"
```

```python tab=Python
import os

import requests

response = requests.get(
    "https://api.notte.cc/data/analytics",
    headers={"Authorization": f"Bearer {os.environ['NOTTE_API_KEY']}"},
    timeout=15,
)
response.raise_for_status()
print(response.json())
```

```typescript tab=TypeScript
const response = await fetch("https://api.notte.cc/data/analytics", {
  method: "GET",
  headers: { Authorization: `Bearer ${process.env.NOTTE_API_KEY}` },
  signal: AbortSignal.timeout(15_000),
});
if (!response.ok) throw new Error(await response.text());
console.log(await response.json());
```

**Example response**

```json tab=200
{}
```

```json tab=422
{
  "detail": [
    {
      "loc": [
        "query",
        "since"
      ],
      "msg": "Invalid input",
      "type": "value_error"
    }
  ]
}
```

## Requests history

`GET /data/analytics/requests`

**Query parameters**

| Name | Type | Required | Description |
| - | - | - | - |
| `since` | string | No |  |
| `until` | string | No |  |
| `limit` | integer | No | Default `25`. |
| `cursor` | string | No |  |

**Headers**

| Name | Type | Required | Description |
| - | - | - | - |
| `X-Notte-Cache-Mode` | string | No | Extraction cache: default, refresh, or bypass. |
| `X-Notte-Cache-Max-Age-Ms` | string | No | Maximum cached result age in milliseconds; zero forces refresh. |
| `X-Notte-Cache-Ttl-Seconds` | string | No | Shorten the server storage TTL; zero bypasses caching. |

**Response**: object

```bash tab=cURL
curl --fail-with-body --max-time 15 --request GET https://api.notte.cc/data/analytics/requests \
  --header "Authorization: Bearer $NOTTE_API_KEY"
```

```python tab=Python
import os

import requests

response = requests.get(
    "https://api.notte.cc/data/analytics/requests",
    headers={"Authorization": f"Bearer {os.environ['NOTTE_API_KEY']}"},
    timeout=15,
)
response.raise_for_status()
print(response.json())
```

```typescript tab=TypeScript
const response = await fetch("https://api.notte.cc/data/analytics/requests", {
  method: "GET",
  headers: { Authorization: `Bearer ${process.env.NOTTE_API_KEY}` },
  signal: AbortSignal.timeout(15_000),
});
if (!response.ok) throw new Error(await response.text());
console.log(await response.json());
```

**Example response**

```json tab=200
{}
```

```json tab=422
{
  "detail": [
    {
      "loc": [
        "query",
        "since"
      ],
      "msg": "Invalid input",
      "type": "value_error"
    }
  ]
}
```

## Requests detail

`GET /data/analytics/requests/{request_id}`

**Path parameters**

| Name | Type | Required | Description |
| - | - | - | - |
| `request_id` | string | Yes |  |

**Headers**

| Name | Type | Required | Description |
| - | - | - | - |
| `X-Notte-Cache-Mode` | string | No | Extraction cache: default, refresh, or bypass. |
| `X-Notte-Cache-Max-Age-Ms` | string | No | Maximum cached result age in milliseconds; zero forces refresh. |
| `X-Notte-Cache-Ttl-Seconds` | string | No | Shorten the server storage TTL; zero bypasses caching. |

**Response**: object

```bash tab=cURL
curl --fail-with-body --max-time 15 --request GET https://api.notte.cc/data/analytics/requests/REPLACE_WITH_REQUEST_ID \
  --header "Authorization: Bearer $NOTTE_API_KEY"
```

```python tab=Python
import os

import requests

response = requests.get(
    "https://api.notte.cc/data/analytics/requests/REPLACE_WITH_REQUEST_ID",
    headers={"Authorization": f"Bearer {os.environ['NOTTE_API_KEY']}"},
    timeout=15,
)
response.raise_for_status()
print(response.json())
```

```typescript tab=TypeScript
const response = await fetch("https://api.notte.cc/data/analytics/requests/REPLACE_WITH_REQUEST_ID", {
  method: "GET",
  headers: { Authorization: `Bearer ${process.env.NOTTE_API_KEY}` },
  signal: AbortSignal.timeout(15_000),
});
if (!response.ok) throw new Error(await response.text());
console.log(await response.json());
```

**Example response**

```json tab=200
{}
```

```json tab=422
{
  "detail": [
    {
      "loc": [
        "path",
        "request_id"
      ],
      "msg": "Invalid input",
      "type": "value_error"
    }
  ]
}
```

## Get policy

`GET /data/cache`

**Headers**

| Name | Type | Required | Description |
| - | - | - | - |
| `X-Notte-Cache-Mode` | string | No | Extraction cache: default, refresh, or bypass. |
| `X-Notte-Cache-Max-Age-Ms` | string | No | Maximum cached result age in milliseconds; zero forces refresh. |
| `X-Notte-Cache-Ttl-Seconds` | string | No | Shorten the server storage TTL; zero bypasses caching. |

**Response**: object

```bash tab=cURL
curl --request GET 'https://api.notte.cc/data/cache' \
  --header "Authorization: Bearer $NOTTE_API_KEY" --fail-with-body --max-time 30
```

```python tab=Python
import os

import requests

response = requests.get(
    "https://api.notte.cc/data/cache",
    headers={"Authorization": f"Bearer {os.environ['NOTTE_API_KEY']}"},
    timeout=30,
)
response.raise_for_status()
print(response.json())
```

```typescript tab=TypeScript
const response = await fetch("https://api.notte.cc/data/cache", {
  method: "GET",
  headers: { Authorization: `Bearer ${process.env.NOTTE_API_KEY}` },
  signal: AbortSignal.timeout(30_000),
});
if (!response.ok) throw new Error(await response.text());
console.log(await response.json());
```

**Example response**

```json tab=200
{}
```

```json tab=422
{
  "detail": [
    {
      "loc": [
        "header",
        "X-Notte-Cache-Mode"
      ],
      "msg": "Invalid input",
      "type": "value_error"
    }
  ]
}
```

## Invalidate cache

`DELETE /data/cache`

**Query parameters**

| Name | Type | Required | Description |
| - | - | - | - |
| `capability` | string | No |  |

**Headers**

| Name | Type | Required | Description |
| - | - | - | - |
| `X-Notte-Cache-Mode` | string | No | Extraction cache: default, refresh, or bypass. |
| `X-Notte-Cache-Max-Age-Ms` | string | No | Maximum cached result age in milliseconds; zero forces refresh. |
| `X-Notte-Cache-Ttl-Seconds` | string | No | Shorten the server storage TTL; zero bypasses caching. |

**Response**: object

```bash tab=cURL
curl --request DELETE 'https://api.notte.cc/data/cache?capability=news' \
  --header "Authorization: Bearer $NOTTE_API_KEY" --fail-with-body --max-time 30
```

```python tab=Python
import os

import requests

response = requests.delete(
    "https://api.notte.cc/data/cache?capability=news",
    headers={"Authorization": f"Bearer {os.environ['NOTTE_API_KEY']}"},
    timeout=30,
)
response.raise_for_status()
print(response.json())
```

```typescript tab=TypeScript
const response = await fetch("https://api.notte.cc/data/cache?capability=news", {
  method: "DELETE",
  headers: { Authorization: `Bearer ${process.env.NOTTE_API_KEY}` },
  signal: AbortSignal.timeout(30_000),
});
if (!response.ok) throw new Error(await response.text());
console.log(await response.json());
```

**Example response**

```json tab=200
{}
```

```json tab=422
{
  "detail": [
    {
      "loc": [
        "query",
        "capability"
      ],
      "msg": "Invalid input",
      "type": "value_error"
    }
  ]
}
```

## Retrieve brand

`POST /data/brand/retrieve`

**Headers**

| Name | Type | Required | Description |
| - | - | - | - |
| `X-Notte-Cache-Mode` | string | No | Extraction cache: default, refresh, or bypass. |
| `X-Notte-Cache-Max-Age-Ms` | string | No | Maximum cached result age in milliseconds; zero forces refresh. |
| `X-Notte-Cache-Ttl-Seconds` | string | No | Shorten the server storage TTL; zero bypasses caching. |

**Response**

| Field | Type | Description |
| - | - | - |
| `status` | string | Default `ok`. |
| `code` | integer | Default `200`. |
| `brand` | object |  |
| `cache_metadata` | object |  |
| `request_id` | string |  |
| `partial` | boolean | Default `false`. |
| `key_metadata` | object |  |

```bash tab=cURL
curl --fail-with-body --max-time 330 --request POST https://api.notte.cc/data/brand/retrieve \
  --header "Authorization: Bearer $NOTTE_API_KEY" \
  --header 'Content-Type: application/json' \
  --data '{
  "type": "by_domain",
  "domain": "stripe.com"
}'
```

```python tab=Python
import os

import requests

response = requests.post(
    "https://api.notte.cc/data/brand/retrieve",
    headers={"Authorization": f"Bearer {os.environ['NOTTE_API_KEY']}"},
    json={"type": "by_domain", "domain": "stripe.com"},
    timeout=330,
)
response.raise_for_status()
print(response.json())
```

```typescript tab=TypeScript
const response = await fetch("https://api.notte.cc/data/brand/retrieve", {
  method: "POST",
  headers: {
    Authorization: `Bearer ${process.env.NOTTE_API_KEY}`,
    "Content-Type": "application/json",
  },
  body: JSON.stringify({
    "type": "by_domain",
    "domain": "stripe.com"
  }),
  signal: AbortSignal.timeout(330_000),
});
if (!response.ok) throw new Error(await response.text());
console.log(await response.json());
```

**Example response**

```json tab=200
{
  "status": "ok",
  "code": 200,
  "brand": null,
  "cache_metadata": {
    "status": "hit",
    "age_ms": 1
  },
  "request_id": "<string>",
  "partial": false,
  "key_metadata": null
}
```

```json tab=422
{
  "detail": [
    {
      "loc": [
        "header",
        "X-Notte-Cache-Mode"
      ],
      "msg": "Invalid input",
      "type": "value_error"
    }
  ]
}
```

## Extract product endpoint

`POST /data/products/extract`

**Headers**

| Name | Type | Required | Description |
| - | - | - | - |
| `X-Notte-Cache-Mode` | string | No | Extraction cache: default, refresh, or bypass. |
| `X-Notte-Cache-Max-Age-Ms` | string | No | Maximum cached result age in milliseconds; zero forces refresh. |
| `X-Notte-Cache-Ttl-Seconds` | string | No | Shorten the server storage TTL; zero bypasses caching. |

**Request body**

| Name | Type | Required | Description |
| - | - | - | - |
| `url` | string | Yes |  |
| `productParams` | object | No |  |

**Response**

| Field | Type | Description |
| - | - | - |
| `requested` | boolean | Default `true`. |
| `success` | boolean | Default `true`. |
| `data` | object |  |

```bash tab=cURL
curl --fail-with-body --max-time 330 --request POST https://api.notte.cc/data/products/extract \
  --header "Authorization: Bearer $NOTTE_API_KEY" \
  --header 'Content-Type: application/json' \
  --data '{
  "url": "https://www.allbirds.com/products/mens-tree-runners",
  "productParams": {
    "dedupeImages": false
  }
}'
```

```python tab=Python
import os

import requests

response = requests.post(
    "https://api.notte.cc/data/products/extract",
    headers={"Authorization": f"Bearer {os.environ['NOTTE_API_KEY']}"},
    json={"url": "https://www.allbirds.com/products/mens-tree-runners", "productParams": {"dedupeImages": False}},
    timeout=330,
)
response.raise_for_status()
print(response.json())
```

```typescript tab=TypeScript
const response = await fetch("https://api.notte.cc/data/products/extract", {
  method: "POST",
  headers: {
    Authorization: `Bearer ${process.env.NOTTE_API_KEY}`,
    "Content-Type": "application/json",
  },
  body: JSON.stringify({
    "url": "https://www.allbirds.com/products/mens-tree-runners",
    "productParams": {
      "dedupeImages": false
    }
  }),
  signal: AbortSignal.timeout(330_000),
});
if (!response.ok) throw new Error(await response.text());
console.log(await response.json());
```

**Example response**

```json tab=200
{
  "requested": true,
  "success": true,
  "data": {
    "isProductPage": false,
    "product": null
  }
}
```

```json tab=422
{
  "detail": [
    {
      "loc": [
        "body",
        "url"
      ],
      "msg": "Invalid input",
      "type": "value_error"
    }
  ]
}
```

## Extract a website styleguide

`GET /data/web/styleguide`

**Query parameters**

| Name | Type | Required | Description |
| - | - | - | - |
| `domain` | string | No |  |
| `directUrl` | string | No |  |
| `maxAgeMs` | integer | No | Default `7776000000`. |
| `colorScheme` | string | No | Default `light`. |
| `timeoutOpts[milliseconds]` | integer | No |  |
| `timeoutOpts[behavior]` | string | No | Default `fail`. |
| `zdr` | string | No | Default `disabled`. |
| `tags` | string | No |  |

**Headers**

| Name | Type | Required | Description |
| - | - | - | - |
| `X-Notte-Cache-Mode` | string | No | Extraction cache: default, refresh, or bypass. |
| `X-Notte-Cache-Max-Age-Ms` | string | No | Maximum cached result age in milliseconds; zero forces refresh. |
| `X-Notte-Cache-Ttl-Seconds` | string | No | Shorten the server storage TTL; zero bypasses caching. |

**Response**

| Field | Type | Description |
| - | - | - |
| `status` | string |  |
| `domain` | string |  |
| `styleguide` | object |  |
| `code` | integer |  |
| `finalDOMState` | string | One of `loaded`, `still-loading`. |
| `cache_metadata` | object |  |
| `request_id` | string |  |

```bash tab=cURL
curl --fail-with-body --max-time 330 --request GET 'https://api.notte.cc/data/web/styleguide?domain=notte.cc' \
  --header "Authorization: Bearer $NOTTE_API_KEY"
```

```python tab=Python
import os

import requests

response = requests.get(
    "https://api.notte.cc/data/web/styleguide?domain=notte.cc",
    headers={"Authorization": f"Bearer {os.environ['NOTTE_API_KEY']}"},
    timeout=330,
)
response.raise_for_status()
print(response.json())
```

```typescript tab=TypeScript
const response = await fetch("https://api.notte.cc/data/web/styleguide?domain=notte.cc", {
  method: "GET",
  headers: {
    Authorization: `Bearer ${process.env.NOTTE_API_KEY}`,
  },
  signal: AbortSignal.timeout(330_000),
});
if (!response.ok) throw new Error(await response.text());
console.log(await response.json());
```

**Example response**

```json tab=200
{
  "status": "ok",
  "domain": "<string>",
  "styleguide": {
    "mode": "light",
    "colors": {
      "accent": "<string>",
      "background": "<string>",
      "text": "<string>"
    },
    "typography": {
      "headings": {},
      "p": null
    },
    "elementSpacing": {
      "xs": "<string>",
      "sm": "<string>",
      "md": "<string>",
      "lg": "<string>",
      "xl": "<string>"
    },
    "shadows": {
      "sm": "<string>",
      "md": "<string>",
      "lg": "<string>",
      "xl": "<string>",
      "inner": "<string>"
    },
    "fontLinks": {},
    "components": {
      "button": {},
      "card": null
    }
  },
  "code": 1,
  "finalDOMState": "loaded",
  "cache_metadata": {
    "status": "hit",
    "age_ms": 0
  },
  "request_id": "<string>"
}
```

```json tab=422
{
  "detail": [
    {
      "loc": [
        "query",
        "domain"
      ],
      "msg": "Invalid input",
      "type": "value_error"
    }
  ]
}
```

## Search maps

`POST /data/maps/search`

**Headers**

| Name | Type | Required | Description |
| - | - | - | - |
| `X-Notte-Cache-Mode` | string | No | Extraction cache: default, refresh, or bypass. |
| `X-Notte-Cache-Max-Age-Ms` | string | No | Maximum cached result age in milliseconds; zero forces refresh. |
| `X-Notte-Cache-Ttl-Seconds` | string | No | Shorten the server storage TTL; zero bypasses caching. |

**Request body**

| Name | Type | Required | Description |
| - | - | - | - |
| `url` | string | No |  |
| `search` | string | No |  |

**Response**

| Field | Type | Description |
| - | - | - |
| `results` | object[] |  |

```bash tab=cURL
curl --fail-with-body --max-time 330 --request POST https://api.notte.cc/data/maps/search \
  --header "Authorization: Bearer $NOTTE_API_KEY" \
  --header 'Content-Type: application/json' \
  --data '{
  "search": "Blue Bottle Coffee in San Francisco"
}'
```

```python tab=Python
import os

import requests

response = requests.post(
    "https://api.notte.cc/data/maps/search",
    headers={"Authorization": f"Bearer {os.environ['NOTTE_API_KEY']}"},
    json={"search": "Blue Bottle Coffee in San Francisco"},
    timeout=330,
)
response.raise_for_status()
print(response.json())
```

```typescript tab=TypeScript
const response = await fetch("https://api.notte.cc/data/maps/search", {
  method: "POST",
  headers: {
    Authorization: `Bearer ${process.env.NOTTE_API_KEY}`,
    "Content-Type": "application/json",
  },
  body: JSON.stringify({
    "search": "Blue Bottle Coffee in San Francisco"
  }),
  signal: AbortSignal.timeout(330_000),
});
if (!response.ok) throw new Error(await response.text());
console.log(await response.json());
```

**Example response**

```json tab=200
{
  "results": [
    {
      "place_id": "",
      "name": null,
      "rating": null,
      "number_of_reviews": 0,
      "website": null,
      "google_maps_url": "<string>",
      "about": null,
      "cid": null,
      "google_category": [
        "<string>"
      ],
      "google_description": null,
      "google_hours": null,
      "google_image": null,
      "google_phone": null,
      "google_price_range_dollar_sign": null,
      "google_reviews_url": "",
      "claimed": false,
      "latitude": null,
      "longitude": null,
      "google_orders_urls": [
        {
          "link": "<string>"
        }
      ],
      "order_online_url": null,
      "borough": null,
      "street_addr": null,
      "street_addr_supplement": null,
      "city": null,
      "postal_code": null,
      "state": null,
      "country": null,
      "address": null,
      "primary_tags": [
        "<string>"
      ],
      "open_status": null
    }
  ]
}
```

```json tab=422
{
  "detail": [
    {
      "loc": [
        "body",
        "url"
      ],
      "msg": "Invalid input",
      "type": "value_error"
    }
  ]
}
```

## List monitors

`GET /data/monitors`

**Query parameters**

| Name | Type | Required | Description |
| - | - | - | - |
| `limit` | integer | No | Default `25`. |
| `cursor` | string | No |  |
| `q` | string | No |  |
| `search_by` | string | No |  |
| `search_type` | string | No | Default `prefix`. |
| `status` | string | No |  |
| `target_type` | string | No |  |
| `change_detection_type` | string | No |  |
| `tags` | string | No |  |
| `tag` | string | No |  |

**Headers**

| Name | Type | Required | Description |
| - | - | - | - |
| `X-Notte-Cache-Mode` | string | No | Extraction cache: default, refresh, or bypass. |
| `X-Notte-Cache-Max-Age-Ms` | string | No | Maximum cached result age in milliseconds; zero forces refresh. |
| `X-Notte-Cache-Ttl-Seconds` | string | No | Shorten the server storage TTL; zero bypasses caching. |

**Response**: object

```bash tab=cURL
curl --fail-with-body --max-time 330 --request GET https://api.notte.cc/data/monitors \
  --header "Authorization: Bearer $NOTTE_API_KEY"
```

```python tab=Python
import os

import requests

response = requests.get(
    "https://api.notte.cc/data/monitors",
    headers={"Authorization": f"Bearer {os.environ['NOTTE_API_KEY']}"},
    timeout=330,
)
response.raise_for_status()
print(response.json())
```

```typescript tab=TypeScript
const response = await fetch("https://api.notte.cc/data/monitors", {
  method: "GET",
  headers: {
    Authorization: `Bearer ${process.env.NOTTE_API_KEY}`,
  },
  signal: AbortSignal.timeout(330_000),
});
if (!response.ok) throw new Error(await response.text());
console.log(await response.json());
```

**Example response**

```json tab=200
{}
```

```json tab=422
{
  "detail": [
    {
      "loc": [
        "query",
        "limit"
      ],
      "msg": "Invalid input",
      "type": "value_error"
    }
  ]
}
```

## Create monitors

`POST /data/monitors`

**Headers**

| Name | Type | Required | Description |
| - | - | - | - |
| `X-Notte-Cache-Mode` | string | No | Extraction cache: default, refresh, or bypass. |
| `X-Notte-Cache-Max-Age-Ms` | string | No | Maximum cached result age in milliseconds; zero forces refresh. |
| `X-Notte-Cache-Ttl-Seconds` | string | No | Shorten the server storage TTL; zero bypasses caching. |

**Request body**

| Name | Type | Required | Description |
| - | - | - | - |
| `mode` | string | No | Default `web`. |
| `name` | string | Yes |  |
| `target` | object | Yes |  |
| `change_detection` | object | No |  |
| `schedule` | object | No |  |
| `tags` | string[] | No |  |
| `webhook` | object | No |  |

**Response**: object

```bash tab=cURL
curl --fail-with-body --max-time 330 --request POST https://api.notte.cc/data/monitors \
  --header "Authorization: Bearer $NOTTE_API_KEY" \
  --header 'Content-Type: application/json' \
  --data '{
  "name": "Pricing changes",
  "target": {
    "type": "page",
    "url": "https://www.notion.com/pricing"
  },
  "schedule": {
    "type": "interval",
    "frequency": 1,
    "unit": "days"
  },
  "webhook": {
    "url": "https://example.com/webhooks/notte",
    "events": [
      "change.detected"
    ]
  }
}'
```

```python tab=Python
import os

import requests

response = requests.post(
    "https://api.notte.cc/data/monitors",
    headers={"Authorization": f"Bearer {os.environ['NOTTE_API_KEY']}"},
    json={
        "name": "Pricing changes",
        "target": {"type": "page", "url": "https://www.notion.com/pricing"},
        "schedule": {"type": "interval", "frequency": 1, "unit": "days"},
        "webhook": {"url": "https://example.com/webhooks/notte", "events": ["change.detected"]},
    },
    timeout=330,
)
response.raise_for_status()
print(response.json())
```

```typescript tab=TypeScript
const response = await fetch("https://api.notte.cc/data/monitors", {
  method: "POST",
  headers: {
    Authorization: `Bearer ${process.env.NOTTE_API_KEY}`,
    "Content-Type": "application/json",
  },
  body: JSON.stringify({
    "name": "Pricing changes",
    "target": {
      "type": "page",
      "url": "https://www.notion.com/pricing"
    },
    "schedule": {
      "type": "interval",
      "frequency": 1,
      "unit": "days"
    },
    "webhook": {
      "url": "https://example.com/webhooks/notte",
      "events": [
        "change.detected"
      ]
    }
  }),
  signal: AbortSignal.timeout(330_000),
});
if (!response.ok) throw new Error(await response.text());
console.log(await response.json());
```

**Example response**

```json tab=201
{}
```

```json tab=422
{
  "detail": [
    {
      "loc": [
        "body",
        "mode"
      ],
      "msg": "Invalid input",
      "type": "value_error"
    }
  ]
}
```

## Monitors limits

`GET /data/monitors/limits`

**Headers**

| Name | Type | Required | Description |
| - | - | - | - |
| `X-Notte-Cache-Mode` | string | No | Extraction cache: default, refresh, or bypass. |
| `X-Notte-Cache-Max-Age-Ms` | string | No | Maximum cached result age in milliseconds; zero forces refresh. |
| `X-Notte-Cache-Ttl-Seconds` | string | No | Shorten the server storage TTL; zero bypasses caching. |

**Response**: object

```bash tab=cURL
curl --fail-with-body --max-time 330 --request GET https://api.notte.cc/data/monitors/limits \
  --header "Authorization: Bearer $NOTTE_API_KEY"
```

```python tab=Python
import os

import requests

response = requests.get(
    "https://api.notte.cc/data/monitors/limits",
    headers={"Authorization": f"Bearer {os.environ['NOTTE_API_KEY']}"},
    timeout=330,
)
response.raise_for_status()
print(response.json())
```

```typescript tab=TypeScript
const response = await fetch("https://api.notte.cc/data/monitors/limits", {
  method: "GET",
  headers: {
    Authorization: `Bearer ${process.env.NOTTE_API_KEY}`,
  },
  signal: AbortSignal.timeout(330_000),
});
if (!response.ok) throw new Error(await response.text());
console.log(await response.json());
```

**Example response**

```json tab=200
{}
```

```json tab=422
{
  "detail": [
    {
      "loc": [
        "header",
        "X-Notte-Cache-Mode"
      ],
      "msg": "Invalid input",
      "type": "value_error"
    }
  ]
}
```

## Credit usage

`GET /data/monitors/credit-usage`

**Query parameters**

| Name | Type | Required | Description |
| - | - | - | - |
| `since` | string | No |  |
| `until` | string | No |  |

**Headers**

| Name | Type | Required | Description |
| - | - | - | - |
| `X-Notte-Cache-Mode` | string | No | Extraction cache: default, refresh, or bypass. |
| `X-Notte-Cache-Max-Age-Ms` | string | No | Maximum cached result age in milliseconds; zero forces refresh. |
| `X-Notte-Cache-Ttl-Seconds` | string | No | Shorten the server storage TTL; zero bypasses caching. |

**Response**: object

```bash tab=cURL
curl --fail-with-body --max-time 330 --request GET https://api.notte.cc/data/monitors/credit-usage \
  --header "Authorization: Bearer $NOTTE_API_KEY"
```

```python tab=Python
import os

import requests

response = requests.get(
    "https://api.notte.cc/data/monitors/credit-usage",
    headers={"Authorization": f"Bearer {os.environ['NOTTE_API_KEY']}"},
    timeout=330,
)
response.raise_for_status()
print(response.json())
```

```typescript tab=TypeScript
const response = await fetch("https://api.notte.cc/data/monitors/credit-usage", {
  method: "GET",
  headers: {
    Authorization: `Bearer ${process.env.NOTTE_API_KEY}`,
  },
  signal: AbortSignal.timeout(330_000),
});
if (!response.ok) throw new Error(await response.text());
console.log(await response.json());
```

**Example response**

```json tab=200
{}
```

```json tab=422
{
  "detail": [
    {
      "loc": [
        "query",
        "since"
      ],
      "msg": "Invalid input",
      "type": "value_error"
    }
  ]
}
```

## Account runs

`GET /data/monitors/runs`

**Query parameters**

| Name | Type | Required | Description |
| - | - | - | - |
| `limit` | integer | No | Default `25`. |
| `cursor` | string | No |  |
| `status` | string | No |  |

**Headers**

| Name | Type | Required | Description |
| - | - | - | - |
| `X-Notte-Cache-Mode` | string | No | Extraction cache: default, refresh, or bypass. |
| `X-Notte-Cache-Max-Age-Ms` | string | No | Maximum cached result age in milliseconds; zero forces refresh. |
| `X-Notte-Cache-Ttl-Seconds` | string | No | Shorten the server storage TTL; zero bypasses caching. |

**Response**: object

```bash tab=cURL
curl --fail-with-body --max-time 330 --request GET https://api.notte.cc/data/monitors/runs \
  --header "Authorization: Bearer $NOTTE_API_KEY"
```

```python tab=Python
import os

import requests

response = requests.get(
    "https://api.notte.cc/data/monitors/runs",
    headers={"Authorization": f"Bearer {os.environ['NOTTE_API_KEY']}"},
    timeout=330,
)
response.raise_for_status()
print(response.json())
```

```typescript tab=TypeScript
const response = await fetch("https://api.notte.cc/data/monitors/runs", {
  method: "GET",
  headers: {
    Authorization: `Bearer ${process.env.NOTTE_API_KEY}`,
  },
  signal: AbortSignal.timeout(330_000),
});
if (!response.ok) throw new Error(await response.text());
console.log(await response.json());
```

**Example response**

```json tab=200
{}
```

```json tab=422
{
  "detail": [
    {
      "loc": [
        "query",
        "limit"
      ],
      "msg": "Invalid input",
      "type": "value_error"
    }
  ]
}
```

## Account changes

`GET /data/monitors/changes`

**Query parameters**

| Name | Type | Required | Description |
| - | - | - | - |
| `limit` | integer | No | Default `25`. |
| `cursor` | string | No |  |
| `monitor_id` | string | No |  |
| `target_type` | string | No |  |
| `change_detection_type` | string | No |  |
| `tag` | string | No |  |
| `since` | string | No |  |
| `until` | string | No |  |

**Headers**

| Name | Type | Required | Description |
| - | - | - | - |
| `X-Notte-Cache-Mode` | string | No | Extraction cache: default, refresh, or bypass. |
| `X-Notte-Cache-Max-Age-Ms` | string | No | Maximum cached result age in milliseconds; zero forces refresh. |
| `X-Notte-Cache-Ttl-Seconds` | string | No | Shorten the server storage TTL; zero bypasses caching. |

**Response**: object

```bash tab=cURL
curl --fail-with-body --max-time 330 --request GET https://api.notte.cc/data/monitors/changes \
  --header "Authorization: Bearer $NOTTE_API_KEY"
```

```python tab=Python
import os

import requests

response = requests.get(
    "https://api.notte.cc/data/monitors/changes",
    headers={"Authorization": f"Bearer {os.environ['NOTTE_API_KEY']}"},
    timeout=330,
)
response.raise_for_status()
print(response.json())
```

```typescript tab=TypeScript
const response = await fetch("https://api.notte.cc/data/monitors/changes", {
  method: "GET",
  headers: {
    Authorization: `Bearer ${process.env.NOTTE_API_KEY}`,
  },
  signal: AbortSignal.timeout(330_000),
});
if (!response.ok) throw new Error(await response.text());
console.log(await response.json());
```

**Example response**

```json tab=200
{}
```

```json tab=422
{
  "detail": [
    {
      "loc": [
        "query",
        "limit"
      ],
      "msg": "Invalid input",
      "type": "value_error"
    }
  ]
}
```

## Retrieve monitors

`GET /data/monitors/{monitor_id}`

**Path parameters**

| Name | Type | Required | Description |
| - | - | - | - |
| `monitor_id` | string | Yes |  |

**Headers**

| Name | Type | Required | Description |
| - | - | - | - |
| `X-Notte-Cache-Mode` | string | No | Extraction cache: default, refresh, or bypass. |
| `X-Notte-Cache-Max-Age-Ms` | string | No | Maximum cached result age in milliseconds; zero forces refresh. |
| `X-Notte-Cache-Ttl-Seconds` | string | No | Shorten the server storage TTL; zero bypasses caching. |

**Response**: object

```bash tab=cURL
curl --fail-with-body --max-time 330 --request GET https://api.notte.cc/data/monitors/mon_REPLACE_WITH_MONITOR_ID \
  --header "Authorization: Bearer $NOTTE_API_KEY"
```

```python tab=Python
import os

import requests

response = requests.get(
    "https://api.notte.cc/data/monitors/mon_REPLACE_WITH_MONITOR_ID",
    headers={"Authorization": f"Bearer {os.environ['NOTTE_API_KEY']}"},
    timeout=330,
)
response.raise_for_status()
print(response.json())
```

```typescript tab=TypeScript
const response = await fetch("https://api.notte.cc/data/monitors/mon_REPLACE_WITH_MONITOR_ID", {
  method: "GET",
  headers: {
    Authorization: `Bearer ${process.env.NOTTE_API_KEY}`,
  },
  signal: AbortSignal.timeout(330_000),
});
if (!response.ok) throw new Error(await response.text());
console.log(await response.json());
```

**Example response**

```json tab=200
{}
```

```json tab=422
{
  "detail": [
    {
      "loc": [
        "path",
        "monitor_id"
      ],
      "msg": "Invalid input",
      "type": "value_error"
    }
  ]
}
```

## Update monitors

`PATCH /data/monitors/{monitor_id}`

**Path parameters**

| Name | Type | Required | Description |
| - | - | - | - |
| `monitor_id` | string | Yes |  |

**Headers**

| Name | Type | Required | Description |
| - | - | - | - |
| `X-Notte-Cache-Mode` | string | No | Extraction cache: default, refresh, or bypass. |
| `X-Notte-Cache-Max-Age-Ms` | string | No | Maximum cached result age in milliseconds; zero forces refresh. |
| `X-Notte-Cache-Ttl-Seconds` | string | No | Shorten the server storage TTL; zero bypasses caching. |

**Request body**

| Name | Type | Required | Description |
| - | - | - | - |
| `name` | string | No |  |
| `target` | object | No |  |
| `change_detection` | object | No |  |
| `schedule` | object | No |  |
| `tags` | string[] | No |  |
| `webhook` | object | No |  |
| `status` | string | No | One of `active`, `paused`. |

**Response**: object

```bash tab=cURL
curl --fail-with-body --max-time 330 --request PATCH https://api.notte.cc/data/monitors/mon_REPLACE_WITH_MONITOR_ID \
  --header "Authorization: Bearer $NOTTE_API_KEY" \
  --header 'Content-Type: application/json' \
  --data '{
  "status": "paused"
}'
```

```python tab=Python
import os

import requests

response = requests.patch(
    "https://api.notte.cc/data/monitors/mon_REPLACE_WITH_MONITOR_ID",
    headers={"Authorization": f"Bearer {os.environ['NOTTE_API_KEY']}"},
    json={"status": "paused"},
    timeout=330,
)
response.raise_for_status()
print(response.json())
```

```typescript tab=TypeScript
const response = await fetch("https://api.notte.cc/data/monitors/mon_REPLACE_WITH_MONITOR_ID", {
  method: "PATCH",
  headers: {
    Authorization: `Bearer ${process.env.NOTTE_API_KEY}`,
    "Content-Type": "application/json",
  },
  body: JSON.stringify({
    "status": "paused"
  }),
  signal: AbortSignal.timeout(330_000),
});
if (!response.ok) throw new Error(await response.text());
console.log(await response.json());
```

**Example response**

```json tab=200
{}
```

```json tab=422
{
  "detail": [
    {
      "loc": [
        "body",
        "name"
      ],
      "msg": "Invalid input",
      "type": "value_error"
    }
  ]
}
```

## Delete monitors

`DELETE /data/monitors/{monitor_id}`

**Path parameters**

| Name | Type | Required | Description |
| - | - | - | - |
| `monitor_id` | string | Yes |  |

**Headers**

| Name | Type | Required | Description |
| - | - | - | - |
| `X-Notte-Cache-Mode` | string | No | Extraction cache: default, refresh, or bypass. |
| `X-Notte-Cache-Max-Age-Ms` | string | No | Maximum cached result age in milliseconds; zero forces refresh. |
| `X-Notte-Cache-Ttl-Seconds` | string | No | Shorten the server storage TTL; zero bypasses caching. |

```bash tab=cURL
curl --fail-with-body --max-time 330 --request DELETE https://api.notte.cc/data/monitors/mon_REPLACE_WITH_MONITOR_ID \
  --header "Authorization: Bearer $NOTTE_API_KEY"
```

```python tab=Python
import os

import requests

response = requests.delete(
    "https://api.notte.cc/data/monitors/mon_REPLACE_WITH_MONITOR_ID",
    headers={"Authorization": f"Bearer {os.environ['NOTTE_API_KEY']}"},
    timeout=330,
)
response.raise_for_status()
print(response.status_code)
```

```typescript tab=TypeScript
const response = await fetch("https://api.notte.cc/data/monitors/mon_REPLACE_WITH_MONITOR_ID", {
  method: "DELETE",
  headers: {
    Authorization: `Bearer ${process.env.NOTTE_API_KEY}`,
  },
  signal: AbortSignal.timeout(330_000),
});
if (!response.ok) throw new Error(await response.text());
console.log(response.status);
```

**Example response**

```text tab=204
No response body
```

```json tab=422
{
  "detail": [
    {
      "loc": [
        "path",
        "monitor_id"
      ],
      "msg": "Invalid input",
      "type": "value_error"
    }
  ]
}
```

## Run now

`POST /data/monitors/{monitor_id}/run`

**Path parameters**

| Name | Type | Required | Description |
| - | - | - | - |
| `monitor_id` | string | Yes |  |

**Headers**

| Name | Type | Required | Description |
| - | - | - | - |
| `X-Notte-Cache-Mode` | string | No | Extraction cache: default, refresh, or bypass. |
| `X-Notte-Cache-Max-Age-Ms` | string | No | Maximum cached result age in milliseconds; zero forces refresh. |
| `X-Notte-Cache-Ttl-Seconds` | string | No | Shorten the server storage TTL; zero bypasses caching. |

**Response**: object

```bash tab=cURL
curl --fail-with-body --max-time 330 --request POST https://api.notte.cc/data/monitors/mon_REPLACE_WITH_MONITOR_ID/run \
  --header "Authorization: Bearer $NOTTE_API_KEY"
```

```python tab=Python
import os

import requests

response = requests.post(
    "https://api.notte.cc/data/monitors/mon_REPLACE_WITH_MONITOR_ID/run",
    headers={"Authorization": f"Bearer {os.environ['NOTTE_API_KEY']}"},
    timeout=330,
)
response.raise_for_status()
print(response.json())
```

```typescript tab=TypeScript
const response = await fetch("https://api.notte.cc/data/monitors/mon_REPLACE_WITH_MONITOR_ID/run", {
  method: "POST",
  headers: {
    Authorization: `Bearer ${process.env.NOTTE_API_KEY}`,
  },
  signal: AbortSignal.timeout(330_000),
});
if (!response.ok) throw new Error(await response.text());
console.log(await response.json());
```

**Example response**

```json tab=202
{}
```

```json tab=422
{
  "detail": [
    {
      "loc": [
        "path",
        "monitor_id"
      ],
      "msg": "Invalid input",
      "type": "value_error"
    }
  ]
}
```

## Monitors runs

`GET /data/monitors/{monitor_id}/runs`

**Path parameters**

| Name | Type | Required | Description |
| - | - | - | - |
| `monitor_id` | string | Yes |  |

**Query parameters**

| Name | Type | Required | Description |
| - | - | - | - |
| `limit` | integer | No | Default `25`. |
| `cursor` | string | No |  |
| `status` | string | No |  |

**Headers**

| Name | Type | Required | Description |
| - | - | - | - |
| `X-Notte-Cache-Mode` | string | No | Extraction cache: default, refresh, or bypass. |
| `X-Notte-Cache-Max-Age-Ms` | string | No | Maximum cached result age in milliseconds; zero forces refresh. |
| `X-Notte-Cache-Ttl-Seconds` | string | No | Shorten the server storage TTL; zero bypasses caching. |

**Response**: object

```bash tab=cURL
curl --fail-with-body --max-time 330 --request GET https://api.notte.cc/data/monitors/mon_REPLACE_WITH_MONITOR_ID/runs \
  --header "Authorization: Bearer $NOTTE_API_KEY"
```

```python tab=Python
import os

import requests

response = requests.get(
    "https://api.notte.cc/data/monitors/mon_REPLACE_WITH_MONITOR_ID/runs",
    headers={"Authorization": f"Bearer {os.environ['NOTTE_API_KEY']}"},
    timeout=330,
)
response.raise_for_status()
print(response.json())
```

```typescript tab=TypeScript
const response = await fetch("https://api.notte.cc/data/monitors/mon_REPLACE_WITH_MONITOR_ID/runs", {
  method: "GET",
  headers: {
    Authorization: `Bearer ${process.env.NOTTE_API_KEY}`,
  },
  signal: AbortSignal.timeout(330_000),
});
if (!response.ok) throw new Error(await response.text());
console.log(await response.json());
```

**Example response**

```json tab=200
{}
```

```json tab=422
{
  "detail": [
    {
      "loc": [
        "path",
        "monitor_id"
      ],
      "msg": "Invalid input",
      "type": "value_error"
    }
  ]
}
```

## Monitors changes

`GET /data/monitors/{monitor_id}/changes`

**Path parameters**

| Name | Type | Required | Description |
| - | - | - | - |
| `monitor_id` | string | Yes |  |

**Query parameters**

| Name | Type | Required | Description |
| - | - | - | - |
| `limit` | integer | No | Default `25`. |
| `cursor` | string | No |  |
| `tag` | string | No |  |
| `since` | string | No |  |
| `until` | string | No |  |

**Headers**

| Name | Type | Required | Description |
| - | - | - | - |
| `X-Notte-Cache-Mode` | string | No | Extraction cache: default, refresh, or bypass. |
| `X-Notte-Cache-Max-Age-Ms` | string | No | Maximum cached result age in milliseconds; zero forces refresh. |
| `X-Notte-Cache-Ttl-Seconds` | string | No | Shorten the server storage TTL; zero bypasses caching. |

**Response**: object

```bash tab=cURL
curl --fail-with-body --max-time 330 --request GET https://api.notte.cc/data/monitors/mon_REPLACE_WITH_MONITOR_ID/changes \
  --header "Authorization: Bearer $NOTTE_API_KEY"
```

```python tab=Python
import os

import requests

response = requests.get(
    "https://api.notte.cc/data/monitors/mon_REPLACE_WITH_MONITOR_ID/changes",
    headers={"Authorization": f"Bearer {os.environ['NOTTE_API_KEY']}"},
    timeout=330,
)
response.raise_for_status()
print(response.json())
```

```typescript tab=TypeScript
const response = await fetch("https://api.notte.cc/data/monitors/mon_REPLACE_WITH_MONITOR_ID/changes", {
  method: "GET",
  headers: {
    Authorization: `Bearer ${process.env.NOTTE_API_KEY}`,
  },
  signal: AbortSignal.timeout(330_000),
});
if (!response.ok) throw new Error(await response.text());
console.log(await response.json());
```

**Example response**

```json tab=200
{}
```

```json tab=422
{
  "detail": [
    {
      "loc": [
        "path",
        "monitor_id"
      ],
      "msg": "Invalid input",
      "type": "value_error"
    }
  ]
}
```

## Retrieve run

`GET /data/monitors/{monitor_id}/runs/{run_id}`

**Path parameters**

| Name | Type | Required | Description |
| - | - | - | - |
| `monitor_id` | string | Yes |  |
| `run_id` | string | Yes |  |

**Headers**

| Name | Type | Required | Description |
| - | - | - | - |
| `X-Notte-Cache-Mode` | string | No | Extraction cache: default, refresh, or bypass. |
| `X-Notte-Cache-Max-Age-Ms` | string | No | Maximum cached result age in milliseconds; zero forces refresh. |
| `X-Notte-Cache-Ttl-Seconds` | string | No | Shorten the server storage TTL; zero bypasses caching. |

**Response**: object

```bash tab=cURL
curl --fail-with-body --max-time 330 --request GET https://api.notte.cc/data/monitors/mon_REPLACE_WITH_MONITOR_ID/runs/run_REPLACE_WITH_RUN_ID \
  --header "Authorization: Bearer $NOTTE_API_KEY"
```

```python tab=Python
import os

import requests

response = requests.get(
    "https://api.notte.cc/data/monitors/mon_REPLACE_WITH_MONITOR_ID/runs/run_REPLACE_WITH_RUN_ID",
    headers={"Authorization": f"Bearer {os.environ['NOTTE_API_KEY']}"},
    timeout=330,
)
response.raise_for_status()
print(response.json())
```

```typescript tab=TypeScript
const response = await fetch("https://api.notte.cc/data/monitors/mon_REPLACE_WITH_MONITOR_ID/runs/run_REPLACE_WITH_RUN_ID", {
  method: "GET",
  headers: {
    Authorization: `Bearer ${process.env.NOTTE_API_KEY}`,
  },
  signal: AbortSignal.timeout(330_000),
});
if (!response.ok) throw new Error(await response.text());
console.log(await response.json());
```

**Example response**

```json tab=200
{}
```

```json tab=422
{
  "detail": [
    {
      "loc": [
        "path",
        "monitor_id"
      ],
      "msg": "Invalid input",
      "type": "value_error"
    }
  ]
}
```

## Retrieve change

`GET /data/monitors/{monitor_id}/changes/{change_id}`

**Path parameters**

| Name | Type | Required | Description |
| - | - | - | - |
| `monitor_id` | string | Yes |  |
| `change_id` | string | Yes |  |

**Headers**

| Name | Type | Required | Description |
| - | - | - | - |
| `X-Notte-Cache-Mode` | string | No | Extraction cache: default, refresh, or bypass. |
| `X-Notte-Cache-Max-Age-Ms` | string | No | Maximum cached result age in milliseconds; zero forces refresh. |
| `X-Notte-Cache-Ttl-Seconds` | string | No | Shorten the server storage TTL; zero bypasses caching. |

**Response**: object

```bash tab=cURL
curl --fail-with-body --max-time 330 --request GET https://api.notte.cc/data/monitors/mon_REPLACE_WITH_MONITOR_ID/changes/chg_REPLACE_WITH_CHANGE_ID \
  --header "Authorization: Bearer $NOTTE_API_KEY"
```

```python tab=Python
import os

import requests

response = requests.get(
    "https://api.notte.cc/data/monitors/mon_REPLACE_WITH_MONITOR_ID/changes/chg_REPLACE_WITH_CHANGE_ID",
    headers={"Authorization": f"Bearer {os.environ['NOTTE_API_KEY']}"},
    timeout=330,
)
response.raise_for_status()
print(response.json())
```

```typescript tab=TypeScript
const response = await fetch("https://api.notte.cc/data/monitors/mon_REPLACE_WITH_MONITOR_ID/changes/chg_REPLACE_WITH_CHANGE_ID", {
  method: "GET",
  headers: {
    Authorization: `Bearer ${process.env.NOTTE_API_KEY}`,
  },
  signal: AbortSignal.timeout(330_000),
});
if (!response.ok) throw new Error(await response.text());
console.log(await response.json());
```

**Example response**

```json tab=200
{}
```

```json tab=422
{
  "detail": [
    {
      "loc": [
        "path",
        "monitor_id"
      ],
      "msg": "Invalid input",
      "type": "value_error"
    }
  ]
}
```

## Rotate secret

`POST /data/monitors/{monitor_id}/webhook/rotate-secret`

**Path parameters**

| Name | Type | Required | Description |
| - | - | - | - |
| `monitor_id` | string | Yes |  |

**Headers**

| Name | Type | Required | Description |
| - | - | - | - |
| `X-Notte-Cache-Mode` | string | No | Extraction cache: default, refresh, or bypass. |
| `X-Notte-Cache-Max-Age-Ms` | string | No | Maximum cached result age in milliseconds; zero forces refresh. |
| `X-Notte-Cache-Ttl-Seconds` | string | No | Shorten the server storage TTL; zero bypasses caching. |

**Response**: object

```bash tab=cURL
curl --fail-with-body --max-time 330 --request POST https://api.notte.cc/data/monitors/mon_REPLACE_WITH_MONITOR_ID/webhook/rotate-secret \
  --header "Authorization: Bearer $NOTTE_API_KEY"
```

```python tab=Python
import os

import requests

response = requests.post(
    "https://api.notte.cc/data/monitors/mon_REPLACE_WITH_MONITOR_ID/webhook/rotate-secret",
    headers={"Authorization": f"Bearer {os.environ['NOTTE_API_KEY']}"},
    timeout=330,
)
response.raise_for_status()
print(response.json())
```

```typescript tab=TypeScript
const response = await fetch("https://api.notte.cc/data/monitors/mon_REPLACE_WITH_MONITOR_ID/webhook/rotate-secret", {
  method: "POST",
  headers: {
    Authorization: `Bearer ${process.env.NOTTE_API_KEY}`,
  },
  signal: AbortSignal.timeout(330_000),
});
if (!response.ok) throw new Error(await response.text());
console.log(await response.json());
```

**Example response**

```json tab=200
{}
```

```json tab=422
{
  "detail": [
    {
      "loc": [
        "path",
        "monitor_id"
      ],
      "msg": "Invalid input",
      "type": "value_error"
    }
  ]
}
```

## Webhooks deliveries

`POST /data/webhooks/deliveries`

**Headers**

| Name | Type | Required | Description |
| - | - | - | - |
| `X-Notte-Cache-Mode` | string | No | Extraction cache: default, refresh, or bypass. |
| `X-Notte-Cache-Max-Age-Ms` | string | No | Maximum cached result age in milliseconds; zero forces refresh. |
| `X-Notte-Cache-Ttl-Seconds` | string | No | Shorten the server storage TTL; zero bypasses caching. |

**Request body**

| Name | Type | Required | Description |
| - | - | - | - |
| `type` | string | Yes |  |
| `monitor_id` | string | No |  |
| `run_id` | string | No |  |
| `status` | string | No | One of `pending`, `delivering`, `retrying`, `delivered`, `failed`, `cancelled`. |
| `created_after` | string | No |  |
| `limit` | integer | No | Default `25`. |
| `cursor` | string | No |  |
| `tags` | string[] | No |  |

**Response**: object

```bash tab=cURL
curl --fail-with-body --max-time 330 --request POST https://api.notte.cc/data/webhooks/deliveries \
  --header "Authorization: Bearer $NOTTE_API_KEY" \
  --header 'Content-Type: application/json' \
  --data '{
  "type": "monitor",
  "limit": 25
}'
```

```python tab=Python
import os

import requests

response = requests.post(
    "https://api.notte.cc/data/webhooks/deliveries",
    headers={"Authorization": f"Bearer {os.environ['NOTTE_API_KEY']}"},
    json={"type": "monitor", "limit": 25},
    timeout=330,
)
response.raise_for_status()
print(response.json())
```

```typescript tab=TypeScript
const response = await fetch("https://api.notte.cc/data/webhooks/deliveries", {
  method: "POST",
  headers: {
    Authorization: `Bearer ${process.env.NOTTE_API_KEY}`,
    "Content-Type": "application/json",
  },
  body: JSON.stringify({
    "type": "monitor",
    "limit": 25
  }),
  signal: AbortSignal.timeout(330_000),
});
if (!response.ok) throw new Error(await response.text());
console.log(await response.json());
```

**Example response**

```json tab=200
{}
```

```json tab=422
{
  "detail": [
    {
      "loc": [
        "body",
        "type"
      ],
      "msg": "Invalid input",
      "type": "value_error"
    }
  ]
}
```

## Retrieve delivery

`GET /data/webhooks/deliveries/{delivery_id}`

**Path parameters**

| Name | Type | Required | Description |
| - | - | - | - |
| `delivery_id` | string | Yes |  |

**Headers**

| Name | Type | Required | Description |
| - | - | - | - |
| `X-Notte-Cache-Mode` | string | No | Extraction cache: default, refresh, or bypass. |
| `X-Notte-Cache-Max-Age-Ms` | string | No | Maximum cached result age in milliseconds; zero forces refresh. |
| `X-Notte-Cache-Ttl-Seconds` | string | No | Shorten the server storage TTL; zero bypasses caching. |

**Response**: object

```bash tab=cURL
curl --fail-with-body --max-time 330 --request GET https://api.notte.cc/data/webhooks/deliveries/del_REPLACE_WITH_DELIVERY_ID \
  --header "Authorization: Bearer $NOTTE_API_KEY"
```

```python tab=Python
import os

import requests

response = requests.get(
    "https://api.notte.cc/data/webhooks/deliveries/del_REPLACE_WITH_DELIVERY_ID",
    headers={"Authorization": f"Bearer {os.environ['NOTTE_API_KEY']}"},
    timeout=330,
)
response.raise_for_status()
print(response.json())
```

```typescript tab=TypeScript
const response = await fetch("https://api.notte.cc/data/webhooks/deliveries/del_REPLACE_WITH_DELIVERY_ID", {
  method: "GET",
  headers: {
    Authorization: `Bearer ${process.env.NOTTE_API_KEY}`,
  },
  signal: AbortSignal.timeout(330_000),
});
if (!response.ok) throw new Error(await response.text());
console.log(await response.json());
```

**Example response**

```json tab=200
{}
```

```json tab=422
{
  "detail": [
    {
      "loc": [
        "path",
        "delivery_id"
      ],
      "msg": "Invalid input",
      "type": "value_error"
    }
  ]
}
```

## Deliveries attempts

`GET /data/webhooks/deliveries/{delivery_id}/attempts`

**Path parameters**

| Name | Type | Required | Description |
| - | - | - | - |
| `delivery_id` | string | Yes |  |

**Query parameters**

| Name | Type | Required | Description |
| - | - | - | - |
| `limit` | integer | No | Default `25`. |
| `cursor` | string | No |  |

**Headers**

| Name | Type | Required | Description |
| - | - | - | - |
| `X-Notte-Cache-Mode` | string | No | Extraction cache: default, refresh, or bypass. |
| `X-Notte-Cache-Max-Age-Ms` | string | No | Maximum cached result age in milliseconds; zero forces refresh. |
| `X-Notte-Cache-Ttl-Seconds` | string | No | Shorten the server storage TTL; zero bypasses caching. |

**Response**: object

```bash tab=cURL
curl --fail-with-body --max-time 330 --request GET https://api.notte.cc/data/webhooks/deliveries/del_REPLACE_WITH_DELIVERY_ID/attempts \
  --header "Authorization: Bearer $NOTTE_API_KEY"
```

```python tab=Python
import os

import requests

response = requests.get(
    "https://api.notte.cc/data/webhooks/deliveries/del_REPLACE_WITH_DELIVERY_ID/attempts",
    headers={"Authorization": f"Bearer {os.environ['NOTTE_API_KEY']}"},
    timeout=330,
)
response.raise_for_status()
print(response.json())
```

```typescript tab=TypeScript
const response = await fetch("https://api.notte.cc/data/webhooks/deliveries/del_REPLACE_WITH_DELIVERY_ID/attempts", {
  method: "GET",
  headers: {
    Authorization: `Bearer ${process.env.NOTTE_API_KEY}`,
  },
  signal: AbortSignal.timeout(330_000),
});
if (!response.ok) throw new Error(await response.text());
console.log(await response.json());
```

**Example response**

```json tab=200
{}
```

```json tab=422
{
  "detail": [
    {
      "loc": [
        "path",
        "delivery_id"
      ],
      "msg": "Invalid input",
      "type": "value_error"
    }
  ]
}
```

## Deliveries retry

`POST /data/webhooks/deliveries/{delivery_id}/retry`

**Path parameters**

| Name | Type | Required | Description |
| - | - | - | - |
| `delivery_id` | string | Yes |  |

**Headers**

| Name | Type | Required | Description |
| - | - | - | - |
| `Idempotency-Key` | string | No |  |
| `X-Notte-Cache-Mode` | string | No | Extraction cache: default, refresh, or bypass. |
| `X-Notte-Cache-Max-Age-Ms` | string | No | Maximum cached result age in milliseconds; zero forces refresh. |
| `X-Notte-Cache-Ttl-Seconds` | string | No | Shorten the server storage TTL; zero bypasses caching. |

**Request body**

| Name | Type | Required | Description |
| - | - | - | - |
| `force` | boolean | No | Default `false`. |
| `tags` | string[] | No |  |

**Response**: object

```bash tab=cURL
curl --fail-with-body --max-time 330 --request POST https://api.notte.cc/data/webhooks/deliveries/del_REPLACE_WITH_DELIVERY_ID/retry \
  --header "Authorization: Bearer $NOTTE_API_KEY" \
  --header 'Content-Type: application/json' \
  --data '{
  "force": false
}'
```

```python tab=Python
import os

import requests

response = requests.post(
    "https://api.notte.cc/data/webhooks/deliveries/del_REPLACE_WITH_DELIVERY_ID/retry",
    headers={"Authorization": f"Bearer {os.environ['NOTTE_API_KEY']}"},
    json={"force": False},
    timeout=330,
)
response.raise_for_status()
print(response.json())
```

```typescript tab=TypeScript
const response = await fetch("https://api.notte.cc/data/webhooks/deliveries/del_REPLACE_WITH_DELIVERY_ID/retry", {
  method: "POST",
  headers: {
    Authorization: `Bearer ${process.env.NOTTE_API_KEY}`,
    "Content-Type": "application/json",
  },
  body: JSON.stringify({
    "force": false
  }),
  signal: AbortSignal.timeout(330_000),
});
if (!response.ok) throw new Error(await response.text());
console.log(await response.json());
```

**Example response**

```json tab=202
{}
```

```json tab=422
{
  "detail": [
    {
      "loc": [
        "path",
        "delivery_id"
      ],
      "msg": "Invalid input",
      "type": "value_error"
    }
  ]
}
```

## People enrich

`POST /data/people/enrich`

**Headers**

| Name | Type | Required | Description |
| - | - | - | - |
| `X-Notte-Cache-Mode` | string | No | Extraction cache: default, refresh, or bypass. |
| `X-Notte-Cache-Max-Age-Ms` | string | No | Maximum cached result age in milliseconds; zero forces refresh. |
| `X-Notte-Cache-Ttl-Seconds` | string | No | Shorten the server storage TTL; zero bypasses caching. |

**Request body**

| Name | Type | Required | Description |
| - | - | - | - |
| `social_urls` | string[] | No |  |
| `name` | object | No |  |
| `email` | string | No |  |
| `company` | object | No |  |
| `education` | object[] | No |  |
| `location` | object | No |  |
| `timeoutOpts` | object | No |  |
| `zdr` | string | No | One of `enabled`, `disabled`. |
| `tags` | string[] | No |  |

**Response**

| Field | Type | Description |
| - | - | - |
| `partial` | boolean |  |
| `match` | object |  |
| `request_id` | string |  |

```bash tab=cURL
curl --fail-with-body --max-time 330 --request POST https://api.notte.cc/data/people/enrich \
  --header "Authorization: Bearer $NOTTE_API_KEY" \
  --header 'Content-Type: application/json' \
  --data '{
  "name": {
    "first": "Simon",
    "last": "Willison"
  },
  "social_urls": [
    "https://github.com/simonw"
  ]
}'
```

```python tab=Python
import os

import requests

response = requests.post(
    "https://api.notte.cc/data/people/enrich",
    headers={"Authorization": f"Bearer {os.environ['NOTTE_API_KEY']}"},
    json={"name": {"first": "Simon", "last": "Willison"}, "social_urls": ["https://github.com/simonw"]},
    timeout=330,
)
response.raise_for_status()
print(response.json())
```

```typescript tab=TypeScript
const response = await fetch("https://api.notte.cc/data/people/enrich", {
  method: "POST",
  headers: {
    Authorization: `Bearer ${process.env.NOTTE_API_KEY}`,
    "Content-Type": "application/json",
  },
  body: JSON.stringify({
    "name": {
      "first": "Simon",
      "last": "Willison"
    },
    "social_urls": [
      "https://github.com/simonw"
    ]
  }),
  signal: AbortSignal.timeout(330_000),
});
if (!response.ok) throw new Error(await response.text());
console.log(await response.json());
```

**Example response**

```json tab=200
{
  "partial": null,
  "match": {
    "status": "candidate",
    "score": 1,
    "person": {
      "social_urls": [],
      "website_urls": [],
      "current_role_status": "present",
      "experience": [],
      "education": [],
      "skills": []
    }
  },
  "request_id": "00000000-0000-4000-8000-000000000001"
}
```

```json tab=422
{
  "detail": [
    {
      "loc": [
        "body",
        "social_urls"
      ],
      "msg": "Invalid input",
      "type": "value_error"
    }
  ]
}
```

## Search news

`POST /data/news/search`

**Headers**

| Name | Type | Required | Description |
| - | - | - | - |
| `X-Notte-Cache-Mode` | string | No | Extraction cache: default, refresh, or bypass. |
| `X-Notte-Cache-Max-Age-Ms` | string | No | Maximum cached result age in milliseconds; zero forces refresh. |
| `X-Notte-Cache-Ttl-Seconds` | string | No | Shorten the server storage TTL; zero bypasses caching. |

**Request body**

| Name | Type | Required | Description |
| - | - | - | - |
| `searchBy` | object | Yes |  |
| `filterBy` | object | No |  |
| `sortBy` | object | No |  |
| `limit` | integer | No | Default `10`. |
| `cursor` | string | No |  |
| `tags` | string[] | No |  |

**Response**

| Field | Type | Description |
| - | - | - |
| `data` | object[] |  |
| `has_more` | boolean |  |
| `next_cursor` | string |  |
| `meta` | object |  |
| `request_id` | string |  |

```bash tab=cURL
curl --fail-with-body --max-time 330 --request POST https://api.notte.cc/data/news/search \
  --header "Authorization: Bearer $NOTTE_API_KEY" \
  --header 'Content-Type: application/json' \
  --data '{
  "searchBy": {
    "type": "entity",
    "entity": {
      "type": "domain",
      "domain": "anthropic.com"
    }
  },
  "sortBy": {
    "type": "newest"
  },
  "limit": 10
}'
```

```python tab=Python
import os

import requests

response = requests.post(
    "https://api.notte.cc/data/news/search",
    headers={"Authorization": f"Bearer {os.environ['NOTTE_API_KEY']}"},
    json={
        "searchBy": {"type": "entity", "entity": {"type": "domain", "domain": "anthropic.com"}},
        "sortBy": {"type": "newest"},
        "limit": 10,
    },
    timeout=330,
)
response.raise_for_status()
print(response.json())
```

```typescript tab=TypeScript
const response = await fetch("https://api.notte.cc/data/news/search", {
  method: "POST",
  headers: {
    Authorization: `Bearer ${process.env.NOTTE_API_KEY}`,
    "Content-Type": "application/json",
  },
  body: JSON.stringify({
    "searchBy": {
      "type": "entity",
      "entity": {
        "type": "domain",
        "domain": "anthropic.com"
      }
    },
    "sortBy": {
      "type": "newest"
    },
    "limit": 10
  }),
  signal: AbortSignal.timeout(330_000),
});
if (!response.ok) throw new Error(await response.text());
console.log(await response.json());
```

**Example response**

```json tab=200
{
  "data": [
    {
      "id": "<string>",
      "story_id": "<string>",
      "url": "<string>",
      "title": "<string>",
      "description": null,
      "language": null,
      "authors": [
        "<string>"
      ],
      "image_url": null,
      "published_at": null,
      "type": "editorial",
      "source": {
        "name": "<string>",
        "domain": "<string>"
      },
      "match": {
        "level": "primary"
      }
    }
  ],
  "has_more": true,
  "next_cursor": null,
  "meta": {
    "count": 1
  },
  "request_id": "<string>"
}
```

```json tab=422
{
  "detail": [
    {
      "loc": [
        "body",
        "searchBy"
      ],
      "msg": "Invalid input",
      "type": "value_error"
    }
  ]
}
```

## Fetch specialized data

`POST /data/web/fetch`

**Headers**

| Name | Type | Required | Description |
| - | - | - | - |
| `X-Notte-Cache-Mode` | string | No | Extraction cache: default, refresh, or bypass. |
| `X-Notte-Cache-Max-Age-Ms` | string | No | Maximum cached result age in milliseconds; zero forces refresh. |
| `X-Notte-Cache-Ttl-Seconds` | string | No | Shorten the server storage TTL; zero bypasses caching. |

**Request body**

| Name | Type | Required | Description |
| - | - | - | - |
| `url` | string | Yes |  |
| `formats` | object | Yes |  |
| `productParams` | object | No |  |
| `markdownParams` | object | No |  |
| `parseParams` | object | No |  |
| `sharedParams` | object | No |  |
| `timeoutOpts` | object | No |  |
| `maxAgeMs` | integer | No | Maximum cached result age in milliseconds. Omit for server policy; zero forces fresh extraction. |
| `zdr` | string | No | One of `enabled`, `disabled`. Default `disabled`. |
| `tags` | string[] | No |  |

**Response**

| Field | Type | Description |
| - | - | - |
| `url` | string |  |
| `html` | object |  |
| `markdown` | object |  |
| `screenshot` | object |  |
| `images` | object |  |
| `bytes` | object |  |
| `parsed` | object |  |
| `highlights` | object |  |
| `json` | object |  |
| `product` | object |  |
| `profile` | null |  |
| `metadata` | object |  |
| `request_id` | string |  |
| `cache_metadata` | object |  |
| `isPartial` | boolean | Default `false`. |

```bash tab=cURL
curl --fail-with-body --max-time 330 --request POST https://api.notte.cc/data/web/fetch \
  --header "Authorization: Bearer $NOTTE_API_KEY" \
  --header 'Content-Type: application/json' \
  --data '{
  "url": "https://www.allbirds.com/products/mens-tree-runners",
  "formats": {
    "product": true,
    "markdown": true
  }
}'
```

```python tab=Python
import os

import requests

response = requests.post(
    "https://api.notte.cc/data/web/fetch",
    headers={"Authorization": f"Bearer {os.environ['NOTTE_API_KEY']}"},
    json={"url": "https://www.allbirds.com/products/mens-tree-runners", "formats": {"product": True, "markdown": True}},
    timeout=330,
)
response.raise_for_status()
print(response.json())
```

```typescript tab=TypeScript
const response = await fetch("https://api.notte.cc/data/web/fetch", {
  method: "POST",
  headers: {
    Authorization: `Bearer ${process.env.NOTTE_API_KEY}`,
    "Content-Type": "application/json",
  },
  body: JSON.stringify({
    "url": "https://www.allbirds.com/products/mens-tree-runners",
    "formats": {
      "product": true,
      "markdown": true
    }
  }),
  signal: AbortSignal.timeout(330_000),
});
if (!response.ok) throw new Error(await response.text());
console.log(await response.json());
```

**Example response**

```json tab=200
{
  "url": "<string>",
  "html": {},
  "markdown": {},
  "screenshot": {},
  "images": {},
  "bytes": {},
  "parsed": {},
  "highlights": {},
  "json": {},
  "product": {},
  "profile": null,
  "metadata": {},
  "request_id": "<string>",
  "cache_metadata": {},
  "isPartial": false
}
```

```json tab=422
{
  "detail": [
    {
      "loc": [
        "body",
        "url"
      ],
      "msg": "Invalid input",
      "type": "value_error"
    }
  ]
}
```

## Youtube endpoint

`POST /data/youtube/extract`

**Headers**

| Name | Type | Required | Description |
| - | - | - | - |
| `X-Notte-Cache-Mode` | string | No | Extraction cache: default, refresh, or bypass. |
| `X-Notte-Cache-Max-Age-Ms` | string | No | Maximum cached result age in milliseconds; zero forces refresh. |
| `X-Notte-Cache-Ttl-Seconds` | string | No | Shorten the server storage TTL; zero bypasses caching. |

**Request body**

| Name | Type | Required | Description |
| - | - | - | - |
| `includeImages` | boolean | No | Default `false`. |
| `url` | string | Yes |  |

**Response**

| Field | Type | Description |
| - | - | - |
| `markdown` | string |  |
| `metadata` | object |  |
| `captions_status` | string | One of `available`, `unavailable`, `disabled`, `not_applicable`. |
| `captions_language` | string |  |
| `captions_automatic` | boolean |  |
| `captions` | object[] |  |
| `videos` | object[] |  |

```bash tab=cURL
curl --fail-with-body --max-time 330 --request POST https://api.notte.cc/data/youtube/extract \
  --header "Authorization: Bearer $NOTTE_API_KEY" \
  --header 'Content-Type: application/json' \
  --data '{
  "url": "https://www.youtube.com/watch?v=jNQXAC9IVRw"
}'
```

```python tab=Python
import os

import requests

response = requests.post(
    "https://api.notte.cc/data/youtube/extract",
    headers={"Authorization": f"Bearer {os.environ['NOTTE_API_KEY']}"},
    json={"url": "https://www.youtube.com/watch?v=jNQXAC9IVRw"},
    timeout=330,
)
response.raise_for_status()
print(response.json())
```

```typescript tab=TypeScript
const response = await fetch("https://api.notte.cc/data/youtube/extract", {
  method: "POST",
  headers: {
    Authorization: `Bearer ${process.env.NOTTE_API_KEY}`,
    "Content-Type": "application/json",
  },
  body: JSON.stringify({
    "url": "https://www.youtube.com/watch?v=jNQXAC9IVRw"
  }),
  signal: AbortSignal.timeout(330_000),
});
if (!response.ok) throw new Error(await response.text());
console.log(await response.json());
```

**Example response**

```json tab=200
{
  "markdown": "<string>",
  "metadata": {
    "kind": "video",
    "url": "<string>",
    "title": "<string>",
    "video_id": null,
    "channel": null,
    "channel_url": null,
    "description": null,
    "duration_seconds": null,
    "views": null,
    "subscribers": null,
    "video_count": null,
    "image_url": null,
    "published": null
  },
  "captions_status": "available",
  "captions_language": null,
  "captions_automatic": null,
  "captions": [
    {
      "start": 1,
      "duration": null,
      "text": "<string>"
    }
  ],
  "videos": [
    {
      "id": "<string>",
      "url": "<string>",
      "title": "<string>",
      "duration": null,
      "views": null,
      "published": null
    }
  ]
}
```

```json tab=422
{
  "detail": [
    {
      "loc": [
        "body",
        "includeImages"
      ],
      "msg": "Invalid input",
      "type": "value_error"
    }
  ]
}
```

## List data apis

`GET /data`

**Headers**

| Name | Type | Required | Description |
| - | - | - | - |
| `X-Notte-Cache-Mode` | string | No | Extraction cache: default, refresh, or bypass. |
| `X-Notte-Cache-Max-Age-Ms` | string | No | Maximum cached result age in milliseconds; zero forces refresh. |
| `X-Notte-Cache-Ttl-Seconds` | string | No | Shorten the server storage TTL; zero bypasses caching. |

**Response** (array of objects)

| Field | Type | Description |
| - | - | - |
| `id` | string |  |
| `name` | string |  |
| `method` | string |  |
| `path` | string |  |

```bash tab=cURL
curl --fail-with-body --max-time 330 --request GET https://api.notte.cc/data \
  --header "Authorization: Bearer $NOTTE_API_KEY"
```

```python tab=Python
import os

import requests

response = requests.get(
    "https://api.notte.cc/data",
    headers={"Authorization": f"Bearer {os.environ['NOTTE_API_KEY']}"},
    timeout=330,
)
response.raise_for_status()
print(response.json())
```

```typescript tab=TypeScript
const response = await fetch("https://api.notte.cc/data", {
  method: "GET",
  headers: {
    Authorization: `Bearer ${process.env.NOTTE_API_KEY}`,
  },
  signal: AbortSignal.timeout(330_000),
});
if (!response.ok) throw new Error(await response.text());
console.log(await response.json());
```

**Example response**

```json tab=200
[
  {
    "id": "<string>",
    "name": "<string>",
    "method": "<string>",
    "path": "<string>"
  }
]
```

```json tab=422
{
  "detail": [
    {
      "loc": [
        "header",
        "X-Notte-Cache-Mode"
      ],
      "msg": "Invalid input",
      "type": "value_error"
    }
  ]
}
```
