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
