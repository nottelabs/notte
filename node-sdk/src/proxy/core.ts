import { validatePath, DEFAULT_ALLOWED_PATTERNS } from './patterns';
import type { NotteProxyConfig } from './types';
import { NotteProxyAuthError } from './types';
import { ACCEPT_RUN_STATUSES_HEADER } from '../run-statuses';
import { defaultApiUrl } from '../region';

const DEFAULT_FORWARD_HEADERS = ['content-type', 'accept', ACCEPT_RUN_STATUSES_HEADER];
const METHODS_WITH_BODY = ['POST', 'PUT', 'PATCH'];
const REDIRECT_STATUSES = new Set([301, 302, 303, 307, 308]);
const CROSS_ORIGIN_STRIPPED_HEADERS = ['Authorization', 'Proxy-Authorization', 'Cookie', 'Host'];
const BODY_HEADERS = [
  'content-type',
  'content-length',
  'content-encoding',
  'content-language',
  'content-location',
];
const LOOPBACK_HOSTS = new Set(['localhost', '127.0.0.1', '[::1]']);
const MAX_REDIRECTS = 10;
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

/** The proxied response's headers: `headers`, plus the upstream headers the client reads. */
function responseHeaders(upstream: globalThis.Response, headers: Record<string, string>): Headers {
  const result = new Headers(headers);
  for (const name of FORWARDED_RESPONSE_HEADERS) {
    const value = upstream.headers.get(name);
    if (value !== null) result.set(name, value);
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
    // Without a configured URL, the forwarded key's region picks the API.
    const apiUrl = (config.apiUrl || defaultApiUrl(apiKey)).replace(/\/$/, '');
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
      const parsedApiUrl = new URL(apiUrl);
      const initialUrl = new URL(targetUrl);
      // Only the configured API's execution endpoint can delegate runtime
      // authentication. Its first HTTPS redirect is the runtime handoff, not
      // a blanket trust in arbitrary API redirects.
      const executionPrefix = `${parsedApiUrl.pathname.replace(/\/$/, '')}/functions/`;
      const executionPath = initialUrl.pathname.startsWith(executionPrefix)
        ? initialUrl.pathname.slice(executionPrefix.length)
        : '';
      const runtimeHandoff =
        request.method === 'POST' &&
        initialUrl.origin === parsedApiUrl.origin &&
        /^[^/]+\/runs\/[^/]+$/.test(executionPath) &&
        !executionPath.endsWith('/create');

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
        if (hop >= MAX_REDIRECTS) {
          throw new Error('Too many API redirects');
        }

        const location = new URL(locationHeader, currentUrl);
        const loopback = LOOPBACK_HOSTS.has(location.hostname);
        if (location.protocol !== 'https:' && !(location.protocol === 'http:' && loopback)) {
          throw new Error(`Refusing to follow a redirect to an insecure URL: ${location.origin}`);
        }
        if (location.username || location.password) {
          throw new Error('Refusing to follow a redirect containing URL credentials');
        }

        const preservesMethod = response.status === 307 || response.status === 308;
        const nextHeaders = new Headers(currentHeaders);
        if (location.origin !== currentUrl.origin) {
          for (const header of CROSS_ORIGIN_STRIPPED_HEADERS) {
            nextHeaders.delete(header);
          }
          const localHandoff =
            location.protocol === 'http:' &&
            initialUrl.protocol === 'http:' &&
            LOOPBACK_HOSTS.has(initialUrl.hostname) &&
            loopback;
          if (!(hop === 0 && preservesMethod && runtimeHandoff && (location.protocol === 'https:' || localHandoff))) {
            nextHeaders.delete('x-notte-api-key');
          }
        }
        // A runtime cannot delegate the key again, even to another path on
        // its own origin. Handle every hop ourselves so fetch cannot leak it.
        if (hop > 0) {
          nextHeaders.delete('x-notte-api-key');
        }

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
