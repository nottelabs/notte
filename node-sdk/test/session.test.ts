import { afterEach, beforeEach, describe, it, expect, expectTypeOf, vi } from 'vitest';
import { mkdir, mkdtemp, readdir, readFile, rm, symlink, writeFile } from 'node:fs/promises';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { CLUSTER_OVERLOAD_RETRY_DELAY_MS, Session, type SessionOptions } from '@/session';
import { MAX_RETRIES_HEADER, TIMEOUT_HEADER } from '@/client';
import { DEFAULT_MAX_RETRIES } from '@/retry';
import type { RemoteFileStorage } from '@/files';
import { NotteAPIError, NotteTimeoutError, sleep } from '@/errors';
import {
  getSessionScript,
  pageObserve,
  pageExecute,
  sessionCookiesGet,
  sessionCookiesSet,
  sessionDebugInfo,
  sessionReplay,
  sessionStart,
  sessionStatus,
  sessionStop,
} from '@/lib/client/sdk.gen';
import type { Cookie, ReplayResponse, SecretProxy, SecretProxySummary, SessionDebugResponse } from '@/index';
import { openBrowser } from '@/utils';
import { executionResult, mockNotteClient, sessionResponse } from './helpers/session-mocks';
import { expectReplaced, planted } from './helpers/local-file';

vi.mock('@/lib/client/sdk.gen', () => ({
  sessionStart: vi.fn(),
  sessionStop: vi.fn(),
  sessionStatus: vi.fn(),
  sessionCookiesSet: vi.fn(),
  sessionCookiesGet: vi.fn(),
  sessionDebugInfo: vi.fn(),
  getSessionScript: vi.fn(),
  pageExecute: vi.fn(),
  pageObserve: vi.fn(),
  sessionReplay: vi.fn(),
  pageScrape: vi.fn(),
}));

vi.mock('@/utils', () => ({
  formatError: (error: unknown) => String(error),
  openBrowser: vi.fn(),
}));

vi.mock('@/errors', async importOriginal => ({
  ...(await importOriginal<typeof import('@/errors')>()),
  sleep: vi.fn(async () => {}),
}));

const apiError = (status: number, body: Record<string, unknown> = {}) => new NotteAPIError('/sessions/start', status, body);

describe('Session Unit Tests', () => {
  let mockClient: ReturnType<typeof mockNotteClient>;
  let warnSpy: ReturnType<typeof vi.spyOn>;

  beforeEach(() => {
    vi.resetAllMocks();
    mockClient = mockNotteClient();
    warnSpy = vi.spyOn(console, 'warn').mockImplementation(() => {});
    vi.spyOn(console, 'info').mockImplementation(() => {});
    vi.spyOn(console, 'error').mockImplementation(() => {});
    vi.mocked(sessionStart).mockResolvedValue({ data: sessionResponse() } as never);
    vi.mocked(sessionStop).mockResolvedValue({ data: sessionResponse({ status: 'closed' }) } as never);
  });

  it.each([undefined, null, 'wss://browser.example/playwright'])(
    'preserves an optional Playwright connection URL (%s)', async playwright_url => {
      const response = sessionResponse({ playwright_url, cdp_url: 'wss://browser.example/cdp' });
      vi.mocked(sessionStart).mockResolvedValueOnce({ data: response } as never);
      const session = new Session(mockClient);

      await session.start();

      expectTypeOf(session.getResponse()!.playwright_url).toEqualTypeOf<string | null | undefined>();
      expect(session.getResponse()?.playwright_url).toBe(playwright_url);
      expect(session.getResponse()?.cdp_url).toBe('wss://browser.example/cdp');
    },
  );

  it('sends a secret proxy entry and exposes its summary', async () => {
    const summary: SecretProxySummary = {
      server: 'https://relay.example.com:443',
      hosts: ['api.stripe.com', '*.adyen.com'],
      ca_sha256: ['ab'.repeat(32)],
    };
    const secret: SecretProxy = {
      type: 'secret',
      server: 'https://relay.example.com:443',
      username: 'proxy-user',
      password: 'proxy-password', // pragma: allowlist secret
      hosts: ['api.stripe.com', '*.adyen.com'],
    };
    vi.mocked(sessionStart).mockResolvedValueOnce({ data: sessionResponse({ secret_proxy: summary }) } as never);
    const session = new Session(mockClient, { proxies: [{ type: 'notte', country: 'gb' }, secret] });

    await session.start();

    expect(sessionStart).toHaveBeenCalledWith(
      expect.objectContaining({ body: { proxies: [{ type: 'notte', country: 'gb' }, secret] } }),
    );
    expectTypeOf(session.getResponse()!.secret_proxy).toEqualTypeOf<SecretProxySummary | null | undefined>();
    expect(session.getResponse()?.secret_proxy).toEqual(summary);
    expect(JSON.stringify(session.getResponse())).not.toContain('proxy-password');
  });

  it('leaves the secret proxy summary unset for other sessions', async () => {
    const session = new Session(mockClient);
    await session.start();
    expect(session.getResponse()?.secret_proxy).toBeUndefined();
  });

  it.each(['scroll_up', 'scroll_down'] as const)('forwards the selector for %s', async type => {
    vi.mocked(pageExecute).mockResolvedValue({ data: executionResult({ success: true }) } as never);
    const session = new Session(mockClient);
    await session.start();
    await session.execute({ type, selector: '#panel', amount: 54 });
    expect(pageExecute).toHaveBeenCalledWith(expect.objectContaining({
      body: { type, selector: '#panel', amount: 54 },
    }));
  });

  describe('constructor', () => {
    it('should create session with default options', () => {
      const session = new Session(mockClient);
      expect(session).toBeDefined();
      expect(session.getId()).toBeNull();
      expect(session.isSessionActive()).toBe(false);
      expect(session.storage).toBeUndefined();
    });

    it('should accept open_viewer as a local option', () => {
      const session = new Session(mockClient, { headless: true, open_viewer: true });
      expect(session.getId()).toBeNull();
    });

    it('should retain the deprecated headless option as a local compatibility type', () => {
      const headless: boolean = true;
      const options: SessionOptions = { headless };
      expectTypeOf<SessionOptions['headless']>().toEqualTypeOf<boolean | undefined>();
      expect(options.headless).toBe(true);
    });
  });

  describe('start', () => {
    it.each<SessionOptions>([
      {},
      { record_session: false },
      { log_session: false },
      { record_session: false, log_session: false },
      { record_session: true, log_session: false },
      { record_session: false, log_session: true },
      { record_session: true, log_session: true },
    ])('omits enabled capture defaults and preserves opt-outs %j on start', async options => {
      const session = new Session(mockClient, options);
      await session.start();
      expect(sessionStart).toHaveBeenCalledWith(expect.objectContaining({ body: Object.fromEntries(Object.entries(options).filter(([, value]) => value !== true)) }));
    });

    it.each([true, false])('forwards block_ads=%s to the session API', async block_ads => {
      const options: SessionOptions = { block_ads };
      expectTypeOf<SessionOptions['block_ads']>().toEqualTypeOf<boolean | undefined>();
      const session = new Session(mockClient, options);
      await session.start();
      expect(sessionStart).toHaveBeenCalledWith(expect.objectContaining({ body: { block_ads } }));
    });

    it('leaves omitted ad blocking to the server default', async () => {
      const session = new Session(mockClient);
      await session.start();
      expect(sessionStart).toHaveBeenCalledWith(expect.objectContaining({ body: {} }));
    });

    it.each(['client', 'auto'] as const)('forwards dialog_policy=%s to the session API', async dialog_policy => {
      const options: SessionOptions = { dialog_policy };
      expectTypeOf<SessionOptions['dialog_policy']>().toEqualTypeOf<'auto' | 'client' | undefined>();
      const session = new Session(mockClient, options);
      await session.start();
      expect(sessionStart).toHaveBeenCalledWith(expect.objectContaining({ body: { dialog_policy } }));
    });

    it('leaves an omitted dialog policy to the server default', async () => {
      const session = new Session(mockClient);
      await session.start();
      const { body } = vi.mocked(sessionStart).mock.calls[0][0] as { body: Record<string, unknown> };
      expect(body).not.toHaveProperty('dialog_policy');
    });

    it('should discard deprecated headless true before calling the API', async () => {
      const session = new Session(mockClient, { headless: true });
      await session.start();

      expect(sessionStart).toHaveBeenCalledWith(expect.objectContaining({ body: {} }));
      expect(warnSpy).toHaveBeenCalledWith(expect.stringContaining('`headless: true` is deprecated'));
    });

    it('sends deprecated headless false and surfaces the API 422', async () => {
      const error = new NotteAPIError('/sessions/start', 422, { detail: 'unsupported headless' });
      vi.mocked(sessionStart).mockRejectedValueOnce(error);
      const session = new Session(mockClient, { headless: false });
      await expect(session.start()).rejects.toBe(error);
      expect(sessionStart).toHaveBeenCalledWith(expect.objectContaining({ body: expect.objectContaining({ headless: false }) }));
    });

    it('does not send local options to the API', async () => {
      const session = new Session(mockClient, {
        open_viewer: false,
        raiseOnFailure: false,
        perception_type: 'deep',
        proxies: false,
      });
      await session.start();
      expect(sessionStart).toHaveBeenCalledWith(expect.objectContaining({ body: { proxies: false } }));
      expect(session.getId()).toBe('session-123');
      expect(session.isSessionActive()).toBe(true);
    });

    it('rejects when the session is already active', async () => {
      const session = new Session(mockClient);
      await session.start();
      await expect(session.start()).rejects.toThrow('Session is already active');
      expect(sessionStart).toHaveBeenCalledTimes(1);
    });

    it('retries on 5xx errors without sleeping and succeeds', async () => {
      vi.mocked(sessionStart)
        .mockRejectedValueOnce(apiError(503))
        .mockRejectedValueOnce(apiError(500))
        .mockResolvedValueOnce({ data: sessionResponse({ session_id: 'after-retry' }) } as never);
      const session = new Session(mockClient);

      await session.start();

      expect(session.getId()).toBe('after-retry');
      expect(sessionStart).toHaveBeenCalledTimes(3);
      expect(sleep).not.toHaveBeenCalled();
      expect(warnSpy).toHaveBeenCalledWith('Failed to start session: retrying (1/2)');
      expect(warnSpy).toHaveBeenCalledWith('Failed to start session: retrying (2/2)');
    });

    it('waits CLUSTER_OVERLOAD_RETRY_DELAY_MS before retrying on 529', async () => {
      vi.mocked(sessionStart)
        .mockRejectedValueOnce(apiError(529, { message: 'cluster overload' }))
        .mockResolvedValueOnce({ data: sessionResponse() } as never);
      const session = new Session(mockClient);

      await session.start();

      expect(sleep).toHaveBeenCalledTimes(1);
      expect(sleep).toHaveBeenCalledWith(CLUSTER_OVERLOAD_RETRY_DELAY_MS);
      expect(CLUSTER_OVERLOAD_RETRY_DELAY_MS).toBe(30_000);
      expect(warnSpy).toHaveBeenCalledWith(expect.stringContaining('cluster overload, retrying in 30 seconds (1/2)'));
    });

    it.each([0, 3])('does not repeat a start after the gateway worker timeout (maxRetries %i)', async maxRetries => {
      // The worker may already have created the session: a second start could leave two running.
      vi.mocked(mockClient.getConfig).mockReturnValue({ baseUrl: 'https://api.notte.cc', timeoutMs: 60_000, maxRetries });
      const error = new NotteAPIError('/sessions/start', 529,
        { error: 'Worker request timeout', detail: 'Worker at 10.0.0.1:8000 did not respond in time' },
        new Response(null, { status: 529, headers: { 'x-error-class': 'WorkerRequestTimeout' } }));
      vi.mocked(sessionStart).mockRejectedValue(error);

      await expect(new Session(mockClient).start()).rejects.toBe(error);
      expect(sessionStart).toHaveBeenCalledTimes(1);
      expect(sleep).not.toHaveBeenCalled();
    });

    describe('with client retries enabled', () => {
      beforeEach(() => {
        vi.mocked(mockClient.getConfig).mockReturnValue({ baseUrl: 'https://api.notte.cc', timeoutMs: 60_000, maxRetries: 3 });
      });
      const overloaded = (status: number, retryAfter?: string) => new NotteAPIError('/sessions/start', status, {},
        new Response(null, { status, headers: retryAfter ? { 'retry-after': retryAfter } : {} }));
      const refused = (code: string) => new TypeError('fetch failed', { cause: Object.assign(new Error(code), { code }) });

      it.each([503, 529])('retries %i with the API Retry-After and opts out of transport retries', async status => {
        vi.mocked(sessionStart)
          .mockRejectedValueOnce(overloaded(status, '4'))
          .mockResolvedValueOnce({ data: sessionResponse() } as never);

        await new Session(mockClient).start();

        expect(sessionStart).toHaveBeenCalledTimes(2);
        expect(sleep).toHaveBeenCalledExactlyOnceWith(4000);
        expect(sessionStart).toHaveBeenCalledWith(expect.objectContaining({ headers: expect.objectContaining({ [MAX_RETRIES_HEADER]: '0' }) }));
      });

      it('sends a start refused for capacity again every 5 s, 6 times by default', async () => {
        // The API asks for a new start 5 s after a 529 that held it for a browser:
        // 6 retries wait 30 s in all, as 3 retries at the former 10 s did.
        expect(DEFAULT_MAX_RETRIES).toBe(6);
        vi.mocked(mockClient.getConfig).mockReturnValue({
          baseUrl: 'https://api.notte.cc', timeoutMs: 60_000, maxRetries: DEFAULT_MAX_RETRIES,
        });
        const error = overloaded(529, '5');
        vi.mocked(sessionStart).mockRejectedValue(error);

        await expect(new Session(mockClient).start()).rejects.toBe(error);

        expect(sessionStart).toHaveBeenCalledTimes(7);
        expect(vi.mocked(sleep).mock.calls.map(call => call[0])).toEqual(Array(6).fill(5000));
      });

      it('does not wait past the shared start deadline', async () => {
        vi.mocked(mockClient.getConfig).mockReturnValue({ baseUrl: 'https://api.notte.cc', timeoutMs: 1000, maxRetries: 3 });
        const error = overloaded(503, '20');
        vi.mocked(sessionStart).mockRejectedValue(error);
        await expect(new Session(mockClient).start()).rejects.toBe(error);
        expect(sessionStart).toHaveBeenCalledTimes(1);
        expect(sleep).not.toHaveBeenCalled();
      });

      it('passes only the remaining timeout to subsequent attempts', async () => {
        vi.spyOn(Date, 'now').mockReturnValue(1000);
        vi.mocked(mockClient.getConfig).mockReturnValue({ baseUrl: 'https://api.notte.cc', timeoutMs: 5000, maxRetries: 3 });
        vi.mocked(sessionStart)
          .mockImplementationOnce(async () => { vi.mocked(Date.now).mockReturnValue(3000); throw overloaded(503, '0'); })
          .mockResolvedValueOnce({ data: sessionResponse() } as never);
        await new Session(mockClient).start();
        expect(sessionStart).toHaveBeenNthCalledWith(2, expect.objectContaining({
          headers: expect.objectContaining({ [TIMEOUT_HEADER]: '3000' }),
        }));
      });

      it('closes a creation that resolves after the shared deadline', async () => {
        vi.spyOn(Date, 'now').mockReturnValue(1000);
        vi.mocked(mockClient.getConfig).mockReturnValue({ baseUrl: 'https://api.notte.cc', timeoutMs: 1000, maxRetries: 3 });
        vi.mocked(sessionStart).mockImplementationOnce(async () => {
          vi.mocked(Date.now).mockReturnValue(2001);
          return { data: sessionResponse() } as never;
        });
        const session = new Session(mockClient);
        const stop = vi.spyOn(session, 'stop').mockResolvedValue(undefined);
        await expect(session.start()).rejects.toBeInstanceOf(NotteTimeoutError);
        expect(stop).toHaveBeenCalledExactlyOnceWith('error');
      });

      it('gives up after maxRetries transient failures', async () => {
        const error = overloaded(529);
        vi.mocked(sessionStart).mockRejectedValue(error);

        await expect(new Session(mockClient).start()).rejects.toBe(error);
        expect(sessionStart).toHaveBeenCalledTimes(4);
        expect(sleep).toHaveBeenCalledTimes(3);
        for (const [ms] of vi.mocked(sleep).mock.calls) expect(ms).toBeLessThanOrEqual(10_000);
      });

      it('retries a refused connection but not a reset one', async () => {
        vi.mocked(sessionStart)
          .mockRejectedValueOnce(refused('ECONNREFUSED'))
          .mockResolvedValueOnce({ data: sessionResponse() } as never);
        await new Session(mockClient).start();
        expect(sessionStart).toHaveBeenCalledTimes(2);

        vi.mocked(sessionStart).mockReset().mockRejectedValue(refused('ECONNRESET'));
        await expect(new Session(mockClient).start()).rejects.toThrow('fetch failed');
        expect(sessionStart).toHaveBeenCalledTimes(1);
      });

      it('still retries other 5xx errors SESSION_START_TRIES times', async () => {
        vi.mocked(sessionStart)
          .mockRejectedValueOnce(apiError(502))
          .mockRejectedValueOnce(apiError(500))
          .mockResolvedValueOnce({ data: sessionResponse() } as never);

        await new Session(mockClient).start();
        expect(sessionStart).toHaveBeenCalledTimes(3);
        expect(sleep).not.toHaveBeenCalled();
      });
    });

    it('never retries 4xx errors', async () => {
      const error = apiError(401, { message: 'invalid api key' });
      vi.mocked(sessionStart).mockRejectedValue(error);
      const session = new Session(mockClient);

      await expect(session.start()).rejects.toBe(error);
      expect(sessionStart).toHaveBeenCalledTimes(1);
      expect(session.isSessionActive()).toBe(false);
    });

    it('gives up after three attempts and rethrows the typed error', async () => {
      const error = apiError(502);
      vi.mocked(sessionStart).mockRejectedValue(error);
      const session = new Session(mockClient);

      await expect(session.start()).rejects.toBe(error);
      expect(sessionStart).toHaveBeenCalledTimes(3);
    });

    it('does not retry non-API errors', async () => {
      vi.mocked(sessionStart).mockRejectedValue(new TypeError('fetch failed'));
      await expect(new Session(mockClient).start()).rejects.toThrow('fetch failed');
      expect(sessionStart).toHaveBeenCalledTimes(1);
    });
  });

  describe('stop', () => {
    it('is a no-op when the session was not started', async () => {
      await new Session(mockClient).stop();
      expect(sessionStop).not.toHaveBeenCalled();
    });

    it('sends the close reason and records the closed response', async () => {
      const session = new Session(mockClient);
      await session.start();
      await session.stop('manual');

      expect(sessionStop).toHaveBeenCalledWith(
        expect.objectContaining({ path: { session_id: 'session-123' }, query: { close_reason: 'manual' } }),
      );
      expect(session.getResponse()?.status).toBe('closed');
      expect(session.getId()).toBeNull();
      expect(session.isSessionActive()).toBe(false);
    });

    it('tolerates a session the API reports as already stopped', async () => {
      vi.mocked(sessionStop).mockRejectedValue(apiError(400, { message: 'Session session-123 is already stopped' }));
      const session = new Session(mockClient);
      await session.start();

      await expect(session.stop()).resolves.toBeUndefined();
      expect(warnSpy).toHaveBeenCalledWith('Session session-123 was already stopped');
      expect(session.isSessionActive()).toBe(false);
    });

    it('rejects when the API reports a status other than closed', async () => {
      vi.mocked(sessionStop).mockResolvedValue({ data: sessionResponse({ status: 'active' }) } as never);
      const session = new Session(mockClient);
      await session.start();
      await expect(session.stop()).rejects.toThrow('[Session] session-123 failed to stop');
      // the session is left active so the caller can retry
      expect(session.isSessionActive()).toBe(true);
    });

    it('rethrows other stop errors', async () => {
      const error = apiError(500, { message: 'boom' });
      vi.mocked(sessionStop).mockRejectedValue(error);
      const session = new Session(mockClient);
      await session.start();
      await expect(session.stop()).rejects.toBe(error);
    });
  });

  describe('status', () => {
    it('returns the session status', async () => {
      vi.mocked(sessionStatus).mockResolvedValue({ data: sessionResponse({ status: 'active' }) } as never);
      const session = new Session(mockClient);
      await session.start();
      expect((await session.status()).status).toBe('active');
      expect(sessionStatus).toHaveBeenCalledWith(expect.objectContaining({ path: { session_id: 'session-123' } }));
    });

    it('rejects when not started', async () => {
      await expect(new Session(mockClient).status()).rejects.toThrow('Session not started');
    });
  });

  describe('replay', () => {
    const replays = [
      { mp4_url: 'https://example.com/replay.mp4', expires_at: '2099-01-01T00:00:00Z' },
      { playlist_content: '#EXTM3U\n#EXT-X-ENDLIST', expires_at: '2099-01-01T00:00:00Z' },
    ] satisfies ReplayResponse[];

    it.each(replays)('retrieves the last closed session without marking it active (%j)', async replay => {
      vi.mocked(sessionStart).mockResolvedValue({ data: sessionResponse({ session_id: 'session-replay' }) } as never);
      vi.mocked(sessionStop).mockResolvedValue({ data: sessionResponse({ session_id: 'session-replay', status: 'closed' }) } as never);
      vi.mocked(sessionReplay).mockResolvedValue({ data: replay } as never);
      const session = new Session(mockClient);
      await session.start();
      await session.stop();

      expectTypeOf<ReturnType<Session['replay']>>().toEqualTypeOf<Promise<ReplayResponse>>();
      expect(await session.replay()).toEqual(replay);
      expect(sessionReplay).toHaveBeenCalledWith(expect.objectContaining({ path: { session_id: 'session-replay' } }));
      expect(session.getId()).toBeNull();
      expect(session.isSessionActive()).toBe(false);
    });

    it('rejects replay when no session has been created', async () => {
      await expect(new Session(mockClient).replay()).rejects.toThrow('Session not started');
      expect(sessionReplay).not.toHaveBeenCalled();
    });

    it('rejects an empty replay response', async () => {
      vi.mocked(sessionReplay).mockResolvedValue({} as never);
      const session = new Session(mockClient);
      await session.start();
      await expect(session.replay()).rejects.toThrow('empty response');
    });

    it('polls on 404 until the replay is ready', async () => {
      vi.mocked(sessionReplay)
        .mockRejectedValueOnce(new NotteAPIError('/replay', 404, { message: 'Replay not found' }))
        .mockRejectedValueOnce(new NotteAPIError('/replay', 404, { detail: 'not ready' }))
        .mockResolvedValueOnce({ data: replays[0] } as never);
      const session = new Session(mockClient);
      await session.start();

      expect(await session.replay({ pollIntervalMs: 10 })).toEqual(replays[0]);
      expect(sessionReplay).toHaveBeenCalledTimes(3);
      expect(sleep).toHaveBeenCalledTimes(2);
      expect(sleep).toHaveBeenCalledWith(10);
    });

    it('waits through stale active state after a successful stop', async () => {
      vi.mocked(sessionStop).mockResolvedValue({ data: sessionResponse({ status: 'closed' }) } as never);
      vi.mocked(sessionReplay)
        .mockRejectedValueOnce(new NotteAPIError('/replay', 404, { message: 'Session is still active' }))
        .mockResolvedValueOnce({ data: replays[0] } as never);
      const session = new Session(mockClient);
      await session.use(async () => undefined);
      expect(await session.replay({ pollIntervalMs: 1 })).toEqual(replays[0]);
      expect(sessionReplay).toHaveBeenCalledTimes(2);
    });

    it('bounds stale active state polling after stop by the replay deadline', async () => {
      vi.mocked(sessionStop).mockResolvedValue({ data: sessionResponse({ status: 'closed' }) } as never);
      vi.mocked(sessionReplay).mockRejectedValue(new NotteAPIError('/replay', 404, { message: 'Session is still active' }));
      const session = new Session(mockClient);
      await session.start();
      await session.stop();
      await expect(session.replay({ timeoutMs: 5, pollIntervalMs: 1 })).rejects.toBeInstanceOf(NotteTimeoutError);
    });

    it('throws when the API says the session is still active', async () => {
      vi.mocked(sessionReplay).mockRejectedValue(new NotteAPIError('/replay', 404, { message: 'Session is still active' }));
      const session = new Session(mockClient);
      await session.start();

      await expect(session.replay()).rejects.toThrow('Session session-123 is still active');
      expect(sleep).not.toHaveBeenCalled();
    });

    it('throws NotteTimeoutError when the deadline passes', async () => {
      vi.mocked(sessionReplay).mockRejectedValue(new NotteAPIError('/replay', 404, {}));
      const session = new Session(mockClient);
      await session.start();

      await expect(session.replay({ timeoutMs: 0, pollIntervalMs: 5 })).rejects.toBeInstanceOf(NotteTimeoutError);
      await expect(session.replay({ timeoutMs: 0, pollIntervalMs: 5 })).rejects.toThrow('not ready within 0ms');
      expect(sleep).not.toHaveBeenCalled();
    });

    it('does not poll when wait is false', async () => {
      const error = new NotteAPIError('/replay', 404, {});
      vi.mocked(sessionReplay).mockRejectedValue(error);
      const session = new Session(mockClient);
      await session.start();

      await expect(session.replay({ wait: false })).rejects.toBe(error);
      expect(sessionReplay).toHaveBeenCalledTimes(1);
    });

    it.each([true, false])('uses its stop state when the API waits for close (stopped=%s)', async stopped => {
      const session = new Session(mockClient);
      await session.start();
      if (stopped) await session.stop();
      vi.mocked(sessionReplay)
        .mockRejectedValueOnce(new NotteAPIError('/replay', 404, { replay_status: 'waiting_for_session', retryable: false }))
        .mockResolvedValueOnce({ data: replays[0] } as never);
      if (stopped) {
        await expect(session.replay()).resolves.toEqual(replays[0]);
        expect(sessionReplay).toHaveBeenCalledTimes(2);
        expect(sleep).toHaveBeenCalledTimes(1);
      } else {
        await expect(session.replay()).rejects.toThrow('still active');
        expect(sessionReplay).toHaveBeenCalledTimes(1);
        expect(sleep).not.toHaveBeenCalled();
      }
    });

    it('keeps polling the old replay when a new session starts on the same object', async () => {
      vi.mocked(sessionStop).mockResolvedValue({ data: sessionResponse({ session_id: 'old-session', status: 'closed' }) } as never);
      vi.mocked(sessionStart)
        .mockResolvedValueOnce({ data: sessionResponse({ session_id: 'old-session' }) } as never)
        .mockResolvedValueOnce({ data: sessionResponse({ session_id: 'new-session' }) } as never);
      const session = new Session(mockClient);
      await session.start();
      await session.stop();
      let rejectFirst!: (error: unknown) => void;
      vi.mocked(sessionReplay)
        .mockImplementationOnce(() => new Promise<never>((_, reject) => { rejectFirst = reject; }))
        .mockResolvedValueOnce({ data: replays[0] } as never);
      const pending = session.replay();
      await session.start();
      rejectFirst(new NotteAPIError('/replay', 404, { replay_status: 'waiting_for_session', retryable: false }));
      await expect(pending).resolves.toEqual(replays[0]);
      expect(session.getId()).toBe('new-session');
      expect(sessionReplay).toHaveBeenCalledTimes(2);
      for (const [options] of vi.mocked(sessionReplay).mock.calls) {
        expect(options.path).toEqual({ session_id: 'old-session' });
      }
    });

    it.each([true, false])('does not poll when recording was disabled at creation (retryable=%s)', async retryable => {
      const session = new Session(mockClient);
      await session.start();
      const error = new NotteAPIError('/replay', 404, { replay_status: 'disabled', retryable });
      vi.mocked(sessionReplay).mockRejectedValue(error);
      await expect(session.replay()).rejects.toBe(error);
      expect(sessionReplay).toHaveBeenCalledTimes(1);
      expect(sleep).not.toHaveBeenCalled();
    });

    it('rethrows non-404 errors immediately', async () => {
      const error = new NotteAPIError('/replay', 500, {});
      vi.mocked(sessionReplay).mockRejectedValue(error);
      const session = new Session(mockClient);
      await session.start();

      await expect(session.replay()).rejects.toBe(error);
      expect(sessionReplay).toHaveBeenCalledTimes(1);
    });
  });

  describe('downloadReplay', () => {
    let tempDir: string;

    beforeEach(async () => {
      tempDir = await mkdtemp(join(tmpdir(), 'notte-replay-'));
    });

    afterEach(async () => {
      vi.unstubAllGlobals();
      await rm(tempDir, { recursive: true, force: true });
    });

    it('writes the mp4 to the given path', async () => {
      vi.mocked(sessionReplay).mockResolvedValue({ data: replaysFixture() } as never);
      const fetchMock = vi.fn(async () => new Response(new Uint8Array([1, 2, 3])));
      vi.stubGlobal('fetch', fetchMock);
      const session = new Session(mockClient);
      await session.start();

      const target = join(tempDir, 'replay.mp4');
      expect(await session.downloadReplay(target)).toBe(target);
      expect(fetchMock).toHaveBeenCalledWith('https://example.com/replay.mp4');
      expect([...(await readFile(target))]).toEqual([1, 2, 3]);
    });

    it.skipIf(process.platform === 'win32')('replaces a symlink at the path instead of writing to its target', async () => {
      vi.mocked(sessionReplay).mockResolvedValue({ data: replaysFixture() } as never);
      vi.stubGlobal('fetch', vi.fn(async () => new Response(new Uint8Array([1, 2, 3]))));
      const session = new Session(mockClient);
      await session.start();

      const { link, victim } = await planted(tempDir, 'replay.mp4');
      expect(await session.downloadReplay(link)).toBe(link);
      await expectReplaced(link, victim, new Uint8Array([1, 2, 3]));
    });

    it.skipIf(process.platform === 'win32')('writes the file at the path it returns, after a symlinked folder and ..', async () => {
      vi.mocked(sessionReplay).mockResolvedValue({ data: replaysFixture() } as never);
      vi.stubGlobal('fetch', vi.fn(async () => new Response(new Uint8Array([1, 2, 3]))));
      const session = new Session(mockClient);
      await session.start();
      await mkdir(join(tempDir, 'work'));
      await mkdir(join(tempDir, 'outside', 'child'), { recursive: true });
      await symlink(join(tempDir, 'outside', 'child'), join(tempDir, 'work', 'link'));

      const returned = await session.downloadReplay(join(tempDir, 'work', 'link') + '/../replay.mp4');
      expect(returned).toBe(join(tempDir, 'work', 'replay.mp4'));
      expect([...(await readFile(returned))]).toEqual([1, 2, 3]);
    });

    it.each(['/', '/.'])('refuses the folder form %s and keeps an existing file', async suffix => {
      vi.mocked(sessionReplay).mockResolvedValue({ data: replaysFixture() } as never);
      vi.stubGlobal('fetch', vi.fn(async () => new Response(new Uint8Array([1, 2, 3]))));
      const session = new Session(mockClient);
      await session.start();
      const target = join(tempDir, 'replay.mp4');
      await writeFile(target, 'keep');

      await expect(session.downloadReplay(`${target}${suffix}`)).rejects.toMatchObject({ code: 'EISDIR' });
      await expect(session.downloadReplay(`${join(tempDir, 'videos')}${suffix}`)).rejects.toMatchObject({ code: 'EISDIR' });
      expect(await readFile(target, 'utf8')).toBe('keep');
      expect(await readdir(tempDir)).toEqual(['replay.mp4']);
    });

    it('throws when the replay has no mp4_url', async () => {
      vi.mocked(sessionReplay).mockResolvedValue({ data: { playlist_content: '#EXTM3U', expires_at: 'x' } } as never);
      const session = new Session(mockClient);
      await session.start();
      await expect(session.downloadReplay(join(tempDir, 'replay.mp4'))).rejects.toThrow('No mp4_url available for download');
    });

    function replaysFixture(): ReplayResponse {
      return { mp4_url: 'https://example.com/replay.mp4', expires_at: '2099-01-01T00:00:00Z' };
    }
  });

  describe('cookies', () => {
    let tempDir: string;
    const cookie: Cookie = { name: 'token', value: 'abc', domain: 'example.com', path: '/', httpOnly: false };

    beforeEach(async () => {
      tempDir = await mkdtemp(join(tmpdir(), 'notte-cookies-'));
      vi.mocked(sessionCookiesSet).mockResolvedValue({ data: { success: true, message: 'ok' } } as never);
      vi.mocked(sessionCookiesGet).mockResolvedValue({ data: { cookies: [cookie] } } as never);
    });

    afterEach(async () => {
      await rm(tempDir, { recursive: true, force: true });
    });

    it('sets and gets cookies', async () => {
      const session = new Session(mockClient);
      await session.start();
      expect(await session.setCookies([cookie])).toEqual({ success: true, message: 'ok' });
      expect(sessionCookiesSet).toHaveBeenCalledWith(expect.objectContaining({ body: { cookies: [cookie] } }));
      expect(await session.getCookies()).toEqual([cookie]);
    });

    it('sets cookies from a JSON file', async () => {
      const file = join(tempDir, 'cookies.json');
      await writeFile(file, JSON.stringify([cookie]));
      const session = new Session(mockClient);
      await session.start();
      await session.setCookiesFromFile(file);
      expect(sessionCookiesSet).toHaveBeenCalledWith(expect.objectContaining({ body: { cookies: [cookie] } }));
    });

    it('warns and continues when the cookie_file does not exist at start', async () => {
      const file = join(tempDir, 'missing.json');
      const session = new Session(mockClient, { cookie_file: file });
      await session.start();
      expect(sessionCookiesSet).not.toHaveBeenCalled();
      expect(warnSpy).toHaveBeenCalledWith(expect.stringContaining(`Cookie file ${file} not found`));
    });

    it('loads the cookie_file on start and appends the session cookies on stop', async () => {
      const file = join(tempDir, 'cookies.json');
      const existing: Cookie = { ...cookie, name: 'existing' };
      await writeFile(file, JSON.stringify([existing]));
      const session = new Session(mockClient, { cookie_file: file });

      await session.start();
      expect(sessionCookiesSet).toHaveBeenCalledWith(expect.objectContaining({ body: { cookies: [existing] } }));

      await session.stop();
      expect(sessionCookiesGet).toHaveBeenCalledTimes(1);
      expect(JSON.parse(await readFile(file, 'utf-8'))).toEqual([existing, cookie]);
      expect(session.isSessionActive()).toBe(false);
    });

    it('stops the remote session with close_reason error when cookie loading fails after start', async () => {
      const file = join(tempDir, 'broken.json');
      await writeFile(file, '{not json');
      const session = new Session(mockClient, { cookie_file: file });

      await expect(session.start()).rejects.toThrow();

      expect(sessionStop).toHaveBeenCalledWith(expect.objectContaining({ query: { close_reason: 'error' } }));
      expect(session.isSessionActive()).toBe(false);
    });

    it('stops the remote session when the cookie upload fails after start', async () => {
      const file = join(tempDir, 'cookies.json');
      await writeFile(file, JSON.stringify([cookie]));
      vi.mocked(sessionCookiesSet).mockRejectedValueOnce(new NotteAPIError('/sessions/x/cookies', 500, { message: 'boom' }));
      const session = new Session(mockClient, { cookie_file: file });

      await expect(session.start()).rejects.toBeInstanceOf(NotteAPIError);

      expect(sessionStop).toHaveBeenCalledWith(expect.objectContaining({ query: { close_reason: 'error' } }));
      expect(session.isSessionActive()).toBe(false);
    });

    it('creates the cookie_file on stop when it did not exist', async () => {
      const file = join(tempDir, 'new.json');
      const session = new Session(mockClient, { cookie_file: file });
      await session.start();
      await session.stop();
      expect(JSON.parse(await readFile(file, 'utf-8'))).toEqual([cookie]);
    });

    it('logs and still stops when saving cookies fails', async () => {
      vi.mocked(sessionCookiesGet).mockRejectedValue(new Error('cookies unavailable'));
      const errorSpy = vi.spyOn(console, 'error').mockImplementation(() => {});
      const session = new Session(mockClient, { cookie_file: join(tempDir, 'cookies.json') });
      await session.start();
      await session.stop();
      expect(errorSpy).toHaveBeenCalledWith(expect.stringContaining('Error saving cookies'));
      expect(sessionStop).toHaveBeenCalled();
    });
  });

  describe('storage', () => {
    it('sends use_file_storage and binds the storage to the session id', async () => {
      const storage = { setSessionId: vi.fn(), forSession: vi.fn() } as unknown as RemoteFileStorage;
      vi.mocked(storage.forSession).mockReturnValue(storage);
      const session = new Session(mockClient, { storage, proxies: false });
      expect(session.storage).toBe(storage);

      await session.start();

      expect(sessionStart).toHaveBeenCalledWith(expect.objectContaining({ body: { proxies: false, use_file_storage: true } }));
      expect(vi.mocked(storage.forSession)).toHaveBeenCalledWith('session-123');
      expect(session.storage).toBe(storage);
    });
  });

  describe('observe', () => {
    const observation = { space: { description: '', interaction_actions: [] }, metadata: {} };

    beforeEach(() => {
      vi.mocked(pageObserve).mockResolvedValue({ data: observation } as never);
    });

    it('defaults to fast perception', async () => {
      const session = new Session(mockClient);
      await session.start();
      expect(await session.observe()).toEqual(observation);
      expect(pageObserve).toHaveBeenCalledWith(expect.objectContaining({ body: { perception_type: 'fast' } }));
    });

    it('keeps the legacy string signature', async () => {
      const session = new Session(mockClient);
      await session.start();
      await session.observe('deep');
      expect(pageObserve).toHaveBeenCalledWith(expect.objectContaining({ body: { perception_type: 'deep' } }));
    });

    it('accepts the full observe request and the session default perception type', async () => {
      const session = new Session(mockClient, { perception_type: 'deep' });
      await session.start();
      await session.observe({ instructions: 'click jobs', max_nb_actions: 5, perception_type: null });
      expect(pageObserve).toHaveBeenCalledWith(
        expect.objectContaining({ body: { instructions: 'click jobs', max_nb_actions: 5, perception_type: 'deep' } }),
      );
    });

    it('warns once per session about deprecated observe options, and still sends them', async () => {
      const warn = vi.spyOn(console, 'warn').mockImplementation(() => undefined);
      const session = new Session(mockClient);
      await session.start();
      await session.observe({ instructions: 'click jobs', perception_type: 'deep' });
      await session.observe({ instructions: 'click jobs', perception_type: 'deep' });
      expect(pageObserve).toHaveBeenLastCalledWith(
        expect.objectContaining({ body: { instructions: 'click jobs', perception_type: 'deep' } }),
      );
      const messages = warn.mock.calls.map(([message]) => String(message)).filter((message) => message.includes('December 1, 2026'));
      expect(messages).toHaveLength(2);
      expect(messages[0]).toContain('`observe({ instructions })` is deprecated');
      expect(messages[0]).toContain('session.act()');
      expect(messages[1]).toContain("use `perception_type: 'fast'` (the default)");
      for (const message of messages) {
        expect(message).toContain('https://docs.notte.cc/features/sessions/observe-migration');
      }
      warn.mockRestore();
    });

    it('warns about a deep session default and not about fast observes', async () => {
      const warn = vi.spyOn(console, 'warn').mockImplementation(() => undefined);
      const fast = new Session(mockClient);
      await fast.start();
      await fast.observe();
      await fast.observe({ perception_type: 'fast', instructions: null });
      expect(warn.mock.calls.filter(([message]) => String(message).includes('December 1, 2026'))).toEqual([]);
      const deep = new Session(mockClient, { perception_type: 'deep' });
      await deep.start();
      await deep.observe();
      expect(warn).toHaveBeenCalledWith(expect.stringContaining("`perception_type: 'deep'` is deprecated"));
      warn.mockRestore();
    });

    it('gives a complete replacement for each deprecated observe option', async () => {
      const warn = vi.spyOn(console, 'warn').mockImplementation(() => undefined);
      const session = new Session(mockClient);
      await session.start();
      await session.observe({ instructions: 'click jobs', perception_type: 'deep' });
      const messages = warn.mock.calls.map(([message]) => String(message)).filter((message) => message.includes('December 1, 2026'));
      expect(messages).toHaveLength(2);
      for (const message of messages) {
        expect(message).not.toMatch(/<<|>>|pending/i);
      }
      // The replacement for instructions: observe without them, which never warns.
      warn.mockClear();
      await session.observe();
      const lastBody = (vi.mocked(pageObserve).mock.lastCall?.[0] as unknown as { body?: Record<string, unknown> } | undefined)?.body ?? {};
      expect(lastBody.instructions).toBeUndefined();
      expect(lastBody.perception_type ?? 'fast').toBe('fast');
      expect(warn.mock.calls.filter(([message]) => String(message).includes('December 1, 2026'))).toEqual([]);
      warn.mockRestore();
    });

    it('rejects when not started', async () => {
      await expect(new Session(mockClient).observe()).rejects.toThrow('Session not started');
    });
  });

  describe('debug info', () => {
    const debug: SessionDebugResponse = {
      debug_url: 'https://debug',
      ws: { cdp: 'wss://api.notte.cc/cdp', recording: 'wss://rec', logs: 'wss://logs' },
      tabs: [
        { metadata: { tab_id: 0, title: 'a', url: 'https://a' }, debug_url: 'https://a/debug', ws_url: 'wss://a' },
        { metadata: { tab_id: 1, title: 'b', url: 'https://b' }, debug_url: 'https://b/debug', ws_url: 'wss://b' },
      ],
    };

    beforeEach(() => {
      vi.mocked(sessionDebugInfo).mockResolvedValue({ data: debug } as never);
    });

    it('returns the debug info', async () => {
      const session = new Session(mockClient);
      await session.start();
      expect(await session.debugInfo()).toEqual(debug);
      expect(sessionDebugInfo).toHaveBeenCalledWith(expect.objectContaining({ path: { session_id: 'session-123' } }));
    });

    it('returns a tab from the debug info', async () => {
      const session = new Session(mockClient);
      await session.start();
      expect(await session.debugTabInfo()).toEqual(debug.tabs[0]);
      expect(await session.debugTabInfo(1)).toEqual(debug.tabs[1]);
      await expect(session.debugTabInfo(2)).rejects.toThrow('Tab 2 not found');
    });
  });

  describe('getScript', () => {
    it('requests a standalone workflow by default and works after stop', async () => {
      const code = { python_script: 'print(1)', json_actions: [] };
      vi.mocked(getSessionScript).mockResolvedValue({ data: code } as never);
      const session = new Session(mockClient);
      await session.start();
      await session.stop();

      expect(await session.getScript()).toEqual(code);
      expect(getSessionScript).toHaveBeenCalledWith(
        expect.objectContaining({ path: { session_id: 'session-123' }, query: { as_workflow: true } }),
      );

      await session.getScript({ as_workflow: false, infer_response_format: true });
      expect(getSessionScript).toHaveBeenLastCalledWith(
        expect.objectContaining({ query: { as_workflow: false, infer_response_format: true } }),
      );
    });
  });

  describe('getters', () => {
    it('should return null for getId when session not started', () => {
      expect(new Session(mockClient).getId()).toBeNull();
    });

    it('should return false for isSessionActive when session not started', () => {
      expect(new Session(mockClient).isSessionActive()).toBe(false);
    });

    it('should return null for getResponse when no operations performed', () => {
      expect(new Session(mockClient).getResponse()).toBeNull();
    });
  });

  describe('context manager', () => {
    it('stops with an error reason and preserves callback exceptions', async () => {
      vi.mocked(sessionStop).mockResolvedValue({
        data: sessionResponse({ status: 'closed', close_reason: 'error' }),
      } as never);
      const callbackError = new Error('callback failed');
      const session = new Session(mockClient);

      await expect(session.use(async () => {
        throw callbackError;
      })).rejects.toBe(callbackError);

      expect(sessionStop).toHaveBeenCalledWith(expect.objectContaining({ query: { close_reason: 'error' } }));
      expect(session.getResponse()?.close_reason).toBe('error');
      expect(warnSpy).toHaveBeenCalledWith(expect.stringContaining('Session exiting because of exception'));
    });

    it('stops with the manual reason and returns the callback result', async () => {
      const session = new Session(mockClient);
      expect(await session.use(async s => s.getId())).toBe('session-123');
      expect(sessionStop).toHaveBeenCalledWith(expect.objectContaining({ query: { close_reason: 'manual' } }));
      expect(session.isSessionActive()).toBe(false);
    });

    it('propagates stop errors when the callback succeeded', async () => {
      vi.mocked(sessionStop).mockRejectedValue(new Error('stop failed'));
      await expect(new Session(mockClient).use(async () => 'ok')).rejects.toThrow('stop failed');
    });

    it('logs stop errors when the callback failed', async () => {
      const errorSpy = vi.spyOn(console, 'error').mockImplementation(() => {});
      vi.mocked(sessionStop).mockRejectedValue(new Error('stop failed'));
      await expect(new Session(mockClient).use(async () => {
        throw new Error('callback failed');
      })).rejects.toThrow('callback failed');
      expect(errorSpy).toHaveBeenCalledWith('[Session] Failed to stop session after callback error:', expect.any(Error));
    });

    it('supports async iteration', async () => {
      const session = new Session(mockClient);
      for await (const active of session) {
        expect(active.isSessionActive()).toBe(true);
      }
      expect(session.isSessionActive()).toBe(false);
      expect(sessionStop).toHaveBeenCalledTimes(1);
    });
  });

  describe('viewer', () => {
    it('should open the viewer when open_viewer is true', async () => {
      vi.mocked(sessionStart).mockResolvedValue({
        data: sessionResponse({ viewer_url: 'https://viewer.notte.cc/session-123' }),
      } as never);

      const session = new Session(mockClient, { headless: true, open_viewer: true });
      await session.start();

      const startCall = vi.mocked(sessionStart).mock.calls[0][0] as { body: Record<string, unknown> };
      expect(startCall.body).toEqual({});
      expect(startCall.body).not.toHaveProperty('open_viewer');
      expect(openBrowser).toHaveBeenCalledWith('https://viewer.notte.cc/session-123');
    });

    it('should not open the viewer when open_viewer is false', async () => {
      vi.mocked(sessionStart).mockResolvedValue({
        data: sessionResponse({ viewer_url: 'https://viewer.notte.cc/session-123' }),
      } as never);

      const session = new Session(mockClient, { headless: true, open_viewer: false });
      await session.start();

      expect(openBrowser).not.toHaveBeenCalled();
    });

    it('should keep the session active when open_viewer is true but viewer_url is missing', async () => {
      const session = new Session(mockClient, { headless: true, open_viewer: true });
      await expect(session.start()).resolves.toBeUndefined();

      expect(session.getId()).toBe('session-123');
      expect(session.isSessionActive()).toBe(true);
      expect(openBrowser).not.toHaveBeenCalled();
      expect(warnSpy).toHaveBeenCalledWith('[Session] No viewer URL available; session started without opening a viewer.');
    });

    it('should throw when opening a viewer before session start', () => {
      expect(() => new Session(mockClient).viewer()).toThrow('Session not started');
    });

    it('should throw when manually opening a viewer without viewer_url', async () => {
      const session = new Session(mockClient);
      await session.start();
      expect(() => session.viewer()).toThrow('No viewer URL available for this session');
    });
  });
});

// Note: For comprehensive integration tests that test actual API interactions,
// see session.integration.test.ts which requires NOTTE_API_KEY environment variable.

describe('Session storage binding', () => {
  it('clones a storage already bound to another session instead of rebinding it', async () => {
    const storage = { forSession: vi.fn(), setSessionId: vi.fn() };
    const clone = { forSession: vi.fn(), setSessionId: vi.fn() };
    storage.forSession.mockReturnValue(clone);
    vi.mocked(sessionStart).mockResolvedValue({ data: sessionResponse({ session_id: 'session-b' }) } as never);

    const session = new Session(mockNotteClient(), { storage: storage as never });
    await session.start();

    expect(storage.forSession).toHaveBeenCalledWith('session-b');
    expect(storage.setSessionId).not.toHaveBeenCalled();
    expect(session.storage).toBe(clone);
    expect(sessionStart).toHaveBeenCalledWith(expect.objectContaining({ body: expect.objectContaining({ use_file_storage: true }) }));
  });
});
