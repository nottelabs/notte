// With Playwright and Chrome installed, run node scripts/check-layout.mjs against the local docs server.
import { createRequire } from "node:module";
import assert from "node:assert/strict";
const { chromium } = createRequire(import.meta.url)("playwright");
const origin = process.env.DOCS_URL || "http://localhost:3210";
const sitemap = await (await fetch(origin + "/docs/sitemap.md")).text();
const routes = [
  ...new Set([...sitemap.matchAll(/^[-] .*?\]\(([^)]+)\.md\)/gm)].map((m) => new URL(m[1], origin).pathname)),
];
assert(routes.includes("/docs"));
const sizes = [
  [3440, 1440],
  [1512, 982],
  [1440, 900],
  [1280, 800],
  [1201, 800],
  [1024, 768],
  [901, 720],
  [756, 982],
  [720, 900],
  [540, 800],
  [430, 932],
  [390, 844],
  [375, 667],
  [320, 568],
];
const browser = await chromium.launch({ channel: "chrome" });
let count = 0,
  failures = 0;
const pending = [...routes];
try {
  await Promise.all(
    Array.from({ length: 4 }, async () => {
      const page = await browser.newPage({ colorScheme: "dark" });
      page.on("pageerror", (error) => {
        failures++;
        console.error(page.url(), error.message.slice(0, 160));
      });
      while (pending.length) {
        const path = pending.shift();
        try {
          const response = await page.goto(origin + path, { waitUntil: "domcontentloaded" });
          assert.equal(response.status(), 200);
          await page.waitForFunction(
            () =>
              document.querySelector("article h1") &&
              !document.querySelector(".code-group:not(:has(.code-tabs))"),
            null,
            { timeout: 10000 },
          );
          await page.evaluate(() => document.fonts.ready);
          for (const [width, height] of sizes) {
            await page.setViewportSize({ width, height });
            const issues = await page.evaluate(() => {
              const errors = new Set();
              for (const e of document.querySelectorAll(
                "html,.topbar,.tabs,.main,.article,.sidebar-scroll,.prose,.starter-tabs,.page-actions,.top-actions,.toc,.page-foot,.code-tabs,.table-wrap,.overview-links,.viewer-demo,.api-operation,.code-file,.crumbs,h1,h2,h3,.side-link,.next-steps,.viewer-options,.viewer-settings,.starter-code,.code-block",
              )) {
                if (!e.clientWidth) continue;
                if (e.scrollWidth > e.clientWidth + 1)
                  errors.add((e.className || e.tagName) + "+" + (e.scrollWidth - e.clientWidth));
              }
              for (const img of document.images)
                if (img.complete && !img.naturalWidth && img.clientWidth) errors.add(img.getAttribute("src"));
              const main = document.querySelector(".main").getBoundingClientRect();
              const status = document.querySelector(".system-status")?.getBoundingClientRect();
              if (
                status &&
                status.top < main.bottom &&
                status.left < document.querySelector("article").getBoundingClientRect().right
              )
                errors.add("status overlaps article");
              return [...errors];
            });
            if (issues.length) {
              failures++;
              console.error(path, width, issues.join(","));
            }
            count++;
          }
        } catch (e) {
          failures++;
          console.error(path, e.message.slice(0, 200));
        }
      }
    }),
  );
} finally {
  await browser.close();
}
console.log({ pages: routes.length, count, failures });
if (failures) process.exitCode = 1;
