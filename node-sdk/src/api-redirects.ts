// Redirects of the generated API clients: NotteClient's, the legacy `createClient()` and the
// exported generated `client`. Each sends with `redirect: 'manual'` and follows the redirect
// in a response interceptor, through the shared policy (`redirect-policy.ts`), so no hop can
// downgrade to plain HTTP or take the API's headers to another origin.

import type { Client } from '@/lib/client/client';
import { isRuntimeHandoff, nextRedirectHop, preservesMethod } from '@/redirect-policy';

/** NotteClient follows only the redirects that keep the method and body. */
export const METHOD_PRESERVING_REDIRECTS: ReadonlySet<number> = new Set([307, 308]);
/** The redirects `fetch` follows by default, which the legacy clients have always followed. */
export const ALL_REDIRECTS: ReadonlySet<number> = new Set([301, 302, 303, 307, 308]);

const BODY_HEADERS = ['content-type', 'content-length', 'content-encoding', 'content-language', 'content-location'];

export interface RedirectPolicyOptions {
  /** Redirect statuses to follow; a response with another status is returned as it is. */
  statuses: ReadonlySet<number>;
  /** The signal the hops of `request` use. Defaults to `request.signal`. */
  signal?: (request: Request) => AbortSignal | undefined;
  /** The error a refused hop throws. Defaults to `Error`. */
  refuse?: (reason: string) => Error;
  /** The configured API URL, whose function runs may hand the runtime key on. Defaults to the client's `baseUrl`. */
  apiUrl?: () => string | undefined;
}

/**
 * Make `client` follow its redirects under the shared policy. Must run before any other
 * response interceptor, which then sees the final response.
 */
export function installRedirectPolicy(client: Client, options: RedirectPolicyOptions): void {
  client.setConfig({ redirect: 'manual' });
  const apiUrl = options.apiUrl ?? (() => client.getConfig().baseUrl);
  client.interceptors.response.use((response, request, opts) => followRedirects(response, request, opts, options, apiUrl()));
}

async function followRedirects(
  response: Response,
  request: Request,
  // Only the fields read here; the generated type is parameterized on the call.
  opts: { fetch?: typeof fetch; serializedBody?: unknown },
  options: RedirectPolicyOptions,
  apiUrl: string | undefined,
): Promise<Response> {
  if (!options.statuses.has(response.status) || !response.headers.get('location')) return response;
  const initialUrl = new URL(request.url);
  // Only the configured API's execution endpoint can delegate runtime authentication. Its
  // first HTTPS redirect is the runtime handoff, not a blanket trust in arbitrary API redirects.
  const runtimeHandoff = !!apiUrl && isRuntimeHandoff(request.method, initialUrl, new URL(apiUrl, initialUrl));
  const refuse = options.refuse ?? ((reason: string) => new Error(reason));
  const signal = options.signal?.(request) ?? request.signal;
  let currentUrl = initialUrl;
  let method = request.method;
  let body = opts.serializedBody as BodyInit | null | undefined;
  let headers = new Headers(request.headers);
  for (let hop = 0; options.statuses.has(response.status) && response.headers.get('location'); hop++) {
    const next = nextRedirectHop({
      hop, status: response.status, initialUrl, from: currentUrl,
      location: response.headers.get('location')!, runtimeHandoff, headers,
    });
    if ('refusal' in next) {
      await response.body?.cancel();
      throw refuse(next.refusal);
    }
    headers = next.headers;
    // As fetch does: a 303 turns anything but GET and HEAD into a GET, and a 301 or 302 a POST.
    if (!preservesMethod(response.status) &&
      (response.status === 303 ? method !== 'GET' && method !== 'HEAD' : method === 'POST')) {
      method = 'GET';
      body = undefined;
      for (const name of BODY_HEADERS) headers.delete(name);
    }
    await response.body?.cancel();
    response = await (opts.fetch ?? fetch)(next.url.toString(), {
      method, headers, body: body ?? undefined, signal, redirect: 'manual',
    });
    currentUrl = next.url;
  }
  return response;
}
