---
title: Notte Secret Proxy
description: Fill card numbers, passwords, 2FA codes and other secrets through your tokenization proxy, without Notte seeing the real values.
type: guide
reviewed: 2026-12-08
readFirst:
  - secret-proxies
related:
  - secret-proxies/evervault
  - secret-proxies/vgs
  - secret-proxies/custom-proxy
  - logins/vaults
---

A secret proxy keeps real secrets out of the browser. Your tokenization provider gives you stand-in values, the agent types them, and your proxy replaces them with the real values on requests to the hosts you list. Every other host stays on the session's normal proxy. Use it to fill card numbers, passwords, 2FA codes and API keys without Notte or the model ever seeing them. [Secret proxies](/docs/secret-proxies) covers the request fields, the rules, response masking and the shared exit IP.

## Before you begin

You need a Notte API key in `NOTTE_API_KEY`, from the [API keys page](https://console.notte.cc/apikeys), and an account with a tokenization provider, or a proxy of your own.

## Pick a proxy

Each option has its own setup page with a complete example:

- [Evervault](/docs/secret-proxies/evervault): fill Evervault Browser Tokens.
- [VGS](/docs/secret-proxies/vgs): reveal VGS aliases through its outbound proxy.
- [Custom proxy](/docs/secret-proxies/custom-proxy): run the open-source browser-secret-proxy, or build your own.

## Check that it worked

Open the session's [live view](/docs/observability/live-view) or [recording](/docs/observability/recordings): the fields hold the stand-in values, never the real secrets. The site's response, such as a successful sign-in or payment, shows that the proxy swapped in the real values.
