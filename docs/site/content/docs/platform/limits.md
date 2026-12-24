---
title: Limits and quotas
description: "Distinguish active resource limits, request rates, session timeouts and credit allowances."
type: guide
reviewed: 2026-12-13
related:
  - reference/rate-limits
  - sessions/lifecycle
  - production/scale
---

Open [Billing](https://console.notte.cc/billing) in the workspace that owns your key and check **Limits**. Run `notte usage` to inspect quotas from the CLI. A different workspace can have different limits.

## Identify the limit

| Symptom | What to check | Next step |
| - | - | - |
| Starting a browser returns `429` even at a low request rate | Active sessions | Stop unused browsers or queue the job. |
| Pausing a browser returns `429` | [Paused sessions](/docs/sessions/lifecycle#pause-and-resume) | Resume or stop one that is paused. |
| A burst of requests returns `429` with free browser slots | Request rate for the endpoint and key | Spread starts over time. |
| A browser closes while your code waits | Session close reason | Check the idle timeout. |
| Work stops with `402` | Credits and included usage | Review [billing](/docs/platform/billing). |

Use the [error class](/docs/reference/rate-limits) to distinguish the two kinds of `429`. For `529`, distinguish a capacity refusal from a [worker timeout](/docs/production/retries#choose-a-recovery-path) before retrying.

## Set a session budget

The default idle timeout is 3 minutes and the default maximum duration is 15 minutes. The API accepts up to 30 minutes of idle time and 1,440 minutes of total runtime, subject to your [plan’s session duration limit](https://www.notte.cc/pricing). Idle time cannot exceed maximum duration.

For example, a workspace with a 15-minute limit cannot request a 60-minute session. The API returns `422` with `NotteApiMaxSessionDurationExceededError`. Reduce `max_duration_minutes` to fit the plan. A busy browser can still hit the maximum duration.

Before requesting higher limits, record your peak active sessions, starts per minute and typical session length. Include those figures when [contacting Notte](https://cal.com/team/notte/demo).
