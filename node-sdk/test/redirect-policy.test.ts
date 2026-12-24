import { readdirSync, readFileSync, statSync } from 'node:fs';
import { join, relative, sep } from 'node:path';
import { describe, expect, it } from 'vitest';
import { redirectRefusal } from '@/redirect-policy';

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

describe('redirect call sites', () => {
  // A request the SDK sends with `redirect: 'manual'` follows its redirects itself, so each
  // such site must check every hop with the shared policy. The list pins every site: a new
  // one (a new file, or another loop in a listed file) fails here until it is checked and
  // added. Each loop has two sites, its first request and its hop request; client.ts's first
  // is `setConfig`, whose redirects the response interceptor follows.
  const MANUAL_REDIRECT_SITES: Record<string, number> = {
    'client.ts': 2,
    'proxy/core.ts': 2,
  };
  const MANUAL = /redirect:\s*(['"`])manual\1/g;
  const found = Object.fromEntries(
    sourceFiles(SRC)
      .map(path => [relative(SRC, path).split(sep).join('/'), (code(path).match(MANUAL) ?? []).length] as const)
      .filter(([, sites]) => sites > 0),
  );

  it('lists every manual-redirect site', () => {
    expect(found).toEqual(MANUAL_REDIRECT_SITES);
  });

  it.each(Object.keys(MANUAL_REDIRECT_SITES))('%s checks every hop with redirectRefusal', name => {
    const calls = (code(join(SRC, name)).match(/redirectRefusal\(/g) ?? []).length;
    expect(calls).toBe(MANUAL_REDIRECT_SITES[name] / 2);
  });
});
