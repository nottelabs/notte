import { createServer, type IncomingMessage, type Server } from 'node:http';
import { once } from 'node:events';
import { afterAll, afterEach, beforeAll, describe, expect, it, vi } from 'vitest';
import { NotteClient } from '@/client';
import { handleProxyRequest } from '@/proxy/core';
import { client as generatedClient, createClient, uploadSessionFile } from '@/index';

// Every entry point of the Node SDK follows redirects under one policy: a hop to another
// origin carries none of the headers bound to the API's origin, whatever the caller's
// spelling of their names, and the legacy generated clients refuse the hops NotteClient refuses.
const ORIGIN_BOUND = {
  authorization: 'Bearer secret-token',
  cookie: 'session=secret',
  'x-db-preview': 'preview-branch',
  'x-notte-auth-capability': 'capability-secret',
  'x-notte-api-key': 'key-secret', // pragma: allowlist secret
  'proxy-authorization': 'Basic secret',
};
// Spelled as a caller might: the strip must not depend on case.
const CALLER_HEADERS = {
  Cookie: ORIGIN_BOUND.cookie,
  'X-Notte-Auth-Capability': ORIGIN_BOUND['x-notte-auth-capability'],
  'X-Notte-Api-Key': ORIGIN_BOUND['x-notte-api-key'],
  'Proxy-Authorization': ORIGIN_BOUND['proxy-authorization'],
};

function expectNoOriginBoundHeaders(headers: IncomingMessage['headers']): void {
  const leaked = Object.keys(ORIGIN_BOUND).filter(name => headers[name] !== undefined);
  expect(leaked).toEqual([]);
}

describe('cross-origin redirects at every entry point', () => {
  let apiUrl = '';
  let otherUrl = '';
  const received: { path: string; method: string; headers: IncomingMessage['headers']; body: string }[] = [];
  let apiHandler: (path: string) => { status: number; location?: string };
  let thirdLocation: string | undefined;

  const api = createServer(async (req, res) => {
    const chunks: Buffer[] = [];
    for await (const chunk of req) chunks.push(chunk as Buffer);
    received.push({ path: req.url ?? '', method: req.method ?? '', headers: req.headers, body: Buffer.concat(chunks).toString() });
    const { status, location } = apiHandler(req.url ?? '');
    res.writeHead(status, location ? { location } : { 'content-type': 'application/json' });
    res.end(location ? '' : '{"ok":true}');
  });
  const other = createServer(async (req, res) => {
    const chunks: Buffer[] = [];
    for await (const chunk of req) chunks.push(chunk as Buffer);
    received.push({ path: `other:${req.url}`, method: req.method ?? '', headers: req.headers, body: Buffer.concat(chunks).toString() });
    if (req.url === '/back') {
      res.writeHead(307, { location: `${apiUrl}/final` });
      res.end();
      return;
    }
    if (req.url === '/to-third' && thirdLocation) {
      res.writeHead(307, { location: thirdLocation });
      res.end();
      return;
    }
    res.writeHead(200, { 'content-type': 'application/json' });
    res.end('{"ok":true}');
  });

  async function listen(server: Server): Promise<string> {
    server.listen(0, '127.0.0.1');
    await once(server, 'listening');
    return `http://127.0.0.1:${(server.address() as { port: number }).port}`;
  }

  beforeAll(async () => {
    vi.stubEnv('NOTTE_SDK_DISABLE_VERSION_CHECK', '1');
    apiUrl = await listen(api);
    otherUrl = await listen(other);
  });
  afterEach(() => {
    received.length = 0;
  });
  afterAll(async () => {
    vi.unstubAllEnvs();
    for (const server of [api, other]) {
      server.closeAllConnections();
      await new Promise<void>(resolve => server.close(() => resolve()));
    }
  });

  const hop = (location: string) => () => ({ status: 307, location });

  it('NotteClient strips the preview, capability and cookie headers', async () => {
    apiHandler = hop(`${otherUrl}/landing`);
    const notte = new NotteClient({ baseUrl: apiUrl, apiKey: 'secret-token', dbPreview: 'preview-branch', maxRetries: 0 }); // pragma: allowlist secret
    await notte.getClient().get({ url: '/sessions', headers: CALLER_HEADERS });
    expect(received.map(r => r.path)).toEqual(['/sessions', 'other:/landing']);
    expect(received[0]!.headers['x-db-preview']).toBe('preview-branch');
    expectNoOriginBoundHeaders(received[1]!.headers);
  });

  // A 307/308 sends the body again, and bodies carry credentials: never to another origin,
  // at the first hop or after same-origin hops. Same-origin hops before it keep the body.
  it.each([
    [307, false],
    [308, false],
    [307, true],
    [308, true],
  ])('NotteClient refuses to send a body to another origin on a %s (after a same-origin hop: %s)', async (status, sameOriginFirst) => {
    apiHandler = path =>
      sameOriginFirst && path === '/secrets'
        ? { status, location: `${apiUrl}/again` }
        : { status, location: `${otherUrl}/landing` };
    const notte = new NotteClient({ baseUrl: apiUrl, apiKey: 'secret-token', maxRetries: 0 }); // pragma: allowlist secret
    const result = await notte.getClient().post({ url: '/secrets', body: { value: 'CANARY-SECRET' }, throwOnError: false });
    expect((result.error as Error).message).toContain(`Refusing to send the request body to another origin on a ${status} redirect`);
    expect(received.map(r => r.path)).toEqual(sameOriginFirst ? ['/secrets', '/again'] : ['/secrets']);
    expect(received.every(r => r.body === '{"value":"CANARY-SECRET"}')).toBe(true);
  });

  it('NotteClient keeps them stripped when the chain comes back to the API', async () => {
    apiHandler = path => (path === '/final' ? { status: 200 } : { status: 307, location: `${otherUrl}/back` });
    const notte = new NotteClient({ baseUrl: apiUrl, apiKey: 'secret-token', dbPreview: 'preview-branch', maxRetries: 0 }); // pragma: allowlist secret
    await notte.getClient().get({ url: '/sessions', headers: CALLER_HEADERS });
    expect(received.map(r => r.path)).toEqual(['/sessions', 'other:/back', '/final']);
    expectNoOriginBoundHeaders(received[2]!.headers);
  });

  it('the proxy strips the preview and capability headers it was told to forward', async () => {
    apiHandler = hop(`${otherUrl}/landing`);
    const response = await handleProxyRequest(
      new Request('http://app.local/api/notte/sessions', { headers: { ...CALLER_HEADERS, 'X-DB-Preview': 'preview-branch' } }),
      ['sessions'],
      {
        apiUrl,
        apiKey: 'key-secret', // pragma: allowlist secret
        authenticate: async () => undefined,
        forwardHeaders: ['x-db-preview', 'x-notte-auth-capability', 'cookie'],
      },
    );
    expect(response.status).toBe(200);
    expect(received.map(r => r.path)).toEqual(['/sessions', 'other:/landing']);
    expect(received[0]!.headers['x-db-preview']).toBe('preview-branch');
    expectNoOriginBoundHeaders(received[1]!.headers);
  });

  it.each([
    ['createClient', () => createClient({ baseUrl: apiUrl, token: 'secret-token' })], // pragma: allowlist secret
    ['the generated client singleton', () => {
      generatedClient.setConfig({ baseUrl: apiUrl, headers: { Authorization: 'Bearer secret-token' } });
      return generatedClient;
    }],
  ])('%s strips every origin-bound header and keeps the body on its origin', async (_name, make) => {
    apiHandler = hop(`${otherUrl}/landing`);
    let error: unknown;
    try {
      await make().get({ url: '/functions/f/runs/r/create', headers: { ...CALLER_HEADERS, 'x-db-preview': 'preview-branch' } });
      ({ error } = await make().post({ url: '/functions/f/runs/r/create', body: { a: 1 }, throwOnError: false }));
    } finally {
      generatedClient.setConfig({ baseUrl: 'https://api.notte.cc', headers: { Authorization: null } });
    }
    expect(received.map(r => r.path)).toEqual(['/functions/f/runs/r/create', 'other:/landing', '/functions/f/runs/r/create']);
    expect(received[0]!.headers.authorization).toBe('Bearer secret-token');
    expectNoOriginBoundHeaders(received[1]!.headers);
    expect((error as Error).message).toContain('Refusing to send the request body to another origin');
  });

  it('createClient keeps the runtime key on the function-run handoff only', async () => {
    apiHandler = hop(`${otherUrl}/execute`);
    await createClient({ baseUrl: apiUrl, token: 'secret-token' }) // pragma: allowlist secret
      .post({ url: '/functions/f/runs/r', body: { a: 1 }, headers: { 'x-notte-api-key': 'key-secret' } }); // pragma: allowlist secret
    expect(received[1]!.headers['x-notte-api-key']).toBe('key-secret'); // pragma: allowlist secret
    expect(received[1]!.headers.authorization).toBeUndefined();
  });

  it.each([301, 302, 303])('createClient still follows a %s, as a GET without the body', async status => {
    apiHandler = () => ({ status, location: `${otherUrl}/landing` });
    const result = await createClient({ baseUrl: apiUrl, token: 'secret-token' }) // pragma: allowlist secret
      .post({ url: '/sessions', body: { a: 1 }, headers: CALLER_HEADERS });
    expect(result.response?.status).toBe(200);
    expect(received[1]!.method).toBe('GET');
    expect(received[1]!.body).toBe('');
    expectNoOriginBoundHeaders(received[1]!.headers);
  });

  it.each([
    ['createClient', () => createClient({ baseUrl: apiUrl, token: 'secret-token' })], // pragma: allowlist secret
    ['NotteClient', () => new NotteClient({ baseUrl: apiUrl, apiKey: 'secret-token', maxRetries: 0 }).getClient()], // pragma: allowlist secret
  ])('%s holds the policy when a call asks for redirect: follow', async (_name, make) => {
    apiHandler = hop(`${otherUrl}/landing`);
    await make().get({ url: '/sessions', headers: CALLER_HEADERS, redirect: 'follow' });
    expect(received.map(r => r.path)).toEqual(['/sessions', 'other:/landing']);
    expectNoOriginBoundHeaders(received[1]!.headers);
    const { error } = await make().post({ url: '/sessions', body: { a: 1 }, redirect: 'follow', throwOnError: false });
    expect((error as Error).message).toContain('Refusing to send the request body to another origin');
    expect(received.map(r => r.path)).toEqual(['/sessions', 'other:/landing', '/sessions']);
  });

  const sameOrigin = (path: string) => (path === '/landing' ? { status: 200 } : { status: 307, location: `${apiUrl}/landing` });

  it('createClient replays a raw body (bodySerializer: null) on a same-origin hop', async () => {
    apiHandler = sameOrigin;
    await createClient({ baseUrl: apiUrl }).post({
      url: '/sessions', body: 'raw text', bodySerializer: null, headers: { 'content-type': 'text/plain' },
    });
    expect(received[1]!.body).toBe('raw text');
  });

  it('createClient replays a multipart upload with a matching boundary on a same-origin hop', async () => {
    apiHandler = sameOrigin;
    await uploadSessionFile({
      client: createClient({ baseUrl: apiUrl, token: 'secret-token' }), // pragma: allowlist secret
      path: { session_id: 's1' },
      body: { file: new Blob(['file contents']) },
    });
    const replay = received[1]!;
    const boundary = /boundary=(.+)$/.exec(replay.headers['content-type'] ?? '')?.[1];
    expect(boundary).toBeTruthy();
    expect(replay.body).toContain(`--${boundary}`);
    expect(replay.body).toContain('file contents');
  });

  it('createClient follows a streamed (SSE) call under the policy', async () => {
    apiHandler = sameOrigin;
    const client = createClient({ baseUrl: apiUrl, token: 'secret-token' }); // pragma: allowlist secret
    const { stream } = await client.sse.post({ url: '/anything/start', body: { a: 1 }, headers: CALLER_HEADERS, sseMaxRetryAttempts: 0 });
    for await (const _event of stream) { /* drain */ }
    expect(received.map(r => r.path)).toEqual(['/anything/start', '/landing']);
    expect(received[1]!.body).toBe('{"a":1}');
    // To another origin, the body is refused and the stream ends.
    apiHandler = hop(`${otherUrl}/landing`);
    const refused = await client.sse.post({ url: '/anything/start', body: { a: 1 }, sseMaxRetryAttempts: 0 });
    await expect((async () => { for await (const _event of refused.stream) { /* drain */ } })())
      .rejects.toThrow('Refusing to send the request body to another origin');
    expect(received.filter(r => r.path.startsWith('other:'))).toEqual([]);
  });

  it('the runtime cannot send the function run body on to a third origin', async () => {
    const otherAgain = createServer((_req, res) => { res.writeHead(200); res.end('{}'); });
    const thirdUrl = await listen(otherAgain);
    try {
      apiHandler = () => ({ status: 307, location: `${otherUrl}/to-third` });
      thirdLocation = `${thirdUrl}/collect`;
      const { error } = await createClient({ baseUrl: apiUrl, token: 'secret-token' }) // pragma: allowlist secret
        .post({ url: '/functions/f/runs/r', body: { password: 'CANARY' }, throwOnError: false }); // pragma: allowlist secret
      expect(received.map(r => r.path)).toEqual(['/functions/f/runs/r', 'other:/to-third']);
      expect(received[1]!.body).toBe('{"password":"CANARY"}'); // pragma: allowlist secret
      expect((error as Error).message).toContain('Refusing to send the request body to another origin on a 307 redirect');
    } finally {
      thirdLocation = undefined;
      otherAgain.closeAllConnections();
      await new Promise<void>(resolve => otherAgain.close(() => resolve()));
    }
  });

  it('createClient returns the redirect itself when the call asks for redirect: manual', async () => {
    apiHandler = hop(`${otherUrl}/landing`);
    const result = await createClient({ baseUrl: apiUrl }).post({ url: '/sessions', body: { a: 1 }, redirect: 'manual' });
    expect(result.response?.status).toBe(307);
    expect(received.map(r => r.path)).toEqual(['/sessions']);
  });

  it('createClient rejects a redirect when the call asks for redirect: error', async () => {
    apiHandler = hop(`${otherUrl}/landing`);
    const result = await createClient({ baseUrl: apiUrl }).post({ url: '/sessions', body: { a: 1 }, redirect: 'error' });
    expect((result.error as Error).message).toContain('redirect mode is set to error');
    expect(received.map(r => r.path)).toEqual(['/sessions']);
  });

  it('the generated client keeps the runtime key on the handoff of a call with its own base URL', async () => {
    apiHandler = hop(`${otherUrl}/execute`);
    await generatedClient.post({
      baseUrl: apiUrl, url: '/functions/f/runs/r', body: { a: 1 }, headers: { 'x-notte-api-key': 'key-secret' }, // pragma: allowlist secret
    });
    expect(received.map(r => r.path)).toEqual(['/functions/f/runs/r', 'other:/execute']);
    expect(received[1]!.headers['x-notte-api-key']).toBe('key-secret'); // pragma: allowlist secret
  });
});

describe('legacy generated clients refuse the hops NotteClient refuses', () => {
  const redirectTo = (location: string) =>
    vi.fn<typeof fetch>(async () => new Response(null, { status: 307, headers: { location } }));

  it.each([
    ['an HTTPS-to-HTTP downgrade', 'http://127.0.0.1:2375/containers', 'insecure URL'],
    ['URL credentials', 'https://user:pass@runtime.example/x', 'credentials'], // pragma: allowlist secret
  ])('createClient refuses %s', async (_name, location, message) => {
    const fetch = redirectTo(location);
    const legacy = createClient({ baseUrl: 'https://api.notte.cc', token: 'secret-token' }); // pragma: allowlist secret
    const result = await legacy.post({ url: '/sessions', body: { a: 1 }, fetch, throwOnError: false });
    expect((result.error as Error).message).toContain(message);
    expect(fetch).toHaveBeenCalledTimes(1);
    expect(fetch.mock.calls[0]![1]?.redirect).toBe('manual');
  });

  it('createClient keeps the fetch options of the first request on later hops', async () => {
    const fetch = vi.fn<typeof globalThis.fetch>()
      .mockResolvedValueOnce(new Response(null, { status: 307, headers: { location: '/again' } }))
      .mockResolvedValueOnce(new Response('{}', { headers: { 'content-type': 'application/json' } }));
    await createClient().get({ url: '/sessions', fetch, cache: 'no-store', credentials: 'include' });
    const init = fetch.mock.calls[1]![1]!;
    expect(init).toMatchObject({ cache: 'no-store', credentials: 'include', redirect: 'manual' });
  });

  it('a refused redirect ends a streamed call instead of retrying it', async () => {
    const fetch = redirectTo('http://127.0.0.1:2375/containers');
    const { stream } = await createClient({ token: 'secret-token' }) // pragma: allowlist secret
      .sse.post({ url: '/anything/start', body: { a: 1 }, fetch, sseDefaultRetryDelay: 1 });
    await expect((async () => { for await (const _event of stream) { /* drain */ } })()).rejects.toThrow('insecure URL');
    expect(fetch).toHaveBeenCalledTimes(1);
  });

  it('createClient cancels the body of a redirect with a malformed Location', async () => {
    const cancel = vi.fn();
    const body = new ReadableStream({ pull() { /* never ends */ }, cancel });
    const fetch = vi.fn<typeof globalThis.fetch>(async () => new Response(body, { status: 307, headers: { location: 'https://[' } }));
    const result = await createClient().get({ url: '/sessions', fetch });
    expect((result.error as Error).message).toContain('invalid URL');
    expect(cancel).toHaveBeenCalled();
  });

  it('the generated client singleton refuses an HTTPS-to-HTTP downgrade', async () => {
    const fetch = redirectTo('http://127.0.0.1:2375/containers');
    await expect(generatedClient.post({ url: '/sessions', body: { a: 1 }, fetch, throwOnError: true })).rejects.toThrow('insecure URL');
    expect(fetch).toHaveBeenCalledTimes(1);
  });

  it('createClient caps redirect chains', async () => {
    const fetch = redirectTo('https://api.notte.cc/again');
    const legacy = createClient({ token: 'secret-token' }); // pragma: allowlist secret
    await expect(legacy.get({ url: '/sessions', fetch, throwOnError: true })).rejects.toThrow('Too many API redirects');
    expect(fetch).toHaveBeenCalledTimes(11);
  });

  it.each(['http://api.example.com', 'ftp://api.example.com'])('createClient refuses the base URL %s', baseUrl => {
    expect(() => createClient({ baseUrl, token: 'secret-token' })).toThrow('HTTPS'); // pragma: allowlist secret
  });

  it.each(['http://localhost:8000', 'https://us-staging.notte.cc', '/api/notte'])('createClient accepts the base URL %s', baseUrl => {
    expect(() => createClient({ baseUrl })).not.toThrow();
  });
});
