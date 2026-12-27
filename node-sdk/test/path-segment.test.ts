// IDs are one URL path segment in hand-written and generated calls, as in Python's `path_segment`.
import fs from 'node:fs';
import path from 'node:path';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { NotteClient } from '@/client';
import { InvalidRequestError } from '@/errors';
import { getSessionSteps } from '@/session-steps';
import { createClient } from '@/index';
import { client as exportedClient } from '@/lib/client/client.gen';
import { listFunctionRunsByFunctionId, sessionStatus, sessionStop, vaultDelete } from '@/lib/client/sdk.gen';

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

// Only a string is one path segment: an object's keys reach the URL unencoded, an array
// is joined, and a number or boolean is no ID. A JavaScript caller or an untyped request
// field can pass any of them, so every one is refused before a request is built.
const NOT_STRINGS: unknown[] = [
  { '../../vaults/V#': '' },
  { a: 'b', c: 'd' },
  ['..'],
  ['a', 'b'],
  [],
  12,
  NaN,
  true,
  { toString: () => 'id' },
  Object.assign(Object.create(null), { '../x#': '' }),
  new String('id'),
  Symbol('id'),
  10n,
];
const label = (value: unknown) => {
  if (typeof value === 'symbol' || typeof value === 'bigint') return String(value);
  try { return JSON.stringify(value) ?? String(value); } catch { return Object.prototype.toString.call(value); }
};

describe('path parameters that are not strings', () => {
  let urls: string[];
  beforeEach(() => {
    vi.stubEnv('NOTTE_SDK_DISABLE_VERSION_CHECK', '1');
    urls = [];
    vi.stubGlobal('fetch', vi.fn(async (request: Request) => {
      urls.push(request.url);
      return json({});
    }));
  });
  afterEach(() => { vi.unstubAllGlobals(); vi.unstubAllEnvs(); vi.restoreAllMocks(); });

  const cases = NOT_STRINGS.map(value => [label(value), value] as const);
  // The generated serializer cannot even turn a symbol into a URL: it throws its own
  // TypeError before the request exists. Every other value reaches the path check.
  const refusal = (value: unknown) => typeof value === 'symbol' ? TypeError : InvalidRequestError;

  it.each(cases)('refuses %s in a generated NotteClient call before sending', async (_, value) => {
    const client = new NotteClient({ apiKey: 'test-key', baseUrl: 'https://api.example.test' }); // pragma: allowlist secret
    const id = value as string;
    await expect(client.sessions.stop(id)).rejects.toBeInstanceOf(refusal(value));
    await expect(client.vaults.delete(id)).rejects.toBeInstanceOf(refusal(value));
    await expect(client.Files('s-1').download(id)).rejects.toBeInstanceOf(refusal(value));
    await expect(client.Files('s-1').delete(id)).rejects.toBeInstanceOf(refusal(value));
    await expect(client.Files(id).list()).rejects.toBeInstanceOf(refusal(value));
    expect(urls).toEqual([]);
  });

  it.each(cases)('refuses %s in a hand-written call before sending', async (_, value) => {
    const client = new NotteClient({ apiKey: 'test-key', baseUrl: 'https://api.example.test' }); // pragma: allowlist secret
    const id = value as string;
    await expect(getSessionSteps(client, id)).rejects.toBeInstanceOf(InvalidRequestError);
    await expect(client.managedAuth.checkConnection(id)).rejects.toBeInstanceOf(InvalidRequestError);
    await expect(client.managedAuth.getOperation(id)).rejects.toBeInstanceOf(InvalidRequestError);
    await expect(client.managedAuth.reauthenticateConnection(id)).rejects.toBeInstanceOf(InvalidRequestError);
    expect(urls).toEqual([]);
  });

  it.each(cases)('refuses %s in calls through createClient() and the exported client', async (_, value) => {
    const legacy = createClient({ baseUrl: 'https://api.example.test', token: 'test-key' }); // pragma: allowlist secret
    const id = value as string;
    await expect(sessionStop({ client: legacy, path: { session_id: id }, throwOnError: true }))
      .rejects.toBeInstanceOf(refusal(value));
    await expect(vaultDelete({ client: legacy, path: { vault_id: id }, throwOnError: true }))
      .rejects.toBeInstanceOf(refusal(value));
    const previous = exportedClient.getConfig().baseUrl;
    exportedClient.setConfig({ baseUrl: 'https://api.example.test' });
    try {
      await expect(sessionStatus({ path: { session_id: id }, throwOnError: true })).rejects.toBeInstanceOf(refusal(value));
    } finally {
      exportedClient.setConfig({ baseUrl: previous });
    }
    expect(urls).toEqual([]);
  });

  it.each(INVALID)('refuses the string %j through createClient() and the exported client', async value => {
    const legacy = createClient({ baseUrl: 'https://api.example.test' });
    await expect(sessionStop({ client: legacy, path: { session_id: value }, throwOnError: true }))
      .rejects.toBeInstanceOf(InvalidRequestError);
    const previous = exportedClient.getConfig().baseUrl;
    exportedClient.setConfig({ baseUrl: 'https://api.example.test' });
    try {
      await expect(sessionStatus({ path: { session_id: value }, throwOnError: true })).rejects.toBeInstanceOf(InvalidRequestError);
    } finally {
      exportedClient.setConfig({ baseUrl: previous });
    }
    expect(urls).toEqual([]);
  });

  it('still escapes a string ID into one segment through every client', async () => {
    const legacy = createClient({ baseUrl: 'https://api.example.test' });
    await sessionStop({ client: legacy, path: { session_id: '../../vaults/V#' }, throwOnError: true });
    const previous = exportedClient.getConfig().baseUrl;
    exportedClient.setConfig({ baseUrl: 'https://api.example.test' });
    try {
      await sessionStatus({ path: { session_id: '../x?y' }, throwOnError: true });
    } finally {
      exportedClient.setConfig({ baseUrl: previous });
    }
    expect(urls).toEqual([
      'https://api.example.test/sessions/..%2F..%2Fvaults%2FV%23/stop',
      'https://api.example.test/sessions/..%2Fx%3Fy',
    ]);
  });

  it('returns the refusal as the call error when the call does not throw on errors', async () => {
    const legacy = createClient({ baseUrl: 'https://api.example.test' });
    const result = await sessionStop({ client: legacy, path: { session_id: ['..'] as unknown as string } });
    expect(result.error).toBeInstanceOf(InvalidRequestError);
    expect(urls).toEqual([]);
  });

  it('ends a streamed call with the refusal instead of retrying it', async () => {
    const legacy = createClient({ baseUrl: 'https://api.example.test' });
    const { stream } = await legacy.sse.get({ url: '/sse/{id}', path: { id: 12 }, sseDefaultRetryDelay: 1 });
    await expect(stream.next()).rejects.toBeInstanceOf(InvalidRequestError);
    expect(urls).toEqual([]);
  });

  it('leaves a missing optional path value as the generated client always has', async () => {
    const client = new NotteClient({ apiKey: 'test-key', baseUrl: 'https://api.example.test' }); // pragma: allowlist secret
    await listFunctionRunsByFunctionId({ client: client.getClient(), path: { function_id: null }, throwOnError: true });
    expect(urls).toEqual(['https://api.example.test/functions/%7Bfunction_id%7D/runs']);
  });
});

describe('generated clients', () => {
  it('are all created by createCheckedClient', () => {
    // A client made with the generated `createClient` directly would skip the path check.
    const root = path.resolve(__dirname, '../src');
    const offenders: string[] = [];
    const walk = (dir: string) => {
      for (const entry of fs.readdirSync(dir, { withFileTypes: true })) {
        const file = path.join(dir, entry.name);
        if (entry.isDirectory()) {
          if (file !== path.join(root, 'lib')) walk(file);
        } else if (/\.tsx?$/.test(entry.name) && file !== path.join(root, 'path-segment.ts')) {
          const source = fs.readFileSync(file, 'utf8');
          const imports = /import\s*\{[^}]*\bcreateClient\b[^}]*\}\s*from\s*['"][^'"]*lib\/client(?:\/client)?(?:\/index)?['"]/.test(source);
          if (imports) offenders.push(path.relative(root, file));
        }
      }
    };
    walk(root);
    expect(offenders).toEqual([]);
  });
});
