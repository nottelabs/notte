import assert from "node:assert/strict";
import { readFileSync } from "node:fs";

const origin = process.env.DOCS_URL || "http://localhost:3210";
const redirects = JSON.parse(readFileSync(new URL("../content/redirects.json", import.meta.url)));
const pages = new Set();
for (const [pattern, target] of Object.entries(redirects)) {
  const path = pattern.replace(":slug*", "legacy/example");
  const url = new URL(target, origin);
  if (url.origin === origin) pages.add(url.pathname);
  for (const suffix of ["", ".md"]) {
    if (suffix && path === "/") continue;
    const res = await fetch(origin + path + suffix + "?lang=ts", { redirect: "manual" });
    const expected = new URL(url);
    if (url.origin === origin) {
      expected.pathname += suffix;
      expected.search = "?lang=ts";
    }
    assert.equal(res.status, 307, path);
    assert.equal(new URL(res.headers.get("location"), origin).href, expected.href, path);
    await res.body?.cancel();
  }
}
for (const path of [...pages, "/llms.txt", "/llms-full.txt", "/robots.txt", "/sitemap.xml"]) {
  for (const suffix of path.startsWith("/docs") ? ["", ".md"] : [""]) {
    const res = await fetch(origin + path + suffix, { redirect: "manual" });
    assert.equal(res.status, 200, path + suffix);
    assert.ok((await res.text()).length, path + suffix);
  }
}
const md = await fetch(origin + "/quickstart", { headers: { Accept: "text/markdown" } });
assert.match(md.headers.get("content-type"), /markdown/);
console.log(Object.keys(redirects).length, "redirects verified,", pages.size, "distinct internal destinations");
for (const path of ["/docs/llms-full.txt", "/docs/llms-full/sessions.txt"]) {
  const res = await fetch(origin + path, { headers: { Accept: "text/markdown" } });
  assert.equal(res.status, 200);
  assert.match(res.headers.get("content-type"), /text\/plain/);
  await res.body.cancel();
}
for (const [accept, expected] of [
  ["text/markdown;q=0, */*", /text\/html/],
  ["text/html;q=0.4, text/markdown", /text\/markdown/],
]) {
  const res = await fetch(origin + "/docs", { headers: { Accept: accept } });
  assert.match(res.headers.get("content-type"), expected);
  await res.body.cancel();
}

async function readPage(path) {
  const response = await fetch(origin + path);
  assert.equal(response.status, 200, path);
  return response.text();
}

const group = "/docs/llms-full/drive-a-browser.txt";
assert.equal(await readPage(group + "?lang=constructor"), await readPage(group));
const controls = await readPage("/docs/control/browser-controls.md");
assert.equal(controls.match(/^## Next steps$/gm)?.length, 1);
const functions = await readPage("/docs/reference/api/functions");
assert.ok(/<code>https:\/\/functions\.notte\.cc\/(?:&#x3C;|&lt;)slug(?:>|&gt;)<\/code>/i.test(functions));

const query = encodeURIComponent("How do I use a webhook?");
const { results } = JSON.parse(await readPage("/api/search?q=" + query));
assert.ok(results.length > 0 && results.length <= 5);
for (const result of results) {
  const { pathname, hash } = new URL(result.url);
  assert.match(pathname, /^\/docs(?:\/|$)/);
  assert.ok(result.excerpt && result.title);
  const html = await readPage(pathname);
  if (hash) assert.ok(html.includes('id="' + decodeURIComponent(hash.slice(1)) + '"'), result.url);
}
assert.match(results[0].title, /webhook/i);
assert.equal((await fetch(origin + "/api/search?q=")).status, 400);
for (const image of ["notte-traceroot", "notte-traceroot-rca"]) {
  const response = await fetch(origin + "/images/" + image + ".png");
  assert.equal(response.status, 200);
  assert.equal(response.headers.get("content-type"), "image/png");
  await response.body?.cancel();
}

for (const method of ["GET", "POST"]) {
  const response = await fetch(origin + "/mcp", { method, redirect: "manual" });
  assert.equal(response.status, 410);
  assert.match(await response.text(), /https:\/\/docs\.notte\.cc\/llms\.txt/);
}
assert.match(await readPage("/docs/mcp.md"), /https:\/\/api\.notte\.cc\/mcp/);
