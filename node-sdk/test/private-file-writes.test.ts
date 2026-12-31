import { readdirSync, readFileSync } from 'node:fs';
import { join, relative } from 'node:path';
import ts from 'typescript';
import { describe, expect, it } from 'vitest';

// Files the SDK writes from session data (downloads, replays, cookies) can hold
// what a page showed, logins included, so they are created readable by their
// owner only (mode 0600), whatever the umask. This check fails when a new call
// that creates a file does not pass that mode, so it is decided on purpose. It
// reads whole calls from the TypeScript syntax tree, so formatting, comments,
// strings and regular expressions cannot hide one.
const SOURCE = join(__dirname, '..', 'src');
const CREATES_FILE = new Set([
  'writeFile',
  'writeFileSync',
  'appendFile',
  'appendFileSync',
  'createWriteStream',
  'copyFile',
  'copyFileSync',
  'open',
  'openSync',
]);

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

/** The name a call is made by: `open(...)`, `fs.open(...)`; a call on an opened `handle` writes to a file `open` set up. */
function calledName(call: ts.CallExpression): string | undefined {
  const callee = call.expression;
  if (ts.isIdentifier(callee)) {
    return callee.text;
  }
  if (ts.isPropertyAccessExpression(callee)) {
    const owner = callee.expression;
    return ts.isIdentifier(owner) && owner.text === 'handle' ? undefined : callee.name.text;
  }
  return undefined;
}

const isPrivateMode = (node: ts.Node | undefined): boolean =>
  node !== undefined && ts.isNumericLiteral(node) && node.getText() === '0o600';

/** Whether the call passes mode 0600 where a mode goes: `open(path, flags, 0o600)` or `{ mode: 0o600 }`. */
function passesPrivateMode(call: ts.CallExpression, name: string): boolean {
  if (name === 'open' || name === 'openSync') {
    return isPrivateMode(call.arguments[2]);
  }
  return call.arguments.some(
    argument =>
      ts.isObjectLiteralExpression(argument) &&
      // A spread could set `mode` again, so an options object with one does not count.
      !argument.properties.some(ts.isSpreadAssignment) &&
      argument.properties.some(
        property =>
          ts.isPropertyAssignment(property) &&
          property.name.getText() === 'mode' &&
          isPrivateMode(property.initializer),
      ),
  );
}

/** Every call in `source` that creates a file without passing mode 0600, as written with whitespace collapsed. */
function fileCreatingCalls(source: string): string[] {
  const file = ts.createSourceFile('source.ts', source, ts.ScriptTarget.Latest, true);
  const calls: string[] = [];
  const visit = (node: ts.Node): void => {
    if (ts.isCallExpression(node)) {
      const name = calledName(node);
      if (name !== undefined && CREATES_FILE.has(name) && !passesPrivateMode(node, name)) {
        calls.push(node.getText(file).replace(/\s+/g, ' ').replace(/\( /g, '(').replace(/,? \)/g, ')'));
      }
    }
    ts.forEachChild(node, visit);
  };
  visit(file);
  return calls;
}

describe('files the SDK creates', () => {
  it('are created with mode 0600 unless they hold no session data', () => {
    const unexpected: string[] = [];
    for (const file of sourceFiles(SOURCE)) {
      for (const call of fileCreatingCalls(readFileSync(file, 'utf8'))) {
        const key = `${relative(SOURCE, file)}: ${call}`;
        if (!(key in NOT_SESSION_DATA)) {
          unexpected.push(key);
        }
      }
    }
    expect(unexpected).toEqual([]);
  });

  it('sees each whole call, whatever surrounds it', () => {
    const source = [
      "const glob = 'src/**/*.ts';",
      'await writeFile(\n  target,\n  data,\n);',
      '// writeFile(commented)',
      '/* open(x) */',
      "await writeFile(target, '(' + data);",
      "await open(other, 'wx', 0o600);",
      "writeFile(target, data + ')', { mode: 0o600 });",
      "writeFile(target, data.replace(/'/g, ''));",
      "open(other, 'wx', 0o600);",
      'await handle.writeFile(data);',
      'writeFile(target, data.subarray(0, 384));',
      'writeFile(target, data, { mode: 384 });',
      'open(target, 384);',
      'writeFile(target, data, { mode: 0o600, ...options });',
      'writeFile(target, data, { ...options, mode: 0o600 });',
    ].join('\n');
    expect(fileCreatingCalls(source)).toEqual([
      'writeFile(target, data)',
      "writeFile(target, '(' + data)",
      "writeFile(target, data.replace(/'/g, ''))",
      'writeFile(target, data.subarray(0, 384))',
      'writeFile(target, data, { mode: 384 })',
      'open(target, 384)',
      'writeFile(target, data, { mode: 0o600, ...options })',
      'writeFile(target, data, { ...options, mode: 0o600 })',
    ]);
  });
});
