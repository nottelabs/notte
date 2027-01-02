/**
 * Typed error hierarchy mirroring `notte_sdk.errors` and the `notte_core` errors
 * the Python SDK raises. Every error thrown by the SDK extends `NotteError`, so
 * callers can `catch (e) { if (e instanceof NotteError) ... }` and branch on the
 * concrete class or on `NotteAPIError.statusCode`.
 */
import type { FunctionRunError, SerializedError } from '@/lib/client/types.gen';

export class NotteError extends Error {
  constructor(message: string, options?: { cause?: unknown }) {
    super(message, options);
    this.name = new.target.name;
  }
}

/**
 * Body of a failed HTTP response, best effort. JSON bodies are exposed as-is;
 * non-JSON bodies (HTML error pages, empty 502s) are wrapped as `{ message }`.
 */
export type NotteAPIErrorBody = Record<string, unknown>;

function describeBody(error: NotteAPIErrorBody): string {
  try {
    return JSON.stringify(error);
  } catch {
    return String(error);
  }
}

/** The API answered with a non-2xx status. */
export class NotteAPIError extends NotteError {
  readonly path: string;
  readonly statusCode: number;
  readonly error: NotteAPIErrorBody;
  readonly response: Response | undefined;

  constructor(path: string, statusCode: number, error: NotteAPIErrorBody, response?: Response) {
    super(`Request to \`${path}\` failed with status code ${statusCode}: ${describeBody(error)}`);
    this.path = path;
    this.statusCode = statusCode;
    this.error = error;
    this.response = response;
  }

  /** The API's own error message, when it sent one. */
  get apiMessage(): string | undefined {
    const message = this.error.message ?? this.error.detail;
    return typeof message === 'string' ? message : undefined;
  }

  /**
   * The kind of error, when the API named one (its `X-Error-Class` header), for example
   * `SessionNotPausableError`. Compare it rather than the message.
   */
  get errorClass(): string | undefined {
    return this.response?.headers.get('x-error-class') ?? undefined;
  }

  static fromBody(path: string, statusCode: number, body: unknown, response?: Response): NotteAPIError {
    return new NotteAPIError(path, statusCode, normalizeErrorBody(body), response);
  }
}

/** The API flagged the failure as an execution error (`x-error-class: NotteApiExecutionError`). */
export class NotteAPIExecutionError extends NotteAPIError {
  constructor(path: string, statusCode: number, error: NotteAPIErrorBody, response?: Response) {
    super(path, statusCode, error, response);
    this.message = `Error on ${path}: ${describeBody(error)}`;
  }
}

/** Missing or rejected credentials. Not retryable. */
export class AuthenticationError extends NotteError {
  constructor(message: string) {
    super(`Authentication failed. ${message}`);
  }
}

/** The request is malformed. Not retryable. */
export class InvalidRequestError extends NotteError {
  constructor(message: string) {
    super(`Invalid request. ${message}`);
  }
}

/** A request or a wait exceeded its deadline. */
export class NotteTimeoutError extends NotteError {}

/** A cloud function run finished with `status: "failed"`. */
export class FailedToRunCloudFunctionError extends NotteError {
  readonly functionId: string;
  readonly functionRunId: string;
  readonly response: unknown;

  constructor(functionId: string, functionRunId: string, response: unknown, message?: string) {
    super(
      message ??
        `Function ${functionId} run ${functionRunId} failed: ${
          typeof response === 'string' ? response : describeBody((response ?? {}) as NotteAPIErrorBody)
        }`,
    );
    this.functionId = functionId;
    this.functionRunId = functionRunId;
    this.response = response;
  }
}

/**
 * A function run ended with status `rejected`: the function raised an
 * `ExpectedFunctionError`, a deliberate refusal such as an account that is not
 * uniquely authorized. `error` is the run's error payload and `code` its
 * machine-readable code. It extends `FailedToRunCloudFunctionError`, so
 * existing handlers still catch it, like `FunctionRunRejectedError` in Python.
 */
export class FunctionRunRejectedError extends FailedToRunCloudFunctionError {
  readonly error: FunctionRunError | null;
  readonly code: string | null;

  constructor(functionId: string, functionRunId: string, response: { result: unknown; error?: FunctionRunError | null }) {
    const error = response.error ?? null;
    const code = typeof error?.code === 'string' && error.code ? error.code : null;
    const detail =
      typeof error?.message === 'string' && error.message
        ? error.message
        : `result '${typeof response.result === 'string' ? response.result : JSON.stringify(response.result)}'`;
    super(
      functionId,
      functionRunId,
      response,
      `Function ${functionId} with run_id=${functionRunId} was rejected${code ? ` (${code})` : ''}: ${detail}`,
    );
    this.error = error;
    this.code = code;
  }
}

/**
 * Base for errors a Notte Function throws to tell the runtime how to treat a
 * failure, like `notte_sdk.errors.FunctionError` in Python. Only meaningful
 * inside the Notte Functions runtime; locally it is a normal `Error`.
 *
 * Extend `ExpectedFunctionError` or `RetryableFunctionError` rather than this
 * class, and override its properties as class fields to describe your error:
 *
 * - `heal`: whether self-healing may rewrite the function after this failure.
 * - `retry`: whether the caller can safely retry the run. The platform never re-runs it.
 * - `status_code`: the HTTP status that describes the failure. Informational: the run
 *   response is still HTTP 200, with the status in its `error` payload.
 * - `code`: a stable machine-readable code. Defaults to the class name in snake_case
 *   (`AccountNotUnique` becomes `account_not_unique`).
 *
 * The runtime recognizes the preset classes by name anywhere in the error's
 * prototype chain, and reads these properties with the same names and
 * defaults as the Python SDK. Unlike the SDK's own errors, these do not extend
 * `NotteError`: your function throws them, not the SDK.
 *
 * @example
 * import { ExpectedFunctionError } from 'notte-sdk';
 *
 * class AccountNotUnique extends ExpectedFunctionError {
 *   status_code = 409;
 * }
 *
 * throw new AccountNotUnique(`${accounts.length} accounts match ${email}`);
 */
export class FunctionError extends Error {
  /** Whether self-healing may rewrite the function after this failure. Defaults to `true`. */
  declare heal: boolean;
  /** Whether the caller can safely retry the run. The platform never re-runs it. Defaults to `false`. */
  declare retry: boolean;
  /** The HTTP status that describes the failure. Informational. Defaults to 500. */
  declare status_code: number;
  /** A stable machine-readable code. When unset, the runtime uses the class name in snake_case. */
  declare code: string | undefined;

  /**
   * @param message - The error message, reported as the run error's `message`.
   * @param options - `cause`, as for any `Error`.
   */
  constructor(message?: string, options?: { cause?: unknown }) {
    super(message, options);
    this.name = new.target.name;
  }
}

/**
 * A deliberate refusal: the function worked and the failure is the correct
 * outcome. The run ends with status `rejected` and is never self-healed.
 * Defaults: `heal` false, `retry` false, `status_code` 422.
 */
export class ExpectedFunctionError extends FunctionError {}

/**
 * A temporary problem, such as a site being down. The run stays `failed` and
 * is not self-healed. `retry` tells the caller that running it again may
 * succeed; the platform does not re-run it.
 * Defaults: `heal` false, `retry` true, `status_code` 503.
 */
export class RetryableFunctionError extends FunctionError {}

// The runtime matches these classes by constructor name. Pin the names so a
// bundler that renames classes cannot change them, and keep the defaults on the
// prototypes, like Python's class attributes: a subclass field, or an
// assignment on an instance, overrides them.
for (const [cls, name, defaults] of [
  [FunctionError, 'FunctionError', { heal: true, retry: false, status_code: 500, code: undefined }],
  [ExpectedFunctionError, 'ExpectedFunctionError', { heal: false, status_code: 422 }],
  [RetryableFunctionError, 'RetryableFunctionError', { heal: false, retry: true, status_code: 503 }],
] as const) {
  Object.defineProperty(cls, 'name', { value: name, configurable: true });
  for (const [key, value] of Object.entries(defaults)) {
    Object.defineProperty(cls.prototype, key, { value, writable: true, configurable: true });
  }
}

/** Structured scrape extraction failed (`StructuredData.success === false`). */
export class ScrapeFailedError extends NotteError {
  readonly structuredError: string | undefined;

  constructor(error: string | undefined) {
    super(`Scrape failed: ${error ?? 'unknown error'}`);
    this.structuredError = error;
  }
}

/**
 * An action executed through `session.execute()` failed. Rehydrated from the
 * structured `exception_detail` payload the API returns, so `errorType` names
 * the concrete server-side error class and the three messages carry the same
 * text Python exposes on `NotteBaseError`.
 */
export class ActionExecutionError extends NotteError {
  readonly errorType: string;
  readonly devMessage: string;
  readonly userMessage: string;
  readonly agentMessage: string;
  readonly shouldRetryLater: boolean;
  readonly shouldNotifyTeam: boolean;

  constructor(detail: SerializedError) {
    super(detail.dev_message || detail.user_message || detail.error_type);
    this.errorType = detail.error_type;
    this.devMessage = detail.dev_message;
    this.userMessage = detail.user_message;
    this.agentMessage = detail.agent_message;
    this.shouldRetryLater = detail.should_retry_later ?? false;
    this.shouldNotifyTeam = detail.should_notify_team ?? false;
  }

  static fromMessage(message: string, errorType = 'NotteBaseError'): ActionExecutionError {
    return new ActionExecutionError({
      error_type: errorType,
      dev_message: message,
      user_message: message,
      agent_message: message,
    });
  }
}

/**
 * The site rejected the CAPTCHA answer and showed the CAPTCHA again
 * (`code: 'captcha_rejected'`). Automatic solving stops for that CAPTCHA on the
 * page, and a new answer in the same browser session is usually rejected too:
 * start a new session instead of retrying. Thrown by `session.execute()` when
 * failures throw. It extends `ActionExecutionError`, which other CAPTCHA
 * failures throw, so existing handlers still catch it, like
 * `CaptchaRejectedError` in Python.
 */
export class CaptchaRejectedError extends ActionExecutionError {
  constructor(message: string) {
    super({ error_type: 'CaptchaRejectedError', dev_message: message, user_message: message, agent_message: message });
  }
}

/**
 * The session is no longer running, so its browser cannot be reached. Thrown by
 * `session.page()` when connecting fails because the session closed, for example
 * after its idle timeout. Start a new session. Mirrors `SessionClosedError` in Python.
 */
export class SessionClosedError extends NotteError {
  readonly sessionId: string;
  readonly status: string;
  readonly closeReason: string | null;

  constructor(
    sessionId: string,
    status: string,
    closeReason: string | null,
    timeouts: { idleTimeoutMinutes?: number; maxDurationMinutes?: number } = {},
    options?: { cause?: unknown },
  ) {
    super(`Session ${sessionId} is closed: ${closeDescription(status, closeReason, timeouts)}. Start a new session.`, options);
    this.sessionId = sessionId;
    this.status = status;
    this.closeReason = closeReason;
  }
}

function closeDescription(
  status: string,
  closeReason: string | null,
  { idleTimeoutMinutes, maxDurationMinutes }: { idleTimeoutMinutes?: number; maxDurationMinutes?: number },
): string {
  switch (closeReason) {
    case 'idle_timeout':
      return idleTimeoutMinutes === undefined
        ? 'it timed out without activity'
        : `it timed out after ${idleTimeoutMinutes} minutes without activity`;
    case 'max_duration':
      return maxDurationMinutes === undefined
        ? 'it reached its maximum duration'
        : `it reached its maximum duration of ${maxDurationMinutes} minutes`;
    case 'manual':
      return 'it was stopped';
    case 'error':
      return 'it ended with an error';
    default:
      return `its status is ${status}`;
  }
}

/** `evaluate_js` reported success but the API build predates the data payload. */
export class EvaluateJsNoDataError extends NotteError {
  constructor() {
    super('evaluate_js returned no data. Upgrade the Notte API to a build that returns the evaluated value.');
  }
}

/** The envelope returned by `session.fetch()` could not be decoded. */
export class FetchResponseDecodeError extends NotteError {
  constructor(reason: string) {
    super(`Failed to decode the response returned by the page fetch: ${reason}`);
  }
}

export function normalizeErrorBody(body: unknown): NotteAPIErrorBody {
  if (body && typeof body === 'object' && !Array.isArray(body)) {
    return body as NotteAPIErrorBody;
  }
  if (body === undefined || body === null || body === '') {
    return {};
  }
  return { message: typeof body === 'string' ? body : String(body) };
}

export interface RetryOptions {
  /** Maximum number of attempts, including the first one. */
  maxTries: number;
  /** Delay between attempts in milliseconds. Defaults to 5000 like the Python decorator. */
  delayMs?: number;
  /** Message of the `Error` raised once every attempt failed. */
  errorMessage?: string;
  /** Only retry when this returns true for the thrown error. Defaults to retrying on any error. */
  shouldRetry?: (error: unknown, attempt: number) => boolean;
  /** Called before sleeping between attempts. Defaults to `console.warn`. */
  onRetry?: (error: unknown, attempt: number, maxTries: number) => void;
}

const DEFAULT_RETRY_MESSAGE = 'An error occurred while executing the function. Try again later...';

/**
 * Wrap an async function so it is retried when it throws, mirroring
 * `notte_sdk.errors.retry`. The final failure is raised as an `Error` whose
 * `cause` is the last underlying error.
 *
 * ```ts
 * const start = retry(() => session.start(), { maxTries: 3, delayMs: 1000 });
 * await start();
 * ```
 */
export function retry<TArgs extends unknown[], TResult>(
  fn: (...args: TArgs) => Promise<TResult>,
  options: RetryOptions,
): (...args: TArgs) => Promise<TResult> {
  const {
    maxTries,
    delayMs = 5000,
    errorMessage = DEFAULT_RETRY_MESSAGE,
    shouldRetry = () => true,
    onRetry = (error, attempt, total) => {
      console.warn(stripTerminalControls(`Failed to execute ${fn.name || 'function'}: ${String(error)} (attempt ${attempt}/${total})`));
    },
  } = options;
  if (!Number.isInteger(maxTries) || maxTries < 1) {
    throw new InvalidRequestError('maxTries must be a positive integer');
  }

  return async (...args: TArgs): Promise<TResult> => {
    let lastError: unknown;
    for (let attempt = 1; attempt <= maxTries; attempt += 1) {
      try {
        return await fn(...args);
      } catch (error) {
        lastError = error;
        if (attempt === maxTries || !shouldRetry(error, attempt)) {
          break;
        }
        onRetry(error, attempt, maxTries);
        await sleep(delayMs);
      }
    }
    throw new Error(errorMessage, { cause: lastError });
  };
}

export function sleep(ms: number): Promise<void> {
  return new Promise(resolve => setTimeout(resolve, ms));
}

// Text from the API, web pages and function output, made safe for a terminal.
// It lives here because this module has no runtime imports; `@/terminal`
// re-exports it with the console helpers that use it.

// Unicode format characters change how the text reads without being seen:
// bidirectional overrides, embeddings, isolates and marks reorder the
// characters around them, and zero-width spaces and joiners, the byte order
// mark, the soft hyphen and tag characters are invisible.
const FORMAT_CHARACTER = /^\p{Cf}$/u;

function isText(code: number): boolean {
  if (code === 0x0a || code === 0x09) return true;
  if (code < 0x20 || code === 0x7f || (code >= 0x80 && code <= 0x9f)) return false;
  return code < 0xad || !FORMAT_CHARACTER.test(String.fromCodePoint(code));
}

/** Index just past the BEL or ST ending a control string at `from`, or -1 if the text ends or another control comes first. */
function stringTerminatorEnd(cs: number[], from: number): number {
  for (let j = from; j < cs.length; j++) {
    const c = cs[j];
    if (c === 0x07 || c === 0x9c) return j + 1;
    if (c === 0x1b && cs[j + 1] === 0x5c) return j + 2;
    if (c < 0x20 || (c >= 0x7f && c <= 0x9f)) return -1;
  }
  return -1;
}

/**
 * Removes escape sequences in their 7-bit (ESC-introduced) and 8-bit (C1)
 * forms, including OSC strings such as titles, hyperlinks and clipboard
 * writes, and every other C0 or C1 control character and DEL. Newlines and
 * tabs stay. An OSC or DCS string that reaches another control character
 * before its terminator loses only its introducer, so the rest stays visible.
 * Unicode format characters (bidirectional controls, zero-width and other
 * invisible characters) are removed too.
 */
export function stripTerminalControls(text: string): string {
  const cs = Array.from(text, (ch) => ch.codePointAt(0) ?? 0);
  if (cs.every(isText)) return text;
  let out = '';
  for (let i = 0; i < cs.length; ) {
    const c = cs[i];
    if (isText(c)) {
      out += String.fromCodePoint(c);
      i++;
      continue;
    }
    let intro = c;
    let next = i + 1;
    if (c === 0x1b && next < cs.length) {
      const d = cs[next];
      if (d >= 0x40 && d <= 0x5f) {
        // ESC [, ESC ], ... are the 7-bit forms of the C1 controls.
        intro = d + 0x40;
        next++;
      } else if (d >= 0x20 && d <= 0x2f) {
        // Intermediate bytes, then a final byte (charset selection).
        while (next < cs.length && cs[next] >= 0x20 && cs[next] <= 0x2f) next++;
        if (next < cs.length && cs[next] >= 0x30 && cs[next] <= 0x7e) next++;
      } else if (d >= 0x30 && d <= 0x7e) {
        // Two-character escapes such as ESC 7 or ESC c.
        next++;
      }
    }
    if (intro === 0x9b) {
      // CSI: parameter and intermediate bytes, then a final byte.
      while (next < cs.length && cs[next] >= 0x20 && cs[next] <= 0x3f) next++;
      if (next < cs.length && cs[next] >= 0x40 && cs[next] <= 0x7e) next++;
    } else if ([0x90, 0x98, 0x9d, 0x9e, 0x9f].includes(intro)) {
      // DCS, SOS, OSC, PM, APC: a string up to BEL or ST.
      const end = stringTerminatorEnd(cs, next);
      if (end > 0) next = end;
    }
    i = next;
  }
  return out;
}
