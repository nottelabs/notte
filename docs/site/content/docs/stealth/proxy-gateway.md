---
title: Proxy gateway
description: Use Notte's residential proxies from curl, an HTTP client, a scraper or your own proxy, and share an exit IP with a browser session.
type: guide
reviewed: 2026-12-08
readFirst:
  - stealth/proxies
related:
  - stealth/proxies
  - secret-proxies
  - secret-proxies/custom-proxy
---

The proxy gateway at `proxy.notte.cc` gives you Notte's residential proxies outside a browser session. Use it from curl, an HTTP client, a scraper, or a proxy of your own, such as a [secret proxy](/docs/secret-proxies) that must exit from the same IP as your session. You mint a short-lived credential with your API key and use it as a standard proxy URL. Browser sessions do not need the gateway: their [built-in proxies](/docs/stealth/proxies) are on by default.

## Before you begin

Put your API key in `NOTTE_API_KEY`. The SDKs have no method for the gateway, so you call it over HTTP. The Python example uses `httpx` (`pip install httpx`), and the Node.js example needs Node.js 24.5 or later.

## Mint a credential

Call `POST /proxies/gateway/credentials` with your API key.

```bash
curl -X POST https://api.notte.cc/proxies/gateway/credentials \
  -H "Authorization: Bearer $NOTTE_API_KEY" \
  -H "Content-Type: application/json" \
  -d '{"country": "us", "sticky_session": "checkout-4821"}'
```

All body fields are optional. Any other field is rejected.

| Field | Description |
| - | - |
| `country` | Two-letter country code, such as `us`. Without `country` or `city`, traffic exits in the US. |
| `city` | City ID, such as `new.york`. Takes precedence over `country`. An unsupported city returns `400` with examples of supported ones. |
| `sticky_session` | 1 to 64 letters, digits or hyphens. Pins every connection made with the credential to one residential exit while that exit stays online. See [Share an exit IP with a session](#share-an-exit-ip-with-a-session). |

The response:

```json
{
  "username": "country-us_sticky-checkout-4821.eyJlIjoi...",
  "password": "kq3V...",
  "expires_at": "2026-11-03T21:00:00Z",
  "proxy_url_tls": "https://country-us_sticky-checkout-4821.eyJlIjoi...:kq3V...@proxy.notte.cc:443",
  "proxy_url_plain": "http://country-us_sticky-checkout-4821.eyJlIjoi...:kq3V...@proxy.notte.cc:3128"
}
```

| Field | Description |
| - | - |
| `proxy_url_tls` | `https://user:pass@proxy.notte.cc:443`. Your client connects to the gateway over TLS. Use it when your client supports HTTPS proxies. |
| `proxy_url_plain` | `http://user:pass@proxy.notte.cc:3128`, for clients that only support HTTP proxies. The credential then travels unencrypted to the gateway, even for `https://` sites, and anyone on the network path can reuse it until it expires. Prefer `proxy_url_tls`. |
| `username`, `password` | The same credential, for clients that take them separately. |
| `expires_at` | When the credential stops working. |

A credential is valid for your plan's maximum session duration, up to 24 hours. You cannot choose another lifetime. Reuse one credential for every request until it expires, and mint a new one before `expires_at`. An expired credential gets `407`.

## Send requests through the gateway

Both proxy URLs work for `https://` sites, through a `CONNECT` tunnel, and for plain `http://` URLs.

```python tab=Python file=gateway.py
import os

import httpx

credential = (
    httpx.post(
        "https://api.notte.cc/proxies/gateway/credentials",
        headers={"Authorization": f"Bearer {os.environ['NOTTE_API_KEY']}"},
        json={"country": "us"},
    )
    .raise_for_status()
    .json()
)

# Every request made with this client exits from a residential IP in the US
with httpx.Client(proxy=credential["proxy_url_tls"]) as http:
    print(http.get("https://api.ipify.org").text)
```

```typescript tab=TypeScript file=gateway.ts
import https from "node:https";

const response = await fetch("https://api.notte.cc/proxies/gateway/credentials", {
  method: "POST",
  headers: {
    Authorization: `Bearer ${process.env.NOTTE_API_KEY}`,
    "Content-Type": "application/json",
  },
  body: JSON.stringify({ country: "us" }),
});
if (!response.ok) throw new Error(`Minting failed: HTTP ${response.status}`);
const credential = (await response.json()) as { proxy_url_tls: string };

// Requests made with this agent exit from a residential IP in the US (Node.js 24.5+)
const agent = new https.Agent({ proxyEnv: { HTTPS_PROXY: credential.proxy_url_tls } });
https.get("https://api.ipify.org", { agent }, (res) => {
  res.setEncoding("utf8");
  res.on("data", (chunk: string) => process.stdout.write(chunk));
});
```

```bash tab=cURL
# Mint a credential, then send a request through it
PROXY_URL=$(curl -sf -X POST https://api.notte.cc/proxies/gateway/credentials \
  -H "Authorization: Bearer $NOTTE_API_KEY" \
  -H "Content-Type: application/json" \
  -d '{"country": "us"}' | jq -er '.proxy_url_tls') || {
  echo "could not mint a gateway credential" >&2
  exit 1
}

curl --proxy "$PROXY_URL" https://api.ipify.org
```

In Node.js, the `proxyEnv` agent option applies to `https.request` and `https.get`, not to `fetch`.

## Share an exit IP with a session

Mint the credential with a `sticky_session`. Then start a browser session whose `notte` proxy has the same `sticky_session`, and the same `country` or `city`. Connections made with the credential and the session's own traffic then exit from the same IP. [Share the exit IP](/docs/secret-proxies#share-the-exit-ip) shows the full setup with a secret proxy.

A session's built-in proxy is already pinned to one exit for the whole session, without `sticky_session`, while that exit stays online. Set `sticky_session` on a session only when several sessions or gateway requests must share an exit.

A sticky exit is a residential IP, so it does not last forever. It holds while the device behind it stays online and can change without notice. New connections with the same `sticky_session` then share a new IP, and a connection still open on the old one can fail and must be retried. Plan for the IP to change during a long task.

## Use your API key directly

For quick tests and your own scripts, the gateway also accepts your API key as the proxy password, so you can skip minting:

```
https://<username>:<NOTTE_API_KEY>@proxy.notte.cc:443
```

```bash
# Your API key is the password, the username picks the exit.
# The proxy URL goes in an environment variable, not on the command line,
# so the key does not show in the process list.
https_proxy="https://country-gb_sticky-checkout-42:$NOTTE_API_KEY@proxy.notte.cc:443" \
  curl --noproxy "" https://api.ipify.org
```

The username picks the exit. Use `notte` on its own, or join options with `_`, such as `country-gb_sticky-checkout-42`.

| Option | Description |
| - | - |
| `notte` | No targeting: traffic exits in the US. Cannot be combined with other options. |
| `country-<code>` | Two-letter country code, such as `country-gb`. |
| `city-<city id>` | City ID, such as `city-new.york`. Takes precedence over `country-`. |
| `sticky-<id>` | 1 to 64 letters, digits or hyphens. Pins every connection that uses the same username to one exit IP while that exit stays online. Works on its own or with `country-` or `city-`. |

As with a minted credential, a browser session whose `notte` proxy has the same `sticky_session`, and the same `country` or `city`, exits from the same IP.

The API key only works over TLS on port 443, so your client must support HTTPS proxies. Your API key gives full access to your workspace and does not expire. For a proxy you run in production, such as a secret proxy, use a minted credential: it only works for proxy traffic, and it expires.

## Check that it worked

The requests above to [api.ipify.org](https://api.ipify.org) print a residential IP address, not your own machine's.

## Billing

Gateway traffic is billed as built-in proxy bandwidth, at the [built-in proxy rate](/docs/stealth/proxies#proxy-billing), to the workspace of the API key that minted the credential, or of the API key used as the password.

## Troubleshooting

### `407`

The credential is missing, invalid or expired, or the API key is invalid. Mint a new credential. If the response has `X-Notte-Proxy-Error: api_key_requires_tls`, you sent the API key on port 3128: use `https://` on port 443.

### `400` with `X-Notte-Proxy-Error: invalid_username`

The username has an unknown option, country or city. Check it against the options table. When minting, an unsupported `city` also returns `400`, with examples of supported ones.

### `402`

The workspace has no remaining balance, or its plan's proxy spend limit is reached.

### `403`

The target is a private, loopback or link-local address. The gateway only reaches public sites.

### `429`

You minted too many credentials, or opened too many connections at once or too quickly. Retry with backoff, and reuse one credential until it expires.

### `503` from the mint endpoint

Credentials or city targeting are temporarily unavailable. Retry, or mint without `city`.

### A connection fails in the middle of a long task

The sticky exit went offline and the IP changed. Retry the request: new connections with the same `sticky_session` share the new IP.
