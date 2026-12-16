---
title: smol machines
description: Give agents on smol machines a Notte cloud browser, so the machine's memory and CPU stay free for the agent and pages get past bot protection.
type: guide
reviewed: 2026-12-14
related:
  - integrations/boxd
  - integrations/e2b
  - cli
  - cli/skill
  - stealth
---

[smol machines](https://smolmachines.com/?ref=notte) runs code in small Linux microVMs, locally with `smolvm` or on smol cloud, through one `Machine` API. Pair it with Notte when an agent on a machine needs a browser: the browser runs on Notte, so the machine's memory and CPU stay free for the agent, and pages get through bot protection with [stealth](/docs/stealth), [proxies](/docs/stealth/proxies) and [CAPTCHA solving](/docs/stealth/captcha-solving). In [our benchmark](https://www.notte.cc/blog/smolmachines), 20 Chromium browsers filled a 4 GB machine and took all of its CPU, while 20 Notte browsers left it idle. Keep Chromium in the machine only to test your own app over `localhost`, one page at a time.

## Before you begin

You need Python 3.11 or later or Node.js 18 or later, and a Notte API key in `NOTTE_API_KEY`, from the [API keys page](https://console.notte.cc/apikeys). To run machines on your computer, [install smolvm](https://smolmachines.com/docs/local?ref=notte) (Apple Silicon macOS, or Linux with KVM). To run them on smol cloud, create an API key in the [smol console](https://smolmachines.com/console?ref=notte) and set `SMOL_CLOUD_TOKEN`. Install the SDKs:

```bash tab=Python
pip install smolmachines "notte-sdk[playwright]"
```

```bash tab=TypeScript
npm install smolmachines notte-sdk playwright-core
```

## Run the Notte CLI in a machine

The program starts an Alpine machine with 512 MB of memory, installs the [Notte CLI](/docs/cli), and drives a Notte browser from inside the machine. The credential binding (`CredentialSpec`) binds your Notte key to `api.notte.cc`: commands in the machine read `NOTTE_API_KEY` as usual, but its value there is a placeholder that no other host can receive. Set `SMOL_TARGET=cloud` to run the same program on smol cloud.

```python tab=Python file=notte_smol.py
import os

from smol import ConnectOptions, CredentialSpec, ExecOptions, Machine, MachineConfig, ResourceSpec

# "local" runs the machine with smolvm on this computer. "cloud" runs it on smol cloud with SMOL_CLOUD_TOKEN.
target = os.environ.get("SMOL_TARGET", "local")

config = MachineConfig(
    image="alpine:3.20",
    resources=ResourceSpec(cpus=1, memory_mb=512, network=True),
    # The machine sees a placeholder in NOTTE_API_KEY. smol swaps in the real key
    # only on HTTPS requests to api.notte.cc.
    credentials=[
        CredentialSpec(
            name="notte",
            env_var="NOTTE_API_KEY",
            hosts=["api.notte.cc"],
            value=os.environ["NOTTE_API_KEY"],
        )
    ],
)


def run(machine: Machine, command: str) -> str:
    result = machine.exec(["sh", "-lc", command], ExecOptions(timeout=240))
    if result.exit_code != 0:
        raise RuntimeError(f"{command} failed: {result.stderr or result.stdout}")
    return result.stdout


with Machine.create(config, ConnectOptions(target=target)) as machine:
    print(run(machine, 'echo "NOTTE_API_KEY in the machine: ${NOTTE_API_KEY:0:16}..."'))
    run(machine, "apk add -q curl ca-certificates")
    run(machine, "curl -fsSL https://notte.cc/install-cli.sh | sh")
    run(machine, "notte sessions start")
    try:
        run(machine, "notte page goto 'https://news.ycombinator.com'")
        print(run(machine, "notte page scrape --only-main-content")[:500])
    finally:
        run(machine, "notte sessions stop --yes")
```

```typescript tab=TypeScript file=notte_smol.ts
import { Machine } from "smolmachines";

// "local" runs the machine with smolvm on this computer. "cloud" runs it on smol cloud with SMOL_CLOUD_TOKEN.
const target = process.env.SMOL_TARGET === "cloud" ? "cloud" : "local";

const machine = await Machine.create(
  {
    image: "alpine:3.20",
    resources: { cpus: 1, memoryMb: 512, network: true },
    // The machine sees a placeholder in NOTTE_API_KEY. smol swaps in the real key
    // only on HTTPS requests to api.notte.cc.
    credentials: [
      { name: "notte", envVar: "NOTTE_API_KEY", hosts: ["api.notte.cc"], value: process.env.NOTTE_API_KEY },
    ],
  },
  { target },
);

async function run(command: string): Promise<string> {
  const result = await machine.exec(["sh", "-lc", command], { timeout: 240 });
  if (result.exitCode !== 0) throw new Error(`${command} failed: ${result.stderr || result.stdout}`);
  return result.stdout;
}

try {
  console.log(await run('echo "NOTTE_API_KEY in the machine: ${NOTTE_API_KEY:0:16}..."'));
  await run("apk add -q curl ca-certificates");
  await run("curl -fsSL https://notte.cc/install-cli.sh | sh");
  await run("notte sessions start");
  try {
    await run("notte page goto 'https://news.ycombinator.com'");
    console.log((await run("notte page scrape --only-main-content")).slice(0, 500));
  } finally {
    await run("notte sessions stop --yes");
  }
} finally {
  await machine.delete();
}
```

Leaving the `with` block, or the `finally` in TypeScript, deletes the machine. The Notte session stops even when a command fails.

## Open many pages at once

An agent that reads many sources or compares many stores opens many pages at once. `notte sessions start -n` starts up to 20 sessions in one call, and each one runs on Notte, so the machine only runs the CLI commands. Run this in the machine after `apk add -q jq`:

```bash
ids=$(notte sessions start -n 3 -o json | jq -r '.[].session_id')
set -- https://www.bbc.com/news https://www.theguardian.com/international https://apnews.com
for id in $ids; do
  (notte page goto "$1" --session-id "$id" > /dev/null && notte page scrape --only-main-content --session-id "$id" > "/tmp/$id.md") &
  shift
done
wait
for id in $ids; do notte sessions stop --yes --session-id "$id"; done
```

Each page's content lands in `/tmp/<session_id>.md`.

## Reach sites behind bot protection

Headless Chromium in a machine gets blocked by most sites behind Akamai, Cloudflare, DataDome or HUMAN. A Notte session presents a current desktop Chrome [fingerprint](/docs/stealth) and solves CAPTCHAs by default. Add `--proxy-country` to give it a [residential address](/docs/stealth/proxies) in that country:

```bash
notte sessions start --proxy-country us
notte page goto https://www.zillow.com
notte page scrape --only-main-content
notte sessions stop --yes
```

## Give a coding agent in the machine a browser

Coding agents such as Claude Code and Codex pick up the [Notte skills](/docs/cli/skill) from `.agents/skills`. `notte skill add` installs them there, under the current directory, and needs `git` and `npx`. In the agent's project directory on the machine, with the same credential binding as above, run:

```bash
apk add -q curl ca-certificates git nodejs npm
curl -fsSL https://notte.cc/install-cli.sh | sh
notte skill add --yes
```

Then start the agent in that directory. It runs commands such as `notte page goto`, `notte page fill` and `notte page scrape` against a browser that runs on Notte, so the machine only needs memory for the agent itself.

## Open a cloud machine's app in a Notte browser

When an agent builds an app on a smol cloud machine, a Notte browser can open it. Publish the app's port and give the browser the port's link from `port_links()` (`portLinks()` in TypeScript), which reaches the port without a smol login. Anyone holding the link reaches the port, so treat it as a secret. The server must listen on `0.0.0.0`. `ttl_seconds=1800` (`ttlSeconds: 1800`) makes smol delete the machine after 30 minutes if the script dies before its own delete runs.

```python tab=Python file=notte_smol_app.py
from notte_sdk import NotteClient
from smol import ConnectOptions, ExecOptions, Machine, MachineConfig, PortSpec

notte = NotteClient()
config = MachineConfig(image="python:3.12-alpine", ports=[PortSpec(host=8000, guest=8000)], ttl_seconds=1800)
machine = Machine.create(config, ConnectOptions(target="cloud"))
try:
    machine.exec(["sh", "-lc", "mkdir -p /srv && echo '<h1>Hello from smol</h1>' > /srv/index.html"])
    machine.exec(["python", "-m", "http.server", "8000", "--bind", "0.0.0.0", "--directory", "/srv"], ExecOptions(background=True))
    # Wait until the server accepts connections. exec returns the exit code instead of raising.
    wait = "for i in $(seq 1 50); do wget -qO- localhost:8000 > /dev/null && exit 0; sleep 0.2; done; exit 1"
    if machine.exec(["sh", "-c", wait]).exit_code != 0:
        raise RuntimeError("The app did not start")

    with notte.Session() as session:
        session.page.goto(machine.port_links()[8000])
        print(session.page.locator("h1").inner_text())
finally:
    machine.delete()
```

```typescript tab=TypeScript file=notte_smol_app.ts
import { NotteClient } from "notte-sdk";
import { chromium } from "playwright-core";
import { Machine } from "smolmachines";

const machine = await Machine.create(
  { image: "python:3.12-alpine", ports: [{ host: 8000, guest: 8000 }], waitForPorts: false, ttlSeconds: 1800 },
  { target: "cloud" },
);
try {
  await machine.exec(["sh", "-lc", "mkdir -p /srv && echo '<h1>Hello from smol</h1>' > /srv/index.html"]);
  await machine.exec(["python", "-m", "http.server", "8000", "--bind", "0.0.0.0", "--directory", "/srv"], { background: true });
  // Wait until the published port accepts connections.
  await machine.waitUntilReady();

  const url = (await machine.portLinks())[8000];
  await new NotteClient().Session().use(async (session) => {
    const browser = await chromium.connectOverCDP(await session.cdpUrl());
    const page = browser.contexts()[0].pages()[0] ?? (await browser.contexts()[0].newPage());
    await page.goto(url);
    console.log(await page.locator("h1").innerText());
  });
} finally {
  await machine.delete();
}
```

Port links work on smol cloud only. A machine on `smolvm` has no public address, so a cloud browser cannot reach it.

## Check that it worked

The first program prints `NOTTE_API_KEY in the machine: SMOL_PLACEHOLDER...`, which shows the real key never entered the machine, then the first lines of the Hacker News front page as the Notte browser saw them. The second prints `Hello from smol`. Each session shows in [Sessions](https://console.notte.cc/sessions) in the Notte Console, with its recording.

## Troubleshooting

### `notte` commands fail with an authentication error

The machine sent its placeholder to a host the credential is not bound to. Check that `hosts` contains `api.notte.cc`. If you set `NOTTE_API_URL` to another Notte API, add that host to `hosts` too.

### `apk add` or the CLI install hangs

The machine has no outbound network. Turn on `network` in the machine resources, or allow the hosts it needs with `allow_hosts` (`allowHosts` in TypeScript).

### The Notte browser cannot open the machine's app

The app is on a `smolvm` machine, which has no public address, or the server listens on `127.0.0.1`. Run the machine on smol cloud, publish the port, and bind the server to `0.0.0.0`.
