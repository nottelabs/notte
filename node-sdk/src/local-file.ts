/**
 * Writing a local file at a name a caller or a default chose (a replay,
 * downloaded function code), like `notte_core.local_file` in Python.
 *
 * The name may already exist in a folder someone else prepared, such as a
 * cloned repository or a shared job folder, and be a symlink to a file
 * elsewhere. Writing to it by name would follow the link and replace that
 * other file. Here the content goes to a new file next to it, which then
 * replaces the entry itself: a symlink is replaced, never followed, and a
 * regular file is still overwritten. A write that fails leaves the name as it
 * was.
 */
import { randomBytes } from 'node:crypto';
import { open, realpath, rename, rm } from 'node:fs/promises';
import { basename, dirname, join, sep } from 'node:path';

/**
 * Replace `path` with a file holding `content`, readable and writable by its
 * owner only (text is written as UTF-8).
 */
export async function writeFileReplacing(path: string, content: Uint8Array | string): Promise<void> {
  const name = basename(path);
  if (name === '' || name === '.' || name === '..' || path.endsWith(sep) || path.endsWith('/')) {
    throw Object.assign(new Error(`${path} names a folder, not a file`), { code: 'EISDIR' });
  }
  // Resolve the folder once for both names: `join` would collapse a `..` after
  // a symlinked folder itself, unlike the kernel does for `path`.
  const directory = await realpath(dirname(path));
  // Not named after the destination: a long chosen name must still fit.
  // Unpredictable name plus O_EXCL ('wx'): nothing planted there is opened.
  const temporary = join(directory, `.notte-${randomBytes(8).toString('hex')}.part`);
  const handle = await open(temporary, 'wx', 0o600);
  try {
    try {
      await handle.chmod(0o600); // the mode `open` used still went through the umask
      await handle.writeFile(content);
    } finally {
      await handle.close();
    }
    await rename(temporary, join(directory, name));
  } catch (error) {
    await rm(temporary, { force: true });
    throw error;
  }
}
