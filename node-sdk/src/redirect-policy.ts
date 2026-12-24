// Redirect policy shared by the API client and the proxy (and with the Python SDK's
// transport): a redirect goes to HTTPS, or to plain HTTP only from one loopback HTTP
// server to another. Never as a downgrade from HTTPS, where the hop would replay the
// request (and its body, on a 307/308) in plaintext to whatever listens on the host.

/** Hostnames as `URL#hostname` spells loopback (it lower-cases names and shortens IPv6). */
const LOOPBACK_HOSTS = new Set(['localhost', '127.0.0.1', '[::1]']);

function isLoopbackHost(url: URL): boolean {
  return LOOPBACK_HOSTS.has(url.hostname);
}

export function isLoopbackHttp(url: URL): boolean {
  return url.protocol === 'http:' && isLoopbackHost(url);
}

/**
 * Why a redirect from `from` (the URL that answered, not the chain's first URL) to
 * `to` must not be followed, or `undefined` when it may be.
 */
export function redirectRefusal(from: URL, to: URL): string | undefined {
  if (to.protocol !== 'https:' && !(isLoopbackHttp(to) && isLoopbackHttp(from))) {
    return `Refusing to follow a redirect to an insecure URL: ${to.origin}`;
  }
  if (to.username || to.password) {
    return 'Refusing to follow a redirect containing URL credentials';
  }
  return undefined;
}
