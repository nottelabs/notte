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

/** The caller's API key for the function runtime, the one header a redirect may hand to another origin. */
export const RUNTIME_KEY_HEADER = 'x-notte-api-key';

/**
 * Headers bound to the API's origin, as the Python SDK's `_ORIGIN_BOUND_HEADERS`. A hop to
 * another origin drops all of them, and once dropped they stay dropped for the rest of the
 * chain, even on a hop back to the API.
 */
export const ORIGIN_BOUND_HEADERS: readonly string[] = [
  'authorization',
  'proxy-authorization',
  'cookie',
  'host',
  'x-db-preview',
  'x-notte-auth-capability',
  RUNTIME_KEY_HEADER,
];

/** At most this many redirects per request, as in the Python SDK. */
export const MAX_REDIRECTS = 10;

/** Statuses that keep the method and body on the next hop. */
export function preservesMethod(status: number): boolean {
  return status === 307 || status === 308;
}

/**
 * Whether a redirect with `status` turns a request with `method` into a GET without its body,
 * as fetch does: a 303 for anything but GET and HEAD, a 301 or 302 for a POST.
 */
export function changesToGet(status: number, method: string): boolean {
  return status === 303 ? method !== 'GET' && method !== 'HEAD' : (status === 301 || status === 302) && method === 'POST';
}

/**
 * Whether `url` is a function-run POST (`functions/{id}/runs/{run_id}`, not `/create`) to the
 * API at `apiUrl`: the request whose first redirect is the runtime handoff.
 */
export function isRuntimeHandoff(method: string, url: URL, apiUrl: URL): boolean {
  if (method !== 'POST' || url.origin !== apiUrl.origin) return false;
  const prefix = `${apiUrl.pathname.replace(/\/$/, '')}/functions/`;
  if (!url.pathname.startsWith(prefix)) return false;
  const path = url.pathname.slice(prefix.length);
  return /^[^/]+\/runs\/[^/]+$/.test(path) && !path.endsWith('/create');
}

export interface RedirectHop {
  /** Number of redirects already followed in this chain (0 for the first). */
  hop: number;
  /** Redirect status of the response. */
  status: number;
  /** The chain's first URL. */
  initialUrl: URL;
  /** The URL that answered with the redirect. */
  from: URL;
  /** The response's `Location` header. */
  location: string;
  /** Whether the chain's first request is the runtime handoff (`isRuntimeHandoff`). */
  runtimeHandoff: boolean;
  /** Headers of the previous hop; not modified. */
  headers: Headers;
  /** Whether the next hop sends the request body again (a body, on a redirect that keeps it). */
  sendsBody?: boolean;
  /**
   * The origins the body may be sent to, as the previous hop returned them. Defaults to the
   * chain's first origin.
   */
  bodyOrigins?: readonly string[];
}

/**
 * The URL and headers of the next hop of a redirect chain, or the reason it must not be
 * followed. Every Node SDK request that follows a redirect goes through here.
 */
export function nextRedirectHop(
  hop: RedirectHop,
): { url: URL; headers: Headers; bodyOrigins: readonly string[] } | { refusal: string } {
  if (hop.hop >= MAX_REDIRECTS) return { refusal: 'Too many API redirects' };
  const url = new URL(hop.location, hop.from);
  // Checked against the URL that answered, so a chain cannot downgrade at any hop.
  const refusal = redirectRefusal(hop.from, url);
  if (refusal) return { refusal };
  const headers = new Headers(hop.headers);
  // The runtime handoff keeps the key, only on its first hop and only to HTTPS, or between
  // loopback HTTP servers for local development.
  const secure = url.protocol === 'https:' || (isLoopbackHttp(url) && isLoopbackHttp(hop.initialUrl));
  const handoff = hop.hop === 0 && preservesMethod(hop.status) && hop.runtimeHandoff && secure;
  if (url.origin !== hop.from.origin) {
    for (const name of ORIGIN_BOUND_HEADERS) {
      if (!(handoff && name === RUNTIME_KEY_HEADER)) headers.delete(name);
    }
  }
  // A runtime cannot hand the key on, even to another path of its own origin.
  if (hop.hop > 0) headers.delete(RUNTIME_KEY_HEADER);
  // A request body (secrets, vault passwords, proxy OAuth secrets, cookies) goes only to the
  // chain's first origin, and to the runtime the function run's handoff hands it to.
  let bodyOrigins = hop.bodyOrigins ?? [hop.initialUrl.origin];
  if (handoff && !bodyOrigins.includes(url.origin)) bodyOrigins = [...bodyOrigins, url.origin];
  if (hop.sendsBody && !bodyOrigins.includes(url.origin)) {
    return { refusal: `Refusing to send the request body to another origin on a ${hop.status} redirect: ${url.origin}` };
  }
  return { url, headers, bodyOrigins };
}
