// Redirects of the generated API clients: NotteClient's, the legacy `createClient()` and the
// exported generated `client`. A request interceptor wraps each call's fetch, streamed (SSE)
// calls included, so every request is sent with `redirect: 'manual'`, whatever the caller's
// options say, and its redirects are followed here through the shared policy
// (`redirect-policy.ts`): no hop can downgrade to plain HTTP or take the API's headers to
// another origin.

import type { Client } from '@/lib/client/client';
import { getValidRequestBody } from '@/lib/client/core/utils.gen';
import { isRuntimeHandoff, nextRedirectHop, preservesMethod } from '@/redirect-policy';

/** NotteClient follows only the redirects that keep the method and body. */
export const METHOD_PRESERVING_REDIRECTS: ReadonlySet<number> = new Set([307, 308]);
/** The redirects `fetch` follows by default, which the legacy clients have always followed. */
export const ALL_REDIRECTS: ReadonlySet<number> = new Set([301, 302, 303, 307, 308]);

const BODY_HEADERS = ['content-type', 'content-length', 'content-encoding', 'content-language', 'content-location'];

export interface RedirectPolicyOptions {
  /** Redirect statuses to follow; a response with another status is returned as it is. */
  statuses: ReadonlySet<number>;
  /** The error a refused hop throws. Defaults to `Error`. */
  refuse?: (reason: string) => Error;
  /** The configured API URL, whose function runs may hand the runtime key on. Defaults to the client's `baseUrl`. */
  apiUrl?: () => string | undefined;
}

/** The fields of a call's resolved options read here. */
interface CallOptions {
  fetch?: typeof fetch;
  body?: unknown;
  bodySerializer?: unknown;
  serializedBody?: unknown;
}

/** Each wrapper this module installed, and the fetch it wraps, so a call is never wrapped twice. */
const wrapped = new WeakMap<typeof fetch, typeof fetch>();

/**
 * Make `client` follow its redirects under the shared policy. Install it after every request
 * interceptor that replaces the call's `fetch`, so it wraps theirs.
 */
export function installRedirectPolicy(client: Client, options: RedirectPolicyOptions): void {
  client.setConfig({ redirect: 'manual' });
  const apiUrl = options.apiUrl ?? (() => client.getConfig().baseUrl);
  client.interceptors.request.use((request, opts) => {
    const call = opts as CallOptions;
    const current = call.fetch ?? globalThis.fetch;
    // An SSE reconnect runs the interceptors again on the same options.
    const base = wrapped.get(current) ?? current;
    const policyFetch: typeof fetch = (input, init) => followRedirects(base, input, init, call, options, apiUrl());
    wrapped.set(policyFetch, base);
    call.fetch = policyFetch;
    return request;
  });
}

async function followRedirects(
  base: typeof fetch,
  input: RequestInfo | URL,
  init: RequestInit | undefined,
  call: CallOptions,
  options: RedirectPolicyOptions,
  apiUrl: string | undefined,
): Promise<Response> {
  let response = await base(input, { ...init, redirect: 'manual' });
  if (!options.statuses.has(response.status) || !response.headers.get('location')) return response;
  // Read from the request as sent, without copying it: a copy would take its body.
  const source = input instanceof Request ? input : undefined;
  const request = {
    url: source?.url ?? String(input),
    method: init?.method ?? source?.method ?? 'GET',
    headers: new Headers(init?.headers ?? source?.headers),
    cache: init?.cache ?? source?.cache,
    credentials: init?.credentials ?? source?.credentials,
    mode: init?.mode ?? source?.mode,
    referrerPolicy: init?.referrerPolicy ?? source?.referrerPolicy,
    signal: init?.signal ?? source?.signal,
  };
  const initialUrl = new URL(request.url);
  // Only the configured API's execution endpoint can delegate runtime authentication. Its
  // first HTTPS redirect is the runtime handoff, not a blanket trust in arbitrary API redirects.
  const runtimeHandoff = !!apiUrl && isRuntimeHandoff(request.method, initialUrl, new URL(apiUrl, initialUrl));
  const refuse = options.refuse ?? ((reason: string) => new Error(reason));
  let currentUrl = initialUrl;
  let method = request.method;
  // The body the first request was built from, by the generated client's own rule.
  let body = getValidRequestBody(call as Parameters<typeof getValidRequestBody>[0]) as BodyInit | null | undefined;
  let headers = request.headers;
  // fetch encodes FormData again with a new boundary: let it write the matching header.
  if (body instanceof FormData) headers.delete('content-type');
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
    response = await base(next.url.toString(), {
      ...init,
      // The first request's fetch options, which a URL and init alone would reset.
      cache: request.cache,
      credentials: request.credentials,
      mode: request.mode,
      referrerPolicy: request.referrerPolicy,
      method,
      headers,
      body: body ?? undefined,
      signal: request.signal,
      redirect: 'manual',
    });
    currentUrl = next.url;
  }
  return response;
}
