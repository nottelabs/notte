import { expect } from 'vitest';
import { lstat, mkdir, readFile, readdir, rm, stat, symlink, writeFile } from 'node:fs/promises';
import { join } from 'node:path';

const VICTIM = 'do not touch';

/** A `name` in a work folder that is a symlink to a file outside it. */
export async function planted(root: string, name: string): Promise<{ link: string; victim: string }> {
  await mkdir(join(root, 'outside'), { recursive: true });
  await mkdir(join(root, 'work'), { recursive: true });
  const victim = join(root, 'outside', `victim-${name}`);
  await writeFile(victim, VICTIM);
  const link = join(root, 'work', name);
  await rm(link, { force: true });
  await symlink(victim, link);
  return { link, victim };
}

/** The link was replaced by a private regular file holding `content`, and its target kept its content. */
export async function expectReplaced(link: string, victim: string, content: Uint8Array | string): Promise<void> {
  expect(await readFile(victim, 'utf8')).toBe(VICTIM);
  expect((await lstat(link)).isSymbolicLink()).toBe(false);
  expect(await readFile(link)).toEqual(Buffer.from(content));
  expect((await stat(link)).mode & 0o777).toBe(0o600);
  expect((await readdir(join(link, '..'))).filter(entry => entry.startsWith('.notte-'))).toEqual([]);
}
