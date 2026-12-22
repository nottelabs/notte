/**
 * What the SDK writes to the console quotes text from the API, web pages and
 * function output. These helpers print it without the escape sequences a
 * terminal would act on (clear the screen, rewrite the clipboard, show a link
 * to another URL). Every console message of the SDK goes through them; a
 * callback the caller passes (such as `onLog`) still receives the text as is.
 */

import { stripTerminalControls } from '@/errors';

export { stripTerminalControls };

function clean(arg: unknown): unknown {
  if (typeof arg === 'string') return stripTerminalControls(arg);
  if (arg instanceof Error) {
    // An error prints as its stack. One whose text holds a control prints as
    // the stripped stack instead; any other is passed on as it is.
    const text = arg.stack ?? String(arg);
    const stripped = stripTerminalControls(text);
    return stripped === text ? arg : stripped;
  }
  return arg;
}

/** `console`, minus terminal controls in string and error arguments. */
export const terminal = {
  log: (...args: unknown[]): void => console.log(...args.map(clean)),
  info: (...args: unknown[]): void => console.info(...args.map(clean)),
  warn: (...args: unknown[]): void => console.warn(...args.map(clean)),
  error: (...args: unknown[]): void => console.error(...args.map(clean)),
};
