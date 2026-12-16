---
title: Proxies
description: Route a session through Notte's residential proxies, pick an exit country, bring your own proxy, or reach private services through Tailscale.
type: guide
reviewed: 2026-12-08
readFirst:
  - sessions/configuration
related:
  - stealth/captcha-solving
  - stealth/proxy-gateway
  - secret-proxies
  - sessions/configuration
---

A proxy changes the IP address that websites see. Sessions use a US residential proxy unless your workspace or session specifies a different default. Pick a country when a site shows different content by location, use your own proxy when you already pay for one, or route the session through your Tailscale tailnet to reach private services.

A session uses one proxy as its exit. Two other tools build on this: a [secret proxy](/docs/secret-proxies) sits next to the exit and carries only the hosts you list, so secrets stay out of the browser, and the [proxy gateway](/docs/stealth/proxy-gateway) lets your own HTTP client or scraper use Notte's residential proxies outside a session.

Proxies are one part of Notte's [stealth](/docs/stealth) defaults. Every session also gets a coherent browser fingerprint whose timezone, locale and geolocation follow the proxy's exit IP, and [CAPTCHA solving](/docs/stealth/captcha-solving) is on by default.

## Before you begin

Put your Notte API key in the `NOTTE_API_KEY` environment variable, then install the SDK.

```bash tab=Python
pip install notte-sdk
```

```bash tab=TypeScript
npm install notte-sdk
```

You set proxies when you start the session. You cannot change them on a running session.

## Use Notte's proxies

Built-in proxies are on by default (`proxies=True`), so a plain session already uses one. This program sets the option explicitly, opens a page and prints whether a proxy was applied.

```python tab=Python file=default_proxy.py
from notte_sdk import NotteClient

client = NotteClient()

with client.Session(proxies=True) as session:
    session.execute(type="goto", url="https://www.notte.cc/")
    print(session.status().proxies)  # True
```

```typescript tab=TypeScript file=default_proxy.ts
import { NotteClient } from "notte-sdk";

const client = new NotteClient();

await client.Session({ proxies: true }).use(async (session) => {
  await session.execute({ type: "goto", url: "https://www.notte.cc/" });
  const status = await session.status();
  console.log(status.proxies); // true
});
```

Set `proxies=False` to start a session without a proxy.

## Reuse an IP address

| Level | IP persistence |
| --- | --- |
| **Rotating** (default on the residential pool) | The IP can change between sessions. |
| **Sticky** | Sessions share the same IP until the device disconnects or the provider rotates it. |
| **Dedicated** | The IP stays fixed as long as it's assigned to your workspace. |

For rotating IPs, leave `sticky_session` unset. For a sticky IP, choose a key like `account-42` (1–64 letters, digits or hyphens) and reuse it with the same location. For a dedicated IP, use its proxy `id` alone.

You can [save the proxy on a profile](/docs/logins/profiles#reuse-a-proxy) or [share a sticky session with the proxy gateway](/docs/stealth/proxy-gateway#share-an-exit-ip-with-a-session).

## Exit from a country

Pass a two-letter country code. The fingerprint's timezone and locale follow the country.

```python tab=Python file=country_proxy.py
from notte_sdk import NotteClient
from notte_sdk.types import NotteProxy, ProxySettings

client = NotteClient()

# Shorthand: a country code
with client.Session(proxies="fr") as session:
    session.execute(type="goto", url="https://www.notte.cc/")

# Same thing, explicit form
proxies: list[ProxySettings] = [NotteProxy.from_country("fr")]
with client.Session(proxies=proxies) as session:
    session.execute(type="goto", url="https://www.notte.cc/")
```

```typescript tab=TypeScript file=country_proxy.ts
import { NotteClient, type NotteProxy } from "notte-sdk";

const client = new NotteClient();

const proxies: NotteProxy[] = [{ type: "notte", country: "fr" }];
await client.Session({ proxies }).use(async (session) => {
  await session.execute({ type: "goto", url: "https://www.notte.cc/" });
});
```

## Bring your own proxy

Pass an external proxy with its `server` URL and credentials. The URL starts with `http://`, `https://` or `socks5://`. With `browser_type="chrome-nitro"`, only HTTP and HTTPS work.

```python tab=Python file=custom_proxy.py
from notte_sdk import NotteClient
from notte_sdk.types import ExternalProxy, ProxySettings

client = NotteClient()

proxies: list[ProxySettings] = [
    ExternalProxy(
        server="http://proxy.example.com:8080",
        username="your-username",
        password="your-password",
    )
]

with client.Session(proxies=proxies) as session:
    session.execute(type="goto", url="https://www.notte.cc/")
```

```typescript tab=TypeScript file=custom_proxy.ts
import { NotteClient } from "notte-sdk";

const client = new NotteClient();

const session = client.Session({
  proxies: [
    {
      type: "external",
      server: "http://proxy.example.com:8080",
      username: "your-username",
      password: "your-password",
    },
  ],
});

await session.use(async (s) => {
  await s.execute({ type: "goto", url: "https://www.notte.cc/" });
});
```

The proxy must be reachable from the internet, and its credentials must be right before you start the session. Not every proxy provider works.

## Reach private services through Tailscale

A session can join your [Tailscale](https://tailscale.com) tailnet and open internal dashboards, staging environments and MagicDNS hosts without exposing them to the internet.

1. In your tailnet policy file, add `tag:notte` to `tagOwners`.
2. Under **Settings → Trust credentials**, create an OAuth client with write access to `auth_keys`, tagged with `tag:notte` only. Any other tag on the client makes sessions fail to join.
3. In **Access controls**, give `tag:notte` access to what the session needs.
4. In the Notte Console, open [Settings → Integrations](https://console.notte.cc/settings/integrations) and add the client ID and secret. Notte checks them with Tailscale before saving and stores the secret encrypted. Each workspace has one Tailscale connection, and only workspace admins can add or remove it.

Sessions in the workspace then use the tailnet with no credentials in your code.

```python tab=Python file=tailnet_proxy.py
from notte_sdk import NotteClient
from notte_sdk.types import ProxySettings, TailnetProxy

client = NotteClient()

proxies: list[ProxySettings] = [TailnetProxy()]
with client.Session(proxies=proxies) as session:
    session.execute(type="goto", url="https://grafana.your-tailnet.ts.net/")
```

```typescript tab=TypeScript file=tailnet_proxy.ts
import { NotteClient } from "notte-sdk";

const client = new NotteClient();

await client.Session({ proxies: [{ type: "tailnet" }] }).use(async (session) => {
  await session.execute({ type: "goto", url: "https://grafana.your-tailnet.ts.net/" });
});
```

You can also pass the credentials in code, which works without a Console connection. Values passed in code take precedence over the Console connection.

```python file=tailnet_proxy_oauth.py
from notte_sdk import NotteClient
from notte_sdk.types import ProxySettings, TailnetProxy

client = NotteClient()

proxies: list[ProxySettings] = [
    TailnetProxy(
        oauth_client_id="your-tailscale-oauth-client-id",
        oauth_client_secret="your-tailscale-oauth-client-secret",
    )
]
with client.Session(proxies=proxies) as session:
    session.execute(type="goto", url="https://grafana.your-tailnet.ts.net/")
```

Once the session runs, it can open any hostname reachable on your tailnet, such as a MagicDNS name.

### Send public traffic through an exit node

By default, only tailnet addresses go through the tailnet, and public sites are reached from Notte's network. Set `exit_node` to send the session's public traffic out through one of your own devices, so sites see that device's IP address, for example `TailnetProxy(exit_node="my-laptop")`. It works with both ways of passing credentials.

- Name the device by hostname, MagicDNS name, Tailscale IP or stable node ID. If the name matches more than one device, the session fails to start.
- The device must be [advertised and approved as an exit node](https://tailscale.com/kb/1103/exit-nodes), and your policy must let `tag:notte` reach `autogroup:internet`.
- If the device is offline or cannot be used as an exit node, the session fails to start instead of falling back to Notte's network. A running session does not switch to another exit node if its exit goes offline.

For a **fixed egress IP**, for example when a site allowlists your IP, run an exit node on a machine with a fixed public IP and point `exit_node` at it.

For **one exit node per user**, so each of your users' sessions leaves from that user's own connection, each user runs Tailscale on their computer or phone with "Run as exit node" turned on, and the device carries an exit tag that your policy lets `tag:notte` use. Store each device's stable node ID (for example `nAbCd1EfGh11CNTRL`, the `nodeId` in the Tailscale API) and pass it as `exit_node` when you start that user's session. Unlike a hostname, it does not change when the device is renamed and never matches two devices.

Each running session is one ephemeral device in your tailnet. Check that your Tailscale plan's device limit covers your exit devices plus the sessions you run at once. [nottelabs/notte-tailscale](https://github.com/nottelabs/notte-tailscale) has a policy template, a Terraform module and a Docker exit node image, for per-user exits and for a fixed-IP server exit.

A Tailscale proxy cannot be combined with a [secret proxy](/docs/secret-proxies).

## Check that it worked

Open [api.ipify.org](https://api.ipify.org) in the session and print the page. You see the proxy's IP address, not your own machine's.

```python tab=Python
with client.Session(proxies="de") as session:
    session.execute(type="goto", url="https://api.ipify.org")
    print(session.scrape())
```

```typescript tab=TypeScript
await client.Session({ proxies: [{ type: "notte", country: "de" }] }).use(async (session) => {
  await session.execute({ type: "goto", url: "https://api.ipify.org" });
  console.log(await session.scrape());
});
```

The session's status also tells you what happened: `proxies` is `true` when a proxy was applied, and `started_without_proxy` is `true` when no managed proxy was available and the session started on Notte's own IP addresses. Check `warnings` for codes such as `PROXY_UNAVAILABLE_NO_PROXY_FALLBACK`.

## Proxy billing

Proxy bandwidth is billed on every session that uses a proxy, built-in or your own (`type: "external"`). Sessions without a proxy are not billed for bandwidth. Bandwidth is everything that passes through the proxy: page content, downloads and media, HTTP headers, authentication data and encryption overhead. It is counted as request plus response bytes, rounded up to the next MB per session.

| Proxy | Rate |
| - | - |
| Notte proxies | $10 per GB |
| Your own proxy (Startup plan) | $0.20 per GB, on top of your provider's price |

For your own proxy, the full bandwidth is first recorded as a **Proxy** charge at $10 per GB. When the session closes, a **BYO Proxy Credit** refunds all but $0.20 per GB of it on the Startup plan. The credit is final, and both lines appear in your usage and billing view. Enterprise plans can have custom terms: see [pricing](https://www.notte.cc/pricing) or [contact us](https://cal.com/team/notte/demo).

## Troubleshooting

### `ERR_TUNNEL_CONNECTION_FAILED`

The proxy had a temporary failure, or the site is not supported by Notte's proxies. Try again in a new session. If it keeps happening on one site, email [support@notte.cc](mailto:support@notte.cc).

### The session starts but the IP is Notte's own

No managed proxy was available, so the session started without one. `started_without_proxy` is `true` and `warnings` has `PROXY_UNAVAILABLE_NO_PROXY_FALLBACK`. Start a new session, or pick a different country.

### A Tailscale session does not start

The OAuth client carries a tag other than `tag:notte`, the `exit_node` is offline or not approved, or its name matches more than one device. Fix the client's tags, or pass the exit node's stable node ID.

### A custom proxy does not connect

The server is not reachable from the internet, the credentials are wrong, or the scheme is not supported for the browser type. Test the proxy from another machine, and use `http://` or `https://` with `chrome-nitro`.
