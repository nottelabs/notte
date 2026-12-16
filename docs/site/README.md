# Notte documentation

Vercel publishes this Next.js site to [docs.notte.cc](https://docs.notte.cc)
from `main`. Edit guides in `content/docs`. Keep using the SDK and CLI
workflows to update the reference sources in [docs/src](../src).

Development and production builds regenerate API pages from the OpenAPI
snapshot and SDK and CLI pages from the published sources in `docs/src`.
Run `pnpm generate` after changing those inputs during development. Edit
introductions under `scripts/` and redirect overrides in `content/legacy.json`.
Generated files are ignored. New resource groups need a navigation entry
and a mapping in the corresponding generator.

## Run locally

Use Python 3.11+, Node.js 24 and pnpm 10.28.2. From the repository root, run

```sh
cd docs/site
pnpm install --frozen-lockfile
pnpm dev
```

Open [the overview](http://localhost:3210/docs). No credentials or SDK install
are required. See the [content guide](CONTENT_GUIDE.md) to edit a page.

## Check a change

Stop the development server first. From this directory, run

```sh
pnpm check
```

This runs unit and example checks, builds and type-checks the site, checks
links, then starts a temporary server to test redirects and Markdown exports.
The Playwright quickstart must match both live testers in
[`docs/src/testers/quickstart`](../src/testers/quickstart). The existing paired
SDK suite runs those programs against staging. Local checks need no API key.

To check a deployed preview, run the release and layout scripts directly.
`pnpm check` always tests a temporary local server. The layout check requires
Chrome and Playwright available via `NODE_PATH`.

```sh
export DOCS_URL=https://your-preview.vercel.app
node scripts/check-release.mjs
node scripts/check-layout.mjs
```

## Assets

[Geist Mono](https://github.com/vercel/geist-font) is distributed under the
[SIL Open Font License](public/GeistMono-OFL.txt). Logos and trademarks belong
to their respective owners.

## Vercel deployments

Use Next.js, Node.js 24 and the project root `docs/site`. Enable **Include
source files outside of the Root Directory** so builds can read the OpenAPI
snapshot, `docs/export_reference.py` and `docs/src`. Changes to those inputs
also need a build, even when no files under `docs/site` change.

Check the Vercel preview before merging. After a merge, verify that the
production deployment uses the expected commit and check the affected pages
on [docs.notte.cc](https://docs.notte.cc).
