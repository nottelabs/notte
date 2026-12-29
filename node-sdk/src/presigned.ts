// Downloads from presigned storage URLs the API returns (function code, replay videos), the
// rule of Python's storage downloads: the URL must be HTTPS, or plain HTTP on a loopback host
// for local development, with no URL credentials, and no redirect is followed. Storage serves
// a presigned object itself, so a redirect means the URL or the answer is not what the API
// meant to hand out. Errors never name the URL: its query holds the signature.

import { NotteError } from '@/errors';
import { isLoopbackHttp } from '@/redirect-policy';

/** Why `url` must not be fetched as a presigned download, or `undefined` when it may be. */
function presignedUrlRefusal(url: string): string | undefined {
  let parsed: URL;
  try {
    parsed = new URL(url);
  } catch {
    return 'Refusing to download from an invalid URL';
  }
  if (parsed.protocol !== 'https:' && !isLoopbackHttp(parsed)) {
    return `Refusing to download from an insecure URL: ${parsed.protocol}//${parsed.host}`;
  }
  if (parsed.username || parsed.password) {
    return 'Refusing to download from a URL containing credentials';
  }
  return undefined;
}

/** `fetch` for a presigned download URL: refuses an insecure URL before sending it, and any redirect. */
export async function fetchPresigned(url: string, init: Omit<RequestInit, 'redirect'> = {}): Promise<Response> {
  const refusal = presignedUrlRefusal(url);
  if (refusal) {
    throw new NotteError(refusal);
  }
  const response = await fetch(url, { ...init, redirect: 'manual' });
  if (response.type === 'opaqueredirect' || (response.status >= 300 && response.status < 400)) {
    await response.body?.cancel();
    throw new NotteError('Refusing to follow a redirect from a presigned download URL');
  }
  return response;
}
