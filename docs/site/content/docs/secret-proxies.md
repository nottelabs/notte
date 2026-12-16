---
title: Secret proxies
description: Let an agent fill card numbers, passwords, 2FA codes and API keys with stand-in values, while your own proxy swaps in the real values on the way to the site.
type: guide
reviewed: 2026-12-08
readFirst:
  - stealth/proxies
related:
  - logins/credentials
  - secret-proxies/evervault
  - secret-proxies/vgs
  - secret-proxies/custom-proxy
---

A secret proxy lets an agent fill card numbers, passwords and other secrets on a site while Notte only handles stand-in values. Your tokenization provider ([Evervault](/docs/secret-proxies/evervault) or [VGS](/docs/secret-proxies/vgs)) or your own proxy (such as the open-source [browser-secret-proxy](/docs/secret-proxies/custom-proxy#use-browser-secret-proxy)) gives you the stand-ins. The agent types them. Traffic to the hosts you list goes through your secret proxy, which replaces each stand-in with the real value on its way to the site. Every other host stays on the session's normal proxy.

It works for any value your proxy can read in the page's requests: card numbers, usernames and passwords, 2FA codes, API keys and tokens. A value the page encrypts before sending cannot be swapped. [Passwords, 2FA codes and API keys](/docs/logins/credentials) covers the non-card cases and compares secret proxies with [vaults](/docs/logins/vaults).

How it works:

1. Your provider creates stand-ins, for example a Luhn-valid card number that keeps the card's brand, or a token that stands for a password.
2. You start a session with a `secret` entry in `proxies`. For this session, the browser trusts your proxy's CA for the hosts you list, and only for those.
3. The agent fills the stand-ins. The page, the agent, screenshots, recordings and network logs contain stand-ins.
4. Requests to the listed hosts go to your secret proxy. For HTTPS sites they go through a tunnel, so Notte only carries encrypted bytes.
5. Your secret proxy decrypts the request, swaps each stand-in for the real value, and sends the request to the site over its own TLS connection.

> [!WARNING]
> Notte does not change responses. If a listed site sends a real value back, for example a page that shows the full card number or an endpoint that echoes the request, that value reaches the browser, and from there the agent, screenshots, recordings and network logs. Configure your secret proxy to replace real values with stand-ins in responses from the listed hosts. Each provider page covers the setting.

## Before you begin

Put your API key in `NOTTE_API_KEY`, and install the SDK:

```bash tab=Python
pip install notte-sdk
```

```bash tab=TypeScript
npm install notte-sdk
```

You also need a secret proxy: [Evervault](/docs/secret-proxies/evervault), [VGS](/docs/secret-proxies/vgs) or a [custom proxy](/docs/secret-proxies/custom-proxy), with its address, credentials and CA certificate.

## Start a session with a secret proxy

Add a `secret` entry to `proxies`, next to the entry that sets the session's exit.

```python tab=Python file=start_session.py
from pathlib import Path

from notte_sdk import NotteClient
from notte_sdk.types import NotteProxy, ProxySettings, SecretProxy

client = NotteClient()

proxies: list[ProxySettings] = [
    # The session's exit for every host you do not list
    NotteProxy.from_country("us"),
    # Your secret proxy, for the listed hosts only
    SecretProxy(
        server="https://secret-proxy.example.com:443",
        username="YOUR_PROXY_USERNAME",
        password="YOUR_PROXY_PASSWORD",
        ca_certificate=Path("your-ca.pem").read_text(),
        hosts=["api.stripe.com", "*.adyen.com"],
    ),
]

with client.Session(proxies=proxies) as session:
    # Server, hosts and CA fingerprints; never the credentials or the certificate
    assert session.response is not None
    summary = session.response.secret_proxy
    if summary is not None:
        print(summary.server, summary.hosts, summary.ca_sha256)
```

```typescript tab=TypeScript file=start_session.ts
import { readFileSync } from "node:fs";
import { NotteClient, type NotteProxy, type SecretProxy } from "notte-sdk";

const client = new NotteClient();

// The session's exit for every host you do not list
const exit: NotteProxy = { type: "notte", country: "us" };

// Your secret proxy, for the listed hosts only
const secret: SecretProxy = {
  type: "secret",
  server: "https://secret-proxy.example.com:443",
  username: "YOUR_PROXY_USERNAME",
  password: "YOUR_PROXY_PASSWORD",
  ca_certificate: readFileSync("your-ca.pem", "utf8"),
  hosts: ["api.stripe.com", "*.adyen.com"],
};

await client.Session({ proxies: [exit, secret] }).use(async (session) => {
  // Server, hosts and CA fingerprints; never the credentials or the certificate
  const summary = session.getResponse()?.secret_proxy;
  if (summary) {
    console.log(summary.server, summary.hosts, summary.ca_sha256);
  }
});
```

| Field | Required | Description |
| - | - | - |
| `server` | Yes, unless the workspace has a [saved configuration](#save-the-configuration-in-the-console) | Your secret proxy, as `http://host:port` or `https://host:port`. It must be a public address: private and loopback IPs, `localhost` and internal names (such as `.local` or `.internal`) are rejected. Put credentials in `username` and `password`, not in the URL. |
| `username`, `password` | No | Basic auth credentials for your secret proxy. Notte never stores or returns them. |
| `ca_certificate` | No, but needed when your proxy decrypts HTTPS | One or more PEM certificates, 16 KB at most. Each must be a CA certificate (`basicConstraints CA:TRUE`) that has not expired. Notte uses it to verify your proxy's own TLS certificate, and the browser trusts it for the certificates your proxy presents for `hosts`. |
| `hosts` | Yes, with `server` | The hosts to send through your secret proxy: exact hostnames, a leading `*.` wildcard, or a [host preset](#use-the-payment-provider-preset) such as `@payments`. `*.example.com` matches `pay.example.com` and deeper subdomains, but not `example.com`. Wildcards on a top-level domain (`*.com`), schemes, paths and ports are rejected. The API reference also allows `*` on its own to route every host, leaving your proxy to decide where to swap; it replaces any other entry. |

Send only the CA certificate. A `ca_certificate` that contains a `PRIVATE KEY` block is rejected. If that happens, rotate the key: it has left your systems.

Rules:

- A session can have at most one `secret` entry.
- The other entry, if any, is the session's exit for every host you do not list: a [built-in or custom proxy](/docs/stealth/proxies), or none for a direct connection.
- A secret proxy cannot be combined with a [Tailscale proxy](/docs/stealth/proxies#reach-private-services-through-tailscale).

The session response has a `secret_proxy` summary (`SecretProxySummary`) with the server, the hosts and the SHA-256 fingerprint of each trusted CA certificate. It never contains the username, the password or the certificate. Read it from `session.response.secret_proxy` in Python or `session.getResponse()?.secret_proxy` in TypeScript.

## Use the payment provider preset

Instead of listing payment provider hosts yourself, add `@payments` to `hosts`, next to your own: `hosts=["@payments", "pay.merchant.example"]`.

`@payments` stands for the hosts that common payment providers' card fields send card data to, a list Notte keeps up to date. It currently covers Stripe, Braintree and Worldpay. Providers that encrypt card data in the page before sending it, such as Adyen, are not in the list: a secret proxy only ever sees encrypted values there, so it has no stand-in to replace.

- A session expands `@payments` when it starts. Its routing, the hosts its CA is trusted for and its `secret_proxy` summary name the expanded hosts, and a running session keeps them.
- A [saved configuration](#save-the-configuration-in-the-console) keeps `@payments`, so new sessions follow the list as it changes. In the Console, it is the **Common payment providers** checkbox.
- Your secret proxy must decrypt the same hosts. List them with `GET /secret-proxy/host-presets`. Each preset has its `hosts`, a `version` that changes whenever they do, and per host the provider and how Notte knows it receives card data.

```bash
curl https://api.notte.cc/secret-proxy/host-presets \
  -H "Authorization: Bearer $NOTTE_API_KEY"
```

An unknown preset is rejected like any other invalid host.

## Save the configuration in the Console

Instead of sending the configuration with every session, a workspace can save one secret proxy under [Settings → Integrations](https://console.notte.cc/settings/integrations) in the Notte Console. The card has presets for VGS, Evervault and a custom proxy, and a **Test connection** button that checks that:

1. the server resolves to a public address,
2. Notte can connect to it,
3. it accepts the credentials, and
4. with a CA certificate, it presents a certificate from that CA for the first exact host in `hosts`.

Only workspace owners and admins can save, change, delete or test the configuration. Notte stores the credentials and certificate encrypted. Each change is recorded in the workspace's audit log and emailed to its owners and admins.

A `secret` entry without `server` uses the saved configuration. Any field you send replaces the saved value for that session only, which is useful for a password that changes per session. A field sent as `null` keeps its saved value.

```python tab=Python file=workspace_session.py
from notte_sdk import NotteClient
from notte_sdk.types import NotteProxy, ProxySettings, SecretProxy

client = NotteClient()

# Use the workspace's saved secret proxy as it is
saved: list[ProxySettings] = [NotteProxy(), SecretProxy()]
with client.Session(proxies=saved) as session:
    print(session.session_id)

# Use the saved secret proxy with a different password for this session
override: list[ProxySettings] = [NotteProxy(), SecretProxy(password="SESSION_PASSWORD")]
with client.Session(proxies=override) as session:
    print(session.session_id)
```

```typescript tab=TypeScript file=workspace_session.ts
import { NotteClient, type SecretProxy } from "notte-sdk";

const client = new NotteClient();

// An entry without `server` uses the workspace's saved secret proxy.
// The published types still require `server` and `hosts`, hence the cast.
const saved = { type: "secret" } as SecretProxy;
await client.Session({ proxies: [{ type: "notte" }, saved] }).use(async (session) => {
  console.log(session.getId());
});

// Use the saved secret proxy with a different password for this session
const override = { type: "secret", password: "SESSION_PASSWORD" } as SecretProxy;
await client.Session({ proxies: [{ type: "notte" }, override] }).use(async (session) => {
  console.log(session.getId());
});
```

An entry that sets `server` never reads the saved configuration, so the saved credentials are only ever sent to the saved server.

## Share the exit IP

By default the site sees two IP addresses: the session's exit for most requests, and your secret proxy's egress for the listed hosts. To give both the same IP, send your secret proxy's outgoing traffic through Notte's [proxy gateway](/docs/stealth/proxy-gateway), pinned to the same residential exit as the session.

1. Mint a gateway credential with a `sticky_session` of your choice: 1 to 64 letters, digits or hyphens. The SDKs have no method for this endpoint, so call it over HTTP.

   ```bash
   curl -X POST https://api.notte.cc/proxies/gateway/credentials \
     -H "Authorization: Bearer $NOTTE_API_KEY" \
     -H "Content-Type: application/json" \
     -d '{"country": "us", "sticky_session": "checkout-4821"}'
   ```

   ```json
   {
     "username": "country-us_sticky-checkout-4821.eyJlIjoi...",
     "password": "kq3V...",
     "expires_at": "2026-11-03T21:00:00Z",
     "proxy_url_tls": "https://country-us_sticky-checkout-4821.eyJlIjoi...:kq3V...@proxy.notte.cc:443",
     "proxy_url_plain": "http://country-us_sticky-checkout-4821.eyJlIjoi...:kq3V...@proxy.notte.cc:3128"
   }
   ```

2. Configure your secret proxy to send its outgoing connections through `proxy.notte.cc` with that credential: `proxy_url_tls` for a proxy that can use TLS to its upstream, or `proxy_url_plain` for one that cannot.

3. Start the session with the same `sticky_session`, and the same `country` or `city`, on its `notte` entry:

```python tab=Python file=shared_exit_session.py
from pathlib import Path

from notte_sdk import NotteClient
from notte_sdk.types import NotteProxy, ProxyGeolocationCountry, ProxySettings, SecretProxy

client = NotteClient()

proxies: list[ProxySettings] = [
    # Same sticky_session and country as the gateway credential
    NotteProxy(country=ProxyGeolocationCountry.UNITED_STATES, sticky_session="checkout-4821"),
    SecretProxy(
        server="https://secret-proxy.example.com:443",
        username="YOUR_PROXY_USERNAME",
        password="YOUR_PROXY_PASSWORD",
        ca_certificate=Path("your-ca.pem").read_text(),
        hosts=["api.stripe.com"],
    ),
]

with client.Session(proxies=proxies) as session:
    print(session.session_id)
```

```typescript tab=TypeScript file=shared_exit_session.ts
import { readFileSync } from "node:fs";
import { NotteClient, type NotteProxy, type SecretProxy } from "notte-sdk";

const client = new NotteClient();

// Same sticky_session and country as the gateway credential.
// sticky_session is not in the published NotteProxy type yet.
const exit: NotteProxy & { sticky_session: string } = {
  type: "notte",
  country: "us",
  sticky_session: "checkout-4821",
};

const secret: SecretProxy = {
  type: "secret",
  server: "https://secret-proxy.example.com:443",
  username: "YOUR_PROXY_USERNAME",
  password: "YOUR_PROXY_PASSWORD",
  ca_certificate: readFileSync("your-ca.pem", "utf8"),
  hosts: ["api.stripe.com"],
};

await client.Session({ proxies: [exit, secret] }).use(async (session) => {
  console.log(session.getId());
});
```

Connections made with the credential and the session's own traffic then exit from the same IP. The credential is valid for your plan's maximum session duration, but the shared IP holds only while its residential device stays online and can change without notice. New connections from both then share a new IP, and a connection still open on the old one can fail and must be retried.

`sticky_session` works with Notte's default residential pool. It cannot be combined with a static IP proxy or a proxy `id` that uses another pool. Whether your provider can send its traffic through another proxy depends on the provider: see [Evervault](/docs/secret-proxies/evervault#share-the-exit-ip) and [VGS](/docs/secret-proxies/vgs#exit-ip).

## Check that it worked

The session prints its `secret_proxy` summary with your server, the expanded hosts and the CA fingerprint. Then fill a stand-in on a listed host, and check on the receiving side (your provider's logs, or a test endpoint) that the real value arrived while the session's [recording](/docs/observability/recordings) shows only the stand-in.

## Troubleshooting

### Requests to a listed host fail with `502` or `ERR_TUNNEL_CONNECTION_FAILED`

Your secret proxy is unreachable or refused the connection, for example because the credentials are wrong. Requests to listed hosts never fall back to the session's exit or a direct connection, because a stand-in sent to the site would fail without a clear error. Requests to every other host are not affected. Run **Test connection** in the Console to find the failing step.

### The session fails to start with `503`

`hosts` names a preset such as `@payments`, and Notte could not read the current list. The session fails instead of starting with a partial list. Retry.

### The session is rejected

Check the fields against the table: a private or internal `server`, a `ca_certificate` over 16 KB, expired, not a CA, or containing a private key, an invalid host or unknown preset, more than one `secret` entry, or a `secret` entry combined with a Tailscale proxy.

### The site receives the stand-in

The request went to a host that is not in `hosts`, or your proxy does not swap values on that host. List the host that actually receives the value, which is often not the host in the address bar. See [List the host that receives the request](/docs/logins/credentials#list-the-host-that-receives-the-request).
