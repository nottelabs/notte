---
title: "Types"
description: "Action and output types used by the TypeScript SDK."
type: reference
reviewed: 2026-12-08
related:
  - reference/typescript
  - reference/api
  - get-started/code
---
## AgentFunctionCodeResponse

```typescript
export type AgentFunctionCodeResponse = {
    /**
     * Python Script
     *
     * Python script to replicate agent steps
     */
    python_script: string;
    /**
     * Json Actions
     *
     * Json actions to replicate agent steps
     */
    json_actions: Array<{
        [key: string]: unknown;
    }>;
};
```

## AnythingStartOptions

```typescript
export type AnythingStartOptions = AnythingStartRequest;
```

## AnythingStartResult

```typescript
export type AnythingStartResult = {
  /** Thread handling this run, from the `x-thread-id` response header. */
  threadId: string | null;
  /** Value of the `x-vercel-ai-ui-message-stream` header: the stream-format version. */
  uiMessageStreamVersion: string | null;
  /** Events of the stream, in order, until the terminating `[DONE]`. */
  chunks: AsyncGenerator<AnythingStreamChunk>;
};
```

## ApiExecutionResponse

```typescript
export type ApiExecutionResponse = {
    /**
     * Started At
     */
    started_at: string;
    /**
     * Ended At
     */
    ended_at: string;
    /**
     * Action
     */
    action: ({
        type: 'form_fill';
    } & FormFillAction) | ({
        type: 'goto';
    } & GotoAction) | ({
        type: 'goto_new_tab';
    } & GotoNewTabAction) | ({
        type: 'close_tab';
    } & CloseTabAction) | ({
        type: 'switch_tab';
    } & SwitchTabAction) | ({
        type: 'go_back';
    } & GoBackAction) | ({
        type: 'go_forward';
    } & GoForwardAction) | ({
        type: 'reload';
    } & ReloadAction) | ({
        type: 'wait';
    } & WaitActionOutput) | ({
        type: 'press_key';
    } & PressKeyAction) | ({
        type: 'scroll_up';
    } & ScrollUpAction) | ({
        type: 'scroll_down';
    } & ScrollDownAction) | ({
        type: 'mouse_click';
    } & MouseClickAction) | ({
        type: 'mouse_move';
    } & MouseMoveAction) | ({
        type: 'mouse_drag';
    } & MouseDragAction) | ({
        type: 'captcha_solve';
    } & CaptchaSolveAction) | ({
        type: 'help';
    } & HelpAction) | ({
        type: 'completion';
    } & CompletionAction) | ({
        type: 'scrape';
    } & ScrapeAction) | ({
        type: 'email_read';
    } & EmailReadAction) | ({
        type: 'email_verification_read';
    } & EmailVerificationReadAction) | ({
        type: 'sms_read';
    } & SmsReadAction) | ({
        type: 'evaluate_js';
    } & EvaluateJsAction) | ({
        type: 'click';
    } & ClickActionOutput) | ({
        type: 'fill';
    } & FillActionOutput) | ({
        type: 'multi_factor_fill';
    } & MultiFactorFillActionOutput) | ({
        type: 'fallback_fill';
    } & FallbackFillActionOutput) | ({
        type: 'check';
    } & CheckActionOutput) | ({
        type: 'select_dropdown_option';
    } & SelectDropdownOptionActionOutput) | ({
        type: 'upload_file';
    } & UploadFileActionOutput) | ({
        type: 'download_file';
    } & DownloadFileActionOutput);
    /**
     * Success
     */
    success: boolean;
    /**
     * Message
     */
    message: string;
    data?: DataSpace | null;
    /**
     * Exception
     */
    exception?: string | null;
    exception_detail?: SerializedError | null;
    captcha?: CaptchaStatus | null;
    /**
     * Action Executed
     */
    action_executed?: boolean | null;
    /**
     * Code
     */
    code?: string | null;
    /**
     * Failed Navigation Url
     */
    failed_navigation_url?: string | null;
};
```

## AuthSessionResponse

```typescript
export type AuthSessionResponse = SessionResponse;
```

## AuthWaitOptions

```typescript
export interface AuthWaitOptions {
  /** Overall waiting deadline, milliseconds. Defaults to 615000. */
  timeoutMs?: number;
  /** Delay between short polling requests, milliseconds. Defaults to 1000. */
  pollIntervalMs?: number;
  signal?: AbortSignal;
}
```

## CaptchaExecutionResponse

```typescript
export type CaptchaExecutionResponse = ApiExecutionResponse & {
  captcha?: CaptchaStatus | null;
  action_executed?: boolean | null;
  code?: string | null;
};
```

## CaptchaSolveAction

```typescript
export type CaptchaSolveAction = {
    /**
     * Type
     */
    type?: 'captcha_solve';
    /**
     * Category
     */
    category?: string;
    /**
     * Description
     */
    description?: string;
    /**
     * Captcha Type
     */
    captcha_type?: 'recaptcha' | 'hcaptcha' | 'image' | 'text' | 'auth0' | 'cloudflare' | 'datadome' | 'arkose labs' | 'geetest' | 'press&hold' | 'unknown' | null;
};
```

### Fields

- **`type`** (`"captcha_solve" | undefined`)
- **`category`** (`string | undefined`)
- **`description`** (`string | undefined`)
- **`captcha_type`** (`"recaptcha" | "hcaptcha" | "image" | "text" | "auth0" | "cloudflare" | "datadome" | "arkose labs" | "geetest" | "press&hold" | "unknown" | null | undefined`)

## CheckActionOutput

```typescript
export type CheckActionOutput = {
    /**
     * Type
     */
    type?: 'check';
    /**
     * Category
     */
    category?: string;
    /**
     * Description
     */
    description?: string;
    /**
     * Id
     */
    id?: string;
    /**
     * Selector
     */
    selector?: string | NodeSelectors | null;
    /**
     * Press Enter
     */
    press_enter?: boolean | null;
    /**
     * Text Label
     */
    text_label?: string | null;
    /**
     * Accessible Name
     */
    accessible_name?: string | null;
    /**
     * Timeout
     *
     * Action timeout in milliseconds
     */
    timeout?: number;
    /**
     * Value
     */
    value: boolean;
};
```

### Fields

- **`type`** (`"check" | undefined`)
- **`category`** (`string | undefined`)
- **`description`** (`string | undefined`)
- **`id`** (`string | undefined`)
- **`selector`** (`string | NodeSelectors | null | undefined`)
- **`press_enter`** (`boolean | null | undefined`)
- **`text_label`** (`string | null | undefined`)
- **`accessible_name`** (`string | null | undefined`)
- **`timeout`** (`number | undefined`): Action timeout in milliseconds
- **`value`** (`boolean`, required)

### Related types

* [NodeSelectors](/docs/reference/typescript/types#nodeselectors)

## ClickActionOutput

```typescript
export type ClickActionOutput = {
    /**
     * Type
     */
    type?: 'click';
    /**
     * Category
     */
    category?: string;
    /**
     * Description
     */
    description?: string;
    /**
     * Id
     */
    id?: string;
    /**
     * Selector
     */
    selector?: string | NodeSelectors | null;
    /**
     * Press Enter
     */
    press_enter?: boolean | null;
    /**
     * Text Label
     */
    text_label?: string | null;
    /**
     * Accessible Name
     */
    accessible_name?: string | null;
    /**
     * Timeout
     *
     * Action timeout in milliseconds
     */
    timeout?: number;
};
```

### Fields

- **`type`** (`"click" | undefined`)
- **`category`** (`string | undefined`)
- **`description`** (`string | undefined`)
- **`id`** (`string | undefined`)
- **`selector`** (`string | NodeSelectors | null | undefined`)
- **`press_enter`** (`boolean | null | undefined`)
- **`text_label`** (`string | null | undefined`)
- **`accessible_name`** (`string | null | undefined`)
- **`timeout`** (`number | undefined`): Action timeout in milliseconds

### Related types

* [NodeSelectors](/docs/reference/typescript/types#nodeselectors)

## Cookie

```typescript
export type Cookie = {
    /**
     * Name
     */
    name: string;
    /**
     * Value
     */
    value: string;
    /**
     * Domain
     */
    domain: string;
    /**
     * Path
     */
    path: string;
    /**
     * Httponly
     */
    httpOnly: boolean;
    /**
     * Expirationdate
     */
    expirationDate?: number | null;
    /**
     * Hostonly
     */
    hostOnly?: boolean | null;
    /**
     * Samesite
     */
    sameSite?: 'Lax' | 'None' | 'Strict' | null;
    /**
     * Secure
     */
    secure?: boolean | null;
    /**
     * Session
     */
    session?: boolean | null;
    /**
     * Storeid
     */
    storeId?: string | null;
    /**
     * Expires
     */
    expires?: number | null;
    /**
     * Partitionkey
     */
    partitionKey?: string | null;
};
```

## Credential

```typescript
export type Credential = {
    /**
     * Username
     */
    username: string | null;
    /**
     * Email
     */
    email: string | null;
    /**
     * Url
     */
    url: string;
};
```

## CredentialsDictInput

```typescript
export type CredentialsDictInput = {
    /**
     * Email
     */
    email?: string;
    /**
     * Username
     */
    username?: string;
    /**
     * Password
     */
    password: string;
    /**
     * Mfa Secret
     */
    mfa_secret?: string;
};
```

## CredentialsDictOutput

```typescript
export type CredentialsDictOutput = {
    /**
     * Email
     */
    email?: string;
    /**
     * Username
     */
    username?: string;
    /**
     * Password
     */
    password: string;
    /**
     * Mfa Secret
     */
    mfa_secret?: string;
};
```

## DeleteFunctionResponse

```typescript
export type DeleteFunctionResponse = {
    /**
     * Status
     *
     * The status of the deletion
     */
    status: 'success' | 'failure';
    /**
     * Message
     *
     * The message of the deletion
     */
    message: string;
};
```

## DeletePersonaResponse

```typescript
export type DeletePersonaResponse = {
    /**
     * Status
     *
     * Status of the deletion
     */
    status: 'success' | 'failure';
    /**
     * Message
     *
     * Message of the deletion
     */
    message?: string;
};
```

## DownloadFileActionOutput

```typescript
export type DownloadFileActionOutput = {
    /**
     * Type
     */
    type?: 'download_file';
    /**
     * Category
     */
    category?: string;
    /**
     * Description
     */
    description?: string;
    /**
     * Id
     */
    id?: string;
    /**
     * Selector
     */
    selector?: string | NodeSelectors | null;
    /**
     * Press Enter
     */
    press_enter?: boolean | null;
    /**
     * Text Label
     */
    text_label?: string | null;
    /**
     * Accessible Name
     */
    accessible_name?: string | null;
    /**
     * Timeout
     *
     * Action timeout in milliseconds
     */
    timeout?: number;
};
```

### Fields
- **`type`** (`"download_file" | undefined`)
- **`category`** (`string | undefined`)
- **`description`** (`string | undefined`)
- **`id`** (`string | undefined`)
- **`selector`** (`string | NodeSelectors | null | undefined`)
- **`press_enter`** (`boolean | null | undefined`)
- **`text_label`** (`string | null | undefined`)
- **`accessible_name`** (`string | null | undefined`)
- **`timeout`** (`number | undefined`) — Action timeout in milliseconds

### Related types

- `NodeSelectors`

## EmailReadAction

```typescript
export type EmailReadAction = {
    /**
     * Type
     */
    type?: 'email_read';
    /**
     * Category
     */
    category?: string;
    /**
     * Description
     */
    description?: string;
    /**
     * Limit
     *
     * Max number of emails to return
     */
    limit?: number;
    /**
     * Timedelta
     *
     * Return only emails that are not older than `timedelta`
     */
    timedelta?: string | null;
    /**
     * Only Unread
     *
     * Return only previously unread emails
     */
    only_unread?: boolean;
};
```

### Fields

- **`type`** (`"email_read" | undefined`)
- **`category`** (`string | undefined`)
- **`description`** (`string | undefined`)
- **`limit`** (`number | undefined`): Max number of emails to return
- **`timedelta`** (`string | null | undefined`): Return only emails that are not older than `timedelta`
- **`only_unread`** (`boolean | undefined`): Return only previously unread emails

## EmailResponse

```typescript
export type EmailResponse = {
    /**
     * Subject
     *
     * Subject of the email
     */
    subject: string;
    /**
     * Email Id
     *
     * Email UUID
     */
    email_id: string;
    /**
     * Created At
     *
     * Creation date
     */
    created_at: string;
    /**
     * Sender Email
     *
     * Email address of the sender
     */
    sender_email: string | null;
    /**
     * Sender Name
     *
     * Name (if available) of the sender
     */
    sender_name: string | null;
    /**
     * Text Content
     *
     * Raw textual body, can be uncorrelated with html content
     */
    text_content?: string | null;
    /**
     * Html Content
     *
     * HTML body, can be uncorrelated with raw content
     */
    html_content?: string | null;
    /**
     * Attachments
     *
     * Files attached to the email, with short-lived download URLs
     */
    attachments?: Array<EmailAttachment>;
    /**
     * Read
     *
     * Whether the email was read before this request
     */
    read: boolean;
};
```

## EmailVerificationReadAction

```typescript
export type EmailVerificationReadAction = {
    /**
     * Type
     */
    type?: 'email_verification_read';
    /**
     * Category
     */
    category?: string;
    /**
     * Description
     */
    description?: string;
    /**
     * Mailbox Id
     *
     * Workspace mailbox connection to read the verification email from
     */
    mailbox_id: string;
    /**
     * Sender Domain
     *
     * Sender domain to search, such as example.com
     */
    sender_domain: string;
    /**
     * Max Age Seconds
     *
     * Maximum age of the verification email in seconds
     */
    max_age_seconds?: number;
};
```

### Fields
- **`type`** (`"email_verification_read" | undefined`)
- **`category`** (`string | undefined`)
- **`description`** (`string | undefined`)
- **`mailbox_id`** (`string`, required) — Workspace mailbox connection to read the verification email from
- **`sender_domain`** (`string`, required) — Sender domain to search, such as example.com
- **`max_age_seconds`** (`number | undefined`) — Maximum age of the verification email in seconds

## EvaluateJsAction

```typescript
export type EvaluateJsAction = {
    /**
     * Type
     */
    type?: 'evaluate_js';
    /**
     * Category
     */
    category?: string;
    /**
     * Description
     */
    description?: string;
    /**
     * Code
     *
     * The JavaScript code to evaluate on the page. Use a single expression or an IIFE for multi-statement code.
     */
    code: string;
};
```

### Fields

- **`type`** (`"evaluate_js" | undefined`)
- **`category`** (`string | undefined`)
- **`description`** (`string | undefined`)
- **`code`** (`string`, required): The JavaScript code to evaluate on the page. Use a single expression or an IIFE for multi-statement code.

## ExecuteAction

```typescript
export type ExecuteAction =
  | Exclude<PageExecuteData['body'], { type: 'scroll_up' | 'scroll_down' }>
  | ({ type: 'scroll_up' } & ScrollUpAction)
  | ({ type: 'scroll_down' } & ScrollDownAction);
```

## ExecuteOptions

```typescript
export interface ExecuteOptions {
  /** Throw when the action fails. Defaults to the session's `raiseOnFailure` (true). */
  raiseOnFailure?: boolean;
}
```

## ExecutionResponse

```typescript
export type ExecutionResponse = {
    /**
     * Success
     *
     * Whether the operation was successful
     */
    success: boolean;
    /**
     * Message
     *
     * A message describing the operation
     */
    message: string;
};
```

## FileDownloadOptions

```typescript
export interface FileDownloadOptions {
  /** Overwrite an existing local file instead of rejecting with `FileExistsError`. */
  force?: boolean;
}
```

## FileListOptions

```typescript
export interface FileListOptions {
  /** Only return files from this source: `user_upload` or `session_download`. */
  source?: FileSource;
  /** Page size. Defaults to 100. */
  limit?: number;
  /** Page offset. Defaults to 0. */
  offset?: number;
}
```

## FillActionOutput

```typescript
export type FillActionOutput = {
    /**
     * Type
     */
    type?: 'fill';
    /**
     * Category
     */
    category?: string;
    /**
     * Description
     */
    description?: string;
    /**
     * Id
     */
    id?: string;
    /**
     * Selector
     */
    selector?: string | NodeSelectors | null;
    /**
     * Press Enter
     */
    press_enter?: boolean | null;
    /**
     * Text Label
     */
    text_label?: string | null;
    /**
     * Accessible Name
     */
    accessible_name?: string | null;
    /**
     * Timeout
     *
     * Action timeout in milliseconds
     */
    timeout?: number;
    /**
     * Value
     */
    value: string;
    /**
     * Clear Before Fill
     */
    clear_before_fill?: boolean;
};
```

### Fields

- **`type`** (`"fill" | undefined`)
- **`category`** (`string | undefined`)
- **`description`** (`string | undefined`)
- **`id`** (`string | undefined`)
- **`selector`** (`string | NodeSelectors | null | undefined`)
- **`press_enter`** (`boolean | null | undefined`)
- **`text_label`** (`string | null | undefined`)
- **`accessible_name`** (`string | null | undefined`)
- **`timeout`** (`number | undefined`): Action timeout in milliseconds
- **`value`** (`string`, required)
- **`clear_before_fill`** (`boolean | undefined`)

### Related types

* [NodeSelectors](/docs/reference/typescript/types#nodeselectors)

## FormFillAction

```typescript
export type FormFillAction = {
    /**
     * Type
     */
    type?: 'form_fill';
    /**
     * Category
     */
    category?: string;
    /**
     * Description
     */
    description?: string;
    /**
     * Value
     */
    value: {
        [key: string]: string;
    };
};
```

### Fields

- **`type`** (`"form_fill" | undefined`)
- **`category`** (`string | undefined`)
- **`description`** (`string | undefined`)
- **`value`** (`\{ [key: string]: string; \}`, required)

## FunctionConstructor

```typescript
export type FunctionConstructor = FunctionConstructorWithId | FunctionConstructorCreate;
```

## FunctionDeleteOptions

```typescript
export interface FunctionDeleteOptions {
	/** Must be `true`: deleting a function is permanent. */
	confirm: boolean;
}
```

## FunctionDownloadOptions

```typescript
export interface FunctionDownloadOptions extends FunctionUrlOptions {
	/** Optional local destination ending in `.py`. Source text is returned whether or not a path is supplied. */
	path?: string;
}
```

## FunctionGetOptions

```typescript
export interface FunctionGetOptions {
	/** Version to fetch. Defaults to the latest version. */
	version?: string;
}
```

## FunctionMetadataUpdateOptions

```typescript
export type FunctionMetadataUpdateOptions = FunctionMetadataUpdateRequest;
```

## FunctionResponse

```typescript
export type FunctionResponse = {
    /**
     * Default Runtime
     */
    default_runtime?: 'standard' | 'extended';
    /**
     * Sdk Generation
     */
    sdk_generation?: 'v19' | 'v110' | 'node110';
    /**
     * Upload Sdk Version
     */
    upload_sdk_version?: string | null;
    /**
     * Function Id
     *
     * The ID of the function
     */
    function_id: string;
    /**
     * Variables
     *
     * The variables to run the function with
     */
    variables?: Array<ParameterInfo> | null;
    /**
     * Created At
     *
     * The creation time of the function
     */
    created_at: string;
    /**
     * Updated At
     *
     * The last update time of the function
     */
    updated_at: string;
    /**
     * Latest Version
     *
     * The version of the function
     */
    latest_version: string;
    /**
     * Versions
     *
     * The versions of the function
     */
    versions: Array<string>;
    /**
     * Status
     *
     * The status of the function
     */
    status: string;
    /**
     * Name
     *
     * The name of the function
     */
    name?: string | null;
    /**
     * Description
     *
     * The description of the function
     */
    description?: string | null;
    /**
     * Slug
     *
     * The function's short name, unique across all functions: it runs at https://functions.notte.cc/<slug>. Assigned at creation and renamable. Null for a function that has none.
     */
    slug?: string | null;
    /**
     * Shared
     *
     * Whether the function is public and can beshared with other users
     */
    shared?: boolean;
    /**
     * Reference Workflow Id
     *
     * Deprecated: use reference_function_id. Removed on 2026-12-28.
     *
     * @deprecated
     */
    reference_workflow_id?: string | null;
    /**
     * Deletion Protected
     *
     * Whether the function is protected from deletion. It must be turned off before a delete.
     */
    deletion_protected?: boolean;
    /**
     * Expected Errors
     *
     * Exception class names whose runs end rejected (an expected error) instead of failed.
     */
    expected_errors?: Array<string>;
    /**
     * Published
     */
    published?: boolean;
    /**
     * Required Secrets
     */
    required_secrets?: Array<string>;
    /**
     * Source
     *
     * Where the function was created from, stamped at creation. Read-only.
     */
    source?: string | null;
    /**
     * Self Healing
     *
     * Whether the build is finished and the function may be healed automatically. Can only be enabled on a function that has a thread for self-heal to resume.
     */
    self_healing?: boolean;
    /**
     * Domain
     *
     * The site this function drives, used to group endpoints in the console. Null when the function never named a site.
     */
    domain?: string | null;
    /**
     * Instructions
     *
     * Builder's operating notes: typical run duration, known failure modes, which parameters matter.
     */
    instructions?: string | null;
    /**
     * Response Format
     *
     * JSON Schema of the value run() returns, or null when the author never documented one.
     */
    response_format?: {
        [key: string]: unknown;
    } | null;
    /**
     * Schedule Cron
     *
     * Cron expression the function runs on, or null if it is not scheduled.
     */
    schedule_cron?: string | null;
    /**
     * Schedule Variables
     *
     * Variables passed to each scheduled run, or null if it is not scheduled.
     */
    schedule_variables?: {
        [key: string]: unknown;
    } | null;
    /**
     * Schedule State
     *
     * 'enabled' while the schedule fires, 'paused' once the backend disabled it after a deterministic failure (exhausted credit, or an inactive function), null when there is no schedule.
     */
    schedule_state?: 'enabled' | 'paused' | null;
    /**
     * Workflow Id
     *
     * Deprecated: use function_id. Removed on 2026-12-28.
     *
     * @deprecated
     */
    readonly workflow_id: string;
    /**
     * Reference Function Id
     *
     * The ID of the function this one was copied from, such as a fork's source, or null
     */
    readonly reference_function_id: string | null;
};
```

## FunctionRollbackOptions

```typescript
export interface FunctionRollbackOptions extends FunctionRollbackRequest {
	/** Whether to restrict the function code. Defaults to true, like `update()`. */
	restricted?: boolean;
}
```

## FunctionRunCreateOptions

```typescript
export interface FunctionRunCreateOptions {
	/** Mark the record as a local run. Defaults to false; the Node SDK only executes on the cloud. */
	local?: boolean;
	/** Saved version to run, from the function's `versions`. Omit to run the latest version. */
	version?: string;
}
```

## FunctionRunCreateResult

```typescript
export interface FunctionRunCreateResult {
	function_id: string;
	function_run_id: string;
	created_at: string;
	status: 'created';
}
```

## FunctionRunListOptions

```typescript
export type FunctionRunListOptions = NonNullable<ListFunctionRunsByFunctionIdData['query']>;
```

## FunctionRunOptions

```typescript
export interface FunctionRunOptions {
	/** Stream logs and wait for completion. Defaults to true. */
	stream?: boolean;
	/** Receive streamed logs instead of printing them to console.log. */
	onLog?: (message: string) => void;
	/**
	 * Throw `FailedToRunCloudFunctionError` when execution fails, or its subclass
	 * `FunctionRunRejectedError` when the run is rejected. Defaults to true, matching Python.
	 */
	raiseOnFailure?: boolean;
	/** Execute a record returned by createRun(). Omit to create a new run. */
	functionRunId?: string;
	/**
	 * Saved version to run, from the function's `versions`. Omit to run the latest version.
	 * A run's version is set when it is created: with `functionRunId`, pass it to `createRun()` instead.
	 */
	version?: string;
	/** Override the saved function runtime; omit to inherit its default. */
	runtime?: FunctionRuntime;
	/**
	 * Deadline of the whole execution in milliseconds. The wait is aborted with
	 * `NotteTimeoutError` once it elapses. Defaults to `FUNCTION_RUN_TIMEOUT_MS` (5 minutes).
	 */
	timeoutMs?: number;
}
```

## FunctionRunResult

```typescript
export interface FunctionRunResult {
	function_id: string;
	function_run_id: string;
	session_id: string | null;
	/** The value returned by the script's `run` function, decoded from JSON. */
	result: unknown;
	/**
	 * `rejected` when the function raised an `ExpectedFunctionError` (a deliberate
	 * refusal), `failed` for any other exception. Neither is a success. An API
	 * without `rejected` support reports deliberate refusals as `failed` too;
	 * `error.kind` is then still `expected` when the API sends `error`.
	 */
	status: FunctionRunStatus;
	/** What a failed or rejected run's exception means, when the API reports it. */
	error?: FunctionRunError;
}
```

## FunctionRunUpdateRequest

```typescript
export type FunctionRunUpdateRequest = Omit<ApiFunctionRunUpdateRequest, 'payloads' | 'result_preview'>;
```

## FunctionScheduleOptions

```typescript
export interface FunctionScheduleOptions {
	/** Cron expression of the schedule. */
	cron: FunctionScheduleCreateRequest['cron'];
	/** Variables passed to every scheduled run. */
	variables?: FunctionScheduleCreateRequest['variables'];
}
```

## FunctionUpdateOptions

```typescript
export interface FunctionUpdateOptions {
	/** Path to the new python code. Must end with `.py`. */
	path?: string;
	/** Only update this version. Defaults to creating a new version. */
	version?: string;
	/** Whether to restrict the function code. Defaults to true, like Python. */
	restricted?: boolean;
}
```

## FunctionUrlOptions

```typescript
export interface FunctionUrlOptions extends FunctionGetOptions {
	/** Overrides the decryption key passed to the constructor. */
	decryption_key?: string;
}
```

## FunctionWithLinkResponse

```typescript
export type FunctionWithLinkResponse = {
    /**
     * Url
     *
     * URL to download file from
     */
    url: string;
    /**
     * Default Runtime
     */
    default_runtime?: 'standard' | 'extended';
    /**
     * Sdk Generation
     */
    sdk_generation?: 'v19' | 'v110' | 'node110';
    /**
     * Upload Sdk Version
     */
    upload_sdk_version?: string | null;
    /**
     * Function Id
     *
     * The ID of the function
     */
    function_id: string;
    /**
     * Variables
     *
     * The variables to run the function with
     */
    variables?: Array<ParameterInfo> | null;
    /**
     * Created At
     *
     * The creation time of the function
     */
    created_at: string;
    /**
     * Updated At
     *
     * The last update time of the function
     */
    updated_at: string;
    /**
     * Latest Version
     *
     * The version of the function
     */
    latest_version: string;
    /**
     * Versions
     *
     * The versions of the function
     */
    versions: Array<string>;
    /**
     * Status
     *
     * The status of the function
     */
    status: string;
    /**
     * Name
     *
     * The name of the function
     */
    name?: string | null;
    /**
     * Description
     *
     * The description of the function
     */
    description?: string | null;
    /**
     * Slug
     *
     * The function's short name, unique across all functions: it runs at https://functions.notte.cc/<slug>. Assigned at creation and renamable. Null for a function that has none.
     */
    slug?: string | null;
    /**
     * Shared
     *
     * Whether the function is public and can beshared with other users
     */
    shared?: boolean;
    /**
     * Reference Workflow Id
     *
     * Deprecated: use reference_function_id. Removed on 2026-12-28.
     *
     * @deprecated
     */
    reference_workflow_id?: string | null;
    /**
     * Deletion Protected
     *
     * Whether the function is protected from deletion. It must be turned off before a delete.
     */
    deletion_protected?: boolean;
    /**
     * Expected Errors
     *
     * Exception class names whose runs end rejected (an expected error) instead of failed.
     */
    expected_errors?: Array<string>;
    /**
     * Published
     */
    published?: boolean;
    /**
     * Required Secrets
     */
    required_secrets?: Array<string>;
    /**
     * Source
     *
     * Where the function was created from, stamped at creation. Read-only.
     */
    source?: string | null;
    /**
     * Self Healing
     *
     * Whether the build is finished and the function may be healed automatically. Can only be enabled on a function that has a thread for self-heal to resume.
     */
    self_healing?: boolean;
    /**
     * Domain
     *
     * The site this function drives, used to group endpoints in the console. Null when the function never named a site.
     */
    domain?: string | null;
    /**
     * Instructions
     *
     * Builder's operating notes: typical run duration, known failure modes, which parameters matter.
     */
    instructions?: string | null;
    /**
     * Response Format
     *
     * JSON Schema of the value run() returns, or null when the author never documented one.
     */
    response_format?: {
        [key: string]: unknown;
    } | null;
    /**
     * Schedule Cron
     *
     * Cron expression the function runs on, or null if it is not scheduled.
     */
    schedule_cron?: string | null;
    /**
     * Schedule Variables
     *
     * Variables passed to each scheduled run, or null if it is not scheduled.
     */
    schedule_variables?: {
        [key: string]: unknown;
    } | null;
    /**
     * Schedule State
     *
     * 'enabled' while the schedule fires, 'paused' once the backend disabled it after a deterministic failure (exhausted credit, or an inactive function), null when there is no schedule.
     */
    schedule_state?: 'enabled' | 'paused' | null;
    /**
     * Version Origins
     *
     * Where each version in `versions` came from, in the same order. Owner reads only: null for a published function read by someone else and on a run's code fetch (`function_run_id`).
     */
    version_origins?: Array<FunctionVersionOriginInfo> | null;
    /**
     * Workflow Id
     *
     * Deprecated: use function_id. Removed on 2026-12-28.
     *
     * @deprecated
     */
    readonly workflow_id: string;
    /**
     * Reference Function Id
     *
     * The ID of the function this one was copied from, such as a fork's source, or null
     */
    readonly reference_function_id: string | null;
};
```

## GeneratedScrollDownAction

```typescript
type GeneratedScrollDownAction = {
    /**
     * Type
     */
    type?: 'scroll_down';
    /**
     * Category
     */
    category?: string;
    /**
     * Description
     */
    description?: string;
    /**
     * Amount
     */
    amount?: number | null;
    /**
     * Selector
     *
     * Optional selector for the scroll container, including iframe paths.
     */
    selector?: string | null;
};
```

## GeneratedScrollUpAction

```typescript
type GeneratedScrollUpAction = {
    /**
     * Type
     */
    type?: 'scroll_up';
    /**
     * Category
     */
    category?: string;
    /**
     * Description
     */
    description?: string;
    /**
     * Amount
     */
    amount?: number | null;
    /**
     * Selector
     *
     * Optional selector for the scroll container, including iframe paths.
     */
    selector?: string | null;
};
```

## GetFunctionRunResponse

```typescript
export type GetFunctionRunResponse = Omit<ApiGetFunctionRunResponse, 'payloads' | 'payload_urls'>;
```

## GlobalScrapeOptions

```typescript
export type GlobalScrapeOptions<T = unknown> = Omit<GlobalScrapeRequest, 'url' | 'response_format' | 'wait_for_authentication' | 'only_images'> & ScrapeOptions<T> & {
  /** Whether to wait for Managed Auth before the scrape request completes. Defaults to true. Authentication failure or timeout can fail the scrape request. */
  wait_for_authentication?: boolean;
};
```

## GoBackAction

```typescript
export type GoBackAction = {
    /**
     * Type
     */
    type?: 'go_back';
    /**
     * Category
     */
    category?: string;
    /**
     * Description
     */
    description?: string;
};
```

### Fields

- **`type`** (`"go_back" | undefined`)
- **`category`** (`string | undefined`)
- **`description`** (`string | undefined`)

## GoForwardAction

```typescript
export type GoForwardAction = {
    /**
     * Type
     */
    type?: 'go_forward';
    /**
     * Category
     */
    category?: string;
    /**
     * Description
     */
    description?: string;
};
```

### Fields

- **`type`** (`"go_forward" | undefined`)
- **`category`** (`string | undefined`)
- **`description`** (`string | undefined`)

## GotoAction

```typescript
export type GotoAction = {
    /**
     * Type
     */
    type?: 'goto';
    /**
     * Category
     */
    category?: string;
    /**
     * Description
     */
    description?: string;
    /**
     * Url
     */
    url: string;
    /**
     * Wait Until
     */
    wait_until?: 'commit' | 'domcontentloaded' | 'load' | 'networkidle' | null;
};
```

### Fields

- **`type`** (`"goto" | undefined`)
- **`category`** (`string | undefined`)
- **`description`** (`string | undefined`)
- **`url`** (`string`, required)
- **`wait_until`** (`"commit" | "domcontentloaded" | "load" | "networkidle" | null | undefined`)

## GotoNewTabAction

```typescript
export type GotoNewTabAction = {
    /**
     * Type
     */
    type?: 'goto_new_tab';
    /**
     * Category
     */
    category?: string;
    /**
     * Description
     */
    description?: string;
    /**
     * Url
     */
    url: string;
};
```

### Fields

- **`type`** (`"goto_new_tab" | undefined`)
- **`category`** (`string | undefined`)
- **`description`** (`string | undefined`)
- **`url`** (`string`, required)

## MessageReadOptions

```typescript
export type MessageReadOptions = NonNullable<PersonaEmailsListData['query']>;
```

## MouseClickAction

```typescript
export type MouseClickAction = {
    /**
     * Type
     */
    type?: 'mouse_click';
    /**
     * Category
     */
    category?: string;
    /**
     * Description
     */
    description?: string;
    /**
     * X
     *
     * Horizontal coordinate in CSS pixels from the top-left corner of the viewport, as in a screenshot at device scale 1
     */
    x: number;
    /**
     * Y
     *
     * Vertical coordinate in CSS pixels from the top-left corner of the viewport, as in a screenshot at device scale 1
     */
    y: number;
    /**
     * Button
     */
    button?: 'left' | 'right' | 'middle';
    /**
     * Click Count
     *
     * 1 for a click, 2 for a double click
     */
    click_count?: number;
};
```

### Fields

- **`type`** (`"mouse_click" | undefined`)
- **`category`** (`string | undefined`)
- **`description`** (`string | undefined`)
- **`x`** (`number`, required): Horizontal coordinate in CSS pixels from the top-left corner of the viewport, as in a screenshot at device scale 1
- **`y`** (`number`, required): Vertical coordinate in CSS pixels from the top-left corner of the viewport, as in a screenshot at device scale 1
- **`button`** (`"left" | "right" | "middle" | undefined`)
- **`click_count`** (`number | undefined`): 1 for a click, 2 for a double click

## MouseDragAction

```typescript
export type MouseDragAction = {
    /**
     * Type
     */
    type?: 'mouse_drag';
    /**
     * Category
     */
    category?: string;
    /**
     * Description
     */
    description?: string;
    /**
     * From X
     *
     * Horizontal start coordinate in CSS pixels from the top-left corner of the viewport, as in a screenshot at device scale 1
     */
    from_x: number;
    /**
     * From Y
     *
     * Vertical start coordinate in CSS pixels from the top-left corner of the viewport, as in a screenshot at device scale 1
     */
    from_y: number;
    /**
     * To X
     *
     * Horizontal end coordinate in CSS pixels from the top-left corner of the viewport, as in a screenshot at device scale 1
     */
    to_x: number;
    /**
     * To Y
     *
     * Vertical end coordinate in CSS pixels from the top-left corner of the viewport, as in a screenshot at device scale 1
     */
    to_y: number;
    /**
     * Steps
     *
     * Number of intermediate pointer moves: more steps make a smoother, slower gesture
     */
    steps?: number;
    /**
     * Button
     */
    button?: 'left' | 'right' | 'middle';
    /**
     * Hold Ms
     *
     * Time to hold the button down before moving, in milliseconds
     */
    hold_ms?: number;
};
```

### Fields

- **`type`** (`"mouse_drag" | undefined`)
- **`category`** (`string | undefined`)
- **`description`** (`string | undefined`)
- **`from_x`** (`number`, required): Horizontal start coordinate in CSS pixels from the top-left corner of the viewport, as in a screenshot at device scale 1
- **`from_y`** (`number`, required): Vertical start coordinate in CSS pixels from the top-left corner of the viewport, as in a screenshot at device scale 1
- **`to_x`** (`number`, required): Horizontal end coordinate in CSS pixels from the top-left corner of the viewport, as in a screenshot at device scale 1
- **`to_y`** (`number`, required): Vertical end coordinate in CSS pixels from the top-left corner of the viewport, as in a screenshot at device scale 1
- **`steps`** (`number | undefined`): Number of intermediate pointer moves: more steps make a smoother, slower gesture
- **`button`** (`"left" | "right" | "middle" | undefined`)
- **`hold_ms`** (`number | undefined`): Time to hold the button down before moving, in milliseconds

## MouseMoveAction

```typescript
export type MouseMoveAction = {
    /**
     * Type
     */
    type?: 'mouse_move';
    /**
     * Category
     */
    category?: string;
    /**
     * Description
     */
    description?: string;
    /**
     * X
     *
     * Horizontal coordinate in CSS pixels from the top-left corner of the viewport, as in a screenshot at device scale 1
     */
    x: number;
    /**
     * Y
     *
     * Vertical coordinate in CSS pixels from the top-left corner of the viewport, as in a screenshot at device scale 1
     */
    y: number;
    /**
     * From X
     *
     * Start of the sweep (horizontal); omit to move from the current pointer position
     */
    from_x?: number | null;
    /**
     * From Y
     *
     * Start of the sweep (vertical); omit to move from the current pointer position
     */
    from_y?: number | null;
    /**
     * Steps
     *
     * Number of intermediate pointer moves: more steps make a smoother, slower gesture
     */
    steps?: number;
};
```

### Fields

- **`type`** (`"mouse_move" | undefined`)
- **`category`** (`string | undefined`)
- **`description`** (`string | undefined`)
- **`x`** (`number`, required): Horizontal coordinate in CSS pixels from the top-left corner of the viewport, as in a screenshot at device scale 1
- **`y`** (`number`, required): Vertical coordinate in CSS pixels from the top-left corner of the viewport, as in a screenshot at device scale 1
- **`from_x`** (`number | null | undefined`): Start of the sweep (horizontal); omit to move from the current pointer position
- **`from_y`** (`number | null | undefined`): Start of the sweep (vertical); omit to move from the current pointer position
- **`steps`** (`number | undefined`): Number of intermediate pointer moves: more steps make a smoother, slower gesture

## NodeSelectors

```typescript
export type NodeSelectors = {
    /**
     * Css Selector
     */
    css_selector: string;
    /**
     * Xpath Selector
     */
    xpath_selector: string;
    /**
     * In Iframe
     */
    in_iframe: boolean;
    /**
     * In Shadow Root
     */
    in_shadow_root: boolean;
    /**
     * Notte Selector
     */
    notte_selector?: string | null;
    /**
     * Iframe Parent Css Selectors
     */
    iframe_parent_css_selectors: Array<string>;
    /**
     * Playwright Selector
     */
    playwright_selector?: string | null;
    /**
     * Python Selector
     */
    python_selector?: string | null;
};
```

## NotteClientConfig

```typescript
export interface NotteClientConfig {
  /** API base URL. Defaults to `NOTTE_API_URL` or `https://api.notte.cc`. */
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
```

## Observation

```typescript
export type Observation = {
    /**
     * Started At
     */
    started_at: string;
    /**
     * Ended At
     */
    ended_at: string;
    /**
     * Metadata of the current page, i.e url, page title, snapshot timestamp.
     */
    metadata: SnapshotMetadata;
    /**
     * Base64 encoded screenshot of the current page
     */
    screenshot: Screenshot;
    /**
     * Available actions in the current state
     */
    space: ActionSpace;
    /**
     * Element States
     *
     * Live state of the interactive elements that have one (current value, checked state, select options, aria state), by action id. Not rendered into the action descriptions.
     */
    element_states?: {
        [key: string]: ElementState;
    } | null;
    /**
     * Fingerprint
     *
     * Hash of the page URL and of the id, label and live state of every interactive element: it changes when the page offers other actions or a field value changes.
     */
    fingerprint?: string | null;
};
```

## ObserveRequest

```typescript
export type ObserveRequest = {
    /**
     * Min Nb Actions
     *
     * The minimum number of actions to list before stopping. If not provided, the listing will continue until the maximum number of actions is reached.
     */
    min_nb_actions?: number | null;
    /**
     * Max Nb Actions
     *
     * The maximum number of actions to list after which the listing will stop. Used when min_nb_actions is not provided.
     */
    max_nb_actions?: number;
    /**
     * Instructions
     *
     * Deprecated: removed on December 1, 2026. Additional instructions to use for the observation. Instead, use session.act() on a local session of the Python SDK, which picks the action and runs it, or call observe() without instructions and pick from the returned actions. See https://docs.notte.cc/features/sessions/observe-migration
     *
     * @deprecated
     */
    instructions?: string | null;
    /**
     * Perception Type
     *
     * Whether to run with fast or deep perception. `deep` is deprecated and removed on December 1, 2026; use `fast` (the default). See https://docs.notte.cc/features/sessions/observe-migration
     */
    perception_type?: 'fast' | 'deep' | null;
};
```

## PageFetchOptions

```typescript
export interface PageFetchOptions {
  /** HTTP method. Defaults to `GET`. */
  method?: string;
  /** Request headers. */
  headers?: Record<string, string>;
  /** Query parameters appended to the URL (before any fragment). Arrays repeat the key. */
  params?: Record<string, unknown>;
  /** JSON body, sent with `Content-Type: application/json` unless a content type is given. */
  json?: unknown;
  /** Form body (`Record`, sent url-encoded) or a raw string body sent verbatim. */
  data?: FetchData;
  /** Abort the request after this many milliseconds. Must be positive. */
  timeoutMs?: number;
  /**
   * Allow `http:` URLs and follow redirects. Off by default because the request
   * carries the page's cookies: an `https:` request redirected to `http:` would
   * send them in cleartext before the response can be inspected, so by default
   * redirects are not followed and a redirected response throws.
   */
  allowInsecure?: boolean;
  /**
   * Browser `fetch` redirect mode. Defaults to `manual` (a redirect throws)
   * unless `allowInsecure` is set, in which case redirects are followed like
   * the Python SDK does.
   */
  redirect?: 'follow' | 'manual' | 'error';
}
```

## PaginatedResponseFunctionRunListItemResponse

```typescript
export type PaginatedResponseFunctionRunListItemResponse = {
    /**
     * Items
     */
    items: Array<FunctionRunListItemResponse>;
    /**
     * Page
     */
    page: number;
    /**
     * Page Size
     */
    page_size: number;
    /**
     * Has Next
     */
    has_next: boolean;
    /**
     * Has Previous
     */
    readonly has_previous: boolean;
};
```

## PaginatedResponseUsageLog

```typescript
export type PaginatedResponseUsageLog = {
    /**
     * Items
     */
    items: Array<UsageLog>;
    /**
     * Page
     */
    page: number;
    /**
     * Page Size
     */
    page_size: number;
    /**
     * Has Next
     */
    has_next: boolean;
    /**
     * Has Previous
     */
    readonly has_previous: boolean;
};
```

## PerceptionType

```typescript
export type PerceptionType = NonNullable<ObserveRequest['perception_type']>;
```

## PersonaConstructor

```typescript
export type PersonaConstructor = PersonaConstructorWithId | PersonaConstructorCreate;
```

## PressKeyAction

```typescript
export type PressKeyAction = {
    /**
     * Type
     */
    type?: 'press_key';
    /**
     * Category
     */
    category?: string;
    /**
     * Description
     */
    description?: string;
    /**
     * Key
     */
    key: string;
};
```

### Fields

- **`type`** (`"press_key" | undefined`)
- **`category`** (`string | undefined`)
- **`description`** (`string | undefined`)
- **`key`** (`string`, required)

## ProfileResponse

```typescript
export type ProfileResponse = {
    /**
     * Profile Id
     *
     * Profile ID (format: `notte-profile-{16 hex chars}`)
     */
    profile_id: string;
    /**
     * Name
     *
     * Profile name
     */
    name: string | null;
    /**
     * Created At
     *
     * Profile creation timestamp
     */
    created_at: string;
    /**
     * Updated At
     *
     * Profile last update timestamp
     */
    updated_at: string;
    /**
     * Persisted Domains
     */
    persisted_domains?: Array<string>;
    /**
     * The session settings saved on the profile, which a session started with it applies by default, or null when none are saved.
     */
    session_config?: ProfileSessionConfig | null;
};
```

## ReloadAction

```typescript
export type ReloadAction = {
    /**
     * Type
     */
    type?: 'reload';
    /**
     * Category
     */
    category?: string;
    /**
     * Description
     */
    description?: string;
};
```

### Fields

- **`type`** (`"reload" | undefined`)
- **`category`** (`string | undefined`)
- **`description`** (`string | undefined`)

## ReplayOptions

```typescript
export interface ReplayOptions {
  /** Poll until the replay is ready instead of failing on 404. Defaults to true. */
  wait?: boolean;
  /** Maximum time to wait for the replay, in milliseconds. Defaults to 240 000. */
  timeoutMs?: number;
  /** Delay between polling attempts, in milliseconds. Defaults to 5 000. */
  pollIntervalMs?: number;
}
```

## ReplayResponse

```typescript
export type ReplayResponse = {
    /**
     * Playlist Content
     */
    playlist_content?: string | null;
    /**
     * Mp4 Url
     */
    mp4_url?: string | null;
    /**
     * Expires At
     */
    expires_at: string;
    /**
     * Mouse Manifest Url
     */
    mouse_manifest_url?: string | null;
    /**
     * Mouse Chunk Urls
     */
    mouse_chunk_urls?: Array<string> | null;
    /**
     * Mouse Next Offset
     */
    mouse_next_offset?: number | null;
    /**
     * Video Start Ms
     */
    video_start_ms?: number | null;
    /**
     * Video Duration Ms
     */
    video_duration_ms?: number | null;
};
```

## SaveProfileOptions

```typescript
export interface SaveProfileOptions {
  /** Existing profile to overwrite with the session's current browser state. */
  profile_id?: string;
  /** Create a new profile with this name and save into it. */
  name?: string;
}
```

## ScheduleDeleteResponse

```typescript
export type ScheduleDeleteResponse = {
    /**
     * Status
     */
    status: string;
};
```

## ScheduleResponse

```typescript
export type ScheduleResponse = {
    /**
     * Status
     */
    status: string;
};
```

## ScrapeAction

```typescript
export type ScrapeAction = {
    /**
     * Type
     */
    type?: 'scrape';
    /**
     * Category
     */
    category?: string;
    /**
     * Description
     */
    description?: string;
    /**
     * Instructions
     */
    instructions?: string | null;
    /**
     * Only Main Content
     *
     * Whether to only scrape the main content of the page. If True, navbars, footers, etc. are excluded.
     */
    only_main_content?: boolean;
    /**
     * Selector
     *
     * Playwright selector to scope the scrape to. Only content inside this selector will be scraped.
     */
    selector?: string | null;
    /**
     * Scrape Links
     *
     * Whether to scrape links from the page. Links are scraped by default.
     */
    scrape_links?: boolean;
    /**
     * Scrape Images
     *
     * Whether to scrape images from the page.
     */
    scrape_images?: boolean;
    /**
     * Ignored Tags
     *
     * HTML tags to ignore from the page.
     */
    ignored_tags?: Array<string> | null;
    /**
     * Response Format
     *
     * JSON schema dict for structured output. Agent can provide a schema to extract structured data.
     */
    response_format?: {
        [key: string]: unknown;
    } | null;
};
```

### Fields

- **`type`** (`"scrape" | undefined`)
- **`category`** (`string | undefined`)
- **`description`** (`string | undefined`)
- **`instructions`** (`string | null | undefined`)
- **`only_main_content`** (`boolean | undefined`): Whether to only scrape the main content of the page. If True, navbars, footers, etc. are excluded.
- **`selector`** (`string | null | undefined`): Playwright selector to scope the scrape to. Only content inside this selector will be scraped.
- **`scrape_links`** (`boolean | undefined`): Whether to scrape links from the page. Links are scraped by default.
- **`scrape_images`** (`boolean | undefined`): Whether to scrape images from the page.
- **`ignored_tags`** (`string[] | null | undefined`): HTML tags to ignore from the page.
- **`response_format`** (`\{ [key: string]: unknown; \} | null | undefined`): JSON schema dict for structured output. Agent can provide a schema to extract structured data.

## ScrapeResult

```typescript
export type ScrapeResult<T> = string | T | StructuredData<T>;
```

## ScrollDownAction

Scroll down on the page or in a selected container.

```typescript
export type ScrollDownAction = GeneratedScrollDownAction & {
  /** Optional selector for the scroll container, including iframe paths. */
  selector?: string | null;
};
```

### Fields

- **`type`** (`"scroll_down" | undefined`)
- **`category`** (`string | undefined`)
- **`description`** (`string | undefined`)
- **`amount`** (`number | null | undefined`)
- **`selector`** (`string | null | undefined`): Optional selector for the scroll container, including iframe paths. Optional selector for the scroll container, including iframe paths.

### Related types

* [GeneratedScrollDownAction](/docs/reference/typescript/types#generatedscrolldownaction)

## ScrollUpAction

Scroll up on the page or in a selected container.

```typescript
export type ScrollUpAction = GeneratedScrollUpAction & {
  /** Optional selector for the scroll container, including iframe paths. */
  selector?: string | null;
};
```

### Fields

- **`type`** (`"scroll_up" | undefined`)
- **`category`** (`string | undefined`)
- **`description`** (`string | undefined`)
- **`amount`** (`number | null | undefined`)
- **`selector`** (`string | null | undefined`): Optional selector for the scroll container, including iframe paths. Optional selector for the scroll container, including iframe paths.

### Related types

* [GeneratedScrollUpAction](/docs/reference/typescript/types#generatedscrollupaction)

## SearchOptions

```typescript
export type SearchOptions = Omit<SearchRequest, 'q'>;
```

## SearchResponse

```typescript
export type SearchResponse = SearchResultsResponse | SearchSourcedAnswerResponse | SearchStructuredResponse;
```

## SearchResultsResponse

```typescript
export interface SearchResultsResponse {
  results: SearchResultItem[];
  [key: string]: unknown;
}
```

## SearchSourcedAnswerResponse

```typescript
export interface SearchSourcedAnswerResponse {
  answer: string;
  sources: SearchSource[];
  [key: string]: unknown;
}
```

## SearchStructuredResponse

```typescript
export type SearchStructuredResponse = Record<string, unknown>;
```

## SecretListOptions

```typescript
export type SecretListOptions = NonNullable<ListSecretsData['query']>;
```

## SecretMetadata

```typescript
export type SecretMetadata = {
    /**
     * Id
     */
    id: string;
    namespace: SecretNamespace;
    /**
     * Name
     */
    name: string;
    /**
     * Key Hint
     */
    key_hint: string;
    /**
     * Created At
     */
    created_at: string;
    /**
     * Last Used At
     */
    last_used_at?: string | null;
};
```

## SecretNamespace

```typescript
export type SecretNamespace = 'llm_provider' | 'function_env' | 'tailscale';
```

## SecretStoreOptions

```typescript
export type SecretStoreOptions = SecretStoreRequest;
```

## SecretValueResponse

```typescript
export type SecretValueResponse = {
    /**
     * Value
     */
    value: string;
};
```

## SelectDropdownOptionActionOutput

```typescript
export type SelectDropdownOptionActionOutput = {
    /**
     * Type
     */
    type?: 'select_dropdown_option';
    /**
     * Category
     */
    category?: string;
    /**
     * Description
     */
    description?: string;
    /**
     * Id
     */
    id?: string;
    /**
     * Selector
     */
    selector?: string | NodeSelectors | null;
    /**
     * Press Enter
     */
    press_enter?: boolean | null;
    /**
     * Text Label
     */
    text_label?: string | null;
    /**
     * Accessible Name
     */
    accessible_name?: string | null;
    /**
     * Timeout
     *
     * Action timeout in milliseconds
     */
    timeout?: number;
    /**
     * Value
     */
    value: string;
};
```

### Fields
- **`type`** (`"select_dropdown_option" | undefined`)
- **`category`** (`string | undefined`)
- **`description`** (`string | undefined`)
- **`id`** (`string | undefined`)
- **`selector`** (`string | NodeSelectors | null | undefined`)
- **`press_enter`** (`boolean | null | undefined`)
- **`text_label`** (`string | null | undefined`)
- **`accessible_name`** (`string | null | undefined`)
- **`timeout`** (`number | undefined`) — Action timeout in milliseconds
- **`value`** (`string`, required)

### Related types

- `NodeSelectors`

## SessionCloseReason

```typescript
export type SessionCloseReason = 'manual' | 'error';
```

## SessionDebugResponse

```typescript
export type SessionDebugResponse = {
    /**
     * Debug Url
     */
    debug_url: string;
    ws: WebSocketUrls;
    /**
     * Tabs
     */
    tabs: Array<TabSessionDebugResponse>;
};
```

## SessionFile

```typescript
export type SessionFile = {
    /**
     * Id
     */
    id: string;
    /**
     * Session Id
     */
    session_id: string;
    /**
     * Filename
     */
    filename: string;
    /**
     * Mime Type
     */
    mime_type: string;
    /**
     * Size
     */
    size: number;
    /**
     * Checksum
     */
    checksum: string;
    /**
     * Created At
     */
    created_at: string;
    /**
     * Expires At
     */
    expires_at: string;
    source: FileSource;
    /**
     * Browser Download Id
     *
     * The browser's id for the download this file came from: Chrome's download guid, which a CDP client reads from `Browser.downloadWillBegin`. Null for files that did not come from a browser download.
     */
    browser_download_id?: string | null;
};
```

## SessionFilesPage

```typescript
export type SessionFilesPage = {
    /**
     * Files
     */
    files: Array<SessionFile>;
    /**
     * Total
     */
    total: number;
    /**
     * Limit
     */
    limit: number;
    /**
     * Offset
     */
    offset: number;
};
```

## SessionOptions

```typescript
export interface SessionOptions extends Omit<ApiSessionStartRequest, 'cdp_url'> {
  /** Wait in the SDK for managed authentication on start(). Defaults to true; use() always waits. */
  wait_for_authentication?: boolean;
  /** Additional server-side login attempts, from 0 to 2. Only sent with auth_ids. */
  auth_retry?: number;
  /**
   * @deprecated Remote sessions always use the supported browser launch mode.
   * Retained as a boolean so existing typed configuration still compiles.
   * `true` is discarded; `false` raises a migration error when starting.
   */
  headless?: boolean;
  /**
   * Open the live viewer in the local default browser after the session starts.
   * This is a local SDK option and is not sent to the API.
   */
  open_viewer?: boolean;
  /**
   * Default for `execute()`: throw `ActionExecutionError` when an action fails.
   * The counterpart of `raise_on_failure` on `RemoteSession`. Defaults to true.
   */
  raiseOnFailure?: boolean;
  /**
   * Default perception type for `observe()`. Defaults to `fast`. `'deep'` is
   * deprecated and removed on December 1, 2026; use `'fast'`.
   */
  perception_type?: PerceptionType;
  /**
   * JSON cookie file: loaded into the session on `start()` when it exists and
   * appended with the session cookies on `stop()`.
   */
  cookie_file?: string;
  /** File storage to attach to the session for uploads and downloads. */
  storage?: RemoteFileStorage;
}
```

## SessionScrapeOptions

```typescript
export type SessionScrapeOptions<T = unknown> = Omit<ScrapeRequest, 'response_format' | 'only_images'> & ScrapeOptions<T>;
```

## SessionScriptOptions

```typescript
export interface SessionScriptOptions {
  /** Return a standalone workflow script rather than only the relevant steps. Defaults to true. */
  as_workflow?: boolean;
  /** Infer a `response_format` schema for scrape calls that have instructions but no schema. */
  infer_response_format?: boolean;
}
```

## SessionStartOptions

```typescript
export interface SessionStartOptions extends AuthWaitOptions {
  /** Override the session default; false returns while authentication continues. */
  wait_for_authentication?: boolean;
}
```

## SessionStep

```typescript
export type SessionStep = NonNullable<SessionResponse['steps']>[number];
```

## SessionStepsIterOptions

```typescript
export interface SessionStepsIterOptions {
  /** Maximum number of steps per page; the API's default when omitted. */
  limit?: number;
}
```

## SessionStepsOptions

```typescript
export interface SessionStepsOptions {
  /**
   * Opaque cursor from a previous page's `next_cursor`. Omit it for the first page.
   * A `NotteAPIError` with status 400 means it is no longer valid: restart from the first page.
   */
  cursor?: string;
  /** Maximum number of steps in the page; the API's default when omitted. */
  limit?: number;
}
```

## SessionStepsResponse

```typescript
export interface SessionStepsResponse {
  /** Steps of the session, in order. */
  steps: SessionStep[];
  /** Cursor of the next page, passed back as is; `null` on the last page. */
  next_cursor: string | null;
}
```

## SmsReadAction

```typescript
export type SmsReadAction = {
    /**
     * Type
     */
    type?: 'sms_read';
    /**
     * Category
     */
    category?: string;
    /**
     * Description
     */
    description?: string;
    /**
     * Limit
     *
     * Max number of sms to return
     */
    limit?: number;
    /**
     * Timedelta
     *
     * Return only sms that are not older than `timedelta`
     */
    timedelta?: string | null;
    /**
     * Only Unread
     *
     * Return only previously unread sms
     */
    only_unread?: boolean;
};
```

### Fields

- **`type`** (`"sms_read" | undefined`)
- **`category`** (`string | undefined`)
- **`description`** (`string | undefined`)
- **`limit`** (`number | undefined`): Max number of sms to return
- **`timedelta`** (`string | null | undefined`): Return only sms that are not older than `timedelta`
- **`only_unread`** (`boolean | undefined`): Return only previously unread sms

## SmsResponse

```typescript
export type SmsResponse = {
    /**
     * Body
     *
     * SMS message body
     */
    body: string;
    /**
     * Sms Id
     *
     * SMS UUID
     */
    sms_id: string;
    /**
     * Created At
     *
     * Creation date
     */
    created_at: string;
    /**
     * Sender
     *
     * SMS sender phone number
     */
    sender: string | null;
    /**
     * Read
     *
     * Whether the message was read before this request
     */
    read: boolean;
};
```

## StructuredData

```typescript
export interface StructuredData<T> {
  success: boolean;
  error?: string | null;
  data?: T | null;
}
```

## SwitchTabAction

```typescript
export type SwitchTabAction = {
    /**
     * Type
     */
    type?: 'switch_tab';
    /**
     * Category
     */
    category?: string;
    /**
     * Description
     */
    description?: string;
    /**
     * Tab Index
     */
    tab_index: number;
};
```

### Fields

- **`type`** (`"switch_tab" | undefined`)
- **`category`** (`string | undefined`)
- **`description`** (`string | undefined`)
- **`tab_index`** (`number`, required)

## TabSessionDebugResponse

```typescript
export type TabSessionDebugResponse = {
    metadata: TabsData;
    /**
     * Debug Url
     */
    debug_url: string;
    /**
     * Ws Url
     */
    ws_url: string;
};
```

## UpdateFunctionRunResponse

```typescript
export type UpdateFunctionRunResponse = {
    /**
     * Function Id
     *
     * The ID of the function
     */
    function_id: string;
    /**
     * Function Run Id
     *
     * The ID of the function run
     */
    function_run_id: string;
    /**
     * Updated At
     */
    updated_at: string;
    /**
     * Status
     */
    status?: 'updated' | 'stopped';
    error?: FunctionRunError | null;
    /**
     * Workflow Id
     *
     * Deprecated: use function_id. Removed on 2026-12-28.
     *
     * @deprecated
     */
    readonly workflow_id: string;
    /**
     * Workflow Run Id
     *
     * Deprecated: use function_run_id. Removed on 2026-12-28.
     *
     * @deprecated
     */
    readonly workflow_run_id: string;
};
```

## UploadableFile

```typescript
export type UploadableFile = string | Blob | Uint8Array;
```

## UploadFileActionOutput

```typescript
export type UploadFileActionOutput = {
    /**
     * Type
     */
    type?: 'upload_file';
    /**
     * Category
     */
    category?: string;
    /**
     * Description
     */
    description?: string;
    /**
     * Id
     */
    id?: string;
    /**
     * Selector
     */
    selector?: string | NodeSelectors | null;
    /**
     * Press Enter
     */
    press_enter?: boolean | null;
    /**
     * Text Label
     */
    text_label?: string | null;
    /**
     * Accessible Name
     */
    accessible_name?: string | null;
    /**
     * Timeout
     *
     * Action timeout in milliseconds
     */
    timeout?: number;
    /**
     * File Path
     */
    file_path: string;
};
```

### Fields
- **`type`** (`"upload_file" | undefined`)
- **`category`** (`string | undefined`)
- **`description`** (`string | undefined`)
- **`id`** (`string | undefined`)
- **`selector`** (`string | NodeSelectors | null | undefined`)
- **`press_enter`** (`boolean | null | undefined`)
- **`text_label`** (`string | null | undefined`)
- **`accessible_name`** (`string | null | undefined`)
- **`timeout`** (`number | undefined`) — Action timeout in milliseconds
- **`file_path`** (`string`, required)

### Related types

- `NodeSelectors`

## UsageLogsOptions

```typescript
export type UsageLogsOptions = NonNullable<GetUsageLogsData['query']>;
```

## UsageOptions

```typescript
export type UsageOptions = NonNullable<GetUsageData['query']>;
```

## UsageResponse

```typescript
export type UsageResponse = {
    /**
     * Plan Type
     */
    plan_type: SubscriptionType | string;
    /**
     * Period
     */
    period: string;
    /**
     * Session Count
     */
    session_count: number;
    /**
     * Function Count
     */
    function_count: number;
    /**
     * Browser Usage Cost
     */
    browser_usage_cost: number;
    /**
     * Proxy Usage Cost
     */
    proxy_usage_cost: number;
    /**
     * Llm Usage Cost
     */
    llm_usage_cost: number;
    /**
     * Function Usage Cost
     */
    function_usage_cost: number;
    /**
     * Total Cost
     */
    total_cost: number;
    /**
     * Subscription Limit Amount
     */
    subscription_limit_amount: number;
    /**
     * Topup Limit Amount
     */
    topup_limit_amount: number;
    /**
     * Subscription Balance Amount
     */
    subscription_balance_amount: number;
    /**
     * Topup Balance Amount
     */
    topup_balance_amount: number;
    /**
     * Balance Amount
     */
    balance_amount: number;
    /**
     * Is Usage Limit Exceeded
     */
    is_usage_limit_exceeded: boolean;
};
```

## VaultConstructor

```typescript
export type VaultConstructor = VaultConstructorWithId | VaultConstructorCreate;
```

## WaitActionOutput

Browser wait-action fields returned in execution responses.

```typescript
export type WaitActionOutput = {
    /**
     * Type
     */
    type?: 'wait';
    /**
     * Category
     */
    category?: string;
    /**
     * Description
     */
    description?: string;
    /**
     * Time Ms
     *
     * The amount of time to wait in milliseconds (max 30 seconds)
     */
    time_ms: number;
};
```

### Fields

- **`type`** (`"wait" | undefined`)
- **`category`** (`string | undefined`)
- **`description`** (`string | undefined`)
- **`time_ms`** (`number`, required): The amount of time to wait in milliseconds (max 30 seconds)

## ZodLikeSchema

```typescript
export interface ZodLikeSchema<T> {
  parse(data: unknown): T;
}
```
