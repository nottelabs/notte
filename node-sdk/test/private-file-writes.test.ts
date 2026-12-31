import { readdirSync, readFileSync } from 'node:fs';
import { join, relative } from 'node:path';
import { describe, expect, it } from 'vitest';

// Files the SDK writes from session data (downloads, replays, cookies) can hold
// what a page showed, logins included, so they are created readable by their
// owner only (mode 0600), whatever the umask. This check fails when a new call
// that creates a file does not pass that mode, so it is decided on purpose.
const SOURCE = join(__dirname, '..', 'src');
const CREATES_FILE = /\b(writeFile|writeFileSync|appendFile|appendFileSync|createWriteStream|copyFile|copyFileSync|open|openSync)\(/;

// Calls that write something other than session data, with the reason.
const NOT_SESSION_DATA: Record<string, string> = {
  // The caller's own function source, written where they asked like any source file.
  'functions.ts: await writeFile(path, code, \'utf8\');': 'function source code',
};

function sourceFiles(directory: string): string[] {
  return readdirSync(directory, { withFileTypes: true }).flatMap(entry => {
    const path = join(directory, entry.name);
    if (entry.isDirectory()) {
      return entry.name === 'lib' ? [] : sourceFiles(path); // lib/ is the generated API client
    }
    return path.endsWith('.ts') ? [path] : [];
  });
}

describe('files the SDK creates', () => {
  it('are created with mode 0600 unless they hold no session data', () => {
    const unexpected: string[] = [];
    for (const file of sourceFiles(SOURCE)) {
      for (const line of readFileSync(file, 'utf8').split('\n')) {
        const code = line.trim();
        if (code.startsWith('*') || code.startsWith('//') || code.startsWith('/*')) {
          continue;
        }
        // An opened handle writes to a file whose mode `open` already set.
        if (!CREATES_FILE.test(code.replace(/\bhandle\.writeFile\(/g, '')) || code.includes('0o600')) {
          continue;
        }
        const key = `${relative(SOURCE, file)}: ${code}`;
        if (!(key in NOT_SESSION_DATA)) {
          unexpected.push(key);
        }
      }
    }
    expect(unexpected).toEqual([]);
  });
});
