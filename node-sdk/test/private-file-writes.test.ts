import { readdirSync, readFileSync } from 'node:fs';
import { join, relative } from 'node:path';
import { describe, expect, it } from 'vitest';

// Files the SDK writes from session data (downloads, replays, cookies) can hold
// what a page showed, logins included, so they are created readable by their
// owner only (mode 0600), whatever the umask. This check fails when a new call
// that creates a file does not pass that mode, so it is decided on purpose.
const SOURCE = join(__dirname, '..', 'src');
// A call on an opened `handle` writes to a file whose mode `open` already set.
const CREATES_FILE =
  /(?<![\w$])(?<!handle\.)(writeFile|writeFileSync|appendFile|appendFileSync|createWriteStream|copyFile|copyFileSync|open|openSync)\(/g;

// Calls that write something other than session data, with the reason.
const NOT_SESSION_DATA: Record<string, string> = {
  // The caller's own function source, written where they asked like any source file.
  "functions.ts: writeFile(path, code, 'utf8')": 'function source code',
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

/** Source with comments blanked out, so commented-out code and examples are not calls. Strings are kept. */
function withoutComments(source: string): string {
  let out = '';
  let index = 0;
  while (index < source.length) {
    const char = source[index]!;
    if (char === "'" || char === '"' || char === '`') {
      const end = endOfString(source, index);
      out += source.slice(index, end);
      index = end;
    } else if (source.startsWith('//', index) || source.startsWith('/*', index)) {
      const close = source.startsWith('//', index) ? source.indexOf('\n', index) : source.indexOf('*/', index) + 2;
      const end = close <= index + 1 ? source.length : close;
      out += source.slice(index, end).replace(/[^\n]/g, ' ');
      index = end;
    } else {
      out += char;
      index++;
    }
  }
  return out;
}

/** The index just past the string literal starting at `start`. */
function endOfString(source: string, start: number): number {
  let end = start + 1;
  while (end < source.length && source[end] !== source[start]) end += source[end] === '\\' ? 2 : 1;
  return end + 1;
}

/**
 * The whole call starting at `start` (the opening parenthesis), across lines, whitespace collapsed.
 * Parentheses inside string literals do not count.
 */
function callAt(source: string, name: string, start: number): string {
  let depth = 0;
  for (let index = start; index < source.length; index++) {
    if (source[index] === "'" || source[index] === '"' || source[index] === '`') {
      index = endOfString(source, index) - 1;
      continue;
    }
    if (source[index] === '(') depth++;
    if (source[index] === ')' && --depth === 0) {
      return `${name}${source.slice(start, index + 1)}`.replace(/\s+/g, ' ').replace(/\( /g, '(').replace(/,? \)/g, ')');
    }
  }
  return `${name}${source.slice(start)}`;
}

describe('files the SDK creates', () => {
  it('are created with mode 0600 unless they hold no session data', () => {
    const unexpected: string[] = [];
    for (const file of sourceFiles(SOURCE)) {
      const source = withoutComments(readFileSync(file, 'utf8'));
      for (const match of source.matchAll(CREATES_FILE)) {
        const call = callAt(source, match[1]!, match.index! + match[0].length - 1);
        const key = `${relative(SOURCE, file)}: ${call}`;
        if (!call.includes('0o600') && !(key in NOT_SESSION_DATA)) {
          unexpected.push(key);
        }
      }
    }
    expect(unexpected).toEqual([]);
  });

  it('sees a call split across lines', () => {
    const source = withoutComments(
      "const glob = 'src/**/*.ts';\nawait writeFile(\n  target,\n  data,\n);\n// writeFile(commented)\n/* open(x) */\n",
    );
    const calls = [...source.matchAll(CREATES_FILE)].map(match =>
      callAt(source, match[1]!, match.index! + match[0].length - 1),
    );
    expect(calls).toEqual(['writeFile(target, data)']);
  });

  it('ignores parentheses inside strings', () => {
    const source = withoutComments(
      "await writeFile(target, '(' + data);\nawait open(other, 'wx', 0o600);\nwriteFile(target, data + ')', { mode: 0o600 });\n",
    );
    const calls = [...source.matchAll(CREATES_FILE)].map(match =>
      callAt(source, match[1]!, match.index! + match[0].length - 1),
    );
    expect(calls).toEqual([
      "writeFile(target, '(' + data)",
      "open(other, 'wx', 0o600)",
      "writeFile(target, data + ')', { mode: 0o600 })",
    ]);
  });
});
