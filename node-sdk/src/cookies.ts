/**
 * Cookie file helpers, the counterpart of `SetCookiesRequest.from_json` and
 * `notte_core.config.create_or_append_cookies_to_file` in Python.
 */
import { execFile } from 'node:child_process';
import { randomBytes } from 'node:crypto';
import { constants, realpathSync } from 'node:fs';
import { chmod, lstat, mkdtemp, open, readFile, realpath, rename, rm, rmdir } from 'node:fs/promises';
import { basename, dirname, join, resolve } from 'node:path';
import { promisify } from 'node:util';
import type { Cookie } from '@/lib/client/types.gen';
import { InvalidRequestError } from '@/errors';
import { terminal } from '@/terminal';

/** Read a JSON cookie file (a list of cookies, like `session.getCookies()` returns). */
export async function readCookiesFile(cookieFile: string): Promise<Cookie[]> {
  return parseCookies(cookieFile, await readFile(cookieFile, 'utf-8'));
}

function parseCookies(cookieFile: string, text: string): Cookie[] {
  const cookies: unknown = JSON.parse(text);
  if (!Array.isArray(cookies)) {
    throw new InvalidRequestError(`Cookie file ${cookieFile} must contain a JSON list of cookies`);
  }
  return cookies as Cookie[];
}

/**
 * Merge `cookies` into the JSON list stored in `cookieFile`, one entry per
 * cookie, creating the file when it does not exist yet.
 *
 * Sessions load the file when they start, so the browser's jar on stop repeats
 * the cookies it loaded: appending them blindly duplicated the whole file on
 * every stop. Merging (rather than overwriting) keeps cookies another session
 * saved to the same file. A cookie is identified by name, domain, path and
 * partition key; the newest value wins.
 */
export async function createOrAppendCookiesToFile(cookieFile: string, cookies: Cookie[]): Promise<void> {
  terminal.info(`🍪 Automatically saving cookies to ${cookieFile}`);
  // Sessions sharing one cookie file (stopped concurrently) must not read the
  // same contents and overwrite each other, so the read-modify-write runs
  // under a per-path lock. The lock is per process; a file shared between
  // processes still needs an external lock.
  await withFileLock(cookieFile, async () => {
    await refuseSymlink(cookieFile);
    let existing: Cookie[] = [];
    try {
      // O_NOFOLLOW: a symlink swapped in after the check above is refused, not read.
      const flag = constants.O_RDONLY | (constants.O_NOFOLLOW ?? 0);
      existing = parseCookies(cookieFile, await readFile(cookieFile, { encoding: 'utf-8', flag }));
    } catch (error) {
      if (errorCode(error) === 'ELOOP') {
        throw symlinkError(cookieFile);
      }
      if (!isNotFound(error)) {
        throw error;
      }
    }
    const merged = new Map<string, Cookie>();
    for (const cookie of [...existing, ...cookies]) {
      merged.set(cookieIdentity(cookie), cookie);
    }
    await writePrivateFile(cookieFile, JSON.stringify([...merged.values()]));
  });
}

async function refuseSymlink(path: string): Promise<void> {
  let isLink = false;
  try {
    isLink = (await lstat(path)).isSymbolicLink();
  } catch (error) {
    if (!isNotFound(error)) {
      throw error;
    }
  }
  if (isLink) {
    throw symlinkError(path);
  }
}

function symlinkError(path: string): InvalidRequestError {
  return new InvalidRequestError(`Refusing to write cookies through the symlink ${path}: pass the path of a regular file`);
}

/**
 * Replace `path` with a file only its owner can read or write.
 *
 * Cookie files hold live logins. The content goes to a new file with mode 0600
 * and no ACL entries, which then replaces `path`: the replacement never follows
 * a symlink at `path`, and a file the umask or the folder's inherited ACL had
 * left readable by others becomes private. On Linux and macOS the new file is
 * created inside a private staging folder in the same directory, so nobody
 * else can open it before it is private: ACL entries are only checked when a
 * file is opened. Windows has no mode bits: the file is created next to `path`
 * and gets the folder's permissions, as any new file there does.
 */
async function writePrivateFile(path: string, content: string): Promise<void> {
  // Resolve the directory once for both files: `join` would collapse a `..`
  // after a symlinked directory itself, unlike the kernel does for `path`, and
  // stage the file elsewhere (or at a drive root for `C:cookies.json`).
  const directory = await realpath(dirname(path));
  const target = join(directory, basename(path));
  const staging = process.platform === 'win32' ? undefined : await mkdtemp(join(directory, '.notte-cookies.'));
  try {
    if (staging !== undefined) {
      await makePrivateDirectory(staging);
    }
    const temp =
      staging === undefined
        ? join(directory, `.notte-cookies.${randomBytes(6).toString('hex')}.tmp`)
        : join(staging, 'cookies.json');
    const handle = await open(temp, 'wx', 0o600);
    try {
      try {
        await handle.chmod(0o600); // the mode `open` used still went through the umask
        await handle.writeFile(content, 'utf-8');
      } finally {
        await handle.close();
      }
      await rename(temp, target);
    } catch (error) {
      await rm(temp, { force: true });
      throw error;
    }
  } finally {
    if (staging !== undefined) {
      await rmdir(staging);
    }
  }
}

const execFileAsync = promisify(execFile);

async function makePrivateDirectory(path: string): Promise<void> {
  await chmod(path, 0o700); // mkdtemp's 0700 went through the umask, which may have dropped search access
  if (process.platform === 'darwin') {
    // Mode bits do not override macOS ACL entries, and a new folder inherits
    // its parent's inheritable ones (a shared folder granting others read on
    // new files): remove them all, so the file created inside inherits none.
    await execFileAsync('/bin/chmod', ['-N', path]);
  }
}

function cookieIdentity(cookie: Cookie): string {
  return JSON.stringify([cookie.name, cookie.domain ?? null, cookie.path ?? null, cookie.partitionKey ?? null]);
}

const fileLocks = new Map<string, Promise<void>>();

/** Run `fn` after every earlier operation queued for the same resolved path. */
async function withFileLock<T>(path: string, fn: () => Promise<T>): Promise<T> {
  // Key on the resolved folder, as the writer does, so two names for one file
  // share a lock. Resolved synchronously: awaiting here would let a later call
  // join the queue first and its newer cookies be overwritten by older ones.
  const key = join(resolvedFolder(dirname(path)), basename(path));
  const previous = fileLocks.get(key) ?? Promise.resolve();
  let release!: () => void;
  const current = new Promise<void>(done => {
    release = done;
  });
  const tail = previous.then(() => current);
  fileLocks.set(key, tail);
  await previous;
  try {
    return await fn();
  } finally {
    release();
    // Evict the entry when nobody queued behind us, so paths used once do not
    // accumulate in long-running processes.
    if (fileLocks.get(key) === tail) {
      fileLocks.delete(key);
    }
  }
}

function resolvedFolder(folder: string): string {
  try {
    return realpathSync.native(folder); // resolves like the writer's `realpath`
  } catch {
    return resolve(folder);
  }
}

/** Test hook: number of cookie files with an in-flight or queued update. */
export function pendingCookieFileLocks(): number {
  return fileLocks.size;
}

function errorCode(error: unknown): string | undefined {
  return typeof error === 'object' && error !== null ? (error as { code?: string }).code : undefined;
}

function isNotFound(error: unknown): boolean {
  return errorCode(error) === 'ENOENT';
}
