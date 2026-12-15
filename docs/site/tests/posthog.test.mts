// The PostHog forward and the country rule (lib/posthog.ts). Run with `pnpm test`.
import { test } from "node:test";
import assert from "node:assert/strict";

import { needsConsent, posthogProxyTarget } from "../lib/posthog.ts";

const DOCS = "https://docs.notte.cc";

test("the forward drops this site's cookies and credentials", () => {
  const headers = new Headers({ cookie: "session=secret", authorization: "Bearer secret", "content-type": "application/json" });
  const target = posthogProxyTarget(`${DOCS}/ingest/e/?ip=0`, headers);
  assert.ok(target);
  assert.equal(target.url.href, "https://us.i.posthog.com/e/?ip=0");
  assert.equal(target.headers.get("cookie"), null);
  assert.equal(target.headers.get("authorization"), null);
  assert.equal(target.headers.get("host"), "us.i.posthog.com");
  assert.equal(target.headers.get("content-type"), "application/json");
});

test("scripts come from PostHog's assets host, and nothing leaves PostHog", () => {
  assert.equal(posthogProxyTarget(`${DOCS}/ingest/static/array.js`, new Headers())?.url.href, "https://us-assets.i.posthog.com/static/array.js");
  assert.equal(posthogProxyTarget(`${DOCS}/ingest/array/phc_x/config`, new Headers())?.url.host, "us-assets.i.posthog.com");
  assert.equal(posthogProxyTarget(`${DOCS}/ingest//evil.example/e/`, new Headers())?.url.host, "us.i.posthog.com");
});

test("only /ingest/ is forwarded", () => {
  assert.equal(posthogProxyTarget(`${DOCS}/docs/quickstart`, new Headers()), null);
  assert.equal(posthogProxyTarget(`${DOCS}/ingest`, new Headers()), null);
  assert.equal(posthogProxyTarget(`${DOCS}/ingestion/e/`, new Headers()), null);
});

test("EU/EEA, UK and unknown countries are not tracked", () => {
  for (const country of ["FR", "DE", "NO", "GB", "", null]) assert.equal(needsConsent(country), true, String(country));
  for (const country of ["US", "CA", "IN", "CH"]) assert.equal(needsConsent(country), false, country);
});
