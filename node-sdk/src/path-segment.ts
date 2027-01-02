import { terminal } from '@/api-redirects';
import { InvalidRequestError } from '@/errors';
import { type Client, type Config, createClient } from '@/lib/client/client';

/** How a refused value is named in the error, without its contents. */
function kind(value: unknown): string {
  if (value === null) return 'null';
  if (Array.isArray(value)) return 'an array';
  return typeof value === 'object' ? 'an object' : `a ${typeof value}`;
}

/**
 * Throw unless `value` can be one URL path segment, as Python's `path_segment` does.
 *
 * Only a string is an ID: the generated serializer writes an object's keys into the URL
 * unencoded and joins an array's items, so either can climb the path. A JavaScript caller
 * or an untyped request field can pass them whatever the TypeScript types say.
 * `encodeURIComponent` escapes `/`, `?`, `#` and `%`, but leaves `.` and `..` alone, and
 * `new URL` resolves those, so the request would climb the path. Empty IDs and IDs with
 * control characters are refused too.
 */
export function checkPathParam(value: unknown): string {
  if (typeof value !== 'string') {
    throw new InvalidRequestError(`Invalid path parameter: an ID must be a string, not ${kind(value)}`);
  }
  if (value === '' || value === '.' || value === '..') {
    throw new InvalidRequestError(`Invalid path parameter ${JSON.stringify(value)}: an ID cannot be empty, '.' or '..'`);
  }
  // eslint-disable-next-line no-control-regex
  if (/[\u0000-\u001f\u007f-\u009f]/.test(value)) {
    throw new InvalidRequestError(`Invalid path parameter ${JSON.stringify(value)}: an ID cannot contain control characters`);
  }
  return value;
}

/** `value`, checked by `checkPathParam`, encoded as exactly one URL path segment. */
export function pathSegment(value: unknown): string {
  return encodeURIComponent(checkPathParam(value));
}

/**
 * Check every path parameter of a generated call before its URL is sent. A missing value
 * (`undefined` or `null`) is left to the generated client, which keeps the placeholder.
 */
export function checkPathParams(path: unknown): void {
  if (path === null || typeof path !== 'object') return;
  for (const value of Object.values(path)) {
    if (value !== undefined && value !== null) checkPathParam(value);
  }
}

/**
 * Refuse a generated call whose path parameters are not single segments. Installed as the
 * client's first request interceptor, so no other interceptor sees the call, and before
 * anything is sent. It runs after the generated client built the URL: a value that cannot
 * be written as text at all (a symbol, an object whose `toString` throws) fails there first,
 * with its own error, and is never sent either. The refusal ends a streamed (SSE) call
 * instead of being retried.
 */
export function installPathCheck(client: Client): Client {
  client.interceptors.request.use((request, opts) => {
    try {
      checkPathParams(opts.path);
    } catch (error) {
      throw error instanceof Error ? terminal(error) : error;
    }
    return request;
  });
  return client;
}

/**
 * A generated API client with the path check installed. Every client the SDK creates comes
 * from here (`test/path-segment.test.ts` checks that nothing else calls `createClient`).
 */
export function createCheckedClient(config?: Config): Client {
  return installPathCheck(createClient(config));
}
