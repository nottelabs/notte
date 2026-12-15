# Notte documentation preview

This Next.js site runs alongside the [Mintlify docs](../src). Changes here only
affect previews during the migration. Keep editing the existing SDK and CLI
references through their usual workflows until the generators move over.

## Run locally

Use Node.js 24 and pnpm 10.28.2. From the repository root, run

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
pnpm test
pnpm check:types
pnpm build
python3 scripts/check-docs.py
pnpm start
```

In another terminal in this directory, run `node scripts/check-release.mjs`.
For the viewport checks, install Chrome and make Playwright available via
`NODE_PATH`, then run `node scripts/check-layout.mjs`. Both scripts accept
`DOCS_URL` to check a deployed preview.

## Assets

[Geist Mono](https://github.com/vercel/geist-font) is distributed under the
[SIL Open Font License](public/GeistMono-OFL.txt). Logos and trademarks belong
to their respective owners.

## Vercel previews

Choose Next.js and set the project root to `docs/site`. Enable **Include source
files outside of the Root Directory** so the build can read
[`openapi/openapi.json`](../../openapi/openapi.json). Git deployments from
`main` stay disabled during the migration.
