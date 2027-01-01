/**
 * The viewer URL carries the session's viewer token: the browser opener is
 * started by an absolute path, never a bare name that Windows would look up in
 * the current directory first.
 */
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { spawn } from 'node:child_process';
import { chmod, mkdir, mkdtemp, rm, symlink, writeFile } from 'node:fs/promises';
import { tmpdir } from 'node:os';
import { delimiter, isAbsolute, join, win32 } from 'node:path';
import { browserOpenCommand, openBrowser } from '@/utils';

vi.mock('node:child_process', () => ({
  spawn: vi.fn(() => ({ on: vi.fn(), unref: vi.fn() })),
}));

const VIEWER_URL = 'https://console.notte.cc/static/viewer?jwt=viewer-token';

describe('browser opener', () => {
  let root: string;
  let install: string;

  beforeEach(async () => {
    root = await mkdtemp(join(tmpdir(), 'notte-opener-'));
    install = join(root, 'install');
    await mkdir(install);
    await writeFile(join(install, 'xdg-open'), '#!/bin/sh\n');
    await chmod(join(install, 'xdg-open'), 0o755);
    vi.mocked(spawn).mockClear();
  });

  afterEach(async () => {
    vi.unstubAllEnvs();
    vi.restoreAllMocks();
    await rm(root, { recursive: true, force: true });
  });

  it.each(['win32', 'darwin', 'linux'] as const)('starts an absolute path on %s', platform => {
    vi.spyOn(process, 'platform', 'get').mockReturnValue(platform);
    vi.stubEnv('PATH', install);
    vi.stubEnv('SystemRoot', 'C:\\Windows');
    openBrowser(VIEWER_URL);
    const [command, args] = vi.mocked(spawn).mock.calls[0] ?? [];
    expect(platform === 'win32' ? win32.isAbsolute(String(command)) : isAbsolute(String(command))).toBe(true);
    expect(args).toContain(VIEWER_URL);
  });

  it('starts rundll32 from the Windows system directory', () => {
    expect(browserOpenCommand(VIEWER_URL, 'win32', { SystemRoot: 'D:\\Win' })?.command).toBe(
      'D:\\Win\\System32\\rundll32.exe',
    );
    expect(browserOpenCommand(VIEWER_URL, 'win32', { SystemRoot: '\\\\server\\share\\Win\\' })?.command).toBe(
      '\\\\server\\share\\Win\\System32\\rundll32.exe',
    );
    // a relative root resolves against the current directory, a drive-less one against the current drive
    for (const SystemRoot of ['Win', '\\Windows', '/Windows', 'D:Windows']) {
      expect(browserOpenCommand(VIEWER_URL, 'win32', { SystemRoot })?.command).toBe(
        'C:\\Windows\\System32\\rundll32.exe',
      );
    }
  });

  it('starts open from /usr/bin on macOS', () => {
    expect(browserOpenCommand(VIEWER_URL, 'darwin', { PATH: '.' })?.command).toBe('/usr/bin/open');
  });

  it('skips PATH entries that mean the current directory', async () => {
    // executables where `.`, an empty entry and `bin` resolve: the current directory and ./bin
    const relative = join(root, 'bin');
    await mkdir(relative);
    for (const planted of [join(root, 'xdg-open'), join(relative, 'xdg-open')]) {
      await writeFile(planted, '#!/bin/sh\n');
      await chmod(planted, 0o755);
    }
    const cwd = process.cwd();
    process.chdir(root);
    try {
      for (const entry of ['.', '', 'bin']) {
        const PATH = [entry, install].join(delimiter);
        expect(browserOpenCommand(VIEWER_URL, 'linux', { PATH })?.command).toBe(join(install, 'xdg-open'));
      }
      expect(browserOpenCommand(VIEWER_URL, 'linux', { PATH: ['.', '', 'bin'].join(delimiter) })).toBeUndefined();
    } finally {
      process.chdir(cwd);
    }
  });

  it('keeps the meaning of a PATH entry that goes through a symlink', async () => {
    const nested = join(install, 'nested');
    await mkdir(nested);
    await symlink(nested, join(root, 'link'));
    const PATH = join(root, 'link') + '/..';
    expect(browserOpenCommand(VIEWER_URL, 'linux', { PATH })?.command).toBe(`${PATH}/xdg-open`);
  });

  it('skips a file that is not executable', async () => {
    const earlier = join(root, 'earlier');
    await mkdir(earlier);
    await writeFile(join(earlier, 'xdg-open'), '#!/bin/sh\n');
    const PATH = [earlier, install].join(delimiter);
    expect(browserOpenCommand(VIEWER_URL, 'linux', { PATH })?.command).toBe(join(install, 'xdg-open'));
  });
});
