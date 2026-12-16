---
title: Custom proxy
description: Run browser-secret-proxy, Notte's open-source secret proxy, on your own infrastructure, or connect a proxy you build that meets Notte's requirements.
type: guide
reviewed: 2026-12-08
readFirst:
  - secret-proxies
related:
  - secret-proxies
  - logins/credentials
  - stealth/proxy-gateway
---

You can use a proxy you run yourself as a Notte [secret proxy](/docs/secret-proxies), for example one connected to your own vault. Notte sends it the browser's traffic to the hosts you list, and nothing else. Start with [browser-secret-proxy](#use-browser-secret-proxy), Notte's open-source secret proxy. To write your own or connect one you already run, see [Build your own](#build-your-own).

## Before you begin

Put your API key in `NOTTE_API_KEY`, and install the SDK:

```bash tab=Python
pip install notte-sdk
```

```bash tab=TypeScript
npm install notte-sdk
```

To build browser-secret-proxy you need Go 1.26 or later, or Docker, and `openssl` to create a CA.

## Use browser-secret-proxy

[browser-secret-proxy](https://github.com/nottelabs/browser-secret-proxy) is an open-source forward proxy (Apache-2.0, written in Go) that you host. The browser and the agent only handle stand-ins. The proxy replaces them with the real values on requests to the hosts you allowlist, so the real values stay on infrastructure you control and never reach Notte.

- **Swaps stand-ins wherever the site expects them**: request headers, the query string, form bodies and JSON bodies, including JSON strings written with `\u` escapes. Each real value is escaped for where it lands.
- **Decrypts only the hosts you allowlist** with `-hosts`. Traffic to every other host is tunneled without decryption.
- **Fails closed.** If a stand-in cannot be resolved, may not go to the request's host, or has expired, the request gets `502` and nothing of it is sent.
- **Masks responses by default.** Real values that a listed site sends back are replaced by their stand-ins before they reach the browser.
- **Looks up real values in one of three ways**, set with `-resolver`:
  - `file`: a JSON file of stand-ins and their real values, reloaded when it changes. A secret manager can write it for you.
  - `http`: a detokenize service you run, called over mutual TLS. Use it when your values already live in a vault or tokenization service with an API, or to compute [2FA codes](/docs/logins/credentials#fill-2fa-codes) at request time.
  - `sealed`: the values travel in the proxy password as a token that your issuer signs and encrypts to the proxy, with no lookup service and no storage.
- **Relays the browser's connection without changing how it looks to the site.**

It handles HTTPS sites only: plain HTTP requests through it are refused.

### 1. Build the proxy

```bash
# Needs Go 1.26 or later
git clone https://github.com/nottelabs/browser-secret-proxy
cd browser-secret-proxy
make build     # bin/browser-secret-proxy
make docker    # or a container image: browser-secret-proxy:dev
```

Releases publish binaries and a signed image, `ghcr.io/nottelabs/browser-secret-proxy:<version>`, on the repository's GitHub Releases page.

### 2. Create a CA

The proxy issues a certificate for each listed host from this CA, and the session's browser trusts it for those hosts only. Anyone holding `ca.key` can impersonate any host to a client that trusts `ca.pem`.

```bash
# The CA the session's browser trusts for the listed hosts. Keep ca.key private.
openssl req -x509 -newkey ec -pkeyopt ec_paramgen_curve:P-256 -nodes -days 30 \
  -subj "/CN=browser-secret-proxy CA" -addext "basicConstraints=critical,CA:TRUE" \
  -addext "keyUsage=critical,keyCertSign" -keyout ca.key -out ca.pem
chmod 600 ca.key
```

### 3. Map stand-ins to real values

Write `swaps.json` and restrict it with `chmod 600 swaps.json`. Pick stand-ins that cannot appear by accident in other traffic, such as a prefix of your own.

```json file=swaps.json
{
  "tok_demo": "<real API token>"
}
```

### 4. Run the proxy

```bash
# Basic auth that Notte sends with every CONNECT
export SECRET_PROXY_USERNAME=proxy-user
export SECRET_PROXY_PASSWORD='a-long-random-password'

./bin/browser-secret-proxy \
  -listen 127.0.0.1:8080 \
  -ca-cert ca.pem -ca-key ca.key \
  -hosts 'api.example.com' \
  -swaps swaps.json
```

The proxy listens in plain HTTP, so its credentials would travel in clear text. Put a TLS terminator in front of it, such as a load balancer with a TLS listener, stunnel, or HAProxy in TCP mode, on a public address Notte can reach. The proxy's [deployment guide](https://github.com/nottelabs/browser-secret-proxy/blob/main/docs/deployment.md) covers Docker, systemd, Kubernetes and TLS setups.

### 5. Start a session

Add a `secret` entry with your terminator's address, the proxy credentials, `ca.pem` and the same hosts as `-hosts`. A host in the entry but not in `-hosts` is tunneled without swaps.

```python tab=Python file=bsp_session.py
from pathlib import Path

from notte_sdk import NotteClient
from notte_sdk.types import NotteProxy, ProxySettings, SecretProxy

client = NotteClient()

proxies: list[ProxySettings] = [
    # The session's exit for every host you do not list
    NotteProxy.from_country("us"),
    SecretProxy(
        # The TLS terminator in front of browser-secret-proxy
        server="https://browser-secret-proxy.example.com:443",
        # SECRET_PROXY_USERNAME and SECRET_PROXY_PASSWORD
        username="proxy-user",
        password="a-long-random-password",
        # The CA from step 2, never its key
        ca_certificate=Path("ca.pem").read_text(),
        # The same hosts as -hosts
        hosts=["api.example.com"],
    ),
]

with client.Session(proxies=proxies) as session:
    # The browser sends the stand-in; api.example.com receives the real value
    session.execute(type="goto", url="https://api.example.com/echo?token=tok_demo")
```

```typescript tab=TypeScript file=bsp_session.ts
import { readFileSync } from "node:fs";
import { NotteClient, type NotteProxy, type SecretProxy } from "notte-sdk";

const client = new NotteClient();

// The session's exit for every host you do not list
const exit: NotteProxy = { type: "notte", country: "us" };

const secret: SecretProxy = {
  type: "secret",
  // The TLS terminator in front of browser-secret-proxy
  server: "https://browser-secret-proxy.example.com:443",
  // SECRET_PROXY_USERNAME and SECRET_PROXY_PASSWORD
  username: "proxy-user",
  password: "a-long-random-password",
  // The CA from step 2, never its key
  ca_certificate: readFileSync("ca.pem", "utf8"),
  // The same hosts as -hosts
  hosts: ["api.example.com"],
};

await client.Session({ proxies: [exit, secret] }).use(async (session) => {
  // The browser sends the stand-in; api.example.com receives the real value
  await session.execute({ type: "goto", url: "https://api.example.com/echo?token=tok_demo" });
});
```

To give the site one IP address for the whole session, set `-upstream-proxy` (or `SECRET_PROXY_UPSTREAM`) to a gateway credential's `proxy_url_tls`. See [Share the exit IP](#share-the-exit-ip).

### Learn more about browser-secret-proxy

- [README](https://github.com/nottelabs/browser-secret-proxy#readme): every flag, format and limit, and the [security model](https://github.com/nottelabs/browser-secret-proxy#security-model).
- [Documentation](https://github.com/nottelabs/browser-secret-proxy/tree/main/docs): [concepts](https://github.com/nottelabs/browser-secret-proxy/blob/main/docs/concepts.md), [deployment](https://github.com/nottelabs/browser-secret-proxy/blob/main/docs/deployment.md), [resolvers](https://github.com/nottelabs/browser-secret-proxy/blob/main/docs/resolvers.md) and [security](https://github.com/nottelabs/browser-secret-proxy/blob/main/docs/security.md).
- [Cookbook](https://github.com/nottelabs/browser-secret-proxy/tree/main/docs/cookbook), one recipe per secret, with the exact flags and values: [card number and CVC at checkout](https://github.com/nottelabs/browser-secret-proxy/blob/main/docs/cookbook/card.md), [password in a login form](https://github.com/nottelabs/browser-secret-proxy/blob/main/docs/cookbook/password-form.md), [password in a JSON login call](https://github.com/nottelabs/browser-secret-proxy/blob/main/docs/cookbook/password-json.md), [2FA TOTP code](https://github.com/nottelabs/browser-secret-proxy/blob/main/docs/cookbook/totp.md), [API token in a Bearer header](https://github.com/nottelabs/browser-secret-proxy/blob/main/docs/cookbook/bearer-token.md), [API key in a query string](https://github.com/nottelabs/browser-secret-proxy/blob/main/docs/cookbook/api-key-query.md) and [response masking](https://github.com/nottelabs/browser-secret-proxy/blob/main/docs/cookbook/masking.md).

## Build your own

To write your own proxy, or connect one you already run, it must:

1. **Be reachable on a public address**, as `http://host:port` or `https://host:port`. With `https://`, its TLS certificate must be valid for that hostname, issued by a public CA or by the CA you send in `ca_certificate`.
2. **Speak the HTTP proxy protocol**: `CONNECT host:443` tunnels for HTTPS sites, and absolute-form requests (`GET http://host/path`) for plain HTTP sites.
3. **Accept Basic auth** in the `Proxy-Authorization` header if you set `username` and `password`, and answer `407` to wrong credentials. Notte then fails the browser's request with `502`.
4. **Decrypt HTTPS for the listed hosts only**, presenting a certificate for the requested host issued by your CA. Send that CA certificate, never its private key, in `ca_certificate`. The browser trusts it for the listed hosts in that session only.
5. **Replace stand-ins with real values only on requests to the listed hosts**, wherever the site expects them: request headers, the query string, form bodies and JSON bodies, including JSON strings written with `\u` escapes. If a value cannot be swapped, return an error instead of forwarding the stand-in.
6. **Replace real values with stand-ins in responses** from the listed hosts, so a site that sends a real value back does not expose it to the browser, the agent, screenshots, recordings or network logs.
7. **Forward requests unchanged apart from the swapped values**, over a new TLS connection to the site that verifies the site's certificate.

To fill 2FA codes, your proxy can also compute a value at request time, for example the current TOTP code for a stored seed. See [Fill 2FA codes](/docs/logins/credentials#fill-2fa-codes).

Start the session as in [step 5](#5-start-a-session), with your proxy's address, credentials, CA certificate and hosts.

## Share the exit IP

To make the site see one IP address for the whole session, send your proxy's outgoing connections for the listed hosts through Notte's [proxy gateway](/docs/stealth/proxy-gateway) with a [gateway credential](/docs/secret-proxies#share-the-exit-ip). Use `proxy_url_tls` if your proxy can use TLS to its upstream, or `proxy_url_plain` if it cannot. Start the session with the same `sticky_session`, and the same `country` or `city`, on its `notte` entry.

```bash
# Your proxy's upstream for listed hosts: Notte's gateway with a minted credential
UPSTREAM=$(curl -s -X POST https://api.notte.cc/proxies/gateway/credentials \
  -H "Authorization: Bearer $NOTTE_API_KEY" \
  -H "Content-Type: application/json" \
  -d '{"country": "us", "sticky_session": "checkout-4821"}' | jq -r '.proxy_url_tls')

# Check it: this request leaves from the same exit as a session with the same sticky_session
curl -s --proxy "$UPSTREAM" https://api.ipify.org
```

The credential is valid for your plan's maximum session duration, so mint a new one for each session or before it expires.

## Check that it worked

With browser-secret-proxy, the proxy logs `swapped stand-ins` with the host and the number of fields, never the values. Because masking is on, the echo endpoint in the example shows the stand-in again, not the real value.

For any proxy, check that a listed host goes through it and presents a certificate from your CA:

```bash
# Through your proxy, a listed host must present a certificate issued by your CA.
# --proxy-cacert verifies the proxy's own certificate with your CA; drop it if the
# proxy uses a certificate from a public CA.
curl -sv -o /dev/null \
  --proxy https://secret-proxy.example.com:443 \
  --proxy-user "YOUR_PROXY_USERNAME:YOUR_PROXY_PASSWORD" \
  --proxy-cacert your-ca.pem \
  --cacert your-ca.pem \
  https://api.stripe.com/
```

You can also save the proxy in the Console with the Custom preset and run **Test connection**, which checks the address, the connection, the credentials and the CA. See [Save the configuration in the Console](/docs/secret-proxies#save-the-configuration-in-the-console).

## Troubleshooting

### The request to a listed host fails with `502`

With browser-secret-proxy, a stand-in could not be resolved, may not go to that host, or has expired, so the proxy failed closed. Check `swaps.json` or your resolver. With any proxy, wrong credentials (`407` from your proxy) or an unreachable proxy also give `502` in the browser.

### The site receives the stand-in

The host is in the session's `hosts` but not in `-hosts`, so it is tunneled without swaps. Keep both lists the same.

### Plain HTTP requests are refused

browser-secret-proxy handles HTTPS sites only. Use the site's HTTPS address.
