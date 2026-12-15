---
title: Styleguide
description: Extract a website's colors, typography, spacing, shadows and components as design tokens.
type: guide
reviewed: 2026-12-08
readFirst:
  - data
related:
  - data/company-enrichment
  - data/raw-fetch
  - reference/api/data
---

`GET /data/web/styleguide` visits a site and returns its design tokens: colors, fonts, spacing, shadows and common components. For logos and company details, use [Company enrichment](/docs/data/company-enrichment). Try it in the [Console playground](https://console.notte.cc/data-apis/styleguide).

## Before you begin

Put your API key in `NOTTE_API_KEY`. Results are cached for 24 hours by default. See [Caching](/docs/data#caching).

## Get a styleguide

```bash
curl "https://api.notte.cc/data/web/styleguide?domain=stripe.com" \
  -H "Authorization: Bearer $NOTTE_API_KEY"
```

The response, abbreviated:

```json
{
  "status": "ok",
  "domain": "stripe.com",
  "styleguide": {
    "mode": "light",
    "colors": { "accent": "#533afd", "background": "#ffffff", "text": "#ffffff" },
    "typography": {
      "headings": {
        "h1": { "fontFamily": "sohne-var", "fontSize": "48px", "fontWeight": 300, "lineHeight": "55.2px" }
      }
    },
    "elementSpacing": {},
    "shadows": {},
    "fontLinks": {},
    "components": {}
  },
  "code": 200,
  "finalDOMState": "loaded",
  "cache_metadata": { "status": "miss", "age_ms": 0 },
  "request_id": "..."
}
```

## Parameters

All parameters are query parameters.

| Parameter | Type | Description |
| - | - | - |
| `domain` | string | The site to analyze, for example `stripe.com` |
| `directUrl` | string | A full URL, when you need a specific page instead of a domain |
| `colorScheme` | string | Which color scheme to capture. Default `light` |
| `maxAgeMs` | integer | The oldest cached result you accept. `0` forces a fresh capture |

`timeoutOpts[milliseconds]`, `timeoutOpts[behavior]`, `zdr` and `tags` are also query parameters. They work as described in [Common parameters](/docs/data#common-parameters).

## Check that it worked

`status` is `ok` and `finalDOMState` is `loaded`.

## Troubleshooting

### `finalDOMState` is `still-loading`

The page had not settled when the styleguide was captured, so some tokens may be missing. Retry with a longer `timeoutOpts[milliseconds]`, or with `maxAgeMs=0` to skip a cached result.

### The styleguide is from the wrong page

`domain` captures the site's main page. Pass `directUrl` with the exact page instead.
