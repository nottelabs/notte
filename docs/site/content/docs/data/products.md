---
title: Products
description: Extract name, price, availability, variants and images from any product page, and detect pages that are not product pages.
type: guide
reviewed: 2026-12-08
readFirst:
  - data
related:
  - data/raw-fetch
  - data/fetch
  - reference/api/data
---

`POST /data/products/extract` reads a product page and returns normalized product data. It also tells you whether the page is a product page at all. You can get the same data as part of [Raw fetch](/docs/data/raw-fetch) with `"formats": {"product": true}`. Try it in the [Console playground](https://console.notte.cc/data-apis/products).

## Before you begin

Put your API key in `NOTTE_API_KEY`. Results are cached for 15 minutes by default. Products takes no `timeoutOpts`, `zdr` or `tags`.

## Extract a product

```bash
curl -X POST https://api.notte.cc/data/products/extract \
  -H "Authorization: Bearer $NOTTE_API_KEY" \
  -H "Content-Type: application/json" \
  -d '{"url": "https://www.allbirds.com/products/mens-tree-runners"}'
```

```json
{
  "requested": true,
  "success": true,
  "data": {
    "isProductPage": true,
    "product": {
      "name": "Men's Tree Runner",
      "brand": "Allbirds",
      "sku": "MENS_TREE_RUNNERS",
      "price": 70.0,
      "regularPrice": null,
      "currency": "USD",
      "availability": "in_stock",
      "imageUrl": "https://www.allbirds.com/cdn/shop/files/...",
      "images": ["..."],
      "features": ["..."],
      "variants": [
        {
          "sku": null,
          "url": "https://www.allbirds.com/products/mens-tree-runners-navy-night?size=8",
          "attributes": {},
          "images": []
        }
      ]
    }
  }
}
```

| Parameter | Type | Description |
| - | - | - |
| `url` | string, required | The product page URL |
| `productParams` | object | `dedupeImages` (default `false`) removes duplicate images from `images` |

## Response fields

`product` has `name`, `description`, `brand`, `sku`, `price`, `regularPrice`, `currency`, `availability`, `category`, `imageUrl`, `images`, `dimensions`, `features`, `targetAudience`, `tags` and `variants`. Each variant has `sku`, `url`, `attributes` and `images`.

Scalar fields the page does not show, such as `regularPrice` or `category`, are `null`. List fields (`images`, `dimensions`, `features`, `targetAudience`, `tags`, `variants`) can be empty or left out.

## Check that it worked

`success` is `true` and `data.isProductPage` is `true`.

## Troubleshooting

### `isProductPage` is `false`

The URL is not a product page, so `product` is `null`. Check that it points to a single product, not a category or search page.

### `images` has duplicates

Send `"productParams": {"dedupeImages": true}`.
