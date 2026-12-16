---
title: Evervault
description: Use Evervault Browser Tokens as stand-ins in a Notte session, with Evervault's browser proxy swapping in the real values for the hosts you allow.
type: guide
reviewed: 2026-12-08
readFirst:
  - secret-proxies
related:
  - secret-proxies
  - logins/credentials
  - stealth/proxy-gateway
---

[Evervault Browser Tokens](https://docs.evervault.com/browser-tokens) turn encrypted card data and credentials into format-preserving stand-ins for an agent to type. Evervault's browser proxy replaces each token with the real value, only on its way to the hostnames you allow. Use it as a Notte [secret proxy](/docs/secret-proxies).

> [!WARNING]
> Evervault's browser proxy does not mask responses, and Notte does not change them either. If a listed site sends a real value back, for example an endpoint that echoes the card number, the real value reaches the browser, and from there the agent, screenshots, recordings and network logs. Only list hosts that do not return the values you swap.

## Before you begin

- Put your Notte API key in `NOTTE_API_KEY`, and install the SDK (`pip install notte-sdk` or `npm install notte-sdk`). The Python example also uses `httpx`; the TypeScript example uses the built-in `fetch`.
- An Evervault app with Browser Tokens, and its app ID and API key, in `EVERVAULT_APP_ID` and `EVERVAULT_API_KEY`.
- The data to fill, encrypted with Evervault, for example with [Card Collection](https://docs.evervault.com/cards/card-collection).
- The hostnames that receive the data: the payment provider or iframe host, not only the merchant's site, or for a login, the host the login form posts to. They must be HTTPS hosts: Evervault's browser proxy only handles `CONNECT` tunnels, so it rejects plain-HTTP requests even with a valid token.

## Map Evervault's values to the secret entry

Each `POST /browser-tokens` call to Evervault returns the stand-ins (`data[].value`) and a `proxyConfiguration` for Evervault's browser proxy. Fill the `secret` entry from it:

| Secret entry field | Value |
| - | - |
| `server` | `https://` + `proxyConfiguration.hostname` + `:` + `proxyConfiguration.port`, for example `https://us-va.browser.relay.evervault.app:443` (US) or `https://eu-ie.browser.relay.evervault.app:443` (EU) |
| `username` | `proxyConfiguration.username`: your Evervault app ID (`app_...`). It does not change, so you can save it. |
| `password` | `proxyConfiguration.password`: a short-lived token issued with each batch of tokens. Send it with each session. |
| `ca_certificate` | Evervault's root CA certificate (`CN=relay.evervault.com`), the single PEM certificate at [ca.evervault.com](https://ca.evervault.com). The session's `secret_proxy.ca_sha256` shows its SHA-256 fingerprint. |
| `hosts` | Exactly the `target` values of the tokens' `permissions`. Both use the same rules: exact hostnames or a leading `*.` wildcard. |

Keep `hosts` and `permissions[].target` identical. Notte sends every host in `hosts` to Evervault, but Evervault only swaps tokens for hosts in `permissions`. A host missing from `permissions` is tunneled through without interception and receives the stand-in.

The tokens and the proxy password stop working when the `ttl` expires. Evervault accepts a `ttl` of at most 900 seconds (15 minutes) and answers `400` to a higher value. Create tokens just before the agent fills them, or create a new batch and a new session when they run out.

To [save the configuration in the Console](/docs/secret-proxies#save-the-configuration-in-the-console) with the Evervault preset, save the server, the username (your app ID), the CA certificate and the hosts, and send only `password` with each session.

## Fill a card through Evervault

This program fills a card number and CVV on `api.stripe.com`. Evervault's egress goes through the session's exit, so the site sees one IP (see [Share the exit IP](#share-the-exit-ip)).

```python tab=Python file=evervault_flow.py
import os

import httpx
from notte_sdk import NotteClient
from notte_sdk.types import NotteProxy, ProxyGeolocationCountry, ProxySettings, SecretProxy

STICKY_SESSION = "checkout-4821"

# 1. Mint a Notte gateway credential pinned to one residential exit
gateway = httpx.post(
    "https://api.notte.cc/proxies/gateway/credentials",
    headers={"Authorization": f"Bearer {os.environ['NOTTE_API_KEY']}"},
    json={"country": "us", "sticky_session": STICKY_SESSION},
).json()

# 2. Create Browser Tokens; Evervault's egress goes through Notte's gateway
tokens = httpx.post(
    "https://api.evervault.com/browser-tokens",
    auth=(os.environ["EVERVAULT_APP_ID"], os.environ["EVERVAULT_API_KEY"]),
    json={
        "data": [
            {"category": "card.number", "value": "ev:encrypted:...", "id": "card-number"},
            {"category": "card.cvv", "value": "ev:encrypted:...", "id": "card-cvv"},
        ],
        "permissions": [{"action": "decrypt", "target": "api.stripe.com"}],
        "ttl": 900,
        "proxySettings": {
            "type": "custom",
            "scheme": "https",
            "hostname": "proxy.notte.cc",
            "port": 443,
            "username": gateway["username"],
            "password": gateway["password"],
        },
    },
).json()
relay = tokens["proxyConfiguration"]

# 3. Start the session: same sticky_session and country, Evervault's relay for the listed host
proxies: list[ProxySettings] = [
    NotteProxy(country=ProxyGeolocationCountry.UNITED_STATES, sticky_session=STICKY_SESSION),
    SecretProxy(
        server=f"https://{relay['hostname']}:{relay['port']}",
        username=relay["username"],
        password=relay["password"],
        ca_certificate=httpx.get("https://ca.evervault.com").text,
        hosts=["api.stripe.com"],
    ),
]

client = NotteClient()
with client.Session(proxies=proxies) as session:
    # 4. The stand-in values the agent types
    stand_ins = {item["id"]: item["value"] for item in tokens["data"]}
    print(session.session_id, stand_ins)
```

```typescript tab=TypeScript file=evervault_flow.ts
import { NotteClient, type NotteProxy, type SecretProxy } from "notte-sdk";

const STICKY_SESSION = "checkout-4821";

// 1. Mint a Notte gateway credential pinned to one residential exit
const gateway = (await (
  await fetch("https://api.notte.cc/proxies/gateway/credentials", {
    method: "POST",
    headers: { Authorization: `Bearer ${process.env.NOTTE_API_KEY}`, "Content-Type": "application/json" },
    body: JSON.stringify({ country: "us", sticky_session: STICKY_SESSION }),
  })
).json()) as { username: string; password: string };

// 2. Create Browser Tokens; Evervault's egress goes through Notte's gateway
const evervaultAuth = Buffer.from(`${process.env.EVERVAULT_APP_ID}:${process.env.EVERVAULT_API_KEY}`).toString("base64");
const tokens = (await (
  await fetch("https://api.evervault.com/browser-tokens", {
    method: "POST",
    headers: { Authorization: `Basic ${evervaultAuth}`, "Content-Type": "application/json" },
    body: JSON.stringify({
      data: [
        { category: "card.number", value: "ev:encrypted:...", id: "card-number" },
        { category: "card.cvv", value: "ev:encrypted:...", id: "card-cvv" },
      ],
      permissions: [{ action: "decrypt", target: "api.stripe.com" }],
      ttl: 900,
      proxySettings: {
        type: "custom",
        scheme: "https",
        hostname: "proxy.notte.cc",
        port: 443,
        username: gateway.username,
        password: gateway.password,
      },
    }),
  })
).json()) as {
  data: { id: string; value: string }[];
  proxyConfiguration: { hostname: string; port: number; username: string; password: string };
};
const relay = tokens.proxyConfiguration;

// 3. Start the session: same sticky_session and country, Evervault's relay for the listed host.
// sticky_session is not in the published NotteProxy type yet.
const exit: NotteProxy & { sticky_session: string } = {
  type: "notte",
  country: "us",
  sticky_session: STICKY_SESSION,
};
const secret: SecretProxy = {
  type: "secret",
  server: `https://${relay.hostname}:${relay.port}`,
  username: relay.username,
  password: relay.password,
  ca_certificate: await (await fetch("https://ca.evervault.com")).text(),
  hosts: ["api.stripe.com"],
};

const client = new NotteClient();
await client.Session({ proxies: [exit, secret] }).use(async (session) => {
  // 4. The stand-in values the agent types
  const standIns = Object.fromEntries(tokens.data.map((item) => [item.id, item.value]));
  console.log(session.getId(), standIns);
});
```

Give the agent the stand-ins from `data[].value`. Evervault swaps them for the real values only on requests to `api.stripe.com`.

## Share the exit IP

By default, Evervault sends requests to the listed hosts from its own datacenter IPs, so those hosts see a different IP than the rest of the session. To give every host the same IP, send Evervault's outgoing traffic through Notte's [proxy gateway](/docs/stealth/proxy-gateway), as the example above does:

1. Mint a [gateway credential](/docs/secret-proxies#share-the-exit-ip) with a `sticky_session` and a `country`.
2. Pass it in `proxySettings` when you create the tokens:

   | `proxySettings` field | Value |
   | - | - |
   | `type` | `custom` |
   | `scheme` | `https` |
   | `hostname` | `proxy.notte.cc` |
   | `port` | `443` |
   | `username`, `password` | The `username` and `password` of the gateway credential |

3. Start the session with the same `sticky_session` and `country` on its `notte` entry.

Evervault accepts egress credentials of up to 256 characters, and the gateway username grows with your `sticky_session`. Keep `sticky_session` to 32 characters or fewer: a 14-character value gives a username of about 150 characters.

## Fill passwords and other credentials

Browser Tokens are not limited to cards. Evervault's docs list passwords, account credentials, recovery codes, one-time backup codes and API keys among the values they can stand for, with the `credential.password` category for passwords. Create the tokens the same way, and set `permissions[].target` and `hosts` to the host that receives the login request, which is often a separate auth domain. See [What you can swap](/docs/logins/credentials#what-you-can-swap).

- Evervault's docs do not describe computing a value at request time, so a TOTP code that changes every 30 seconds needs a [custom proxy](/docs/logins/credentials#fill-2fa-codes) or a [Notte vault](/docs/logins/credentials#secret-proxy-or-vault).
- Some sites encrypt values in the page before sending them, so the request carries no token to swap. Evervault notes that some payment provider flows need shims, which it manages. Test each site first. See [Values the page encrypts before sending](/docs/logins/credentials#values-the-page-encrypts-before-sending).

## Check that it worked

The program prints the session ID and the stand-ins. The session's `secret_proxy.ca_sha256` matches the fingerprint of Evervault's root CA. After the agent submits the form, the payment provider receives the real card, while the session's [recording](/docs/observability/recordings) shows only stand-ins.

## Troubleshooting

### Requests to the listed hosts fail with `407` or `502`

The Evervault proxy password is wrong or expired, so Evervault refuses the connection. Requests to other hosts keep working. Create a new batch of tokens and start a new session with the new password. See [Secret proxies troubleshooting](/docs/secret-proxies#troubleshooting).

### `400` from Evervault when you create tokens

The `ttl` is over 900 seconds. Set it to 900 or less.

### Evervault refuses the `proxySettings` credential

Evervault accepts egress credentials of up to 256 characters, and a long `sticky_session` makes the gateway username longer. Keep `sticky_session` to 32 characters or fewer.

### The site receives the stand-in

The host is in `hosts` but not in `permissions[].target`, or the request went over plain HTTP. Make the two lists identical and use HTTPS hosts only.

## Learn more

- [Evervault Browser Tokens](https://docs.evervault.com/browser-tokens)
