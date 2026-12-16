import { spawn } from "node:child_process";
import { createInterface } from "node:readline";

const server = spawn(process.execPath, ["node_modules/next/dist/bin/next", "start", "-H", "127.0.0.1", "-p", "0"], {
  stdio: ["ignore", "pipe", "inherit"],
});
async function check() {
  let origin;
  for await (const line of createInterface({ input: server.stdout })) {
    origin ??= line.match(/http:\/\/127\.0\.0\.1:\d+/)?.[0];
    if (line.includes("Ready in") && origin) {
      process.env.DOCS_URL = origin;
      await import("./check-release.mjs");
      return;
    }
  }
  throw new Error("Next.js failed to start");
}

try {
  await check();
} finally {
  server.kill();
}
