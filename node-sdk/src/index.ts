export { checkForLatestVersion, startVersionCheck } from '@/version-check';

// Re-export all generated types and services
export * from '@/lib/client/types.gen';
export * from '@/lib/client/sdk.gen';

// Preserve public names when generated operation and model names change.
import type { WaitActionOutput } from '@/lib/client/types.gen';
export type WaitAction = WaitActionOutput;
export { retry as retryWebhookDelivery } from '@/lib/client/sdk.gen';
export { fetchSpecializedData as scrapeSpecializedData } from '@/lib/client/sdk.gen';
export type {
  FetchSpecializedDataData as ScrapeSpecializedDataData,
  FetchSpecializedDataError as ScrapeSpecializedDataError,
  FetchSpecializedDataErrors as ScrapeSpecializedDataErrors,
  FetchSpecializedDataResponse as ScrapeSpecializedDataResponse,
  FetchSpecializedDataResponses as ScrapeSpecializedDataResponses,
} from '@/lib/client/types.gen';

// Re-export client for direct access. The generated operations above send through it by
// default, so it follows redirects under the same policy as NotteClient.
import { client } from '@/lib/client/client.gen';
import { ALL_REDIRECTS, installRedirectPolicy } from '@/api-redirects';
import { createCheckedClient, installPathCheck } from '@/path-segment';
// First, so a call with an ID that is not one path segment is refused before anything else.
installPathCheck(client);
installRedirectPolicy(client, { statuses: ALL_REDIRECTS });
export { client };

// Export main SDK classes
export { NotteClient, DEFAULT_NOTTE_API_URL, DEFAULT_REQUEST_TIMEOUT_MS, TIMEOUT_HEADER } from '@/client';
export { Session } from '@/session';
export type { ResourceRequestOptions } from '@/resources.gen';
export { NotteVault } from '@/vaults';
export { NottePersona } from '@/personas';
export { NotteFunction } from '@/functions';
export { Encryption } from '@/encryption';
export { SessionFiles, RemoteFileStorage, FileNotFoundError, FileExistsError, sanitizeFilename } from '@/files';
export type { FileSource, SessionFile, SessionFilesPage, FileListOptions, FileDownloadOptions, UploadableFile } from '@/files';

// Errors and helpers
export {
  NotteError,
  NotteAPIError,
  NotteAPIExecutionError,
  AuthenticationError,
  InvalidRequestError,
  NotteTimeoutError,
  FailedToRunCloudFunctionError,
  FunctionRunRejectedError,
  FunctionError,
  ExpectedFunctionError,
  RetryableFunctionError,
  ScrapeFailedError,
  ActionExecutionError,
  CaptchaRejectedError,
  EvaluateJsNoDataError,
  FetchResponseDecodeError,
  SessionClosedError,
  retry,
} from '@/errors';
export type { NotteAPIErrorBody, RetryOptions } from '@/errors';
export { DEFAULT_MAX_RETRIES } from '@/retry';

// Scrape helpers shared by `client.scrape()` and `session.scrape()`
export { processScrapeResponse } from '@/scrape';
export type { ScrapeOptions, ScrapeResult, SessionScrapeOptions, StructuredData, ZodLikeSchema } from '@/scrape';

// Export types
export type {
  NotteClientConfig,
  GlobalScrapeOptions,
  SessionListOptions,
  VaultListOptions,
  FunctionListOptions,
} from '@/client';
export type {
  SessionOptions,
  ExecuteOptions,
  ReplayOptions,
  SaveProfileOptions,
  SessionScriptOptions,
  PerceptionType,
  SessionCloseReason,
} from '@/session';
export {
  CLUSTER_OVERLOAD_RETRY_DELAY_MS,
  SESSION_START_TRIES,
  CAPTCHA_SOLVE_TIMEOUT_MS,
  observeServerOwnedDialog,
  installServerOwnedDialogPolicy,
} from '@/session';

// Typed actions for `session.execute()` (`import { actions } from 'notte-sdk'`)
export { actions, isCaptchaSolveAction } from '@/actions';
export type { ExecuteAction, ActionType, ActionOfType, ActionInput, ScrollUpAction, ScrollDownAction } from '@/actions';

// In-page fetch helpers used by `session.fetch()`
export { PageFetchResponse, PageFetchHTTPError, buildFetchScript, responseFromEvaluated } from '@/page-fetch';
export type { PageFetchOptions, PageFetchCredentials, FetchData } from '@/page-fetch';

// Cookie file helpers
export { readCookiesFile, createOrAppendCookiesToFile } from '@/cookies';
export type { VaultConstructor, VaultConstructorWithId, VaultConstructorCreate, CredentialField } from '@/vaults';
export { getRootDomain, validateUrl, validateMfaSecret, isValidMfaSecret, validateCredentials, CREDENTIAL_FIELDS } from '@/vaults';
export type { PersonaConstructor, MessageReadOptions, PersonaListOptions, PersonaResponseWithInternalEmail } from '@/personas';
export type {
  FunctionConstructor,
  FunctionConstructorWithId,
  FunctionConstructorCreate,
  FunctionRuntime,
  FunctionRunStatus,
  GetFunctionRunResponse,
  GetFunctionRunResponseWritable,
  FunctionRunUpdateRequest,
  FunctionRunResponse,
  FunctionRunOptions,
  FunctionRunStartResult,
  FunctionRunResult,
  FunctionRunCreateResult,
  FunctionRunCreateOptions,
  FunctionRunListOptions,
  FunctionGetOptions,
  FunctionUpdateOptions,
  FunctionDeleteOptions,
  FunctionMetadataUpdateOptions,
  FunctionScheduleOptions,
  FunctionRollbackOptions,
  FunctionUrlOptions,
  FunctionDownloadOptions,
} from '@/functions';
export { FUNCTION_RUN_TIMEOUT_MS, FUNCTION_RUN_ENDPOINTS, RUN_API_KEY_HEADER } from '@/functions';

// Top-level API wrappers
export type {
  SearchOptions,
  SearchResponse,
  SearchResultItem,
  SearchResultsResponse,
  SearchSource,
  SearchSourcedAnswerResponse,
  SearchStructuredResponse,
} from '@/search';
export { NotteAnything } from '@/anything';
export type { AnythingStartOptions, AnythingStartResult, AnythingStreamChunk } from '@/anything';
export { NotteSecrets } from '@/secrets';
export type { SecretListOptions, SecretStoreOptions } from '@/secrets';
export { NotteUsage } from '@/usage';
export type { UsageOptions, UsageLogsOptions, UsageLogEndpoint } from '@/usage';

// Export proxy types and errors (the proxy module itself is available via 'notte-sdk/next' and 'notte-sdk/proxy')
export type { NotteProxyConfig } from '@/proxy/types';
export { NotteProxyAuthError } from '@/proxy/types';

// Create a configured client instance (legacy support)
import { DEFAULT_NOTTE_API_URL as DEFAULT_API_URL } from '@/client';
import { InvalidRequestError } from '@/errors';
import { isLoopbackHttp } from '@/redirect-policy';

export const createClient = (config?: { baseUrl?: string; token?: string }) => {
  const baseUrl = config?.baseUrl || DEFAULT_API_URL;
  // As NotteClient: HTTPS, plain HTTP only on loopback, or a same-origin proxy path ('/api/notte').
  if (!/^\/(?!\/)/.test(baseUrl)) {
    const url = new URL(baseUrl);
    if (url.protocol !== 'https:' && !isLoopbackHttp(url)) {
      throw new InvalidRequestError(
        'API base URL must use HTTPS (HTTP is only allowed on loopback for local development)',
      );
    }
  }
  const client = createCheckedClient({ baseUrl });
  // Before any other interceptor, so they see the response at the end of the chain.
  installRedirectPolicy(client, { statuses: ALL_REDIRECTS });

  if (config?.token) {
    client.interceptors.request.use((request: any) => {
      request.headers.set('Authorization', `Bearer ${config.token}`);
      return request;
    });
  }

  return client;
};

// Default export - NotteClient for convenience
export { NotteClient as default } from '@/client';

export type { CaptchaStatus, CaptchaExecutionResponse } from '@/captcha';
export { NotteManagedAuth, ManagedAuthError } from '@/managed-auth';
export type { AuthSessionResponse as SessionResponse, AuthSessionResponse, ManagedAuthOperation, ManagedAuthReadiness, ManagedAuthRunResponse, AuthWaitOptions, ManagedAuthRunOptions } from '@/managed-auth';
export type { SessionStartOptions } from '@/session';
export type { SessionStep, SessionStepsResponse, SessionStepsOptions, SessionStepsIterOptions } from '@/session-steps';
