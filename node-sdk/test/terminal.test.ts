import { readdirSync, readFileSync } from 'node:fs';
import { join } from 'node:path';
import { describe, expect, it, vi } from 'vitest';
import { stripTerminalControls, terminal } from '@/terminal';

// Clear the screen, set the title, write the clipboard (OSC 52), hide a link
// (OSC 8), an 8-bit CSI and OSC, a carriage return, a DEL and a bell, and
// Unicode format characters that reorder text (bidi override, isolate, mark)
// or are invisible (zero-width space and joiner, byte order mark, a tag).
const HOSTILE =
  'safe\u001b[2J\u202e\u2066\u200f\u200b\u200d\ufeff\u{E0041}\u001b[Htext\u001b]0;pwned\u0007\u001b]52;c;ZWNobw==\u001b\\' +
  '\u001b]8;;https://attacker.example/\u001b\\click\u001b]8;;\u001b\\\u009b31m\u009d0;c1title\u009c\rover\u007f\u0007\ttabbed';
const HOSTILE_STRIPPED = 'safetextclickover\ttabbed';

describe('stripTerminalControls', () => {
  it.each([
    [HOSTILE, HOSTILE_STRIPPED],
    ['plain text, é ü 中文 😀\n\tok', 'plain text, é ü 中文 😀\n\tok'],
    ['a\u009b2J\u009b31mb', 'ab'],
    ['a\u009d52;c;ZWNobw==\u009cb', 'ab'],
    ['a\u009d0;pwned\u0007b', 'ab'],
    ['a\u001b]0;pwned\u001b\\b', 'ab'],
    ['a\u001b]8;;https://attacker.example/\u009cb', 'ab'],
    ['a\u001bPq#0\u001b\\\u001b_pwned\u001b\\\u0090q\u009cb', 'ab'],
    ['a\u001b(0b', 'ab'],
    ['a\u001bcb', 'ab'],
    ['a\u001b]8;;https://attacker.example/\u001b\\\u001b[1m\u009b4mclick\u001b]0;pwned\u0007\u001b]8;;\u001b\\b', 'aclickb'],
    ['code 204815\u001b', 'code 204815'],
    ['code 204815\u009b', 'code 204815'],
    ['a\u0085\u008d\u009ab\u007f\u0007\rc', 'abc'],
    // An OSC with no terminator loses only its introducer; the rest stays visible.
    ['a\u001b]8;;rest\nnext', 'a8;;rest\nnext'],
    ['invoice\u202efdp.exe', 'invoicefdp.exe'],
    ['a\u202ab\u202bc\u202cd\u202de\u202ef', 'abcdef'],
    ['\u2066admin@notte.cc\u2069 \u2067x\u2068y\u2069', 'admin@notte.cc xy'],
    ['a\u200eb\u200fc\u061cd', 'abcd'],
    ['co\u200bde\u200c1\u200d2\u20603\ufeff4', 'code1234'],
    ['pay\u00adpal\u180e', 'paypal'],
    ['hi\u{E0001}\u{E0041}\u{E007F}', 'hi'],
    ['a\u001b]0;t\u202e\u0007b', 'ab'],
    ['\u05e9\u05dc\u05d5\u05dd \u0645\u0631\u062d\u0628\u0627 \u2764\ufe0f', '\u05e9\u05dc\u05d5\u05dd \u0645\u0631\u062d\u0628\u0627 \u2764\ufe0f'],
  ])('strips %j', (input, want) => {
    expect(stripTerminalControls(input)).toBe(want);
  });
});

describe('terminal', () => {
  it('prints strings and errors without terminal controls and other values as they are', () => {
    const warn = vi.spyOn(console, 'warn').mockImplementation(() => undefined);
    try {
      const value = { kept: HOSTILE };
      terminal.warn(`Execution failed with message: '${HOSTILE}'`, new Error(HOSTILE), value, 3);
      const [message, error, object, number] = warn.mock.calls[0]!;
      expect(message).toBe(`Execution failed with message: '${HOSTILE_STRIPPED}'`);
      expect(String(error)).toContain(`Error: ${HOSTILE_STRIPPED}`);
      expect(String(error)).not.toMatch(/[\u0000-\u0008\u000b-\u001f\u007f-\u009f]|\p{Cf}/u);
      expect(object).toBe(value);
      expect(number).toBe(3);
    } finally {
      warn.mockRestore();
    }
  });

  // A console call that skipped `terminal` would print API and page text raw.
  it('is the only way the SDK writes to the console', () => {
    const src = join(__dirname, '..', 'src');
    const offenders: string[] = [];
    const walk = (dir: string): void => {
      for (const entry of readdirSync(dir, { withFileTypes: true })) {
        const path = join(dir, entry.name);
        if (entry.isDirectory()) walk(path);
        else if (entry.name.endsWith('.ts') && entry.name !== 'terminal.ts') {
          readFileSync(path, 'utf8')
            .split('\n')
            .forEach((line, index) => {
              const code = line.trimStart();
              if (code.startsWith('*') || code.startsWith('//') || code.startsWith('/*')) return;
              // `console.x(stripTerminalControls(...))` strips explicitly; errors.ts has no imports to reach `terminal`.
              const calls = code.replace(/\bconsole\.(log|info|warn|error|debug|trace)\(stripTerminalControls\(/g, '');
              if (/\bconsole\.(log|info|warn|error|debug|trace)\b|process\.std(out|err)\.write/.test(calls)) {
                offenders.push(`${path}:${index + 1}`);
              }
            });
        }
      }
    };
    walk(src);
    expect(offenders).toEqual([]);
  });
});
