import { ACCEPT_RUN_STATUSES_HEADER } from '@/run-statuses';
import { NotteManagedAuth, type AuthSessionResponse as SessionResponse } from '@/managed-auth';
import { createClient } from '@/lib/client/client';
import { createResources } from '@/resources.gen';
import { getParseAs } from '@/lib/client/client/utils.gen';
import { Session, type SessionOptions } from '@/session';
import type {
  FunctionListItemResponse,
  GlobalScrapeRequest,
  ListFunctionsData,
  ListSessionsData,
  ListVaultsData,
  PersonaResponse,
  Vault,
} from '@/lib/client/types.gen';
import { NotteVault, type VaultConstructor } from '@/vaults';
import { NottePersona, withPersonaDefaults, type PersonaConstructor, type PersonaListOptions } from '@/personas';
import { NotteFunction, type FunctionConstructor } from '@/functions';
import {
  healthCheck,
  listFunctions,
  listPersonas,
  listSessions,
  listVaults,
  scrapeWebpage,
  searchWeb,
} from '@/lib/client/sdk.gen';
import {
  buildScrapeBody,
  processScrapeResponse,
  type ScrapeOptions,
  type ScrapeResult,
  type StructuredData,
  type ZodLikeSchema,
} from '@/scrape';
import { SDK_VERSION } from '@/version';
import { checkPathParams } from '@/path-segment';
import { clientUserAgent } from '@/client-info';
import { RemoteFileStorage, SessionFiles } from '@/files';
import type { SearchOptions, SearchResponse, SearchResultsResponse, SearchSourcedAnswerResponse, SearchStructuredResponse } from '@/search';
import { NotteAnything } from '@/anything';
import { NotteSecrets } from '@/secrets';
import {
  getSessionSteps,
  iterSessionSteps,
  type SessionStep,
  type SessionStepsIterOptions,
  type SessionStepsOptions,
  type SessionStepsResponse,
} from '@/session-steps';
import { NotteUsage } from '@/usage';
import {
  AuthenticationError,
  InvalidRequestError,
  NotteAPIError,
  NotteAPIExecutionError,
  NotteTimeoutError,
  normalizeErrorBody,
} from '@/errors';
import { createUpgradeErrorMessage, startVersionCheck, upgradeSuggestion } from '@/version-check';
import { createRetryingFetch, DEFAULT_MAX_RETRIES } from '@/retry';

import { DEFAULT_NOTTE_API_URL, defaultApiUrl } from '@/region';

export { DEFAULT_NOTTE_API_URL };
export const DEFAULT_REQUEST_TIMEOUT_MS = 60_000;
/** Request origin header, the Node counterpart of `sdk-python`. */
export const REQUEST_ORIGIN = 'sdk-node';
/**
 * Per-call header read by the client's request interceptor to override the
 * default request timeout. `0` disables the timeout (streaming responses).
 * The header is stripped before the request leaves the process.
 */
export const TIMEOUT_HEADER = 'x-notte-timeout-ms';
/**
 * Per-call header read by the request interceptor to override `maxRetries`
 * for one request. Stripped before the request leaves the process.
 */
export const MAX_RETRIES_HEADER = 'x-notte-max-retries';
const DB_PREVIEW_ENV = 'NOTTE_DB_PREVIEW_BRANCH';
const DB_PREVIEW_HEADER = 'x-db-preview';
export { ACCEPT_RUN_STATUSES_HEADER };
const EXECUTION_ERROR_CLASS = 'NotteApiExecutionError';

export interface NotteClientConfig {
  /**
   * API base URL. Defaults to `NOTTE_API_URL`, else `https://eu-api.notte.cc` for an EU API key
   * (`sk-notte-eu-...`, `sk-notte-org-eu-...`, `nat_eu_...`) and `https://api.notte.cc` for any other.
   */
  baseUrl?: string;
  /** API key. Defaults to `NOTTE_API_KEY`. Optional only for relative proxy base URLs. */
  apiKey?: string;
  /** Default per-request timeout in milliseconds. Defaults to 60 000, like the Python SDK. */
  timeoutMs?: number;
  /** Maximum CAPTCHA wait in seconds, separate from each HTTP timeout. Defaults to 180. */
  captchaTimeoutSeconds?: number;
  /** Database preview branch. Defaults to `NOTTE_DB_PREVIEW_BRANCH`. Internal. */
  dbPreview?: string;
  /** Log every request like `NotteClient(verbose=True)` in Python. */
  verbose?: boolean;
  /**
   * Retries for transient failures (502, 503, 504, 529, and connection
   * errors), with exponential backoff and full jitter. `Retry-After` is
   * honored. POST and PATCH requests are only retried when the API cannot
   * have processed them (503, 529, connection refused), so they are never
   * applied twice. A 529 marked `X-Error-Class: WorkerRequestTimeout` (an API
   * worker did not answer in time) is treated like a 504. All attempts share
   * the request timeout. Defaults to 6;
   * `0` disables retries.
   */
  maxRetries?: number;
}

export type SessionListOptions = NonNullable<ListSessionsData['query']>;
export type VaultListOptions = NonNullable<ListVaultsData['query']>;
export type FunctionListOptions = NonNullable<ListFunctionsData['query']>;
/** Options of `client.scrape()`: the global scrape request minus `url`, plus the SDK-only scrape options. */
export type GlobalScrapeOptions<T = unknown> = Omit<GlobalScrapeRequest, 'url' | 'response_format' | 'wait_for_authentication' | 'only_images'> & ScrapeOptions<T> & {
  /** Whether to wait for Managed Auth before the scrape request completes. Defaults to true. Authentication failure or timeout can fail the scrape request. */
  wait_for_authentication?: boolean;
};

type ResolvedConfig = Required<Pick<NotteClientConfig, 'baseUrl' | 'timeoutMs' | 'verbose' | 'captchaTimeoutSeconds' | 'maxRetries'>> &
  Pick<NotteClientConfig, 'apiKey' | 'dbPreview'>;

function isRelativeProxyUrl(baseUrl: string): boolean {
  // '/api/notte' is a same-origin proxy path; '//host' is protocol-relative and not allowed.
  return /^\/(?!\/)/.test(baseUrl);
}

/** Whether a request targets the configured API's `/functions` endpoints. */
function isFunctionsRequest(requestUrl: string, baseUrl: string): boolean {
  const url = new URL(requestUrl);
  const api = new URL(baseUrl, url);
  const prefix = `${api.pathname.replace(/\/$/, '')}/functions`;
  return url.origin === api.origin && (url.pathname === prefix || url.pathname.startsWith(`${prefix}/`));
}

/** What `client.Agent` throws: the Agent API was removed in notte-sdk 1.10. */
export const AGENT_REMOVED_MESSAGE = `client.Agent was removed in notte-sdk 1.10. Drive the session with act() instead:

    const session = client.Session();
    await session.start();
    try {
      await session.execute({ type: 'goto', url: 'https://example.com' });
      let result;
      for (let i = 0; i < 20; i++) {
        result = await client.sessions.act(session.getId()!, { instruction: 'describe the task here' });
        if (result.status !== 'executed') break; // done, blocked or stale
      }
      if (result?.status !== 'done') throw new Error(\`task stopped before it was done: \${result?.status}\`);
      const data = await session.scrape({ instructions: 'what to extract' });
    } finally {
      await session.stop();
    }

See https://docs.notte.cc/features/sessions/act`;

/** Entry point for sessions, functions, vaults, personas, and session files. */
export class NotteClient {
  private readonly config: ResolvedConfig;
  private readonly client = createClient();
  private readonly resources = createResources(this.client, () => this.config.apiKey ?? '');

  constructor(config: NotteClientConfig = {}) {
    const apiKey = config.apiKey || process.env.NOTTE_API_KEY;
    // Without a configured URL, the credential's region picks the API.
    const baseUrl = config.baseUrl || process.env.NOTTE_API_URL || defaultApiUrl(apiKey);
    const dbPreview = config.dbPreview || process.env[DB_PREVIEW_ENV] || undefined;
    const timeoutMs = config.timeoutMs ?? DEFAULT_REQUEST_TIMEOUT_MS;
    const captchaTimeoutSeconds = config.captchaTimeoutSeconds ?? 180;
    if (!Number.isFinite(captchaTimeoutSeconds) || captchaTimeoutSeconds <= 0) {
      throw new InvalidRequestError('captchaTimeoutSeconds must be positive and finite');
    }
    if (!(timeoutMs >= 0)) {
      throw new InvalidRequestError('timeoutMs must be a non-negative number');
    }
    const maxRetries = config.maxRetries ?? DEFAULT_MAX_RETRIES;
    if (!Number.isInteger(maxRetries) || maxRetries < 0) {
      throw new InvalidRequestError('maxRetries must be a non-negative integer');
    }

    // Only skip the apiKey check for relative proxy paths (e.g. '/api/notte').
    // Any HTTPS URL—including staging—still requires a key.
    const isProxyMode = isRelativeProxyUrl(baseUrl);
    if (!isProxyMode) {
      const url = new URL(baseUrl);
      const loopback = ['localhost', '127.0.0.1', '[::1]'].includes(url.hostname);
      if (url.protocol !== 'https:' && !(url.protocol === 'http:' && loopback)) {
        throw new InvalidRequestError(
          'API base URL must use HTTPS (HTTP is only allowed on loopback for local development)',
        );
      }
    }
    if (!apiKey && !isProxyMode) {
      throw new AuthenticationError(
        'NOTTE_API_KEY needs to be provided. Pass config.apiKey or set the NOTTE_API_KEY environment variable.',
      );
    }

    this.config = {
      baseUrl, apiKey, timeoutMs, captchaTimeoutSeconds, dbPreview, maxRetries, verbose: config.verbose ?? false,
    };

    if (baseUrl !== defaultApiUrl(apiKey) && !isProxyMode) {
      console.warn(`NOTTE_API_URL is set to: ${baseUrl}`);
    }

    // Use redirect:'manual' so we handle 3xx ourselves.
    // Node's undici drops POST bodies on cross-origin 307 redirects
    // (e.g. when the API gateway redirects to AWS Lambda function URLs).
    // throwOnError makes every generated call reject with the typed error
    // built by the error interceptor below, like `BaseClient.request` in Python.
    this.client.setConfig({
      baseUrl: this.config.baseUrl,
      redirect: 'manual',
      throwOnError: true,
    });

    this.client.interceptors.request.use((request: Request, opts) => {
      // `new URL` has already resolved a '.' or '..' ID: refuse the call before it is sent.
      checkPathParams(opts.path);
      const headers = new Headers(request.headers);
      if (this.config.apiKey) headers.set('Authorization', `Bearer ${this.config.apiKey}`);
      headers.set('x-notte-request-origin', REQUEST_ORIGIN);
      headers.set('x-notte-sdk-version', SDK_VERSION);
      const userAgent = clientUserAgent();
      if (userAgent) headers.set('user-agent', userAgent);
      if (this.config.dbPreview) headers.set(DB_PREVIEW_HEADER, this.config.dbPreview);
      // A caller's own value wins, so a request can still ask for the legacy statuses.
      if (!headers.has(ACCEPT_RUN_STATUSES_HEADER) && isFunctionsRequest(request.url, this.config.baseUrl)) {
        headers.set(ACCEPT_RUN_STATUSES_HEADER, 'rejected');
      }

      const override = headers.get(TIMEOUT_HEADER);
      headers.delete(TIMEOUT_HEADER);
      const retriesOverride = headers.get(MAX_RETRIES_HEADER);
      headers.delete(MAX_RETRIES_HEADER);
      const timeoutMs = override !== null ? Number(override) : this.config.timeoutMs;

      if (this.config.verbose) {
        console.info(`Making \`${request.method}\` request to \`${request.url}\``);
      }
      // Use the original signal: even request.signal follows opts.signal via
      // an undici WeakRef and can stop receiving aborts after garbage collection.
      const callerSignal = opts.signal ?? request.signal;
      const deadline = timeoutMs > 0 ? withTimeout(callerSignal, timeoutMs) : undefined;
      const signal = deadline?.signal ?? callerSignal;
      const timed = new Request(request, { headers, signal });
      pendingRequests.set(timed, { signal, release: deadline?.release ?? (() => undefined), expiresAt: deadline?.expiresAt ?? Infinity });

      // Pass the strongly held signal in fetch's init, bypassing Request's weak
      // signal-following link. Keeping the Request preserves all fetch options
      // (including streamed uploads), without reconstructing them field by field.
      // Wrap the resolved fetch per call so custom transports and redirects use it too.
      // SSE reconnects reuse opts; never wrap a previous attempt's signal.
      const transport = originalTransports.get(opts) ?? opts.fetch ?? globalThis.fetch;
      originalTransports.set(opts, transport);
      const retrying = createRetryingFetch({
        fetch: transport,
        maxRetries: () => retriesOverride !== null ? Number(retriesOverride) : this.config.maxRetries,
        deadline: () => deadline?.expiresAt,
      });
      opts.fetch = (input, init) => retrying(input, { ...init, signal });
      return timed;
    });

    // Follow 307/308 redirects manually, replaying the original body.
    // Also normalizes Content-Type from text/plain to application/json
    // (AWS Lambda function URLs return JSON with the wrong Content-Type).
    this.client.interceptors.response.use(async (response: Response, request: Request, opts: any) => {
      const initialUrl = new URL(request.url);
      let currentUrl = initialUrl;
      const headers = new Headers(request.headers);
      // Only the configured API's execution endpoint can delegate runtime
      // authentication. Its first HTTPS redirect is the runtime handoff, not
      // a blanket trust in an AWS domain or in arbitrary API redirects.
      const apiUrl = new URL(this.config.baseUrl, initialUrl);
      const executionPrefix = `${apiUrl.pathname.replace(/\/$/, '')}/functions/`;
      const executionPath = initialUrl.pathname.slice(executionPrefix.length);
      const runtimeHandoff = request.method === 'POST' &&
        initialUrl.origin === apiUrl.origin && initialUrl.pathname.startsWith(executionPrefix) &&
        /^[^/]+\/runs\/[^/]+$/.test(executionPath) && !executionPath.endsWith('/create');
      for (let hop = 0; (response.status === 307 || response.status === 308) && response.headers.get('location'); hop++) {
        if (hop >= 10) throw new InvalidRequestError('Too many API redirects');
        const location = new URL(response.headers.get('location')!, currentUrl);
        const loopback = ['localhost', '127.0.0.1', '[::1]'].includes(location.hostname);
        // Plain HTTP only from one loopback HTTP server to another: never as a downgrade
        // from HTTPS, where a 307/308 would replay the body in plaintext.
        const fromLoopbackHttp = currentUrl.protocol === 'http:' &&
          ['localhost', '127.0.0.1', '[::1]'].includes(currentUrl.hostname);
        if (location.protocol !== 'https:' && !(location.protocol === 'http:' && loopback && fromLoopbackHttp)) {
          throw new InvalidRequestError(`Refusing to follow a redirect to an insecure URL: ${location.origin}`);
        }
        if (location.username || location.password) {
          throw new InvalidRequestError('Refusing to follow a redirect containing URL credentials');
        }
        if (location.origin !== currentUrl.origin) {
          headers.delete('Authorization');
          const localHandoff = location.protocol === 'http:' && initialUrl.protocol === 'http:' &&
            ['localhost', '127.0.0.1', '[::1]'].includes(initialUrl.hostname) && loopback;
          if (!(hop === 0 && runtimeHandoff && (location.protocol === 'https:' || localHandoff))) {
            headers.delete('x-notte-api-key');
          }
        }
        // A runtime cannot delegate the key again, even to another path on
        // its own origin. Handle every hop ourselves so fetch cannot leak it.
        if (hop > 0) headers.delete('x-notte-api-key');
        await response.body?.cancel();
        const headerRecord: Record<string, string> = {};
        headers.forEach((v, k) => { headerRecord[k] = v; });
        response = await (opts.fetch ?? fetch)(location.toString(), {
          method: request.method,
          headers: headerRecord,
          body: opts.serializedBody ?? undefined,
          signal: requestSignal(request),
          redirect: 'manual',
        });
        currentUrl = location;
      }

      // Normalize text/plain → application/json (Lambda function URLs)
      const ct = response.headers.get('content-type') ?? '';
      if (opts.parseAs !== 'stream' && ct.split(';')[0]?.trim() === 'text/plain') {
        const body = await response.arrayBuffer();
        const headers = new Headers(response.headers);
        headers.set('content-type', 'application/json');
        return new Response(body, { status: response.status, statusText: response.statusText, headers });
      }

      return response;
    });

    // Non-streaming calls are not finished until their body has arrived.
    // Buffer under the deadline, then let the generated client parse normally.
    // Explicit streams have a caller-owned lifetime (Function.run supplies its
    // own signal/deadline); do not buffer them or delay delivery of live logs.
    this.client.interceptors.response.use(async (response: Response, request: Request, opts: any) => {
      try {
        const parseAs = opts.parseAs === 'auto'
          ? getParseAs(response.headers.get('content-type'))
          : opts.parseAs;
        if (parseAs !== 'stream' && response.body) {
          const body = await response.arrayBuffer();
          const buffered = new Response(body, {
            status: response.status, statusText: response.statusText, headers: response.headers,
          });
          Object.defineProperty(buffered, 'url', { value: response.url });
          return buffered;
        }
        return response;
      } finally {
        releaseDeadline(request);
      }
    });

    // Turn raw failures into the typed error hierarchy.
    this.client.interceptors.error.use((error: unknown, response: Response | undefined, request: Request | undefined) => {
      releaseDeadline(request);
      return this.toTypedError(error, response, request);
    });

    startVersionCheck();
  }

  /**
   * Map the raw value the generated client rejects with into a `NotteError`.
   * HTTP failures become `NotteAPIError` (or `NotteAPIExecutionError` when the
   * API flags them), timeouts become `NotteTimeoutError`, anything else is
   * returned untouched.
   */
  private toTypedError(error: unknown, response: Response | undefined, request: Request | undefined): unknown {
    if (error instanceof NotteAPIError) {
      return error;
    }
    // Fetch body reads may throw AbortError even when the signal's reason is
    // TimeoutError. Preserve caller cancellation and report SDK deadlines as
    // timeouts rather than HTTP errors with a misleading status of 200.
    const signal = request && requestSignal(request);
    if (signal?.aborted) {
      error = signal.reason ?? error;
    }
    if (isTimeoutAbort(error)) {
      const target = request ? ` to \`${requestPath(request)}\`` : '';
      return new NotteTimeoutError(`Request${target} ${(error as Error).message}`, { cause: error });
    }
    if (signal?.aborted) return error;
    if (response) {
      const path = requestPath(request, response);
      const body = normalizeErrorBody(error);
      if (response.status === 422) {
        const latest = upgradeSuggestion();
        const message = typeof body.message === 'string' ? body.message : '';
        const looksLikeSchemaMismatch =
          message.includes('extra_forbidden') || message.includes('Extra inputs are not permitted') || message.includes("'type':");
        if (latest && looksLikeSchemaMismatch) {
          return new NotteAPIError(
            path,
            response.status,
            { ...body, message: createUpgradeErrorMessage('API returned 422 validation error', latest, message) },
            response,
          );
        }
      }
      if (response.headers.get('x-error-class') === EXECUTION_ERROR_CLASS) {
        return new NotteAPIExecutionError(path, response.status, body, response);
      }
      return new NotteAPIError(path, response.status, body, response);
    }
    return error;
  }

  /**
   * Add the database preview branch to a websocket URL served by the Notte API.
   * The websocket handshake reads the branch from the query string, so without
   * it a preview-branch session is looked up in the default database.
   */
  withDbPreview(url: string): string {
    if (!this.config.dbPreview) {
      return url;
    }
    const parsed = new URL(url);
    parsed.searchParams.set('db_preview', this.config.dbPreview);
    return parsed.toString();
  }

  /**
   * Health check the Notte API. Resolves when the API answers 200 and rejects
   * with a `NotteAPIError` (or a network error) otherwise.
   */
  async healthCheck(): Promise<void> {
    await healthCheck({ client: this.client });
  }

  /**
   * Create a new session
   */
  Session(options: SessionOptions = {}): Session {
    return new Session(this, options);
  }

  /** Removed in notte-sdk 1.10: throws an error pointing to the act loop. @internal */
  get Agent(): never {
    throw new Error(AGENT_REMOVED_MESSAGE);
  }

  /** Generated file operations; use Files(sessionId) for local file IO helpers. */
  get files() {
    return this.resources.files;
  }

  /** Access files owned by a specific session, including closed sessions. */
  Files(sessionId: string): SessionFiles {
    return new SessionFiles(this.getClient(), sessionId);
  }

  /**
   * File storage to attach to a session, the counterpart of `client.FileStorage()`.
   *
   * ```ts
   * const storage = client.FileStorage();
   * await client.Session({ storage }).use(async session => {
   *   await storage.upload('./invoice.pdf');
   *   const files = await storage.list({ source: 'session_download' });
   * });
   * ```
   */
  FileStorage(sessionId?: string): RemoteFileStorage {
    return new RemoteFileStorage(this, sessionId);
  }

  /**
   * Create or access a vault
   */
  Vault(options?: VaultConstructor): NotteVault {
    return new NotteVault(this, options);
  }

  /**
   * Create or access a persona
   */
  Persona(options?: PersonaConstructor): NottePersona {
    return new NottePersona(this, options);
  }

  /**
   * Create or access a function
   */
  NotteFunction(options: FunctionConstructor): NotteFunction {
    return new NotteFunction(this, options);
  }

  /** Alias of `NotteFunction`, matching `client.Function` in Python. */
  Function(options: FunctionConstructor): NotteFunction {
    return this.NotteFunction(options);
  }

  /** Client-bound session API operations. `list()` retains its array return value. */
  get sessions() {
    return {
      ...this.resources.sessions,
      list: async (options: SessionListOptions = {}): Promise<SessionResponse[]> => {
        const response = await listSessions({ client: this.getClient(), query: options });
        return response.data?.items ?? [];
      },
      /**
       * One page of the session's steps (`{ steps, next_cursor }`), from
       * `GET /sessions/{session_id}/steps`. Each step has the shape of an item of
       * `status().steps`. Pass `next_cursor` back as `cursor`, as is, for the next
       * page; it is `null` on the last page. A `NotteAPIError` with status 400 means
       * the cursor is no longer valid: restart from the first page (no `cursor`).
       */
      steps: (sessionId: string, options: SessionStepsOptions = {}): Promise<SessionStepsResponse> =>
        getSessionSteps(this, sessionId, options),
      /**
       * Every step of the session, following `next_cursor` page by page. A cursor
       * that is no longer valid stops the iteration with the 400 `NotteAPIError`,
       * after the steps already yielded; start a new iteration to read them again.
       *
       * ```ts
       * for await (const step of client.sessions.iterSteps(sessionId, { limit: 50 })) {
       *   console.log(step);
       * }
       * ```
       */
      iterSteps: (sessionId: string, options: SessionStepsIterOptions = {}): AsyncGenerator<SessionStep, void, undefined> =>
        iterSessionSteps(this, sessionId, options),
    };
  }

  /** Client-bound vault API operations. `list()` retains its array return value. */
  get vaults() {
    return {
      ...this.resources.vaults,
      list: async (options: VaultListOptions = {}): Promise<Vault[]> => {
        const response = await listVaults({ client: this.getClient(), query: options });
        return response.data?.items ?? [];
      },
    };
  }

  /** Client-bound function API operations. `list()` retains its array return value. */
  get functions() {
    return {
      ...this.resources.functions,
      list: async (options: FunctionListOptions = {}): Promise<FunctionListItemResponse[]> => {
        const response = await listFunctions({ client: this.getClient(), query: options });
        return response.data?.items ?? [];
      },
    };
  }

  /**
   * Search the public web (`POST /search`). Returns ranked results by default,
   * an answer with sources with `outputType: 'sourcedAnswer'`, or structured
   * output with `outputType: 'structured'`.
   *
   * ```ts
   * import { NotteClient } from 'notte-sdk';
   *
   * const client = new NotteClient();
   * const { results } = await client.search('notte browser agents');
   * const { answer } = await client.search('what is notte?', { outputType: 'sourcedAnswer' });
   * ```
   */
  async search(query: string, options?: SearchOptions & { outputType?: 'searchResults' }): Promise<SearchResultsResponse>;
  async search(query: string, options: SearchOptions & { outputType: 'sourcedAnswer' }): Promise<SearchSourcedAnswerResponse>;
  async search(query: string, options: SearchOptions & { outputType: 'structured' }): Promise<SearchStructuredResponse>;
  async search(query: string, options: SearchOptions): Promise<SearchResponse>;
  async search(query: string, options: SearchOptions = {}): Promise<SearchResponse> {
    const response = await searchWeb({
      client: this.getClient(),
      body: { ...options, q: query },
      throwOnError: true,
    });
    return response.data as SearchResponse;
  }

  /** Anything API (`POST /anything/start`). */
  get anything(): NotteAnything {
    return new NotteAnything(this);
  }

  /** Workspace secrets (`/secrets`). */
  get secrets(): NotteSecrets {
    return new NotteSecrets(this);
  }

  /** Managed authentication: verify connections, request login, and wait for readiness. */
  get managedAuth(): NotteManagedAuth {
    return new NotteManagedAuth(this);
  }

  /** Usage and billing (`/usage`, `/usage/logs`). */
  get usage(): NotteUsage {
    return new NotteUsage(this);
  }

  /**
   * Personas client for listing and managing personas
   */
  get personas() {
    const personas = this.resources.personas;
    return {
      ...personas,
      create: async (...args: Parameters<typeof personas.create>) =>
        withPersonaDefaults(await personas.create(...args)),
      get: async (...args: Parameters<typeof personas.get>) =>
        withPersonaDefaults(await personas.get(...args)),
      update: async (...args: Parameters<typeof personas.update>) =>
        withPersonaDefaults(await personas.update(...args)),
      list: async (options?: PersonaListOptions): Promise<PersonaResponse[]> => {
        const response = await listPersonas({
          client: this.getClient(),
          query: options || {},
        });
        return ((response.data as any)?.items || []).map(withPersonaDefaults);
      },
    };
  }

  /**
   * Get the configured client instance
   */
  getClient() {
    return this.client;
  }

  /** Client-bound profile API operations, generated from OpenAPI. */
  get profiles() {
    return this.resources.profiles;
  }

  /**
   * Scrape a webpage directly (without session).
   *
   * ```ts
   * const markdown = await client.scrape('https://www.notte.cc', { only_main_content: true });
   * const product = await client.scrape('https://www.notte.cc', { response_format: Product, instructions: 'Extract the product' });
   * ```
   *
   * With `response_format` or `instructions`, the extracted data is returned
   * directly and a failed extraction throws `ScrapeFailedError`. Pass
   * `raiseOnFailure: false` to receive the `StructuredData` wrapper instead.
   */
  async scrape(url: string, options?: GlobalScrapeOptions<unknown> & { response_format?: undefined; instructions?: undefined | null }): Promise<string>;
  async scrape<T>(url: string, options: GlobalScrapeOptions<T> & { response_format: ZodLikeSchema<T>; raiseOnFailure?: true }): Promise<T>;
  async scrape<T>(url: string, options: GlobalScrapeOptions<T> & { response_format: ZodLikeSchema<T>; raiseOnFailure: false }): Promise<StructuredData<T>>;
  async scrape(url: string, options: GlobalScrapeOptions<unknown>): Promise<ScrapeResult<unknown>>;
  async scrape<T = unknown>(url: string, options: GlobalScrapeOptions<T> = {}): Promise<ScrapeResult<T>> {
    const body = await buildScrapeBody(options);
    const response = await scrapeWebpage({
      client: this.getClient(),
      body: { url, ...body } as GlobalScrapeRequest,
    });
    return processScrapeResponse<T>(response.data, options);
  }

  /**
   * Get the client configuration
   */
  getConfig(): NotteClientConfig {
    return { ...this.config };
  }
}

function requestPath(request: Request | undefined, response?: Response): string {
  const url = request?.url ?? response?.url;
  if (!url) {
    return 'unknown';
  }
  try {
    return new URL(url).pathname;
  } catch {
    return url;
  }
}

function isTimeoutAbort(error: unknown): boolean {
  return typeof error === 'object' && error !== null && (error as { name?: string }).name === 'TimeoutError';
}

function timeoutReason(timeoutMs: number): DOMException {
  return new DOMException(`timed out after ${timeoutMs}ms`, 'TimeoutError');
}

// Keep the signal available for typed error mapping even after releasing the
// timer. Weak keys let completed requests (and their signals) be collected.
const pendingRequests = new WeakMap<Request, Deadline>();
const originalTransports = new WeakMap<object, typeof fetch>();

function requestSignal(request: Request): AbortSignal {
  return pendingRequests.get(request)?.signal ?? request.signal;
}

function releaseDeadline(request: Request | undefined): void {
  if (request) pendingRequests.get(request)?.release();
}

interface Deadline {
  signal: AbortSignal;
  /** Clear the timer and detach from the caller's signal. Idempotent. */
  release: () => void;
  /** When the deadline fires, in ms since the epoch. */
  expiresAt: number;
}

/**
 * Combine the caller's signal with a deadline. `AbortSignal.any` (Node 20.3+)
 * lets the runtime drop the composite signal once the request settles, so a
 * long-lived caller signal never accumulates listeners.
 */
function withTimeout(signal: AbortSignal | null | undefined, timeoutMs: number): Deadline {
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(timeoutReason(timeoutMs)), timeoutMs);
  const expiresAt = Date.now() + timeoutMs;
  timer.unref?.();
  let detach: () => void = () => undefined;
  let composite: AbortSignal;

  const signalAny = (AbortSignal as unknown as { any?: (signals: AbortSignal[]) => AbortSignal }).any;
  if (typeof signalAny === 'function') {
    composite = signalAny.call(AbortSignal, signal ? [signal, controller.signal] : [controller.signal]);
  } else {
    // Fallback for runtimes without AbortSignal.any.
    composite = controller.signal;
    if (signal) {
      if (signal.aborted) {
        controller.abort(signal.reason);
      } else {
        const forward = () => controller.abort(signal.reason);
        signal.addEventListener('abort', forward, { once: true });
        detach = () => signal.removeEventListener('abort', forward);
      }
    }
  }

  let released = false;
  const release = () => {
    if (released) return;
    released = true;
    clearTimeout(timer);
    detach();
  };
  composite.addEventListener('abort', release, { once: true });
  return { signal: composite, release, expiresAt };
}
