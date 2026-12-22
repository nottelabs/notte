/**
 * Cookie file helpers: concurrent appends to one file must not lose writes.
 */
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { execFileSync } from 'node:child_process';
import { chmod, lstat, mkdir, mkdtemp, readFile, readdir, rm, stat, symlink, writeFile } from 'node:fs/promises';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import type { Cookie } from '@/lib/client/types.gen';
import { InvalidRequestError } from '@/errors';
import { createOrAppendCookiesToFile, pendingCookieFileLocks, readCookiesFile } from '@/cookies';

// Lets a test make the symlink check miss a symlink, as when one is swapped in
// right after it.
const fsHooks = vi.hoisted(() => ({ lstatMissesSymlinks: false }));
vi.mock('node:fs/promises', async importOriginal => {
  const actual = await importOriginal<typeof import('node:fs/promises')>();
  return {
    ...actual,
    lstat: async (...args: Parameters<typeof actual.lstat>) => {
      const stats = await actual.lstat(...args);
      return fsHooks.lstatMissesSymlinks ? Object.assign(stats, { isSymbolicLink: () => false }) : stats;
    },
  };
});

const aclEntries = (path: string): string[] =>
  execFileSync('/bin/ls', ['-led', path], { encoding: 'utf-8' }).trimEnd().split('\n').slice(1);

const cookie = (name: string): Cookie => ({ name, value: 'v', domain: 'example.com', path: '/', httpOnly: false });

describe('cookie files', () => {
  let dir: string;

  beforeEach(async () => {
    dir = await mkdtemp(join(tmpdir(), 'notte-cookie-test-'));
    vi.spyOn(console, 'info').mockImplementation(() => undefined);
  });

  afterEach(async () => {
    fsHooks.lstatMissesSymlinks = false;
    vi.restoreAllMocks();
    await rm(dir, { recursive: true, force: true });
  });

  it('rejects a file that is not a JSON list', async () => {
    const file = join(dir, 'bad.json');
    await writeFile(file, '{"name": "x"}');
    await expect(readCookiesFile(file)).rejects.toBeInstanceOf(InvalidRequestError);
  });

  it('creates the file when missing and appends afterwards', async () => {
    const file = join(dir, 'cookies.json');
    await createOrAppendCookiesToFile(file, [cookie('a')]);
    await createOrAppendCookiesToFile(file, [cookie('b')]);
    expect((await readCookiesFile(file)).map(c => c.name)).toEqual(['a', 'b']);
  });

  it.skipIf(process.platform === 'win32')('saves the file readable by its owner only', async () => {
    const file = join(dir, 'cookies.json');
    const previous = process.umask(0o022);
    try {
      await createOrAppendCookiesToFile(file, [cookie('a')]);
    } finally {
      process.umask(previous);
    }
    expect((await stat(file)).mode & 0o777).toBe(0o600);
    expect(await readdir(dir)).toEqual(['cookies.json']);
  });

  it.skipIf(process.platform === 'win32')('makes an existing readable cookie file private', async () => {
    const file = join(dir, 'cookies.json');
    await writeFile(file, JSON.stringify([cookie('a')]));
    await chmod(file, 0o644);
    await createOrAppendCookiesToFile(file, [cookie('b')]);
    expect((await stat(file)).mode & 0o777).toBe(0o600);
    expect((await readCookiesFile(file)).map(c => c.name)).toEqual(['a', 'b']);
  });

  it('refuses a cookie file that is a symlink', async () => {
    const target = join(dir, 'other.json');
    await writeFile(target, '[]');
    const file = join(dir, 'cookies.json');
    await symlink(target, file);
    await expect(createOrAppendCookiesToFile(file, [cookie('a')])).rejects.toThrow(/symlink/);
    expect(await readFile(target, 'utf-8')).toBe('[]');
    expect((await lstat(file)).isSymbolicLink()).toBe(true);
  });

  it.skipIf(process.platform === 'win32')('refuses a symlink that appears after the check', async () => {
    const target = join(dir, 'other.json');
    await writeFile(target, '[]');
    const file = join(dir, 'cookies.json');
    await symlink(target, file);
    fsHooks.lstatMissesSymlinks = true;
    await expect(createOrAppendCookiesToFile(file, [cookie('a')])).rejects.toBeInstanceOf(InvalidRequestError);
    expect(await readFile(target, 'utf-8')).toBe('[]');
  });

  it.skipIf(process.platform !== 'darwin')('drops ACL entries the folder grants others', async () => {
    const shared = join(dir, 'shared');
    await mkdir(shared);
    execFileSync('/bin/chmod', ['+a', 'everyone allow read,file_inherit', shared]);
    const file = join(shared, 'cookies.json');

    await createOrAppendCookiesToFile(file, [cookie('a')]);
    expect(aclEntries(file)).toEqual([]);

    // Replacing an existing private file must not bring the folder's grant back either.
    await createOrAppendCookiesToFile(file, [cookie('b')]);
    expect(aclEntries(file)).toEqual([]);
    expect(await readdir(shared)).toEqual(['cookies.json']);
    expect((await readCookiesFile(file)).map(c => c.name)).toEqual(['a', 'b']);
  });

  it('keeps one entry per cookie, the newest value winning', async () => {
    const file = join(dir, 'cookies.json');
    await createOrAppendCookiesToFile(file, [cookie('a'), cookie('b')]);
    await createOrAppendCookiesToFile(file, [{ ...cookie('a'), value: 'new' }, cookie('b')]);
    const saved = await readCookiesFile(file);
    expect(saved.map(c => [c.name, c.value])).toEqual([
      ['a', 'new'],
      ['b', cookie('b').value],
    ]);
  });

  it('serialises concurrent appends to the same file so no write is lost', async () => {
    const file = join(dir, 'shared.json');
    const names = Array.from({ length: 25 }, (_, i) => `c${i}`);

    await Promise.all(names.map(name => createOrAppendCookiesToFile(file, [cookie(name)])));

    const saved = JSON.parse(await readFile(file, 'utf-8')) as Cookie[];
    expect(saved.map(c => c.name).sort()).toEqual([...names].sort());
  });

  it('applies concurrent updates of one cookie in call order', async () => {
    const file = join(dir, 'order.json');
    await Promise.all(['1', '2', '3'].map(value => createOrAppendCookiesToFile(file, [{ ...cookie('a'), value }])));
    expect((await readCookiesFile(file)).map(c => c.value)).toEqual(['3']);
  });

  it('evicts the per-path lock once the last queued update completes', async () => {
    const file = join(dir, 'evict.json');
    await Promise.all([createOrAppendCookiesToFile(file, [cookie('a')]), createOrAppendCookiesToFile(file, [cookie('b')])]);
    expect(pendingCookieFileLocks()).toBe(0);
  });

  it('locks per resolved path, so different files proceed independently', async () => {
    const a = join(dir, 'a.json');
    const b = join(dir, 'b.json');
    await Promise.all([createOrAppendCookiesToFile(a, [cookie('a')]), createOrAppendCookiesToFile(b, [cookie('b')])]);
    expect((await readCookiesFile(a)).map(c => c.name)).toEqual(['a']);
    expect((await readCookiesFile(b)).map(c => c.name)).toEqual(['b']);
  });
});
