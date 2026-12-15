import assert from "node:assert/strict";
import { readFileSync, readdirSync } from "node:fs";
import { test } from "node:test";

test("the API index lists every OpenAPI operation exactly once", () => {
  const { paths } = JSON.parse(readFileSync("../../openapi/openapi.json", "utf8"));
  const operations = Object.entries(paths).flatMap(([path, item]) =>
    Object.keys(item as Record<string, unknown>)
      .filter(method => /^(get|post|put|patch|delete|head|options|trace)$/.test(method))
      .map(method => method.toUpperCase() + " " + path)
  );
  const dir = "content/docs/reference/api";
  const index = readdirSync(dir).flatMap(file =>
    Array.from(readFileSync(dir + "/" + file, "utf8").matchAll(/^\| ([A-Z]+) \| `([^`]+)` \|/gm),
      ([, method, path]) => method + " " + path)
  );
  assert.deepEqual(index.sort(), operations.sort());
});

test("every published SDK and CLI source has a legacy destination", () => {
  const redirects = JSON.parse(readFileSync("content/redirects.json", "utf8"));
  for (const family of ["sdk-reference", "typescript-sdk-reference", "cli-reference"]) {
    for (const file of readdirSync("../src/" + family, { recursive: true, encoding: "utf8" })) {
      if (!file.endsWith(".mdx")) continue;
      const path = "/" + family + "/" + file.slice(0, -4);
      assert.ok(redirects[path]?.startsWith("/docs/"), path);
    }
  }
});

test("the Python client constructor redirects to its generated parameters", () => {
  const redirects = JSON.parse(readFileSync("content/redirects.json", "utf8"));
  assert.equal(redirects["/sdk-reference/notteclient/__init__"], "/docs/reference/python#client-configuration");
  const page = readFileSync("content/docs/reference/python.md", "utf8");
  const config = page.split("## Client configuration\n")[1].split("\n## ")[0];
  assert.match(config, /`server_url`/);
  assert.match(config, /`captcha_timeout_seconds`/);
});

test("every legacy navigation page and redirect has a destination", () => {
  const { navigation, redirects } = JSON.parse(readFileSync("../src/docs.json", "utf8"));
  const destinations = JSON.parse(readFileSync("content/redirects.json", "utf8"));
  function checkNavigation(node: unknown) {
    if (!node || typeof node !== "object") return;
    for (const [key, value] of Object.entries(node)) {
      if (key === "pages" && Array.isArray(value)) {
        for (const page of value) {
          if (typeof page === "string") assert.ok(destinations["/" + page], page);
        }
      }
      checkNavigation(value);
    }
  }
  checkNavigation(navigation);
  for (const { source } of redirects) assert.ok(destinations[source], source);
});
