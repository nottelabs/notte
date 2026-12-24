import { readdirSync, readFileSync, statSync } from 'node:fs';
import { join, relative } from 'node:path';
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
  // A request the SDK sends with `redirect: 'manual'` follows its redirects itself, so it
  // must check each hop with the shared policy.
  it.each(sourceFiles(SRC).filter(path => /redirect:\s*'manual'/.test(code(path))).map(path => [
    relative(SRC, path),
    path,
  ]))('%s checks every hop with redirectRefusal', (_name, path) => {
    expect(code(path)).toContain('redirectRefusal(');
  });
});
