---
title: VGS
description: Fill VGS aliases in a Notte session, with the VGS outbound proxy revealing the real values only on requests to your listed hosts.
type: guide
reviewed: 2026-12-08
readFirst:
  - secret-proxies
related:
  - secret-proxies
  - logins/credentials
  - secret-proxies/custom-proxy
---

VGS stores sensitive data in its vault and gives you aliases in its place. Its [outbound proxy](https://docs.verygoodsecurity.com/vault/http-proxy/outbound-connection) sits between a client and third parties and reveals the real values in transit, following the routes you configure. Use it as a Notte [secret proxy](/docs/secret-proxies): the agent types aliases, and VGS reveals them only on requests to your listed hosts.

## Before you begin

- Put your Notte API key in `NOTTE_API_KEY`, and install the SDK (`pip install notte-sdk` or `npm install notte-sdk`).
- A VGS vault holding the data to fill, and its vault ID (it starts with `tnt`).
- Aliases the site's form accepts. For card numbers, the `FPE_6_T_4` alias format keeps the card's format and Luhn check (see [operations](https://docs.verygoodsecurity.com/vault/http-proxy/operations)). For passwords, API keys and other data, generic formats such as `UUID` can stand for any data (see [aliases](https://docs.verygoodsecurity.com/vault/tokens)).
- The hostnames that receive the data: the payment provider or iframe host, not only the merchant's site, or for a login, the host the login form posts to.

## Configure VGS

1. **Create an outbound route for each host** you will list in `hosts`, with that host as its upstream host. VGS answers requests to a host with no matching route with HTTP `400` ([FAQ](https://docs.verygoodsecurity.com/vault/faq)).
2. **Reveal aliases in requests.** On each route, add a request-phase filter with a reveal operation that selects the field where the agent types the alias: the form field name for form posts, a JSONPath for JSON bodies, or a regex ([selecting data elements](https://docs.verygoodsecurity.com/vault/http-proxy/operations)).
3. **Redact real values in responses.** On each route, add a response-phase filter with a redact operation that selects every field where the site can return a real value. VGS then stores the value and returns an alias instead, as in its [card issuing guide](https://docs.verygoodsecurity.com/vault/guides/card-issuing). A response that matches no filter passes through unchanged, so check what each listed host returns. See [why this matters](/docs/secret-proxies).
4. **Get outbound access credentials** in your vault's settings ([access credentials](https://docs.verygoodsecurity.com/vault/http-proxy/outbound-connection/access-credentials)). VGS shows the password only once, when you generate the credentials.
5. **Download the VGS certificate** for your environment (sandbox or live) from the **Code snippets** section of the VGS dashboard.

Then fill the `secret` entry:

| Secret entry field | Value |
| - | - |
| `server` | `https://<VAULT_ID>.<ENVIRONMENT>.verygoodproxy.com:8443`, where `<ENVIRONMENT>` is `sandbox` or `live` |
| `username`, `password` | Your outbound access credentials |
| `ca_certificate` | The VGS certificate for that environment (`sandbox.pem` or `live.pem`) |
| `hosts` | The upstream hosts of your outbound routes |

The access credentials do not change per session, so you can [save the configuration in the Console](/docs/secret-proxies#save-the-configuration-in-the-console) with the VGS preset and start sessions with `{"type": "secret"}`.

## Start a session through VGS

```python tab=Python file=vgs_session.py
from pathlib import Path

from notte_sdk import NotteClient
from notte_sdk.types import NotteProxy, ProxySettings, SecretProxy

client = NotteClient()

proxies: list[ProxySettings] = [
    NotteProxy.from_country("us"),
    SecretProxy(
        server="https://tntXXXXXXXXX.sandbox.verygoodproxy.com:8443",
        username="YOUR_VGS_ACCESS_CREDENTIAL_USERNAME",
        password="YOUR_VGS_ACCESS_CREDENTIAL_PASSWORD",
        # The VGS certificate from your dashboard's "Code snippets" section
        ca_certificate=Path("sandbox.pem").read_text(),
        hosts=["api.stripe.com"],
    ),
]

with client.Session(proxies=proxies) as session:
    print(session.session_id)
```

```typescript tab=TypeScript file=vgs_session.ts
import { readFileSync } from "node:fs";
import { NotteClient, type SecretProxy } from "notte-sdk";

const client = new NotteClient();

const vgs: SecretProxy = {
  type: "secret",
  server: "https://tntXXXXXXXXX.sandbox.verygoodproxy.com:8443",
  username: "YOUR_VGS_ACCESS_CREDENTIAL_USERNAME",
  password: "YOUR_VGS_ACCESS_CREDENTIAL_PASSWORD",
  // The VGS certificate from your dashboard's "Code snippets" section
  ca_certificate: readFileSync("sandbox.pem", "utf8"),
  hosts: ["api.stripe.com"],
};

await client.Session({ proxies: [{ type: "notte", country: "us" }, vgs] }).use(async (session) => {
  console.log(session.getId());
});
```

The agent types the aliases. VGS reveals them on requests to `api.stripe.com`.

## Fill passwords and other credentials

Reveal a password or API key alias the same way as a card alias: add a route for the host that receives it, and a request-phase reveal filter that selects its field, such as the password input's form field name or the JSONPath of the password in a JSON login request. See [What you can swap](/docs/logins/credentials#what-you-can-swap) for where each kind of secret usually appears and which host to list.

VGS's public docs do not describe computing a value at request time, so a TOTP code that changes every 30 seconds needs a [custom proxy](/docs/logins/credentials#fill-2fa-codes) or a [Notte vault](/docs/logins/credentials#secret-proxy-or-vault).

## Exit IP

VGS's public docs describe no setting to send outbound traffic through another proxy. Requests to the listed hosts leave from VGS's IP addresses (listed in its [FAQ](https://docs.verygoodsecurity.com/vault/faq)), not from the session's exit. Notte's [shared exit IP](/docs/secret-proxies#share-the-exit-ip) is not available with VGS unless VGS supports an upstream proxy for your vault.

## Check that it worked

The session's `secret_proxy` summary lists your VGS server and hosts. Fill an alias and submit the form: the site accepts it (for a card, the payment goes through), while the session's [recording](/docs/observability/recordings) shows only the alias.

## Troubleshooting

### `400` on requests to a listed host

The host has no matching outbound route in VGS. Create a route with that host as its upstream host.

### The site receives the alias

The route has no request-phase reveal filter for that field, or the filter selects the wrong field. Check the form field name or JSONPath of the request the page sends.

### A real value shows in the page or recording

No response-phase redact filter matched it. Add a redact filter for every field where the site returns the real value.

## Learn more

- [VGS outbound routes](https://docs.verygoodsecurity.com/vault/http-proxy/outbound-connection)
- [Filters](https://docs.verygoodsecurity.com/vault/http-proxy/filters) and [operations](https://docs.verygoodsecurity.com/vault/http-proxy/operations)
