import { describe, expect, it, vi } from 'vitest';

// Windows path rules on every platform: a UNC share root such as \\server\share
// is its own folder (`dirname` returns it unchanged), so it names a folder.
vi.mock('node:path', async () => {
  const path = await vi.importActual<typeof import('node:path')>('node:path');
  return { ...path.win32, default: path.win32 };
});

// Stands in for the file system: the first call a write makes is `realpath`
// of its folder, so reaching it means the name check passed.
const realpath = vi.fn(async () => {
  throw new Error('reached the file system');
});
vi.mock('node:fs/promises', async () => {
  const fs = await vi.importActual<typeof import('node:fs/promises')>('node:fs/promises');
  return { ...fs, realpath, default: { ...fs, realpath } };
});

const { writeFileReplacing } = await import('@/local-file');

describe('writeFileReplacing with Windows paths', () => {
  it.each(['\\\\server\\share.py', '\\\\server\\share', '//server/share.py', 'C:\\'])(
    'refuses the root %s before touching the file system',
    async path => {
      realpath.mockClear();
      await expect(writeFileReplacing(path, 'x')).rejects.toMatchObject({ code: 'EISDIR' });
      expect(realpath).not.toHaveBeenCalled();
    },
  );

  it('accepts a file inside a share', async () => {
    realpath.mockClear();
    await expect(writeFileReplacing('\\\\server\\share\\replay.mp4', 'x')).rejects.toThrow('reached the file system');
    expect(realpath).toHaveBeenCalledWith('\\\\server\\share\\');
  });
});
