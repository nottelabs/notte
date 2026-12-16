---
title: Release stages and deprecations
description: "Assess preview features, find deprecated calls and test a migration before upgrading."
type: guide
reviewed: 2026-12-13
related:
  - control/observe-migration
  - reference/errors
---

Use the [changelog](https://www.notte.cc/changelog) and the reference for the feature you call to check what changed. Record the SDK version you tested alongside your Function version so you can reproduce a failure.

## Plan around a release label

| Label you encounter | Recommended action |
| - | - |
| Preview, experimental or beta | Try it on a small workload and keep a fallback. Check the feature’s own terms before relying on it. |
| Deprecated | Identify every caller, including scheduled jobs. Test the replacement while the old path still works. |
| Removed | Update callers before retrying. Pinning an older SDK cannot restore a removed server feature. |

## Find affected requests

Look for SDK warnings and, when provided, the `Deprecation`, `Sunset` and `Link` HTTP headers. Record the endpoint and migration date without logging credentials. Follow the migration guide for the specific endpoint.

For example, older `observe()` calls could pass `perception_type="deep"` or `instructions`. The [observe migration guide](/docs/control/observe-migration) covers the replacements for both options. Search deployed Function code as well as your application for those parameters.

## Verify the replacement

Compare the old and new results on saved test inputs. Roll out to a small batch, check failures and latency, then update scheduled jobs. Remove the old path once all callers have switched.
