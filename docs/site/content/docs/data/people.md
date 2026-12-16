---
title: People enrichment
description: Find a person's profile, role, experience and social links from a name, email, employer or social profile.
type: guide
reviewed: 2026-12-08
readFirst:
  - data
related:
  - data/company-enrichment
  - reference/api/data
---

`POST /data/people/enrich` takes whatever you know about a person and returns the matching profile. The more clues you send, the better the match. Try it in the [Console playground](https://console.notte.cc/data-apis/people).

## Before you begin

Put your API key in `NOTTE_API_KEY`. Results are cached for 24 hours by default. See [Caching](/docs/data#caching).

## Enrich a person

```bash
curl -X POST https://api.notte.cc/data/people/enrich \
  -H "Authorization: Bearer $NOTTE_API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
    "name": {"first": "Ada", "last": "Lovelace"},
    "company": {"domain": "example.com"}
  }'
```

The response has this shape (values are illustrative):

```json
{
  "partial": false,
  "match": {
    "status": "candidate",
    "score": 87,
    "person": { "name": {}, "current_role": {}, "social_urls": [], "education": [] }
  },
  "request_id": "..."
}
```

Check `match.status` first:

- `candidate`: `score` is the match confidence and `person` is the profile. `person` can include `name`, `email`, `avatar_url`, `bio`, `location`, `social_urls`, `website_urls`, `current_role`, `experience`, `education`, `skills` and `last_updated`.
- `not_found`: no one matched. `score` and `person` are `null`.

`partial: true` means the result is incomplete.

## Parameters

All fields are optional, but send at least one clue.

| Parameter | Type | Description |
| - | - | - |
| `social_urls` | string[] | Social profile URLs for the person |
| `name` | object | `first` and `last` |
| `email` | string | The person's email address |
| `company` | object | `name` and/or `domain` of their employer |
| `education` | object[] | Each item can have `institution` (`name` and/or `domain`), `degree`, `field_of_study` and `graduation_year` |
| `location` | object | `city`, `region` and `country` |
| `timeoutOpts` | object | `milliseconds` and `behavior`: `fail` (default) returns an error on timeout, `return-partial` returns what was found |
| `zdr` | string | `enabled` or `disabled` (default). See [Common parameters](/docs/data#common-parameters) |
| `tags` | string[] | Free-form labels attached to the request |

## Check that it worked

`match.status` is `candidate` with a `score`, and `partial` is `false`.

## Troubleshooting

### `match.status` is `not_found`

No one matched the clues. Add more, for example a social profile URL, an email, or the employer's `domain`.

### The match is the wrong person

A name alone is ambiguous. Add `company`, `location` or `education`, and check `score` before you use the profile.

### `partial` is `true`

The search timed out with `return-partial`. Raise `timeoutOpts.milliseconds` and retry.
