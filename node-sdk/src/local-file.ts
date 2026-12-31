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
import { execFile } from 'node:child_process';
import { randomBytes } from 'node:crypto';
import { chmod, mkdtemp, open, realpath, rename, rm, rmdir } from 'node:fs/promises';
import { basename, dirname, join, sep } from 'node:path';
import { promisify } from 'node:util';

const execFileAsync = promisify(execFile);

/** Make a folder `mkdtemp` just created private, so files created inside get no other access. */
export async function makePrivateDirectory(path: string): Promise<void> {
  await chmod(path, 0o700); // mkdtemp's 0700 went through the umask, which may have dropped search access
  if (process.platform === 'darwin') {
    // Mode bits do not override macOS ACL entries, and a new folder inherits
    // its parent's inheritable ones (a shared folder granting others read on
    // new files): remove them all, so the file created inside inherits none.
    await execFileAsync('/bin/chmod', ['-N', path]);
  }
}

/**
 * Throw `EISDIR` when `path` names a folder (`videos/`, `replay.mp4/.`, `..`).
 * Check the name as the caller gave it: `resolve` drops those suffixes.
 */
export function refuseFolderName(path: string): void {
  const name = basename(path);
  // A path that is its own folder is a root (`/`, a Windows drive or share root such as `\\server\share`).
  const isRoot = dirname(path) === path;
  if (name === '' || name === '.' || name === '..' || isRoot || path.endsWith(sep) || path.endsWith('/')) {
    throw Object.assign(new Error(`${path} names a folder, not a file`), { code: 'EISDIR' });
  }
}

/**
 * Replace `path` with a file holding `content`, readable and writable by its
 * owner only (text is written as UTF-8). On Linux and macOS the file is
 * created inside a private staging folder in the same folder, so it gets no
 * ACL entries from the folder and nobody else can open it while it is
 * written. Windows has no mode bits: the file is created next to `path` and
 * gets the folder's permissions.
 */
export async function writeFileReplacing(path: string, content: Uint8Array | string): Promise<void> {
  refuseFolderName(path);
  const name = basename(path);
  // Resolve the folder once for both names: `join` would collapse a `..` after
  // a symlinked folder itself, unlike the kernel does for `path`.
  const directory = await realpath(dirname(path));
  // Not named after the destination: a long chosen name must still fit.
  const staging = process.platform === 'win32' ? undefined : await mkdtemp(join(directory, '.notte-'));
  try {
    if (staging !== undefined) {
      await makePrivateDirectory(staging);
    }
    // Unpredictable name plus O_EXCL ('wx'): nothing planted there is opened.
    const temporary =
      staging === undefined ? join(directory, `.notte-${randomBytes(8).toString('hex')}.part`) : join(staging, 'file');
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
  } finally {
    if (staging !== undefined) {
      await rmdir(staging);
    }
  }
}
