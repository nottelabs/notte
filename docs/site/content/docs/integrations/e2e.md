---
title: e2e
description: Run e2e web tests on Notte cloud browsers through e2e's BrowserProvider interface.
type: guide
reviewed: 2026-12-08
readFirst:
  - control/cdp
related:
  - integrations
  - sessions/lifecycle
  - control/cdp
---

[e2e](https://e2e.com/docs) is a web testing framework. The [e2e example](https://github.com/nottelabs/notte/tree/main/examples/e2e) runs its tests on Notte browsers through e2e's native `BrowserProvider` interface. You need no local browser, and no model for the included test. It is TypeScript only.

## Before you begin

You need:

- Node.js 24.8 or later.
- A Notte API key in `NOTTE_API_KEY`, from the [API keys page](https://console.notte.cc/apikeys).

## Run a test

Clone the [Notte repository](https://github.com/nottelabs/notte) and run the tests from `examples/e2e`:

```bash
npm ci
export NOTTE_API_KEY=...
npm test
```

The project includes the provider, `e2e.config.ts`, and a test that opens a public page and checks a link.

## Test your application

Set `app.url` in `e2e.config.ts` to an app the cloud browser can reach. Write tests with e2e's `app`, `screen` and `expect` fixtures, and keep `notte()` as the browser provider.

The runner releases each attempt's browser on success or failure, and the example sets a three-minute session limit. The provider is minimal: it does not implement downloads, provider recordings or lease sweeping, and e2e's [per-attempt scope limits](https://e2e.com/docs/browser#pick-a-lease-scope) apply.

To add model-driven agent steps, follow e2e's [model configuration guide](https://e2e.com/docs/models).

## Check that it worked

`npm test` reports the test as passed, and its session shows as closed in [Sessions](https://console.notte.cc/sessions) in the Notte Console.
