import { afterEach, beforeEach, describe, expect, it } from 'vitest';
import { execFileSync } from 'node:child_process';
import { lstat, mkdir, mkdtemp, readFile, readdir, rm, symlink, writeFile } from 'node:fs/promises';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { writeFileReplacing } from '@/local-file';
import { expectReplaced, planted } from './helpers/local-file';

describe.skipIf(process.platform === 'win32')('writeFileReplacing', () => {
  let root: string;

  beforeEach(async () => {
    root = await mkdtemp(join(tmpdir(), 'notte-local-file-'));
  });

  afterEach(async () => {
    await rm(root, { recursive: true, force: true });
  });

  it('replaces a symlink, not its target', async () => {
    const { link, victim } = await planted(root, 'out.bin');
    await writeFileReplacing(link, new Uint8Array([1, 2, 3]));
    await expectReplaced(link, victim, new Uint8Array([1, 2, 3]));
  });

  it('replaces a dangling symlink', async () => {
    const link = join(root, 'out.bin');
    await symlink(join(root, 'missing', 'target'), link);
    await writeFileReplacing(link, 'new');
    expect((await lstat(link)).isSymbolicLink()).toBe(false);
    expect(await readFile(link, 'utf8')).toBe('new');
    expect(await readdir(root)).toEqual(['out.bin']);
  });

  it('overwrites a regular file', async () => {
    const target = join(root, 'out.bin');
    await writeFile(target, 'old content, longer');
    await writeFileReplacing(target, 'new');
    expect(await readFile(target, 'utf8')).toBe('new');
  });

  it('writes text as UTF-8', async () => {
    const { link, victim } = await planted(root, 'code.py');
    await writeFileReplacing(link, "print('é')\n");
    await expectReplaced(link, victim, "print('é')\n");
  });

  it('removes its temporary file when the rename fails', async () => {
    await mkdir(join(root, 'folder'));
    await writeFile(join(root, 'folder', 'inside'), 'x');
    await expect(writeFileReplacing(join(root, 'folder'), 'x')).rejects.toThrow();
    expect(await readdir(root)).toEqual(['folder']);
  });

  it.each(['.', '..', 'folder/'])('refuses %s, which names a folder', async name => {
    await mkdir(join(root, 'folder'));
    await expect(writeFileReplacing(`${root}/${name}`, 'x')).rejects.toThrow('names a folder');
    expect(await readdir(root)).toEqual(['folder']);
  });
  it.each(['/', '/.'])('refuses the folder form %s of an existing file', async suffix => {
    const target = join(root, 'out.bin');
    await writeFile(target, 'keep');
    await expect(writeFileReplacing(`${target}${suffix}`, 'x')).rejects.toThrow('names a folder');
    expect(await readFile(target, 'utf8')).toBe('keep');
    expect(await readdir(root)).toEqual(['out.bin']);
  });

  it.skipIf(process.platform !== 'darwin')('gives a replaced file no ACL entries from its folder', async () => {
    const target = join(root, 'out.bin');
    await writeFileReplacing(target, 'private');
    // A folder that grants everyone read on new files, added after the file was made private.
    execFileSync('/bin/chmod', ['+a', 'everyone allow read,file_inherit', root]);
    await writeFile(join(root, 'probe'), '');
    expect(aclOf(join(root, 'probe'))).toContain('everyone'); // the folder does pass the entry to new files
    await rm(join(root, 'probe'));
    await writeFileReplacing(target, 'replaced');
    expect(await readFile(target, 'utf8')).toBe('replaced');
    expect(aclOf(target)).toBe('');
  });
});

/** The ACL lines `ls -le` prints under the file's own line (empty without ACL entries). */
function aclOf(path: string): string {
  return execFileSync('/bin/ls', ['-le', path], { encoding: 'utf8' }).split('\n').slice(1).join('\n').trim();
}

describe('SDK writers', () => {
  // Each of these opens its name so that a symlink there is refused ('wx', O_EXCL) or replaced.
  const allowed = new Set(['local-file.ts', 'cookies.ts', 'files.ts']);
  const writesByName = /(?<![.\w])writeFile(Sync)?\(|createWriteStream\(|(?<![.\w])open(Sync)?\([^)]*'(w|a)\+?'/;

  it('never open a path by name for writing: they go through writeFileReplacing', async () => {
    const source = join(__dirname, '..', 'src');
    const found: string[] = [];
    for (const entry of await readdir(source, { recursive: true })) {
      if (!entry.endsWith('.ts') || entry.startsWith('lib') || allowed.has(entry)) {
        continue;
      }
      const lines = (await readFile(join(source, entry), 'utf8')).split('\n');
      lines.forEach((line, index) => {
        const code = line.trimStart();
        if (!code.startsWith('*') && !code.startsWith('//') && writesByName.test(line)) {
          found.push(`${entry}:${index + 1}`);
        }
      });
    }
    expect(found).toEqual([]);
  });
});
