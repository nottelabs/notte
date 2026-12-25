/** `session.pause()` and `session.resume()`. Mirrors `tests/sdk/test_session_pause.py`. */
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { chromium } from 'playwright-core';
import { NotteAPIError, NotteTimeoutError, SessionClosedError } from '@/errors';
import { Session } from '@/session';
import {
  sessionAuthReadiness,
  sessionCookiesGet,
  sessionPause,
  sessionResume,
  sessionStart,
  sessionStatus,
  sessionStop,
} from '@/lib/client/sdk.gen';
import { mockNotteClient, sessionResponse } from './helpers/session-mocks';

vi.mock('@/lib/client/sdk.gen', () => ({
  sessionAuthReadiness: vi.fn(),
  sessionCookiesGet: vi.fn(),
  sessionPause: vi.fn(),
  sessionResume: vi.fn(),
  sessionStart: vi.fn(),
  sessionStatus: vi.fn(),
  sessionStop: vi.fn(),
}));

vi.mock('playwright-core', () => ({ chromium: { connectOverCDP: vi.fn() } }));

const FIRST = 'wss://example.test/first';
const SECOND = 'wss://example.test/second';

function browser() {
  const page = {};
  return {
    contexts: () => [{ on: vi.fn(), pages: () => [page] }],
    isConnected: vi.fn(() => true),
    close: vi.fn().mockResolvedValue(undefined),
  };
}

function answer(operation: unknown, overrides: Parameters<typeof sessionResponse>[0]) {
  vi.mocked(operation as typeof sessionStart).mockResolvedValue({ data: sessionResponse(overrides) } as never);
}

describe('session.pause() and session.resume()', () => {
  let session: Session;

  beforeEach(async () => {
    vi.resetAllMocks();
    vi.spyOn(console, 'warn').mockImplementation(() => {});
    answer(sessionStart, { cdp_url: FIRST });
    answer(sessionPause, { status: 'paused' });
    answer(sessionResume, { cdp_url: SECOND });
    answer(sessionStatus, { status: 'paused' });
    answer(sessionStop, { status: 'closed' });
    session = new Session(mockNotteClient());
    await session.start();
  });

  it('reconnects to the new CDP URL after a resume', async () => {
    const [before, after] = [browser(), browser()];
    vi.mocked(chromium.connectOverCDP).mockResolvedValueOnce(before as never).mockResolvedValueOnce(after as never);
    const page = await session.page();

    await session.pause();
    expect(before.close).toHaveBeenCalledTimes(1);
    expect(session.isSessionActive()).toBe(true);
    await session.resume();

    expect(await session.page()).not.toBe(page);
    expect(vi.mocked(chromium.connectOverCDP).mock.calls.map(call => call[0])).toEqual([FIRST, SECOND]);
    expect(vi.mocked(sessionPause).mock.calls[0]![0].path).toEqual({ session_id: 'session-123' });
    expect(vi.mocked(sessionResume).mock.calls[0]![0].path).toEqual({ session_id: 'session-123' });
  });

  it('keeps the page when the pause is refused', async () => {
    const connected = browser();
    vi.mocked(chromium.connectOverCDP).mockResolvedValue(connected as never);
    const page = await session.page();
    const refused = new NotteAPIError('sessions/session-123/pause', 409, {});
    vi.mocked(sessionPause).mockRejectedValue(refused);

    await expect(session.pause()).rejects.toBe(refused);
    expect(await session.cdpUrl()).toBe(FIRST);
    expect(sessionStatus).not.toHaveBeenCalled();
    expect(connected.close).not.toHaveBeenCalled();
    expect(await session.page()).toBe(page);
  });

  it('treats a pause the API could not confirm as paused', async () => {
    const connected = browser();
    vi.mocked(chromium.connectOverCDP).mockResolvedValue(connected as never);
    await session.page();
    const headers = { 'x-error-class': 'SessionPauseUnconfirmedError' };
    const error = new NotteAPIError('sessions/session-123/pause', 503, {}, new Response(null, { status: 503, headers }));
    vi.mocked(sessionPause).mockRejectedValue(error);

    await expect(session.pause()).rejects.toBe(error);
    expect(connected.close).toHaveBeenCalledTimes(1);
    await expect(session.cdpUrl()).rejects.toThrow('call resume()');
  });

  it('replaces a page disconnected by another client, and keeps a connected one', async () => {
    const [before, after] = [browser(), browser()];
    vi.mocked(chromium.connectOverCDP).mockResolvedValueOnce(before as never).mockResolvedValueOnce(after as never);
    answer(sessionStatus, { cdp_url: SECOND });
    const page = await session.page();
    expect(await session.page()).toBe(page);
    expect(sessionStatus).not.toHaveBeenCalled();

    before.isConnected.mockReturnValue(false);
    expect(await session.page()).not.toBe(page);
    expect(vi.mocked(chromium.connectOverCDP).mock.calls.map(call => call[0])).toEqual([FIRST, SECOND]);
    expect(sessionStatus).toHaveBeenCalledTimes(1);
  });

  it('reads the session again after a pause that timed out', async () => {
    vi.mocked(sessionPause).mockRejectedValue(new NotteTimeoutError('timed out'));
    vi.mocked(chromium.connectOverCDP).mockResolvedValue(browser() as never);
    await session.page();
    await expect(session.pause()).rejects.toThrow('timed out');
    // Even while Playwright still reports the connection open.
    await expect(session.page()).rejects.toThrow('call resume()');
  });

  it('does not replace a newer response with a slow status read', async () => {
    let answerStatus: (value: never) => void = () => {};
    vi.mocked(sessionStatus).mockReturnValueOnce(new Promise(resolve => { answerStatus = resolve; }) as never);
    const read = session.status();
    await session.pause();
    await session.resume();
    answerStatus({ data: sessionResponse({ status: 'paused' }) } as never);
    await read;
    expect(await session.cdpUrl()).toBe(SECOND);
  });

  it('reports a session that closed while its page was open', async () => {
    const connected = browser();
    vi.mocked(chromium.connectOverCDP).mockResolvedValue(connected as never);
    await session.page();
    connected.isConnected.mockReturnValue(false);
    vi.mocked(sessionStatus)
      .mockResolvedValueOnce({ data: sessionResponse({ status: 'timed_out' }) } as never)
      .mockRejectedValue(new Error('status unavailable'));
    await expect(session.page()).rejects.toBeInstanceOf(SessionClosedError);
    expect(chromium.connectOverCDP).toHaveBeenCalledTimes(1);
  });

  it.each(['SessionPauseExpiredError', 'SessionNotResumableError'])('notices that a resume closed the session (%s)', async errorClass => {
    const response = new Response(null, { status: 409, headers: { 'x-error-class': errorClass } });
    vi.mocked(sessionResume).mockRejectedValue(new NotteAPIError('sessions/session-123/resume', 409, {}, response));
    answer(sessionStatus, { status: 'closed' });
    await expect(session.resume()).rejects.toMatchObject({ errorClass });
    await expect(session.page()).rejects.toBeInstanceOf(SessionClosedError);
  });

  it.each(['answers', 'fails'])('ignores a resume that %s after the session was replaced', async outcome => {
    let settle: () => void = () => {};
    vi.mocked(sessionResume).mockReturnValue(new Promise((resolve, reject) => {
      settle = () => outcome === 'answers'
        ? resolve({ data: sessionResponse({ cdp_url: SECOND }) } as never)
        : reject(new NotteTimeoutError('timed out'));
    }) as never);
    const resumed = session.resume().catch(() => {});
    await session.stop();
    answer(sessionStart, { session_id: 'session-456', cdp_url: FIRST });
    await session.start();
    const connected = browser();
    vi.mocked(chromium.connectOverCDP).mockResolvedValue(connected as never);
    const page = await session.page();
    settle();
    await resumed;
    expect(session.getResponse()?.session_id).toBe('session-456');
    expect(await session.page()).toBe(page);
    expect(sessionStatus).not.toHaveBeenCalled();
    expect(connected.close).not.toHaveBeenCalled();
  });

  it('polls again, within its deadline, when another status read overtakes the auth wait', async () => {
    answer(sessionStart, { status: 'authenticating' });
    session = new Session(mockNotteClient());
    await session.start({ wait_for_authentication: false });
    vi.mocked(sessionAuthReadiness).mockResolvedValue({ data: { status: 'active' } } as never);
    // Each read of the wait is overtaken by one of the caller, which still sees the login running.
    let overtaken = 0;
    vi.mocked(sessionStatus).mockImplementation((async (options: { signal?: AbortSignal }) => {
      if (!options.signal) return { data: sessionResponse({ status: 'authenticating' }) };
      overtaken += 1;
      await session.status();
      return { data: sessionResponse({ status: 'active' }) };
    }) as never);
    await expect(session.waitForAuth({ timeoutMs: 100, pollIntervalMs: 10 })).rejects.toThrow('Timed out waiting');
    expect(overtaken).toBeGreaterThan(1);

    answer(sessionStatus, { status: 'active', cdp_url: SECOND });
    await session.waitForAuth({ pollIntervalMs: 10 });
    expect(await session.cdpUrl()).toBe(SECOND);
  });

  it.each(['readiness', 'status'])('ends an auth wait whose session was replaced during its %s read', async read => {
    answer(sessionStart, { status: 'authenticating' });
    session = new Session(mockNotteClient());
    await session.start({ wait_for_authentication: false });
    const replace = async () => {
      await session.stop();
      answer(sessionStart, { session_id: 'session-456', status: 'authenticating' });
      await session.start({ wait_for_authentication: false });
    };
    vi.mocked(sessionAuthReadiness).mockImplementation((async () => {
      if (read === 'readiness') await replace();
      return { data: { status: 'active' } };
    }) as never);
    vi.mocked(sessionStatus).mockImplementation((async () => {
      if (read === 'status') await replace();
      return { data: sessionResponse({ status: 'active' }) };
    }) as never);
    await expect(session.waitForAuth()).rejects.toThrow('session-123 was stopped');
    expect(session.getResponse()).toMatchObject({ session_id: 'session-456', status: 'authenticating' });
  });

  it('keeps the page after a pause that timed out and did not happen', async () => {
    const connected = browser();
    vi.mocked(chromium.connectOverCDP).mockResolvedValue(connected as never);
    const page = await session.page();
    vi.mocked(sessionPause).mockRejectedValue(new NotteTimeoutError('timed out'));
    answer(sessionStatus, { status: 'active' });
    await expect(session.pause()).rejects.toThrow('timed out');
    expect(await session.page()).toBe(page);
    expect(connected.close).not.toHaveBeenCalled();
  });

  it('uses the CDP URL a status read answers, until the session is stopped', async () => {
    answer(sessionStatus, { cdp_url: SECOND });
    await session.status();
    expect(await session.cdpUrl()).toBe(SECOND);
    await session.stop();
    // The session's record can close after the stop answered.
    await session.status();
    expect(session.getResponse()?.status).toBe('closed');
  });

  it('says to resume a paused session, and uses one resumed elsewhere', async () => {
    await session.pause();
    await expect(session.cdpUrl()).rejects.toThrow('Session session-123 is paused: call resume() to use its browser.');
    answer(sessionStatus, { cdp_url: SECOND });
    expect(await session.cdpUrl()).toBe(SECOND);
  });

  it('stops a paused session without reading its cookies', async () => {
    session = new Session(mockNotteClient(), { cookie_file: '/nonexistent/cookies.json' });
    await session.start();
    await session.pause();
    await session.stop();
    expect(sessionCookiesGet).not.toHaveBeenCalled();
    expect(sessionStop).toHaveBeenCalledTimes(1);
  });

  it('does not let a status read begun before a second failed pause vouch for the session', async () => {
    vi.mocked(sessionPause).mockRejectedValue(new NotteTimeoutError('timed out'));
    await expect(session.pause()).rejects.toThrow('timed out');
    let answerStatus: (value: never) => void = () => {};
    vi.mocked(sessionStatus).mockReturnValueOnce(new Promise(resolve => { answerStatus = resolve; }) as never);
    const read = session.status();
    await expect(session.pause()).rejects.toThrow('timed out');
    answerStatus({ data: sessionResponse({ cdp_url: FIRST }) } as never);
    await read;
    await expect(session.cdpUrl()).rejects.toThrow('call resume()');
  });

  it('notices a pause that fails while a resume closes the page', async () => {
    const connected = browser();
    vi.mocked(chromium.connectOverCDP).mockResolvedValue(connected as never);
    await session.page();
    vi.mocked(sessionPause).mockRejectedValue(new NotteTimeoutError('timed out'));
    connected.close.mockImplementation(async () => { await session.pause().catch(() => {}); });
    await session.resume();
    await expect(session.cdpUrl()).rejects.toThrow('call resume()');
  });

  it('stops a session paused elsewhere without reading its cookies', async () => {
    const connected = browser();
    vi.mocked(chromium.connectOverCDP).mockResolvedValue(connected as never);
    session = new Session(mockNotteClient(), { cookie_file: '/nonexistent/cookies.json' });
    await session.start();
    await session.page();
    connected.isConnected.mockReturnValue(false);
    await session.stop();
    expect(sessionCookiesGet).not.toHaveBeenCalled();
    expect(sessionStop).toHaveBeenCalledTimes(1);
  });

  it('needs a started session', async () => {
    const unstarted = new Session(mockNotteClient());
    await expect(unstarted.pause()).rejects.toThrow('Session not started');
    await expect(unstarted.resume()).rejects.toThrow('Session not started');
  });
});
