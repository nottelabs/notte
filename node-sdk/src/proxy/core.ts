import { validatePath, DEFAULT_ALLOWED_PATTERNS } from './patterns';
import type { NotteProxyConfig } from './types';
import { NotteProxyAuthError } from './types';
import { ACCEPT_RUN_STATUSES_HEADER } from '../run-statuses';
import { isRuntimeHandoff, nextRedirectHop } from '../redirect-policy';

const DEFAULT_API_URL = 'https://api.notte.cc';
const DEFAULT_FORWARD_HEADERS = ['content-type', 'accept', ACCEPT_RUN_STATUSES_HEADER];
const METHODS_WITH_BODY = ['POST', 'PUT', 'PATCH'];
const REDIRECT_STATUSES = new Set([301, 302, 303, 307, 308]);
const BODY_HEADERS = [
  'content-type',
  'content-length',
  'content-encoding',
  'content-language',
  'content-location',
];
const MAX_HANDOFF_BODY_BYTES = 5 * 1024 * 1024;
const TYPED_ARRAY_TAG = Object.getOwnPropertyDescriptor(
  Object.getPrototypeOf(Uint8Array.prototype),
  Symbol.toStringTag,
)?.get;

function isUint8Array(value: unknown): value is Uint8Array {
  try {
    return TYPED_ARRAY_TAG?.call(value) === 'Uint8Array';
  } catch {
    return false;
  }
}

class RequestBodyTooLargeError extends Error {
  constructor(maxBytes: number) {
    super(`Request body exceeds the ${maxBytes}-byte limit`);
    this.name = 'RequestBodyTooLargeError';
  }
}

async function readBoundedBody(request: Request, maxBytes: number): Promise<Uint8Array<ArrayBuffer>> {
  if (request.bodyUsed) {
    throw new TypeError('Body has already been used');
  }

  const signal = request.signal;
  const abortError = () =>
    signal?.reason instanceof Error ? signal.reason : new Error('Request aborted');

  if (signal?.aborted) {
    void request.body?.cancel(signal.reason).catch(() => {});
    throw abortError();
  }

  const contentLength = request.headers.get('content-length');
  if (contentLength !== null && /^\d+$/.test(contentLength.trim())) {
    if (Number(contentLength.trim()) > maxBytes) {
      void request.body?.cancel().catch(() => {});
      throw new RequestBodyTooLargeError(maxBytes);
    }
  }

  if (!request.body) {
    return new Uint8Array(0);
  }

  const reader = request.body.getReader();
  let buffer = new Uint8Array(0);
  let total = 0;

  let cleanupAbort: (() => void) | undefined;
  const abortPromise = signal
    ? new Promise<never>((_, reject) => {
        const onAbort = () => {
          void reader.cancel(signal.reason).catch(() => {});
          reject(abortError());
        };
        signal.addEventListener('abort', onAbort, { once: true });
        cleanupAbort = () => signal.removeEventListener('abort', onAbort);
      })
    : undefined;
  abortPromise?.catch(() => {});

  const readLoop = async (): Promise<Uint8Array<ArrayBuffer>> => {
    for (;;) {
      if (signal?.aborted) {
        void reader.cancel(signal.reason).catch(() => {});
        throw abortError();
      }
      const { done, value } = await reader.read();
      if (done) {
        if (signal?.aborted) {
          throw abortError();
        }
        return buffer.subarray(0, total);
      }
      if (!isUint8Array(value)) {
        void reader.cancel().catch(() => {});
        throw new TypeError('Request body chunk must be a Uint8Array');
      }
      if (value.byteLength === 0) {
        continue;
      }
      const nextTotal = total + value.byteLength;
      if (nextTotal > maxBytes) {
        void reader.cancel().catch(() => {});
        throw new RequestBodyTooLargeError(maxBytes);
      }
      if (nextTotal > buffer.byteLength) {
        const nextCapacity = Math.min(maxBytes, Math.max(4096, buffer.byteLength * 2, nextTotal));
        const grown = new Uint8Array(nextCapacity);
        grown.set(buffer.subarray(0, total));
        buffer = grown;
      }
      buffer.set(value, total);
      total = nextTotal;
    }
  };

  try {
    const loopPromise = readLoop();
    if (abortPromise) {
      loopPromise.catch(() => {});
      return await Promise.race([loopPromise, abortPromise]);
    }
    return await loopPromise;
  } finally {
    cleanupAbort?.();
    reader.releaseLock();
  }
}
/**
 * Upstream response headers the client's retry policy reads (`retry.ts`): a
 * 529 marked `X-Error-Class: WorkerRequestTimeout` may already have been
 * processed and must not be retried as a refusal, and `Retry-After` sets the
 * wait. `X-Error-Class` also marks execution errors (`NotteAPIExecutionError`).
 */
const FORWARDED_RESPONSE_HEADERS = ['x-error-class', 'retry-after'];

/**
 * Sent with every proxied response. The proxy serves upstream bodies, including
 * files a session's browser downloaded from any page, from the embedding app's
 * origin: they must never run there as a document. `sandbox` gives a body opened
 * as a page an opaque origin with no script, and `nosniff` stops a browser from
 * guessing an executable type. Neither changes what `fetch` reads.
 */
const INERT_RESPONSE_HEADERS = {
  'X-Content-Type-Options': 'nosniff',
  'Content-Security-Policy': "sandbox; default-src 'none'",
};

/** The upstream bodies the SDK client reads as API responses; every other body is served as a download. */
function isApiBody(contentType: string): boolean {
  const mediaType = contentType.split(';', 1)[0]!.trim().toLowerCase();
  return (
    mediaType === 'application/json' ||
    (mediaType.startsWith('application/') && mediaType.endsWith('+json')) ||
    mediaType === 'text/event-stream'
  );
}

/** The upstream's `attachment` disposition (keeping its file name), else a bare `attachment`. */
function attachmentDisposition(upstream: globalThis.Response): string {
  const value = upstream.headers.get('content-disposition');
  return value !== null && /^attachment\s*(;|$)/i.test(value) ? value : 'attachment';
}

/**
 * The proxied response's headers: `headers`, plus the upstream headers the
 * client reads, plus the headers that keep the body inert on the app's origin.
 * Every response built from an upstream response must go through here.
 */
function responseHeaders(upstream: globalThis.Response, headers: Record<string, string>): Headers {
  const result = new Headers(headers);
  for (const name of FORWARDED_RESPONSE_HEADERS) {
    const value = upstream.headers.get(name);
    if (value !== null) result.set(name, value);
  }
  for (const [name, value] of Object.entries(INERT_RESPONSE_HEADERS)) {
    result.set(name, value);
  }
  if (!isApiBody(result.get('content-type') ?? '')) {
    result.set('Content-Disposition', attachmentDisposition(upstream));
  }
  return result;
}

/**
 * Framework-agnostic proxy handler that forwards requests to the Notte API.
 *
 * Takes a standard Web API `Request`, injects authentication, and returns
 * a standard Web API `Response`. Works with any runtime that supports
 * the Web API standards (Node 18+, Deno, Bun, Cloudflare Workers).
 *
 * @param request - The incoming HTTP request (standard Web API Request)
 * @param pathSegments - The path segments after the proxy base path (e.g., ['sessions', 'start'])
 * @param config - Proxy configuration including API key, auth hooks, etc.
 * @returns A standard Web API Response
 */
export async function handleProxyRequest(
  request: Request,
  pathSegments: string[],
  config: NotteProxyConfig,
): Promise<Response> {
  try {
    // Step 1: Path validation
    if (config.allowedPatterns !== false) {
      const patterns = config.allowedPatterns || DEFAULT_ALLOWED_PATTERNS;
      const pathValidation = validatePath(pathSegments, patterns);

      if (!pathValidation.isValid) {
        return new Response(
          JSON.stringify({
            error: 'Invalid API endpoint',
            details: pathValidation.error,
          }),
          {
            status: 400,
            headers: { 'Content-Type': 'application/json' },
          },
        );
      }
    }

    // Step 2: Authentication
    if (typeof config.authenticate !== 'function') {
      throw new NotteProxyAuthError('Proxy caller authentication is required');
    }
    let apiKey = config.apiKey || process.env.NOTTE_API_KEY;

    if (config.authenticate) {
      const result = await config.authenticate(request);
      if (typeof result === 'string') {
        apiKey = result;
      }
    }

    if (!apiKey) {
      return new Response(
        JSON.stringify({ error: 'No API key configured' }),
        {
          status: 401,
          headers: { 'Content-Type': 'application/json' },
        },
      );
    }

    // Step 3: Build target URL
    const apiUrl = (config.apiUrl || DEFAULT_API_URL).replace(/\/$/, '');
    const path = pathSegments.join('/');
    const incomingUrl = new URL(request.url);
    const searchParams = incomingUrl.searchParams.toString();
    const targetUrl = `${apiUrl}/${path}${searchParams ? `?${searchParams}` : ''}`;

    // Step 4: Build headers
    const forwardHeaders = new Headers();
    forwardHeaders.set('Authorization', `Bearer ${apiKey}`);
    // Function run endpoints authenticate with their own header (the API does
    // not forward `Authorization` to the runtime), so inject it as well.
    forwardHeaders.set('x-notte-api-key', apiKey);
    forwardHeaders.set(
      'x-notte-request-origin',
      config.requestOrigin || 'sdk-proxy',
    );

    // The client's opt-in to the `rejected` run status is part of the SDK's own
    // protocol, like the headers injected above: forward it whatever the caller
    // lists, or runs through the proxy would report deliberate refusals as `failed`.
    const headersToForward = new Set([
      ...(config.forwardHeaders || DEFAULT_FORWARD_HEADERS),
      ACCEPT_RUN_STATUSES_HEADER,
    ]);
    for (const header of headersToForward) {
      const value = request.headers.get(header);
      if (value) {
        forwardHeaders.set(header, value);
      }
    }

    // Step 5: onBeforeRequest hook
    if (config.onBeforeRequest) {
      await config.onBeforeRequest({
        path,
        method: request.method,
        headers: forwardHeaders,
        url: targetUrl,
        incomingRequest: request,
      });
    }

    // Step 6: Forward the request, handling redirects manually so custom auth
    // headers (`x-notte-api-key`) cannot leak across origins or to insecure URLs.
    const hasBody = METHODS_WITH_BODY.includes(request.method) && request.body !== null;

    let response: globalThis.Response;
    try {
      const initialUrl = new URL(targetUrl);
      // Only the configured API's execution endpoint can delegate runtime
      // authentication. Its first HTTPS redirect is the runtime handoff, not
      // a blanket trust in arbitrary API redirects.
      const runtimeHandoff = isRuntimeHandoff(request.method, initialUrl, new URL(apiUrl));

      const bufferedBody =
        runtimeHandoff && hasBody
          ? await readBoundedBody(request, MAX_HANDOFF_BODY_BYTES)
          : undefined;
      let currentUrl = initialUrl;
      let currentMethod = request.method;
      let currentHeaders = forwardHeaders;
      let currentHasBody = hasBody;

      const initialOptions: RequestInit = {
        method: currentMethod,
        headers: currentHeaders,
        signal: request.signal,
        redirect: 'manual',
      };
      if (currentHasBody) {
        if (bufferedBody !== undefined) {
          initialOptions.body = bufferedBody;
        } else {
          initialOptions.body = request.body;
          (initialOptions as RequestInit & { duplex?: string }).duplex = 'half';
        }
      }

      response = await fetch(targetUrl, initialOptions);

      for (let hop = 0; ; hop++) {
        const locationHeader = response.headers.get('location');
        if (!REDIRECT_STATUSES.has(response.status) || !locationHeader) {
          break;
        }
        await response.body?.cancel();
        // The shared policy: no downgrade, no URL credentials, at most 10 hops, and none of
        // the API's headers (`ORIGIN_BOUND_HEADERS`) on a hop to another origin.
        const next = nextRedirectHop({
          hop,
          status: response.status,
          initialUrl,
          from: currentUrl,
          location: locationHeader,
          runtimeHandoff,
          headers: currentHeaders,
        });
        if ('refusal' in next) {
          throw new Error(next.refusal);
        }
        const location = next.url;
        const nextHeaders = next.headers;

        if (
          (response.status === 303 && currentMethod !== 'GET' && currentMethod !== 'HEAD') ||
          ((response.status === 301 || response.status === 302) && currentMethod === 'POST')
        ) {
          currentMethod = 'GET';
          currentHasBody = false;
          for (const header of BODY_HEADERS) {
            nextHeaders.delete(header);
          }
        }

        if (currentHasBody && bufferedBody === undefined) {
          throw new Error('Cannot replay streamed request body across redirect');
        }

        const hopOptions: RequestInit = {
          method: currentMethod,
          headers: nextHeaders,
          signal: request.signal,
          redirect: 'manual',
        };
        if (currentHasBody && bufferedBody !== undefined) {
          hopOptions.body = bufferedBody;
        }

        response = await fetch(location.toString(), hopOptions);
        currentUrl = location;
        currentHeaders = nextHeaders;
      }
    } catch (fetchError) {
      if (fetchError instanceof RequestBodyTooLargeError) {
        return new Response(
          JSON.stringify({
            error: 'Request body too large',
            details: fetchError.message,
          }),
          {
            status: 413,
            headers: { 'Content-Type': 'application/json' },
          },
        );
      }
      const errorMessage =
        fetchError instanceof Error
          ? fetchError.message
          : 'Unknown fetch error';
      return new Response(
        JSON.stringify({
          error: 'Failed to forward request to Notte API',
          details: errorMessage,
        }),
        {
          status: 502,
          headers: { 'Content-Type': 'application/json' },
        },
      );
    }

    // Step 7: Handle response
    const contentType = response.headers.get('content-type') || '';

    const isBinaryResponse =
      contentType.startsWith('image/') ||
      contentType.startsWith('video/') ||
      contentType.startsWith('audio/') ||
      contentType.includes('octet-stream');

    const isStreamingResponse = contentType.includes('text/event-stream');

    // For streaming responses, pass through the body with appropriate headers
    if (isStreamingResponse && response.body) {
      return new Response(response.body, {
        status: response.status,
        statusText: response.statusText,
        headers: responseHeaders(response, {
          'Content-Type': contentType,
          'Cache-Control': 'no-cache',
          Connection: 'keep-alive',
        }),
      });
    }

    // For all other responses with a body stream, pass it through directly
    if (response.body) {
      return new Response(response.body, {
        status: response.status,
        statusText: response.statusText,
        headers: responseHeaders(response, { 'Content-Type': contentType }),
      });
    }

    // Fallback for responses without a body stream: buffer appropriately
    if (isBinaryResponse) {
      const data = await response.arrayBuffer();
      return new Response(data, {
        status: response.status,
        statusText: response.statusText,
        headers: responseHeaders(response, { 'Content-Type': contentType }),
      });
    }

    // Fallback: buffer as text
    const data = await response.text();
    return new Response(data, {
      status: response.status,
      statusText: response.statusText,
      headers: responseHeaders(response, { 'Content-Type': contentType }),
    });
  } catch (error) {
    // NotteProxyAuthError from authenticate() → 401
    if (error instanceof NotteProxyAuthError) {
      return new Response(
        JSON.stringify({ error: error.message }),
        {
          status: 401,
          headers: { 'Content-Type': 'application/json' },
        },
      );
    }

    // Re-throw unexpected errors so the adapter layer can handle them
    throw error;
  }
}
