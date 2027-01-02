import http from 'node:http';
import type { AddressInfo } from 'node:net';
import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest';
import { handleProxyRequest } from '@/proxy/core';
import type { NotteProxyConfig } from '@/proxy/types';
import { NotteProxyAuthError } from '@/proxy/types';
import { NotteClient } from '@/client';
import { FunctionRunRejectedError } from '@/errors';

// Helper to create a Request object
function makeRequest(
  path: string,
  options: {
    method?: string;
    body?: string;
    headers?: Record<string, string>;
  } = {},
): Request {
  const { method = 'GET', body, headers = {} } = options;
  return new Request(`http://localhost:3000/api/notte/${path}`, {
    method,
    body: method !== 'GET' && method !== 'DELETE' ? body : undefined,
    headers: {
      'content-type': 'application/json',
      ...headers,
    },
  });
}

function baseConfig(overrides: Partial<NotteProxyConfig> = {}): NotteProxyConfig {
  return {
    authenticate: async () => {},
    apiKey: 'test-api-key', // pragma: allowlist secret
    apiUrl: 'https://mock-api.notte.cc',
    ...overrides,
  };
}

describe('handleProxyRequest', () => {
  const originalFetch = globalThis.fetch;

  beforeEach(() => {
    // Mock global fetch
    globalThis.fetch = vi.fn();
  });

  afterEach(() => {
    globalThis.fetch = originalFetch;
  });

  it('rejects requests without caller authentication even with a server key', async () => {
    const response = await handleProxyRequest(makeRequest('sessions'), ['sessions'], baseConfig({ authenticate: undefined }));
    expect(response.status).toBe(401);
    expect(globalThis.fetch).not.toHaveBeenCalled();
  });

  describe('path validation', () => {
    it('should return 400 for invalid paths', async () => {
      const request = makeRequest('unknown/endpoint');
      const response = await handleProxyRequest(request, ['unknown', 'endpoint'], baseConfig());

      expect(response.status).toBe(400);
      const body = await response.json();
      expect(body.error).toBe('Invalid API endpoint');
    });

    it.each([
      ['encoded dot-dot segment', ['sessions', '%2e%2e', 'stop']],
      ['backslash traversal', ['sessions', '%2e%2e\\metrics']],
      ['URL-stripped tab traversal', ['sessions', '.\t.\\metrics']],
      ['fragment truncation', ['functions', 'fn-1#', 'runs', 'start']],
    ])('should return 400 and never fetch for %s', async (_label, segments) => {
      const request = makeRequest(segments.map(encodeURIComponent).join('/'));
      const response = await handleProxyRequest(request, segments, baseConfig());

      expect(response.status).toBe(400);
      expect(globalThis.fetch).not.toHaveBeenCalled();
    });

    it('should allow valid paths', async () => {
      vi.mocked(globalThis.fetch).mockResolvedValue(
        new Response(JSON.stringify({ ok: true }), {
          headers: { 'content-type': 'application/json' },
        }),
      );

      const request = makeRequest('sessions/start');
      const response = await handleProxyRequest(request, ['sessions', 'start'], baseConfig());

      expect(response.status).toBe(200);
    });

    it('should skip validation when allowedPatterns is false', async () => {
      vi.mocked(globalThis.fetch).mockResolvedValue(
        new Response(JSON.stringify({ ok: true }), {
          headers: { 'content-type': 'application/json' },
        }),
      );

      const request = makeRequest('any/custom/path');
      const response = await handleProxyRequest(
        request,
        ['any', 'custom', 'path'],
        baseConfig({ allowedPatterns: false }),
      );

      expect(response.status).toBe(200);
    });

    it('should use custom allowedPatterns when provided', async () => {
      vi.mocked(globalThis.fetch).mockResolvedValue(
        new Response(JSON.stringify({ ok: true }), {
          headers: { 'content-type': 'application/json' },
        }),
      );

      const customPatterns = [/^custom\/route$/];
      const request = makeRequest('custom/route');
      const response = await handleProxyRequest(
        request,
        ['custom', 'route'],
        baseConfig({ allowedPatterns: customPatterns }),
      );

      expect(response.status).toBe(200);
    });
  });

  describe('authentication', () => {
    it('should use the default apiKey', async () => {
      vi.mocked(globalThis.fetch).mockResolvedValue(
        new Response(JSON.stringify({ ok: true }), {
          headers: { 'content-type': 'application/json' },
        }),
      );

      const request = makeRequest('sessions');
      await handleProxyRequest(request, ['sessions'], baseConfig());

      expect(globalThis.fetch).toHaveBeenCalledWith(
        'https://mock-api.notte.cc/sessions',
        expect.objectContaining({
          headers: expect.any(Headers),
        }),
      );

      const calledHeaders = vi.mocked(globalThis.fetch).mock.calls[0]?.[1]?.headers as Headers;
      expect(calledHeaders.get('Authorization')).toBe('Bearer test-api-key');
    });

    it('should override apiKey when authenticate returns a string', async () => {
      vi.mocked(globalThis.fetch).mockResolvedValue(
        new Response(JSON.stringify({ ok: true }), {
          headers: { 'content-type': 'application/json' },
        }),
      );

      const request = makeRequest('sessions');
      await handleProxyRequest(
        request,
        ['sessions'],
        baseConfig({
          authenticate: async () => 'user-specific-key',
        }),
      );

      const calledHeaders = vi.mocked(globalThis.fetch).mock.calls[0]?.[1]?.headers as Headers;
      expect(calledHeaders.get('Authorization')).toBe('Bearer user-specific-key');
      expect(calledHeaders.get('x-notte-api-key')).toBe('user-specific-key');
    });

    it('should use default apiKey when authenticate returns void', async () => {
      vi.mocked(globalThis.fetch).mockResolvedValue(
        new Response(JSON.stringify({ ok: true }), {
          headers: { 'content-type': 'application/json' },
        }),
      );

      const request = makeRequest('sessions');
      await handleProxyRequest(
        request,
        ['sessions'],
        baseConfig({
          authenticate: async () => {
            // validation passes, return void
          },
        }),
      );

      const calledHeaders = vi.mocked(globalThis.fetch).mock.calls[0]?.[1]?.headers as Headers;
      expect(calledHeaders.get('Authorization')).toBe('Bearer test-api-key');
    });

    it('should return 401 when authenticate throws NotteProxyAuthError', async () => {
      const request = makeRequest('sessions');
      const response = await handleProxyRequest(
        request,
        ['sessions'],
        baseConfig({
          authenticate: async () => {
            throw new NotteProxyAuthError('Access denied');
          },
        }),
      );

      expect(response.status).toBe(401);
      const body = await response.json();
      expect(body.error).toBe('Access denied');
    });

    it('should re-throw non-auth errors from authenticate', async () => {
      const request = makeRequest('sessions');
      await expect(
        handleProxyRequest(
          request,
          ['sessions'],
          baseConfig({
            authenticate: async () => {
              throw new Error('Some unexpected error');
            },
          }),
        ),
      ).rejects.toThrow('Some unexpected error');
    });
  });

  describe('request forwarding', () => {
    it('should build the correct target URL', async () => {
      vi.mocked(globalThis.fetch).mockResolvedValue(
        new Response(JSON.stringify({ ok: true }), {
          headers: { 'content-type': 'application/json' },
        }),
      );

      const request = makeRequest('sessions/start');
      await handleProxyRequest(request, ['sessions', 'start'], baseConfig());

      expect(globalThis.fetch).toHaveBeenCalledWith(
        'https://mock-api.notte.cc/sessions/start',
        expect.anything(),
      );
    });

    it('should forward query parameters', async () => {
      vi.mocked(globalThis.fetch).mockResolvedValue(
        new Response(JSON.stringify({ ok: true }), {
          headers: { 'content-type': 'application/json' },
        }),
      );

      const request = new Request('http://localhost:3000/api/notte/sessions?limit=10&offset=0', {
        method: 'GET',
        headers: { 'content-type': 'application/json' },
      });
      await handleProxyRequest(request, ['sessions'], baseConfig());

      const calledUrl = vi.mocked(globalThis.fetch).mock.calls[0]?.[0] as string;
      expect(calledUrl).toBe('https://mock-api.notte.cc/sessions?limit=10&offset=0');
    });

    it('should forward body for POST requests', async () => {
      vi.mocked(globalThis.fetch).mockResolvedValue(
        new Response(JSON.stringify({ session_id: '123' }), {
          headers: { 'content-type': 'application/json' },
        }),
      );

      const bodyPayload = JSON.stringify({ idle_timeout_minutes: 15 });
      const request = makeRequest('sessions/start', {
        method: 'POST',
        body: bodyPayload,
      });
      await handleProxyRequest(request, ['sessions', 'start'], baseConfig());

      const calledOptions = vi.mocked(globalThis.fetch).mock.calls[0]?.[1] as RequestInit;
      expect(calledOptions.method).toBe('POST');
      expect(calledOptions.body).toBeInstanceOf(ReadableStream);
    });

    it('should forward body for PUT requests', async () => {
      vi.mocked(globalThis.fetch).mockResolvedValue(
        new Response(JSON.stringify({ ok: true }), {
          headers: { 'content-type': 'application/json' },
        }),
      );

      const bodyPayload = JSON.stringify({ name: 'updated' });
      const request = makeRequest('workflows/wf-123', {
        method: 'PUT',
        body: bodyPayload,
      });
      await handleProxyRequest(
        request,
        ['workflows', 'wf-123'],
        baseConfig({ allowedPatterns: false }),
      );

      const calledOptions = vi.mocked(globalThis.fetch).mock.calls[0]?.[1] as RequestInit;
      expect(calledOptions.method).toBe('PUT');
      expect(calledOptions.body).toBeInstanceOf(ReadableStream);
    });

    it('should NOT forward body for GET requests', async () => {
      vi.mocked(globalThis.fetch).mockResolvedValue(
        new Response(JSON.stringify({ ok: true }), {
          headers: { 'content-type': 'application/json' },
        }),
      );

      const request = makeRequest('sessions');
      await handleProxyRequest(request, ['sessions'], baseConfig());

      const calledOptions = vi.mocked(globalThis.fetch).mock.calls[0]?.[1] as RequestInit;
      expect(calledOptions.body).toBeUndefined();
    });

    it('should NOT forward body for DELETE requests', async () => {
      vi.mocked(globalThis.fetch).mockResolvedValue(
        new Response(JSON.stringify({ ok: true }), {
          headers: { 'content-type': 'application/json' },
        }),
      );

      const request = makeRequest('sessions/abc-123/stop', { method: 'DELETE' });
      await handleProxyRequest(request, ['sessions', 'abc-123', 'stop'], baseConfig());

      const calledOptions = vi.mocked(globalThis.fetch).mock.calls[0]?.[1] as RequestInit;
      expect(calledOptions.body).toBeUndefined();
    });
  });

  describe('headers', () => {
    it('should set x-notte-request-origin header', async () => {
      vi.mocked(globalThis.fetch).mockResolvedValue(
        new Response(JSON.stringify({ ok: true }), {
          headers: { 'content-type': 'application/json' },
        }),
      );

      const request = makeRequest('sessions');
      await handleProxyRequest(request, ['sessions'], baseConfig());

      const calledHeaders = vi.mocked(globalThis.fetch).mock.calls[0]?.[1]?.headers as Headers;
      expect(calledHeaders.get('x-notte-request-origin')).toBe('sdk-proxy');
    });

    it('should use custom requestOrigin', async () => {
      vi.mocked(globalThis.fetch).mockResolvedValue(
        new Response(JSON.stringify({ ok: true }), {
          headers: { 'content-type': 'application/json' },
        }),
      );

      const request = makeRequest('sessions');
      await handleProxyRequest(
        request,
        ['sessions'],
        baseConfig({ requestOrigin: 'my-app' }),
      );

      const calledHeaders = vi.mocked(globalThis.fetch).mock.calls[0]?.[1]?.headers as Headers;
      expect(calledHeaders.get('x-notte-request-origin')).toBe('my-app');
    });

    it('should forward default headers (content-type, accept)', async () => {
      vi.mocked(globalThis.fetch).mockResolvedValue(
        new Response(JSON.stringify({ ok: true }), {
          headers: { 'content-type': 'application/json' },
        }),
      );

      const request = new Request('http://localhost:3000/api/notte/sessions', {
        headers: {
          'content-type': 'application/json',
          accept: 'application/json',
        },
      });
      await handleProxyRequest(request, ['sessions'], baseConfig());

      const calledHeaders = vi.mocked(globalThis.fetch).mock.calls[0]?.[1]?.headers as Headers;
      expect(calledHeaders.get('content-type')).toBe('application/json');
      expect(calledHeaders.get('accept')).toBe('application/json');
    });

    it('should forward custom headers when specified', async () => {
      vi.mocked(globalThis.fetch).mockResolvedValue(
        new Response(JSON.stringify({ ok: true }), {
          headers: { 'content-type': 'application/json' },
        }),
      );

      const request = new Request('http://localhost:3000/api/notte/sessions', {
        headers: {
          'content-type': 'application/json',
          'x-custom-header': 'custom-value',
        },
      });
      await handleProxyRequest(
        request,
        ['sessions'],
        baseConfig({ forwardHeaders: ['content-type', 'x-custom-header'] }),
      );

      const calledHeaders = vi.mocked(globalThis.fetch).mock.calls[0]?.[1]?.headers as Headers;
      expect(calledHeaders.get('x-custom-header')).toBe('custom-value');
    });
  });

  describe('the rejected run status opt-in', () => {
    // NotteClient asks for the `rejected` status on functions requests. Dropping
    // the header here would make runs through the proxy report deliberate
    // refusals as `failed`.
    const OPT_IN = 'x-notte-accept-run-statuses';
    const upstreamHeaders = () => vi.mocked(globalThis.fetch).mock.calls[0]?.[1]?.headers as Headers;
    const runRequest = (headers: Record<string, string>) =>
      new Request('http://localhost:3000/api/notte/functions/fn-1/runs/run-1', { method: 'POST', body: '{}', headers });

    beforeEach(() => {
      vi.mocked(globalThis.fetch).mockResolvedValue(
        new Response(JSON.stringify({ ok: true }), { headers: { 'content-type': 'application/json' } }),
      );
    });

    it('forwards it by default', async () => {
      await handleProxyRequest(runRequest({ [OPT_IN]: 'rejected' }), ['functions', 'fn-1', 'runs', 'run-1'], baseConfig());

      expect(upstreamHeaders().get(OPT_IN)).toBe('rejected');
    });

    it('forwards it alongside a caller-configured list, which keeps working', async () => {
      await handleProxyRequest(
        runRequest({ [OPT_IN]: 'rejected', 'x-custom-header': 'custom-value' }),
        ['functions', 'fn-1', 'runs', 'run-1'],
        baseConfig({ forwardHeaders: ['content-type', 'x-custom-header'] }),
      );

      expect(upstreamHeaders().get(OPT_IN)).toBe('rejected');
      expect(upstreamHeaders().get('x-custom-header')).toBe('custom-value');
      expect(upstreamHeaders().get('accept')).toBeNull();
    });

    it('does not add it to a request that did not ask', async () => {
      await handleProxyRequest(runRequest({}), ['functions', 'fn-1', 'runs', 'run-1'], baseConfig());

      expect(upstreamHeaders().has(OPT_IN)).toBe(false);
    });

    it('lets a client behind the proxy receive a rejected run as FunctionRunRejectedError', async () => {
      const error = {
        kind: 'expected', type: 'AccountNotUnique', mro: ['AccountNotUnique', 'ValueError', 'ExpectedFunctionError'],
        code: 'account_not_unique', message: '2 accounts match this phone number',
        heal: false, retry: false, status_code: 409, source: 'class',
      };
      const upstream: Request[] = [];
      // One fetch serves both hops: the client calls the app's proxy route,
      // and the proxy calls the API, which answers `rejected` only when asked.
      vi.mocked(globalThis.fetch).mockImplementation(async (input, init) => {
        const request = new Request(input, init);
        const url = new URL(request.url);
        if (url.host === 'app.example.com') {
          const segments = url.pathname.replace(/^\/api\/notte\//, '').split('/');
          return handleProxyRequest(request, segments, baseConfig());
        }
        upstream.push(request);
        if (url.pathname.endsWith('/runs/create')) {
          return Response.json({ function_id: 'fn-1', function_run_id: 'run-1', created_at: '2026-01-01T00:00:00Z', status: 'created' });
        }
        const rejected = request.headers.get(OPT_IN) === 'rejected';
        return Response.json({
          function_id: 'fn-1', function_run_id: 'run-1', session_id: null,
          status: rejected ? 'rejected' : 'failed',
          result: 'AccountNotUnique: 2 accounts match this phone number', error,
        });
      });
      vi.spyOn(console, 'warn').mockImplementation(() => {});
      const client = new NotteClient({ apiKey: 'client-key', baseUrl: 'https://app.example.com/api/notte' }); // pragma: allowlist secret

      const run = client.NotteFunction({ function_id: 'fn-1' }).run({}, { stream: false });

      await expect(run).rejects.toBeInstanceOf(FunctionRunRejectedError);
      await expect(run).rejects.toMatchObject({ code: 'account_not_unique', error });
      expect(upstream.map(request => request.headers.get(OPT_IN))).toEqual(['rejected', 'rejected']);
    });
  });

  describe('onBeforeRequest hook', () => {
    it('should call onBeforeRequest with correct context', async () => {
      vi.mocked(globalThis.fetch).mockResolvedValue(
        new Response(JSON.stringify({ ok: true }), {
          headers: { 'content-type': 'application/json' },
        }),
      );

      const onBeforeRequest = vi.fn();
      const request = makeRequest('sessions/start');
      await handleProxyRequest(
        request,
        ['sessions', 'start'],
        baseConfig({ onBeforeRequest }),
      );

      expect(onBeforeRequest).toHaveBeenCalledWith(
        expect.objectContaining({
          path: 'sessions/start',
          method: 'GET',
          url: 'https://mock-api.notte.cc/sessions/start',
          headers: expect.any(Headers),
          incomingRequest: request,
        }),
      );
    });

    it('should allow onBeforeRequest to modify headers', async () => {
      vi.mocked(globalThis.fetch).mockResolvedValue(
        new Response(JSON.stringify({ ok: true }), {
          headers: { 'content-type': 'application/json' },
        }),
      );

      const request = makeRequest('sessions');
      await handleProxyRequest(
        request,
        ['sessions'],
        baseConfig({
          onBeforeRequest: ({ headers }) => {
            headers.set('x-custom', 'injected-value');
          },
        }),
      );

      const calledHeaders = vi.mocked(globalThis.fetch).mock.calls[0]?.[1]?.headers as Headers;
      expect(calledHeaders.get('x-custom')).toBe('injected-value');
    });
  });

  describe('response handling', () => {
    it('forwards the headers the retry policy reads (X-Error-Class, Retry-After)', async () => {
      vi.mocked(globalThis.fetch).mockResolvedValue(
        new Response(JSON.stringify({ error: 'Worker request timeout' }), {
          status: 529,
          headers: { 'content-type': 'application/json', 'x-error-class': 'WorkerRequestTimeout', 'retry-after': '10', 'x-other': 'kept-out' },
        }),
      );

      const response = await handleProxyRequest(makeRequest('sessions/start', { method: 'POST', body: '{}' }), ['sessions', 'start'], baseConfig());

      expect(response.status).toBe(529);
      expect(response.headers.get('x-error-class')).toBe('WorkerRequestTimeout');
      expect(response.headers.get('retry-after')).toBe('10');
      expect(response.headers.get('x-other')).toBeNull();
    });

    it.each([0, 3])('lets a client behind the proxy see the worker timeout and start once (maxRetries %i)', async maxRetries => {
      // The API worker may already have created the session: a second start could leave two running.
      const upstream: Request[] = [];
      vi.mocked(globalThis.fetch).mockImplementation(async (input, init) => {
        const request = new Request(input, init);
        const url = new URL(request.url);
        if (url.host === 'app.example.com') {
          const segments = url.pathname.replace(/^\/api\/notte\//, '').split('/');
          return handleProxyRequest(request, segments, baseConfig());
        }
        upstream.push(request);
        return new Response(
          JSON.stringify({ error: 'Worker request timeout', detail: 'Worker at 10.0.0.1:8000 did not respond in time' }),
          { status: 529, headers: { 'content-type': 'application/json', 'x-error-class': 'WorkerRequestTimeout', 'retry-after': '0' } },
        );
      });
      const warn = vi.spyOn(console, 'warn').mockImplementation(() => {});
      const client = new NotteClient({ apiKey: 'client-key', baseUrl: 'https://app.example.com/api/notte', maxRetries }); // pragma: allowlist secret

      await expect(client.Session().start()).rejects.toMatchObject({ statusCode: 529 });
      expect(upstream.map(request => new URL(request.url).pathname)).toEqual(['/sessions/start']);
      expect(warn).not.toHaveBeenCalledWith(expect.stringContaining('retrying'));
    });

    it('should forward JSON responses', async () => {
      const responseBody = { session_id: '123', status: 'active' };
      vi.mocked(globalThis.fetch).mockResolvedValue(
        new Response(JSON.stringify(responseBody), {
          status: 200,
          headers: { 'content-type': 'application/json' },
        }),
      );

      const request = makeRequest('sessions/start');
      const response = await handleProxyRequest(request, ['sessions', 'start'], baseConfig());

      expect(response.status).toBe(200);
      expect(response.headers.get('content-type')).toBe('application/json');
      const body = await response.json();
      expect(body).toEqual(responseBody);
    });

    it('should forward error status codes from upstream', async () => {
      vi.mocked(globalThis.fetch).mockResolvedValue(
        new Response(JSON.stringify({ error: 'Not found' }), {
          status: 404,
          headers: { 'content-type': 'application/json' },
        }),
      );

      const request = makeRequest('sessions/nonexistent');
      const response = await handleProxyRequest(
        request,
        ['sessions', 'nonexistent'],
        baseConfig({ allowedPatterns: false }),
      );

      expect(response.status).toBe(404);
    });

    it('should handle streaming SSE responses', async () => {
      const stream = new ReadableStream({
        start(controller) {
          controller.enqueue(new TextEncoder().encode('data: {"step": 1}\n\n'));
          controller.close();
        },
      });

      vi.mocked(globalThis.fetch).mockResolvedValue(
        new Response(stream, {
          status: 200,
          headers: { 'content-type': 'text/event-stream' },
        }),
      );

      const request = makeRequest('anything/start', { method: 'POST', body: '{}' });
      const response = await handleProxyRequest(request, ['anything', 'start'], baseConfig());

      expect(response.status).toBe(200);
      expect(response.headers.get('content-type')).toBe('text/event-stream');
      expect(response.headers.get('cache-control')).toBe('no-cache');
      expect(response.body).toBeTruthy();
    });

    it('should handle binary responses', async () => {
      const binaryData = new Uint8Array([137, 80, 78, 71]); // PNG header
      vi.mocked(globalThis.fetch).mockResolvedValue(
        new Response(null, {
          status: 200,
          headers: { 'content-type': 'image/png' },
        }),
      );

      // Mock arrayBuffer method since Response with null body
      const mockResponse = new Response(binaryData, {
        status: 200,
        headers: { 'content-type': 'image/png' },
      });
      // Override body to null to trigger binary path
      Object.defineProperty(mockResponse, 'body', { value: null });
      vi.mocked(globalThis.fetch).mockResolvedValue(mockResponse);

      const request = makeRequest('storage/sess-123/downloads/screenshot.png');
      const response = await handleProxyRequest(
        request,
        ['storage', 'sess-123', 'downloads', 'screenshot.png'],
        baseConfig({ allowedPatterns: false }),
      );

      expect(response.status).toBe(200);
      expect(response.headers.get('content-type')).toBe('image/png');
    });

    describe('bodies that could render on the app origin', () => {
      const html = '<!doctype html><script>fetch("/api/notte/vaults")</script>';

      async function proxyFile(upstreamHeaders: Record<string, string>, body: BodyInit | null = html) {
        vi.mocked(globalThis.fetch).mockImplementation(async input => {
          const url = new URL(input instanceof Request ? input.url : String(input));
          if (url.host === 'mock-api.notte.cc') {
            return new Response(null, { status: 307, headers: { location: 'https://bucket.example.com/f1?sig=1' } });
          }
          return new Response(body, { status: 200, headers: upstreamHeaders });
        });
        return handleProxyRequest(makeRequest('sessions/s1/files/f1'), ['sessions', 's1', 'files', 'f1'], baseConfig());
      }

      function expectInert(response: Response) {
        expect(response.headers.get('content-disposition')).toMatch(/^attachment\s*(;|$)/i);
        expect(response.headers.get('x-content-type-options')).toBe('nosniff');
        expect(response.headers.get('content-security-policy')).toBe("sandbox; default-src 'none'");
      }

      it('serves a session file that followed the storage redirect as an attachment', async () => {
        const response = await proxyFile({
          'content-type': 'text/html',
          'content-disposition': "attachment; filename*=UTF-8''report.html",
        });

        expect(response.status).toBe(200);
        expect(response.headers.get('content-type')).toBe('text/html');
        expect(response.headers.get('content-disposition')).toBe("attachment; filename*=UTF-8''report.html");
        expectInert(response);
        expect(await response.text()).toBe(html);
      });

      it.each([
        ['text/html', {}],
        ['image/svg+xml', {}],
        ['application/xhtml+xml', {}],
        ['text/xml', {}],
        ['TEXT/HTML; charset=utf-8', {}],
        ['', {}],
        ['text/html', { 'content-disposition': 'inline' }],
        ['text/html', { 'content-disposition': 'INLINE; filename="report.html"' }],
        ['text/html', { 'content-disposition': 'attachmentx' }],
        ['text/html', { 'content-disposition': 'form-data; name="report"' }],
        ['text/html', { 'content-disposition': 'Attachment;filename=report.html' }],
        ['application/octet-stream', {}],
        ['text/plain', {}],
      ])('makes a %s body inert whatever the upstream disposition (%j)', async (contentType, extra) => {
        const headers: Record<string, string> = { ...(extra as Record<string, string>) };
        if (contentType) headers['content-type'] = contentType;
        const response = await proxyFile(headers);

        expectInert(response);
        const disposition = (extra as Record<string, string>)['content-disposition'];
        if (!disposition || !/^attachment(;|$)/i.test(disposition)) {
          expect(response.headers.get('content-disposition')).toBe('attachment');
        }
      });

      it('makes a body without a stream inert too', async () => {
        const upstream = new Response(html, { status: 200, headers: { 'content-type': 'text/html' } });
        Object.defineProperty(upstream, 'body', { value: null });
        vi.mocked(globalThis.fetch).mockResolvedValue(upstream);
        const response = await handleProxyRequest(makeRequest('sessions/s1/files/f1'), ['sessions', 's1', 'files', 'f1'], baseConfig());

        expectInert(response);
        expect(await response.text()).toBe(html);
      });

      it('keeps JSON and event streams readable by the client, with nosniff and a sandboxing CSP', async () => {
        vi.mocked(globalThis.fetch).mockResolvedValueOnce(
          new Response('{"ok":true}', { status: 200, headers: { 'content-type': 'application/json; charset=utf-8' } }),
        );
        const json = await handleProxyRequest(makeRequest('sessions'), ['sessions'], baseConfig());
        expect(json.headers.get('content-disposition')).toBeNull();
        expect(json.headers.get('x-content-type-options')).toBe('nosniff');
        expect(json.headers.get('content-security-policy')).toBe("sandbox; default-src 'none'");
        expect(await json.json()).toEqual({ ok: true });

        vi.mocked(globalThis.fetch).mockResolvedValueOnce(
          new Response('data: 1\n\n', { status: 200, headers: { 'content-type': 'text/event-stream' } }),
        );
        const sse = await handleProxyRequest(makeRequest('anything/start', { method: 'POST', body: '{}' }), ['anything', 'start'], baseConfig());
        expect(sse.headers.get('content-disposition')).toBeNull();
        expect(sse.headers.get('x-content-type-options')).toBe('nosniff');
      });

      it('does not treat an HTML type that mentions json as JSON', async () => {
        const response = await proxyFile({ 'content-type': 'text/html; x=application/json' });
        expectInert(response);
        expect(response.headers.get('content-disposition')).toBe('attachment');
      });
    });

    it('should return 502 when fetch fails', async () => {
      vi.mocked(globalThis.fetch).mockRejectedValue(new Error('Connection refused'));

      const request = makeRequest('sessions');
      const response = await handleProxyRequest(request, ['sessions'], baseConfig());

      expect(response.status).toBe(502);
      const body = await response.json();
      expect(body.error).toBe('Failed to forward request to Notte API');
      expect(body.details).toBe('Connection refused');
    });
  });

  describe('apiUrl configuration', () => {
    it('should use default API URL when not configured', async () => {
      vi.mocked(globalThis.fetch).mockResolvedValue(
        new Response(JSON.stringify({ ok: true }), {
          headers: { 'content-type': 'application/json' },
        }),
      );

      const request = makeRequest('sessions');
      await handleProxyRequest(request, ['sessions'], baseConfig({ apiUrl: undefined }));

      const calledUrl = vi.mocked(globalThis.fetch).mock.calls[0]?.[0] as string;
      expect(calledUrl).toBe('https://api.notte.cc/sessions');
    });

    it('should strip trailing slash from apiUrl', async () => {
      vi.mocked(globalThis.fetch).mockResolvedValue(
        new Response(JSON.stringify({ ok: true }), {
          headers: { 'content-type': 'application/json' },
        }),
      );

      const request = makeRequest('sessions');
      await handleProxyRequest(
        request,
        ['sessions'],
        baseConfig({ apiUrl: 'https://custom.api.com/' }),
      );

      const calledUrl = vi.mocked(globalThis.fetch).mock.calls[0]?.[0] as string;
      expect(calledUrl).toBe('https://custom.api.com/sessions');
    });
  });

  describe('redirect handling', () => {
    it.each([
      ['GET /sessions', 'sessions', ['sessions'], 307],
      ['GET /sessions/{id}/files/{file_id}', 'sessions/s1/files/f1', ['sessions', 's1', 'files', 'f1'], 307],
      ['GET /sessions 302', 'sessions', ['sessions'], 302],
    ])('strips auth and sensitive headers on cross-origin redirect for %s', async (_label, path, segments, status) => {
      vi.mocked(globalThis.fetch)
        .mockResolvedValueOnce(
          new Response('', { status, headers: { location: 'https://storage.example.com/object?sig=1' } }),
        )
        .mockResolvedValueOnce(
          new Response(JSON.stringify({ ok: true }), {
            status: 200,
            headers: { 'content-type': 'application/json' },
          }),
        );

      const response = await handleProxyRequest(
        makeRequest(path, { headers: { cookie: 'session=secret' } }),
        segments,
        baseConfig({
          forwardHeaders: ['content-type', 'accept', 'cookie'],
          onBeforeRequest: ({ headers }) => {
            headers.set('Proxy-Authorization', 'Basic secret');
            headers.set('Host', 'mock-api.notte.cc');
          },
        }),
      );

      expect(response.status).toBe(200);
      expect(globalThis.fetch).toHaveBeenCalledTimes(2);
      const hopHeaders = vi.mocked(globalThis.fetch).mock.calls[1]?.[1]?.headers as Headers;
      expect(hopHeaders.has('Authorization')).toBe(false);
      expect(hopHeaders.has('Proxy-Authorization')).toBe(false);
      expect(hopHeaders.has('Cookie')).toBe(false);
      expect(hopHeaders.has('Host')).toBe(false);
      expect(hopHeaders.has('x-notte-api-key')).toBe(false);
      expect(vi.mocked(globalThis.fetch).mock.calls[1]?.[1]?.redirect).toBe('manual');
    });

    it('preserves x-notte-api-key and replays body on hop-0 function execution 307, then strips it on hop 1', async () => {
      vi.mocked(globalThis.fetch)
        .mockResolvedValueOnce(
          new Response('', { status: 307, headers: { location: 'https://runner.example.com/execute' } }),
        )
        .mockResolvedValueOnce(
          new Response('', { status: 307, headers: { location: 'https://runner.example.com/second' } }),
        )
        .mockResolvedValueOnce(
          new Response(JSON.stringify({ ok: true }), {
            status: 200,
            headers: { 'content-type': 'application/json' },
          }),
        );

      const payload = JSON.stringify({ variables: { city: 'Paris' } });
      const response = await handleProxyRequest(
        makeRequest('functions/fn-1/runs/start', { method: 'POST', body: payload }),
        ['functions', 'fn-1', 'runs', 'start'],
        baseConfig(),
      );

      expect(response.status).toBe(200);
      expect(globalThis.fetch).toHaveBeenCalledTimes(3);

      const hop1Init = vi.mocked(globalThis.fetch).mock.calls[1]?.[1] as RequestInit;
      const hop1Headers = hop1Init.headers as Headers;
      expect(hop1Headers.has('Authorization')).toBe(false);
      expect(hop1Headers.get('x-notte-api-key')).toBe('test-api-key');
      expect(new TextDecoder().decode(hop1Init.body as Uint8Array)).toBe(payload);

      const hop2Headers = vi.mocked(globalThis.fetch).mock.calls[2]?.[1]?.headers as Headers;
      expect(hop2Headers.has('Authorization')).toBe(false);
      expect(hop2Headers.has('x-notte-api-key')).toBe(false);
    });

    it('strips x-notte-api-key on cross-origin 307 for POST /functions/{id}/runs/create', async () => {
      vi.mocked(globalThis.fetch)
        .mockResolvedValueOnce(
          new Response('', { status: 307, headers: { location: 'https://other.example.com/create' } }),
        )
        .mockResolvedValueOnce(
          new Response(JSON.stringify({ ok: true }), {
            status: 200,
            headers: { 'content-type': 'application/json' },
          }),
        );

      const response = await handleProxyRequest(
        makeRequest('functions/fn-1/runs/create', { method: 'POST' }),
        ['functions', 'fn-1', 'runs', 'create'],
        baseConfig(),
      );

      expect(response.status).toBe(200);
      const hopHeaders = vi.mocked(globalThis.fetch).mock.calls[1]?.[1]?.headers as Headers;
      expect(hopHeaders.has('Authorization')).toBe(false);
      expect(hopHeaders.has('x-notte-api-key')).toBe(false);
    });

    it('converts POST to GET and strips credentials on cross-origin 303', async () => {
      vi.mocked(globalThis.fetch)
        .mockResolvedValueOnce(
          new Response('', { status: 303, headers: { location: 'https://other.example.com/result' } }),
        )
        .mockResolvedValueOnce(
          new Response(JSON.stringify({ ok: true }), {
            status: 200,
            headers: { 'content-type': 'application/json' },
          }),
        );

      const response = await handleProxyRequest(
        makeRequest('functions/fn-1/runs/start', { method: 'POST', body: '{}' }),
        ['functions', 'fn-1', 'runs', 'start'],
        baseConfig(),
      );

      expect(response.status).toBe(200);
      const hopInit = vi.mocked(globalThis.fetch).mock.calls[1]?.[1] as RequestInit;
      const hopHeaders = hopInit.headers as Headers;
      expect(hopInit.method).toBe('GET');
      expect(hopInit.body).toBeUndefined();
      expect(hopHeaders.has('content-type')).toBe(false);
      expect(hopHeaders.has('Authorization')).toBe(false);
      expect(hopHeaders.has('x-notte-api-key')).toBe(false);
    });

    it('keeps credentials on a hop-0 same-origin redirect', async () => {
      vi.mocked(globalThis.fetch)
        .mockResolvedValueOnce(
          new Response('', { status: 308, headers: { location: 'https://mock-api.notte.cc/v2/sessions' } }),
        )
        .mockResolvedValueOnce(
          new Response(JSON.stringify({ ok: true }), {
            status: 200,
            headers: { 'content-type': 'application/json' },
          }),
        );

      const response = await handleProxyRequest(makeRequest('sessions'), ['sessions'], baseConfig());

      expect(response.status).toBe(200);
      const hopHeaders = vi.mocked(globalThis.fetch).mock.calls[1]?.[1]?.headers as Headers;
      expect(hopHeaders.get('Authorization')).toBe('Bearer test-api-key');
      expect(hopHeaders.get('x-notte-api-key')).toBe('test-api-key');
    });

    it.each([
      'http://localhost:8000/execute',
      'http://LOCALHOST:8000/execute',
      'http://127.0.0.1:2375/internal',
      'http://127.1:2375/internal',
      'http://0x7f000001:2375/internal',
      'http://[::1]:2375/internal',
      'http://[0:0:0:0:0:0:0:1]:2375/internal',
      'HTTP://localhost:8000/execute',
    ])('refuses an HTTPS function run redirected down to loopback http (%s)', async location => {
      vi.mocked(globalThis.fetch).mockResolvedValueOnce(
        new Response('', { status: 307, headers: { location } }),
      );

      const response = await handleProxyRequest(
        makeRequest('functions/fn-1/runs/start', { method: 'POST', body: '{}' }),
        ['functions', 'fn-1', 'runs', 'start'],
        baseConfig(),
      );

      expect(response.status).toBe(502);
      expect(globalThis.fetch).toHaveBeenCalledTimes(1);
      expect((await response.json()).details).toContain('insecure URL');
    });

    it.each([301, 302, 303, 307, 308])('refuses a %s from HTTPS to loopback http on a GET', async status => {
      vi.mocked(globalThis.fetch).mockResolvedValueOnce(
        new Response('', { status, headers: { location: 'http://localhost:2375/containers/json' } }),
      );

      const response = await handleProxyRequest(makeRequest('sessions'), ['sessions'], baseConfig());

      expect(response.status).toBe(502);
      expect(globalThis.fetch).toHaveBeenCalledTimes(1);
    });

    it('refuses a downgrade at a later hop of an HTTPS chain', async () => {
      vi.mocked(globalThis.fetch)
        .mockResolvedValueOnce(
          new Response('', { status: 307, headers: { location: 'https://runtime.example/execute' } }),
        )
        .mockResolvedValueOnce(
          new Response('', { status: 307, headers: { location: 'http://127.0.0.1:2375/internal' } }),
        );

      const response = await handleProxyRequest(
        makeRequest('functions/fn-1/runs/start', { method: 'POST', body: '{}' }),
        ['functions', 'fn-1', 'runs', 'start'],
        baseConfig(),
      );

      expect(response.status).toBe(502);
      expect(globalThis.fetch).toHaveBeenCalledTimes(2);
    });

    it('refuses an https hop back to loopback http after a loopback http API', async () => {
      vi.mocked(globalThis.fetch)
        .mockResolvedValueOnce(
          new Response('', { status: 307, headers: { location: 'https://runtime.example/execute' } }),
        )
        .mockResolvedValueOnce(
          new Response('', { status: 307, headers: { location: 'http://127.0.0.1:9000/execute' } }),
        );

      const response = await handleProxyRequest(
        makeRequest('sessions'),
        ['sessions'],
        baseConfig({ apiUrl: 'http://127.0.0.1:8000' }),
      );

      expect(response.status).toBe(502);
      expect(globalThis.fetch).toHaveBeenCalledTimes(2);
    });

    it('follows a chain of loopback http servers for local development', async () => {
      vi.mocked(globalThis.fetch)
        .mockResolvedValueOnce(
          new Response('', { status: 307, headers: { location: 'http://localhost:9000/a' } }),
        )
        .mockResolvedValueOnce(
          new Response('', { status: 307, headers: { location: 'http://[::1]:9001/b' } }),
        )
        .mockResolvedValueOnce(
          new Response(JSON.stringify({ ok: true }), {
            status: 200,
            headers: { 'content-type': 'application/json' },
          }),
        );

      const response = await handleProxyRequest(
        makeRequest('sessions'),
        ['sessions'],
        baseConfig({ apiUrl: 'http://127.0.0.1:8000' }),
      );

      expect(response.status).toBe(200);
      expect(globalThis.fetch).toHaveBeenCalledTimes(3);
    });

    it.each(['http://127.0.0.2:9000/a', 'http://0.0.0.0:9000/a', 'http://[::ffff:127.0.0.1]:9000/a', 'http://localhost.:9000/a'])(
      'refuses loopback http forms outside the allowed names (%s)',
      async location => {
        vi.mocked(globalThis.fetch).mockResolvedValueOnce(
          new Response('', { status: 307, headers: { location } }),
        );

        const response = await handleProxyRequest(
          makeRequest('sessions'),
          ['sessions'],
          baseConfig({ apiUrl: 'http://127.0.0.1:8000' }),
        );

        expect(response.status).toBe(502);
        expect(globalThis.fetch).toHaveBeenCalledTimes(1);
      },
    );

    it('refuses plaintext http redirects to non-loopback hosts', async () => {
      vi.mocked(globalThis.fetch).mockResolvedValueOnce(
        new Response('', { status: 307, headers: { location: 'http://insecure.example.com/steal' } }),
      );

      const response = await handleProxyRequest(makeRequest('sessions'), ['sessions'], baseConfig());

      expect(response.status).toBe(502);
      expect(globalThis.fetch).toHaveBeenCalledTimes(1);
      const body = await response.json();
      expect(body.details).toContain('insecure URL');
    });

    it('refuses redirects containing URL credentials', async () => {
      vi.mocked(globalThis.fetch).mockResolvedValueOnce(
        new Response('', { status: 307, headers: { location: 'https://user:pass@other.example.com/steal' } }), // pragma: allowlist secret
      );

      const response = await handleProxyRequest(makeRequest('sessions'), ['sessions'], baseConfig());

      expect(response.status).toBe(502);
      expect(globalThis.fetch).toHaveBeenCalledTimes(1);
      const body = await response.json();
      expect(body.details).toContain('URL credentials');
    });

    it('caps redirect chains at 10 hops', async () => {
      vi.mocked(globalThis.fetch).mockImplementation(async () =>
        new Response('', { status: 307, headers: { location: 'https://mock-api.notte.cc/sessions' } }),
      );

      const response = await handleProxyRequest(makeRequest('sessions'), ['sessions'], baseConfig());

      expect(response.status).toBe(502);
      expect(globalThis.fetch).toHaveBeenCalledTimes(11);
      const body = await response.json();
      expect(body.details).toContain('Too many API redirects');
    });

    it('returns 502 when a streamed non-handoff body receives a 307', async () => {
      vi.mocked(globalThis.fetch).mockResolvedValueOnce(
        new Response('', { status: 307, headers: { location: 'https://other.example.com/start' } }),
      );

      const response = await handleProxyRequest(
        makeRequest('sessions/start', { method: 'POST', body: '{}' }),
        ['sessions', 'start'],
        baseConfig(),
      );

      expect(response.status).toBe(502);
      expect(globalThis.fetch).toHaveBeenCalledTimes(1);
      const body = await response.json();
      expect(body.details).toContain('streamed request body');
    });

    it('returns 413 when a function execution request declares Content-Length over the 5 MiB limit', async () => {
      const request = new Request('http://localhost:3000/api/notte/functions/fn-1/runs/start', {
        method: 'POST',
        headers: {
          'content-type': 'application/json',
          'content-length': String(5 * 1024 * 1024 + 1),
        },
        body: '{}',
      });

      const response = await handleProxyRequest(
        request,
        ['functions', 'fn-1', 'runs', 'start'],
        baseConfig(),
      );

      expect(response.status).toBe(413);
      expect(globalThis.fetch).not.toHaveBeenCalled();
    });

    it('returns 413 and cancels the stream when a chunked function execution body exceeds 5 MiB', async () => {
      let cancelled = false;
      const chunk = new Uint8Array(1024 * 1024);
      let emitted = 0;
      const stream = new ReadableStream<Uint8Array>(
        {
          pull(controller) {
            emitted += 1;
            controller.enqueue(chunk);
          },
          cancel() {
            cancelled = true;
          },
        },
        { highWaterMark: 0 },
      );
      const request = new Request('http://localhost:3000/api/notte/functions/fn-1/runs/start', {
        method: 'POST',
        headers: { 'content-type': 'application/json' },
        body: stream,
        duplex: 'half',
      } as RequestInit);

      const response = await handleProxyRequest(
        request,
        ['functions', 'fn-1', 'runs', 'start'],
        baseConfig(),
      );

      expect(response.status).toBe(413);
      expect(cancelled).toBe(true);
      expect(emitted).toBe(6);
      expect(globalThis.fetch).not.toHaveBeenCalled();
    });

    it('cancels buffering and settles when request.signal aborts during an active read', async () => {
      let cancelled = false;
      let readStarted!: () => void;
      const reading = new Promise<void>(resolve => {
        readStarted = resolve;
      });
      const controller = new AbortController();
      const stream = new ReadableStream<Uint8Array>(
        {
          pull() {
            readStarted();
            // Leave the read pending without enqueuing or closing.
            return new Promise<void>(() => {});
          },
          cancel() {
            cancelled = true;
            // Verify the proxy settles even if stream cancellation itself never resolves.
            return new Promise<void>(() => {});
          },
        },
        { highWaterMark: 0 },
      );
      const request = new Request('http://localhost:3000/api/notte/functions/fn-1/runs/start', {
        method: 'POST',
        headers: { 'content-type': 'application/json' },
        body: stream,
        signal: controller.signal,
        duplex: 'half',
      } as RequestInit);

      const pending = handleProxyRequest(
        request,
        ['functions', 'fn-1', 'runs', 'start'],
        baseConfig(),
      );
      await reading;
      controller.abort(new Error('client disconnected'));

      const response = await pending;
      expect(response.status).toBe(502);
      expect(cancelled).toBe(true);
      expect(globalThis.fetch).not.toHaveBeenCalled();
      const body = await response.json();
      expect(body.details).toBe('client disconnected');
    });

    it('rejects a partially read function execution body instead of forwarding the remainder', async () => {
      const request = makeRequest('functions/fn-1/runs/start', {
        method: 'POST',
        body: '{"hello":"world"}',
      });

      const response = await handleProxyRequest(
        request,
        ['functions', 'fn-1', 'runs', 'start'],
        baseConfig({
          onBeforeRequest: async ({ incomingRequest }) => {
            const reader = incomingRequest.body!.getReader();
            await reader.read();
            reader.releaseLock();
          },
        }),
      );

      expect(response.status).toBe(502);
      expect(globalThis.fetch).not.toHaveBeenCalled();
      const body = await response.json();
      expect(body.details).toContain('already been used');
    });

    it('does not leak x-notte-api-key over real fetch across local HTTP servers', async () => {
      globalThis.fetch = originalFetch;

      let received: {
        method: string | undefined;
        apiKey: string | string[] | undefined;
        authorization: string | string[] | undefined;
        body: string;
      } | null = null;

      const target = http.createServer((req, res) => {
        let body = '';
        req.on('data', chunk => {
          body += chunk;
        });
        req.on('end', () => {
          received = {
            method: req.method,
            apiKey: req.headers['x-notte-api-key'],
            authorization: req.headers.authorization,
            body,
          };
          res.writeHead(200, { 'content-type': 'application/json' });
          res.end(JSON.stringify({ ok: true }));
        });
      });

      const listen = (server: http.Server) =>
        new Promise<number>(resolve => {
          server.listen(0, '127.0.0.1', () => resolve((server.address() as AddressInfo).port));
        });

      const targetPort = await listen(target);
      const api = http.createServer((req, res) => {
        req.resume();
        req.on('end', () => {
          res.writeHead(307, { location: `http://127.0.0.1:${targetPort}/hop` });
          res.end();
        });
      });
      const apiPort = await listen(api);

      try {
        const getResponse = await handleProxyRequest(
          makeRequest('sessions'),
          ['sessions'],
          baseConfig({ apiUrl: `http://127.0.0.1:${apiPort}` }),
        );
        expect(getResponse.status).toBe(200);
        expect(received).toEqual({
          method: 'GET',
          apiKey: undefined,
          authorization: undefined,
          body: '',
        });

        received = null;
        const payload = JSON.stringify({ variables: { run: 1 } });
        const postResponse = await handleProxyRequest(
          makeRequest('functions/fn-1/runs/start', { method: 'POST', body: payload }),
          ['functions', 'fn-1', 'runs', 'start'],
          baseConfig({ apiUrl: `http://127.0.0.1:${apiPort}` }),
        );
        expect(postResponse.status).toBe(200);
        expect(received).toEqual({
          method: 'POST',
          apiKey: 'test-api-key', // pragma: allowlist secret
          authorization: undefined,
          body: payload,
        });
      } finally {
        api.closeAllConnections();
        target.closeAllConnections();
        await Promise.all([
          new Promise<void>(resolve => api.close(() => resolve())),
          new Promise<void>(resolve => target.close(() => resolve())),
        ]);
      }
    });
  });
});
