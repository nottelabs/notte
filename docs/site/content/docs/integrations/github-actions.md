---
title: GitHub Actions
description: Repair a JSON selector map against the live DOM of a Notte browser, in a manual GitHub Actions workflow you review.
type: guide
reviewed: 2026-12-08
readFirst:
  - control/cdp
related:
  - integrations
  - control/cdp
  - sessions/lifecycle
---

The [GitHub Actions example](https://github.com/nottelabs/notte/tree/main/examples/github-actions) repairs a JSON selector map with a Notte browser. For each entry it finds the element with the exact accessible role and name, derives a stable CSS selector from the live DOM, and checks that the selector is unique. It updates selector data, not application code, and needs no model key. It comes in Python and TypeScript.

## Before you begin

You need:

- Linux or macOS, with Python 3.11 or later and [uv](https://docs.astral.sh/uv/), or Node.js 24.8 or later.
- A Notte API key in `NOTTE_API_KEY`, from the [API keys page](https://console.notte.cc/apikeys).

Clone the [Notte repository](https://github.com/nottelabs/notte) and open `examples/github-actions`.

## Run a repair locally

Edit `selectors.json` with your page URL and, for each selector, its expected role (`link` or `button`) and exact name. Then run the repair:

```bash tab=Python
uv sync --locked
export NOTTE_API_KEY=...
uv run --locked python repair.py
```

```bash tab=TypeScript
npm ci
export NOTTE_API_KEY=...
npm start
```

The recipe writes a proposal and closes its browser. It refuses missing, ambiguous or unstable targets, and cross-origin redirects.

## Run the workflow

1. Copy the project to the same path in your repository.
2. Copy the [manual workflow](https://github.com/nottelabs/notte/blob/main/.github/workflows/selector-repair.yml) into `.github/workflows`.
3. Add `NOTTE_API_KEY` to your repository's Actions secrets.
4. Run **Review browser selector repairs** on `main`.

The default run produces an artifact for you to review.

## Open a draft pull request

Enable the `create_pr` input to open a draft PR with the repairs. Only that job gets repository write permissions. Before it replaces known selector fields, it checks the producing job's artifact digest, the source hash, that `main` has not moved, the fixed map path and the repair branch contents.

Your repository must allow Actions to create pull requests. Nothing merges automatically, and PRs created with `GITHUB_TOKEN` usually need their required checks started separately.

## Check that it worked

The workflow run lists the proposal artifact. With `create_pr` on, a draft PR appears that changes only the selector fields in your map.
