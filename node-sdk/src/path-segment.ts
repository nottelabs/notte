import { InvalidRequestError } from '@/errors';

/**
 * Throw unless `value` can be one URL path segment, as Python's `path_segment` does.
 *
 * `encodeURIComponent` escapes `/`, `?`, `#` and `%`, but leaves `.` and `..` alone, and
 * `new URL` resolves those, so the request would climb the path. Empty IDs and IDs with
 * control characters are refused too.
 */
export function checkPathParam(value: string): string {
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
export function pathSegment(value: string): string {
  return encodeURIComponent(checkPathParam(value));
}

/** Check every string path parameter of a generated call before its URL is sent. */
export function checkPathParams(path: unknown): void {
  if (path === null || typeof path !== 'object') return;
  for (const value of Object.values(path)) {
    if (typeof value === 'string') checkPathParam(value);
  }
}
