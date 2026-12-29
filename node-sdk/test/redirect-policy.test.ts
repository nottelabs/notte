import { readdirSync, readFileSync, statSync } from 'node:fs';
import { join, relative, sep } from 'node:path';
import { describe, expect, it } from 'vitest';
import { nextRedirectHop, ORIGIN_BOUND_HEADERS, redirectRefusal } from '@/redirect-policy';

const SRC = join(__dirname, '..', 'src');

// Source without its comment lines, so a comment that mentions the mode does not count.
function code(path: string): string {
  return readFileSync(path, 'utf8').split('\n').filter(line => !/^\s*(\/\/|\*|\/\*)/.test(line)).join('\n');
}

function sourceFiles(dir: string): string[] {
  return readdirSync(dir).flatMap(name => {
    const path = join(dir, name);
    if (statSync(path).isDirectory()) return name === 'lib' ? [] : sourceFiles(path);
    return path.endsWith('.ts') ? [path] : [];
  });
}

describe('redirectRefusal', () => {
  it.each([
    ['https://api.notte.cc/a', 'https://runtime.example/b'],
    ['http://localhost:8000/a', 'http://127.0.0.1:9000/b'],
    ['http://127.0.0.1:8000/a', 'http://[::1]:9000/b'],
    ['http://localhost:8000/a', 'https://runtime.example/b'],
  ])('follows %s -> %s', (from, to) => {
    expect(redirectRefusal(new URL(from), new URL(to))).toBeUndefined();
  });

  it.each([
    ['https://api.notte.cc/a', 'http://localhost:8000/b'],
    ['https://localhost:8443/a', 'http://localhost:8000/b'],
    ['https://api.notte.cc/a', 'http://[::1]:8000/b'],
    ['https://api.notte.cc/a', 'http://runtime.example/b'],
    ['http://localhost:8000/a', 'http://runtime.example/b'],
    ['http://runtime.example/a', 'http://localhost:8000/b'],
    ['http://localhost:8000/a', 'ftp://localhost/b'],
    ['http://localhost:8000/a', 'http://127.0.0.2:8000/b'],
  ])('refuses %s -> %s', (from, to) => {
    expect(redirectRefusal(new URL(from), new URL(to))).toContain('insecure URL');
  });

  it('refuses URL credentials', () => {
    expect(redirectRefusal(new URL('https://api.notte.cc/a'), new URL('https://u:p@runtime.example/b'))).toContain(
      'credentials',
    );
  });
});

describe('nextRedirectHop', () => {
  const API_HEADERS = {
    Authorization: 'Bearer k',
    'Proxy-Authorization': 'Basic p',
    Cookie: 'session=s',
    'X-DB-Preview': 'branch',
    'X-Notte-Auth-Capability': 'capability',
    'X-Notte-Api-Key': 'k', // pragma: allowlist secret
  };
  const hop = (from: string, location: string, extra: Partial<Parameters<typeof nextRedirectHop>[0]> = {}) =>
    nextRedirectHop({
      hop: 0, status: 307, initialUrl: new URL(from), from: new URL(from), location,
      runtimeHandoff: false, headers: new Headers(API_HEADERS), ...extra,
    });
  const kept = (result: ReturnType<typeof nextRedirectHop>) => {
    if ('refusal' in result) throw new Error(result.refusal);
    return ORIGIN_BOUND_HEADERS.filter(name => result.headers.has(name));
  };

  it('matches the Python SDK header list', () => {
    expect(ORIGIN_BOUND_HEADERS).toEqual(expect.arrayContaining(
      ['authorization', 'cookie', 'x-db-preview', 'x-notte-auth-capability', 'x-notte-api-key'],
    ));
  });

  it.each([
    ['another host', 'https://api.notte.cc/a', 'https://evil.example/b'],
    ['another port', 'https://api.notte.cc/a', 'https://api.notte.cc:8443/b'],
    ['an upgrade to HTTPS', 'http://localhost:8000/a', 'https://localhost:8000/b'],
    ['another loopback port', 'http://localhost:8000/a', 'http://localhost:9000/b'],
    ['a subdomain', 'https://api.notte.cc/a', 'https://x.api.notte.cc/b'],
    ['a protocol-relative URL', 'https://api.notte.cc/a', '//evil.example/b'],
  ])('drops every origin-bound header on a hop to %s', (_name, from, location) => {
    expect(kept(hop(from, location))).toEqual([]);
  });

  it.each([
    ['a relative path', 'https://api.notte.cc/a', '/b'],
    ['an explicit default port', 'https://api.notte.cc/a', 'https://api.notte.cc:443/b'],
    ['an upper-case host', 'https://api.notte.cc/a', 'https://API.NOTTE.CC/b'],
  ])('keeps them on a hop to %s (same origin)', (_name, from, location) => {
    expect(kept(hop(from, location))).toEqual(ORIGIN_BOUND_HEADERS.filter(name => name !== 'host'));
  });

  it('keeps only the runtime key on the first hop of the runtime handoff', () => {
    expect(kept(hop('https://api.notte.cc/functions/f/runs/r', 'https://runtime.example/x', { runtimeHandoff: true })))
      .toEqual(['x-notte-api-key']);
  });

  it.each([
    ['a later hop', { hop: 1 }],
    ['a 302', { status: 302 }],
    ['a request that is not the handoff', { runtimeHandoff: false }],
  ])('drops the runtime key on %s', (_name, extra) => {
    expect(kept(hop('https://api.notte.cc/functions/f/runs/r', 'https://runtime.example/x', { runtimeHandoff: true, ...extra })))
      .toEqual([]);
  });

  it.each([
    ['a downgrade', 'http://api.notte.cc/b', 'insecure URL'],
    ['a downgrade to loopback', 'http://127.0.0.1:2375/b', 'insecure URL'],
    ['URL credentials', 'https://u:p@api.notte.cc/b', 'credentials'], // pragma: allowlist secret
  ])('refuses %s', (_name, location, message) => {
    const result = hop('https://api.notte.cc/a', location);
    expect('refusal' in result && result.refusal).toContain(message);
  });

  it('refuses the eleventh hop', () => {
    expect(hop('https://api.notte.cc/a', '/b', { hop: 10 })).toEqual({ refusal: 'Too many API redirects' });
  });

  it('leaves the previous hop headers as they are', () => {
    const headers = new Headers(API_HEADERS);
    hop('https://api.notte.cc/a', 'https://evil.example/b', { headers });
    expect(headers.get('cookie')).toBe('session=s');
  });
});

describe('redirect call sites', () => {
  // A request the SDK sends with `redirect: 'manual'` follows its redirects itself, so each
  // such site must plan every hop with the shared policy. The lists pin every site: a new
  // one (a new file, or another loop in a listed file) fails here until it is checked and
  // added. Each loop has two sites, its first request and its hop request. `presigned.ts`
  // has one and no loop: it refuses every redirect instead of following it.
  const MANUAL_REDIRECT_SITES: Record<string, number> = {
    'api-redirects.ts': 2,
    'presigned.ts': 1,
    'proxy/core.ts': 2,
  };
  const HOP_PLANNERS: Record<string, number> = {
    'api-redirects.ts': 1,
    'proxy/core.ts': 1,
  };
  const MANUAL = /redirect:\s*(['"`])manual\1/g;
  const count = (pattern: RegExp) => Object.fromEntries(
    sourceFiles(SRC)
      .map(path => [relative(SRC, path).split(sep).join('/'), (code(path).match(pattern) ?? []).length] as const)
      .filter(([, sites]) => sites > 0),
  );

  it('lists every manual-redirect site', () => {
    expect(count(MANUAL)).toEqual(MANUAL_REDIRECT_SITES);
  });

  it('plans every hop with nextRedirectHop', () => {
    expect(count(/(?<![\w.]|function\s)nextRedirectHop\(/g)).toEqual(HOP_PLANNERS);
  });

  it('installs the redirect policy on every generated client', () => {
    // NotteClient's client, the legacy createClient() and, in index.ts, the exported singleton.
    expect(count(/(?<![\w.])(createClient|createGeneratedClient)\(\s*(\{|\))/g)).toEqual({ 'client.ts': 1, 'index.ts': 1 });
    expect(count(/(?<![\w.]|function\s)installRedirectPolicy\(/g)).toEqual({ 'client.ts': 1, 'index.ts': 2 });
  });

  it('downloads every presigned storage URL through fetchPresigned', () => {
    // Function code and the replay MP4. A new presigned download fails here until it uses it.
    expect(count(/(?<![\w.]|function\s)fetchPresigned\(/g)).toEqual({ 'functions.ts': 1, 'session.ts': 1 });
  });

  it('lists every direct fetch', () => {
    // Every other request goes through a generated client. A direct fetch follows redirects
    // the way it is told to, so each one is checked and pinned here with the reason it is safe.
    expect(count(/(?<![\w.]|async\s)fetch\s*\(/g)).toEqual({
      // Its manual redirects are planned by nextRedirectHop (above).
      'proxy/core.ts': 2,
      // Presigned run payload upload and download: `redirect: 'error'`, no API headers.
      'run-payloads.ts': 2,
      // fetchPresigned: presigned storage downloads, HTTPS (or loopback HTTP) only, every redirect refused.
      'presigned.ts': 1,
      // Script text run inside the browser page, not a request from the SDK.
      'page-fetch.ts': 1,
    });
  });
});
