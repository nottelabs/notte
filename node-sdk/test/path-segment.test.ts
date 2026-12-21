// IDs are one URL path segment in hand-written and generated calls, as in Python's `path_segment`.
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { NotteClient } from '@/client';
import { InvalidRequestError } from '@/errors';
import { getSessionSteps } from '@/session-steps';

const json = (body: unknown) => new Response(JSON.stringify(body), { headers: { 'content-type': 'application/json' } });
const INVALID = ['', '.', '..', 'id\n', 'id\u0000', 'id\u007f'];

describe('path parameters', () => {
  let urls: string[];
  let client: NotteClient;
  beforeEach(() => {
    vi.stubEnv('NOTTE_SDK_DISABLE_VERSION_CHECK', '1');
    urls = [];
    vi.stubGlobal('fetch', vi.fn(async (request: Request) => {
      urls.push(request.url);
      return json({ steps: [], next_cursor: null });
    }));
    client = new NotteClient({ apiKey: 'test-key', baseUrl: 'https://api.example.test' }); // pragma: allowlist secret
  });
  afterEach(() => { vi.unstubAllGlobals(); vi.unstubAllEnvs(); vi.restoreAllMocks(); });

  it('escapes an ID into one segment', async () => {
    await getSessionSteps(client, '../../vaults/V/card#');
    await client.managedAuth.getOperation('../x?y').catch(() => undefined);
    expect(urls).toEqual([
      'https://api.example.test/sessions/..%2F..%2Fvaults%2FV%2Fcard%23/steps',
      'https://api.example.test/managed-auth/operations/..%2Fx%3Fy',
    ]);
  });

  it.each(INVALID)('refuses the hand-written ID %j before sending', async value => {
    await expect(getSessionSteps(client, value)).rejects.toBeInstanceOf(InvalidRequestError);
    await expect(client.managedAuth.checkConnection(value)).rejects.toBeInstanceOf(InvalidRequestError);
    await expect(client.managedAuth.getOperation(value)).rejects.toBeInstanceOf(InvalidRequestError);
    await expect(client.managedAuth.refreshConnection(value)).rejects.toBeInstanceOf(InvalidRequestError);
    expect(urls).toEqual([]);
  });

  it.each(INVALID)('refuses the generated-call ID %j before sending', async value => {
    await expect(client.secrets.delete(value)).rejects.toBeInstanceOf(InvalidRequestError);
    expect(urls).toEqual([]);
  });
});
