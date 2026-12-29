import { readFile, writeFile } from 'node:fs/promises';
import { basename } from 'node:path';
import { NotteClient, TIMEOUT_HEADER } from '@/client';
import { Encryption } from '@/encryption';
import { offloadRunPayloads, resolveRunPayloads } from '@/run-payloads';
import { fetchPresigned } from '@/presigned';
import { FailedToRunCloudFunctionError, FunctionRunRejectedError, InvalidRequestError, NotteAPIError, NotteError, NotteTimeoutError } from '@/errors';
import type {
	DeleteFunctionResponse,
	FunctionMetadataUpdateRequest,
	FunctionResponse,
	FunctionRunUpdateRequest as ApiFunctionRunUpdateRequest,
	FunctionRollbackRequest,
	FunctionRunError,
	FunctionScheduleCreateRequest,
	FunctionWithLinkResponse,
	GetFunctionRunResponse as ApiGetFunctionRunResponse,
	GetFunctionRunResponseWritable as ApiGetFunctionRunResponseWritable,
	ListFunctionRunsByFunctionIdData,
	PaginatedResponseFunctionRunListItemResponse,
	RunFunctionRequest,
	ScheduleDeleteResponse,
	ScheduleResponse,
	UpdateFunctionRunResponse,
} from '@/lib/client/types.gen';
import {
	functionCreate,
	functionDelete,
	functionDownloadUrl,
	functionMetadataUpdate,
	functionRollback,
	functionScheduleDelete,
	functionScheduleSet,
	functionUpdate,
	listFunctionRunsByFunctionId,
} from '@/lib/client/sdk.gen';
import { terminal } from '@/terminal';

const DOWNLOAD_TIMEOUT_MS = 30_000;
/** Default deadline of `run()`, the counterpart of `WorkflowsClient.WORKFLOW_RUN_TIMEOUT` (5 minutes). */
export const FUNCTION_RUN_TIMEOUT_MS = 5 * 60 * 1000;

/**
 * Run endpoints that the OpenAPI spec does not describe. They are the Python
 * SDK's `WorkflowsClient.CREATE_WORKFLOW_RUN` and `START_WORKFLOW_RUN` paths
 * and are only ever called through `NotteFunction.postRunEndpoint()`.
 */
export const FUNCTION_RUN_ENDPOINTS = {
	/** `POST` creates a run record without executing it (`CreateFunctionRunRequest`). */
	create: '/functions/{function_id}/runs/create',
	/** `POST` executes a previously created run (`StartFunctionRunRequest`). */
	start: '/functions/{function_id}/runs/{run_id}',
} as const;

/**
 * The run endpoints hand the caller's key to the execution runtime through
 * this header (the `Authorization` header is not forwarded), so `run()` sends
 * it whenever the client holds a key, like `WorkflowsClient.run` in Python.
 * Proxy-mode clients have no key; their proxy must add the header itself.
 */
export const RUN_API_KEY_HEADER = 'x-notte-api-key'; // pragma: allowlist secret

export type FunctionRuntime = NonNullable<RunFunctionRequest['runtime']>;
/** Function run values after the SDK downloads stored payloads. */
export type GetFunctionRunResponse = Omit<ApiGetFunctionRunResponse, 'payloads' | 'payload_urls'>;
/** Writable run fields retained for compatibility with existing SDK consumers. */
export type GetFunctionRunResponseWritable = Omit<ApiGetFunctionRunResponseWritable, 'payloads' | 'payload_urls'>;
/** Inline fields accepted by updateRun; the SDK manages storage references. */
export type FunctionRunUpdateRequest = Omit<ApiFunctionRunUpdateRequest, 'payloads' | 'result_preview'>;

export type FunctionRunStatus = GetFunctionRunResponse['status'];
const FUNCTION_RUN_STATUSES: readonly FunctionRunStatus[] = ['closed', 'active', 'failed', 'rejected'];

/** Reference an existing function by ID. */
export interface FunctionConstructorWithId {
	function_id: string;
	/** Key used to decrypt the download URL of Notte managed functions. */
	decryption_key?: string;
	path?: never;
}

/**
 * Create a function from a local `.py` file, like `client.Function(path=...)`
 * in Python. The upload happens on the first operation that needs the ID.
 */
export interface FunctionConstructorCreate {
	/** Path to the python file containing the `run` function. Must end with `.py`. */
	path: string;
	name?: string | null;
	description?: string | null;
	/** Whether the function is public and shared with other users. Defaults to false. */
	shared?: boolean;
	decryption_key?: string;
	function_id?: never;
}

export type FunctionConstructor = FunctionConstructorWithId | FunctionConstructorCreate;

/** Result of executing a run, the counterpart of `FunctionRunResponse` in Python. */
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
/** Alias of `FunctionRunResult` using the Python model name. */
export type FunctionRunResponse = FunctionRunResult;
/** @deprecated `run()` now returns `FunctionRunResult` whether or not it streams. */
export type FunctionRunStartResult = FunctionRunResult;

/** Run record returned by `createRun()`, the counterpart of `CreateFunctionRunResponse` in Python. */
export interface FunctionRunCreateResult {
	function_id: string;
	function_run_id: string;
	created_at: string;
	status: 'created';
}

export interface FunctionRunCreateOptions {
	/** Mark the record as a local run. Defaults to false; the Node SDK only executes on the cloud. */
	local?: boolean;
	/** Saved version to run, from the function's `versions`. Omit to run the latest version. */
	version?: string;
}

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

export interface FunctionGetOptions {
	/** Version to fetch. Defaults to the latest version. */
	version?: string;
}

export interface FunctionUrlOptions extends FunctionGetOptions {
	/** Overrides the decryption key passed to the constructor. */
	decryption_key?: string;
}

export interface FunctionDownloadOptions extends FunctionUrlOptions {
	/** Optional local destination ending in `.py`. Source text is returned whether or not a path is supplied. */
	path?: string;
}

export interface FunctionUpdateOptions {
	/** Path to the new python code. Must end with `.py`. */
	path?: string;
	/** Only update this version. Defaults to creating a new version. */
	version?: string;
	/** Whether to restrict the function code. Defaults to true, like Python. */
	restricted?: boolean;
}

/** Metadata fields accepted by `PATCH /functions/{function_id}`. */
export type FunctionMetadataUpdateOptions = FunctionMetadataUpdateRequest;

export interface FunctionDeleteOptions {
	/** Must be `true`: deleting a function is permanent. */
	confirm: boolean;
}

export interface FunctionScheduleOptions {
	/** Cron expression of the schedule. */
	cron: FunctionScheduleCreateRequest['cron'];
	/** Variables passed to every scheduled run. */
	variables?: FunctionScheduleCreateRequest['variables'];
}

export interface FunctionRollbackOptions extends FunctionRollbackRequest {
	/** Whether to restrict the function code. Defaults to true, like `update()`. */
	restricted?: boolean;
}

/**
 * Query options for listing a function's runs: `page`, `page_size`,
 * `only_active`, `only_current_token`, `include_system`, `source`.
 */
export type FunctionRunListOptions = NonNullable<ListFunctionRunsByFunctionIdData['query']>;

type FunctionRunEndpointRequest = {
	url: (typeof FUNCTION_RUN_ENDPOINTS)[keyof typeof FUNCTION_RUN_ENDPOINTS];
	path: { function_id: string; run_id?: string };
	body: Record<string, unknown>;
	parseAs?: 'json' | 'stream';
	headers?: Record<string, string>;
	signal?: AbortSignal;
};

/**
 * Cloud function saved in the Notte console, the counterpart of
 * `notte.Function` in Python.
 *
 * ```ts
 * const fn = client.NotteFunction({ function_id: '<your-function-id>' });
 * const result = await fn.run({ url: 'https://example.com' });
 *
 * const created = client.NotteFunction({ path: './scraper.py', name: 'Scraper' });
 * await created.run(); // uploads scraper.py first
 * ```
 */
export class NotteFunction {
	private readonly client: NotteClient;
	private _functionId: string | null = null;
	private initPromise: Promise<string> | null = null;
	private createData: FunctionConstructorCreate | null = null;
	public readonly decryptionKey?: string;

	constructor(client: NotteClient, options: FunctionConstructor) {
		this.client = client;
		this.decryptionKey = options.decryption_key;
		if (options.function_id !== undefined) {
			if (options.function_id.length === 0) {
				throw new InvalidRequestError('function_id cannot be empty');
			}
			this._functionId = options.function_id;
		} else if (options.path !== undefined) {
			assertPythonPath(options.path);
			// Defer the upload until an operation needs the ID, like NotteVault.
			this.createData = options;
		} else {
			throw new InvalidRequestError("Either 'function_id' or 'path' must be provided");
		}
	}

	/** The function ID. Throws before a `path`-constructed function has been uploaded. */
	get functionId(): string {
		if (this._functionId === null) {
			throw new InvalidRequestError(
				'Function not initialized. Await a function operation (for example `await fn.get()`) before reading its ID.',
			);
		}
		return this._functionId;
	}

	/** Alias of the `functionId` accessor. */
	getFunctionId(): string {
		return this.functionId;
	}

	private async ensureInitialized(): Promise<string> {
		if (this._functionId !== null) {
			return this._functionId;
		}
		if (this.initPromise === null) {
			const createData = this.createData;
			this.createData = null;
			if (createData === null) {
				throw new InvalidRequestError('Function not initialized');
			}
			this.initPromise = this.createFunction(createData);
		}
		return this.initPromise;
	}

	private async createFunction(data: FunctionConstructorCreate): Promise<string> {
		const file = await readPythonFile(data.path);
		const response = await functionCreate({
			client: this.client.getClient(),
			throwOnError: true,
			body: { file, name: data.name, description: data.description, shared: data.shared },
		});
		this._functionId = response.data.function_id;
		terminal.info(`[Function] ${this._functionId} created successfully.`);
		return this._functionId;
	}

	/**
	 * Get the function metadata together with its download URL, the
	 * counterpart of `client.functions.get()` in Python.
	 *
	 * @param options - Optional version selector; omitted means the latest version.
	 * @returns Function metadata, version history, and the download link returned by the API.
	 * @throws NotteAPIError if the function cannot be retrieved.
	 * @example
	 * const { latest_version, versions } = await fn.get();
	 */
	async get(options: FunctionGetOptions = {}): Promise<FunctionWithLinkResponse> {
		const functionId = await this.ensureInitialized();
		const response = await functionDownloadUrl({
			client: this.client.getClient(),
			throwOnError: true,
			path: { function_id: functionId },
			query: options.version !== undefined ? { version: options.version } : {},
		});
		return response.data;
	}

	/**
	 * Upload a new version of the code, mirroring `function.update(path=...)`.
	 *
	 * @param options - Local Python file path, optional version, and code-access settings.
	 * @returns Updated function metadata, including its latest version.
	 * @throws InvalidRequestError if the path is missing or does not end in `.py`.
	 * @throws NotteAPIError if the upload is rejected.
	 * @example
	 * const updated = await fn.update({ path: './scraper.py' });
	 * console.log(updated.latest_version);
	 */
	async update(options: FunctionUpdateOptions): Promise<FunctionResponse> {
		if (options.path === undefined) {
			throw new InvalidRequestError("'path' must be provided");
		}
		const functionId = await this.ensureInitialized();
		const file = await readPythonFile(options.path);
		const response = await functionUpdate({
			client: this.client.getClient(),
			throwOnError: true,
			path: { function_id: functionId },
			query: {
				restricted: options.restricted,
				...(options.version !== undefined ? { version: options.version } : {}),
			},
			body: { file },
		});
		terminal.info(`[Function] ${functionId} updated successfully to version ${response.data.latest_version}.`);
		return response.data;
	}

	/**
	 * Update the function metadata (name, description, default runtime, ...).
	 *
	 * @param options - Metadata fields to update, such as name, description, or default runtime.
	 * @returns Updated function metadata.
	 * @throws NotteAPIError if the metadata update is rejected.
	 * @example
	 * await fn.updateMetadata({ name: 'Price monitor', default_runtime: 'extended' });
	 */
	async updateMetadata(options: FunctionMetadataUpdateOptions): Promise<FunctionResponse> {
		const functionId = await this.ensureInitialized();
		const response = await functionMetadataUpdate({
			client: this.client.getClient(),
			throwOnError: true,
			path: { function_id: functionId },
			body: options,
		});
		return response.data;
	}

	/**
	 * Delete the function permanently. This cannot be undone, so it must be confirmed.
	 *
	 * A function with deletion protection on cannot be deleted until it is turned off
	 * with `updateMetadata({ deletion_protected: false })`.
	 *
	 * @param options - Must set `confirm` to `true`.
	 * @returns The API's function-deletion confirmation.
	 * @throws InvalidRequestError if `confirm` is not `true`.
	 * @throws NotteAPIError if the function cannot be deleted.
	 * @example
	 * await fn.delete({ confirm: true });
	 */
	async delete(options: FunctionDeleteOptions): Promise<DeleteFunctionResponse> {
		if (options?.confirm !== true) {
			throw new InvalidRequestError('Deleting a function is permanent. Call delete({ confirm: true }) to proceed.');
		}
		const functionId = await this.ensureInitialized();
		const response = await functionDelete({
			client: this.client.getClient(),
			throwOnError: true,
			path: { function_id: functionId },
		});
		terminal.info(`[Function] ${functionId} deleted successfully.`);
		return response.data;
	}

	/**
	 * Schedule the function to run on a cron expression.
	 *
	 * @param options - Cron expression and optional variables passed to each scheduled execution.
	 * @returns The saved schedule configuration.
	 * @throws NotteAPIError if the schedule cannot be saved.
	 * @example
	 * await fn.setSchedule({ cron: '0 9 * * *', variables: { url: 'https://example.com' } });
	 */
	async setSchedule(options: FunctionScheduleOptions): Promise<ScheduleResponse> {
		const functionId = await this.ensureInitialized();
		const response = await functionScheduleSet({
			client: this.client.getClient(),
			throwOnError: true,
			path: { function_id: functionId },
			body: { cron: options.cron, variables: options.variables ?? null },
		});
		return response.data;
	}

	/**
	 * Remove the function schedule.
	 *
	 * @returns The API's schedule-deletion confirmation.
	 * @throws NotteAPIError if schedule deletion fails.
	 * @example
	 * await fn.deleteSchedule();
	 */
	async deleteSchedule(): Promise<ScheduleDeleteResponse> {
		const functionId = await this.ensureInitialized();
		const response = await functionScheduleDelete({
			client: this.client.getClient(),
			throwOnError: true,
			path: { function_id: functionId },
		});
		return response.data;
	}

	/**
	 * Roll the function back to a previous version.
	 *
	 * @param options - Target version and optional code-access restriction, which defaults to true.
	 * @returns Updated function metadata after rollback.
	 * @throws NotteAPIError if the requested version cannot be restored.
	 * @example
	 * const { versions } = await fn.get();
	 * await fn.rollback({ version: versions[0] });
	 */
	async rollback(options: FunctionRollbackOptions): Promise<FunctionResponse> {
		const functionId = await this.ensureInitialized();
		const response = await functionRollback({
			client: this.client.getClient(),
			throwOnError: true,
			path: { function_id: functionId },
			query: { restricted: options.restricted },
			body: { version: options.version },
		});
		return response.data;
	}

	/**
	 * Get metadata for a specific function run.
	 *
	 * @param functionRunId - ID of a run belonging to this function.
	 * @returns The run's current status, logs, and result metadata. This does not wait for completion.
	 * @throws NotteAPIError if the run cannot be retrieved.
	 * @example
	 * const run = await fn.getRun(result.function_run_id);
	 * console.log(run.status, run.logs);
	 */
	async getRun(functionRunId: string): Promise<GetFunctionRunResponse> {
		const functionId = await this.ensureInitialized();
		const response = await this.client.getClient().get<{ 200: GetFunctionRunResponse }, unknown, true>({
			url: '/functions/{function_id}/runs/{run_id}',
			path: { function_id: functionId, run_id: functionRunId },
			query: { payload_mode: 'references' },
			throwOnError: true,
		});
		return resolveRunPayloads(response.data);
	}

	/**
	 * Update a run, uploading fields above 1 MiB directly to private storage.
	 *
	 * @param functionRunId - ID of a run belonging to this function.
	 * @param fields - Status and fields to update. Omitted fields remain unchanged.
	 * @returns Confirmation of the persisted update.
	 * @throws Error if a field exceeds 256 MiB or an upload fails; the update is not finalized.
	 * @example
	 * await fn.updateRun(runId, { status: 'closed', result: { records } });
	 */
	async updateRun(functionRunId: string, fields: FunctionRunUpdateRequest): Promise<UpdateFunctionRunResponse> {
		const functionId = await this.ensureInitialized();
		const client = this.client.getClient();
		const path = { function_id: functionId, run_id: functionRunId };
		const body = await offloadRunPayloads(client, path, fields);
		const response = await client.patch<{ 200: UpdateFunctionRunResponse }, unknown, true>({
			url: '/functions/{function_id}/runs/{run_id}', path, body,
			headers: { 'Content-Type': 'application/json' }, throwOnError: true,
		});
		return response.data;
	}

	/**
	 * Compatibility alias for getRun().
	 * @deprecated Use getRun() instead. Retained for backwards compatibility.
	 */
	async retrieve(functionRunId: string): Promise<GetFunctionRunResponse> {
		return this.getRun(functionRunId);
	}

	/**
	 * Create a cloud run record without starting execution, like
	 * `function.create_run()` in Python. Use this only when you need the ID
	 * before execution, then pass it to `run(variables, { functionRunId })`.
	 * `run()` otherwise creates a new run on its own.
	 *
	 * @param options - Run-record settings; `local` defaults to false. Node execution remains cloud-only. `version` pins a saved version; omitted means the latest.
	 * @returns A created run record and its ID. No function code has executed yet.
	 * @throws NotteAPIError if run creation is rejected.
	 * @example
	 * const created = await fn.createRun();
	 * const result = await fn.run({ url: 'https://example.com' }, { functionRunId: created.function_run_id });
	 *
	 * const { versions } = await fn.get();
	 * const pinned = await fn.createRun({ version: versions[0] });
	 */
	async createRun(options: FunctionRunCreateOptions = {}): Promise<FunctionRunCreateResult> {
		const functionId = await this.ensureInitialized();
		return this.postRunEndpoint<FunctionRunCreateResult>({
			url: FUNCTION_RUN_ENDPOINTS.create,
			path: { function_id: functionId },
			body: { local: options.local ?? false, ...(options.version !== undefined ? { version: options.version } : {}) },
		});
	}

	/**
	 * List the runs of this function.
	 *
	 * Includes completed runs by default. Set `only_active: true` to retrieve
	 * only in-flight runs. Use the response pagination metadata to request
	 * additional pages.
	 *
	 * @param options - Pagination and filtering options. `only_active` defaults to false, including completed runs.
	 * @returns One page of run records and pagination metadata; additional pages require another call.
	 * @throws NotteAPIError if the run history cannot be retrieved.
	 * @example
	 * const { items } = await fn.runs({ page_size: 20 });
	 */
	async runs(options: FunctionRunListOptions = {}): Promise<PaginatedResponseFunctionRunListItemResponse> {
		const functionId = await this.ensureInitialized();
		const response = await listFunctionRunsByFunctionId({
			client: this.client.getClient(),
			throwOnError: true,
			path: { function_id: functionId },
			query: options,
		});
		return response.data;
	}

	/**
	 * Run the function on the cloud and wait for its result, streaming logs by
	 * default like `function.run(**variables)` in Python.
	 *
	 * Pass `{ stream: false }` to receive the backend's JSON response without
	 * live logs; execution still blocks until completion. Pass `functionRunId`
	 * to execute a record returned by `createRun()`; otherwise a new run record
	 * is created first, exactly like Python. Pass `version` to run a saved
	 * version instead of the latest one. A failed execution throws
	 * `FailedToRunCloudFunctionError` and a rejected one (the function raised an
	 * `ExpectedFunctionError`) its subclass `FunctionRunRejectedError`, unless
	 * `raiseOnFailure` is false; the wait is aborted with `NotteTimeoutError` after `timeoutMs`.
	 *
	 * @param variables - JSON-serializable keyword arguments passed to the Python function's `run` entry point.
	 * @param options - Log streaming, failure handling, runtime, run ID, version, and timeout settings.
	 * @returns The completed execution response. The function's return value is in `result`. Disabling streaming still waits for completion.
	 * @throws FailedToRunCloudFunctionError if execution fails and `raiseOnFailure` is true.
	 * @throws FunctionRunRejectedError if the run is rejected and `raiseOnFailure` is true.
	 * @throws NotteTimeoutError if the execution request exceeds `timeoutMs`.
	 * @throws InvalidRequestError if the run options are invalid.
	 * @example
	 * const result = await fn.run({ url: 'https://example.com' });
	 * console.log(result.result);
	 *
	 * const { versions } = await fn.get();
	 * await fn.run({ url: 'https://example.com' }, { version: versions[0] });
	 *
	 * await fn.run({ url: 'https://example.com' }, { runtime: 'extended', onLog: line => logger.info(line) });
	 */
	async run(variables: Record<string, unknown> = {}, options: FunctionRunOptions = {}): Promise<FunctionRunResult> {
		const stream = options.stream ?? true;
		const timeoutMs = options.timeoutMs ?? FUNCTION_RUN_TIMEOUT_MS;
		if (!(timeoutMs > 0)) {
			throw new InvalidRequestError('timeoutMs must be a positive number');
		}
		if (options.version !== undefined && options.functionRunId !== undefined) {
			throw new InvalidRequestError("Pass version to createRun({ version }) instead; a run's version is set when it is created");
		}
		const functionId = await this.ensureInitialized();
		// Create the run record first, like RemoteWorkflow.run in Python.
		const functionRunId = options.functionRunId ?? (await this.createRun({ version: options.version })).function_run_id;
		const body: RunFunctionRequest = {
			workflow_id: functionId,
			variables,
			stream,
			...(options.runtime !== undefined ? { runtime: options.runtime } : {}),
		};
		// The run deadline replaces the client's per-request timeout, which would
		// otherwise cut a long execution (or its log stream) short.
		const headers: Record<string, string> = { [TIMEOUT_HEADER]: '0' };
		const apiKey = this.client.getConfig().apiKey;
		if (apiKey) {
			headers[RUN_API_KEY_HEADER] = apiKey;
		}
		const endpointPath = FUNCTION_RUN_ENDPOINTS.start
			.replace('{function_id}', functionId)
			.replace('{run_id}', functionRunId);
		const parseAs = stream ? 'stream' : 'json';
		const controller = new AbortController();
		let timedOut = false;
		const timer = Number.isFinite(timeoutMs)
			? setTimeout(() => {
				timedOut = true;
				controller.abort(new DOMException(`Function run timed out after ${timeoutMs}ms`, 'TimeoutError'));
			}, timeoutMs)
			: undefined;
		timer?.unref?.();
		try {
			const raw = await this.postRunEndpoint<unknown>({
				url: FUNCTION_RUN_ENDPOINTS.start,
				path: { function_id: functionId, run_id: functionRunId },
				body: { ...body, function_run_id: functionRunId },
				parseAs,
				headers,
				signal: controller.signal,
			});
			const result = stream
				? await readFunctionStream(raw as ReadableStream<Uint8Array>, options.onLog ?? terminal.log, endpointPath, controller.signal)
				: parseFunctionRunResult(raw, endpointPath);
			// A rejected run is never a result: it raises the subclass, so existing
			// `FailedToRunCloudFunctionError` handlers still catch it.
			if (result.status === 'rejected' && (options.raiseOnFailure ?? true)) {
				throw new FunctionRunRejectedError(functionId, result.function_run_id, result);
			}
			if (result.status === 'failed' && (options.raiseOnFailure ?? true)) {
				throw new FailedToRunCloudFunctionError(functionId, result.function_run_id, result);
			}
			return result;
		} catch (error) {
			if (timedOut) {
				throw new NotteTimeoutError(`Function ${functionId} run timed out after ${timeoutMs}ms`, { cause: error });
			}
			throw error;
		} finally {
			clearTimeout(timer);
		}
	}

	/**
	 * Get the download URL of the function code, decrypting it when the API
	 * returns an encrypted one (Notte managed functions).
	 *
	 * @param options - Optional version and decryption-key override.
	 * @returns An HTTP(S) URL for downloading the function source.
	 * @throws InvalidRequestError if an encrypted URL has no usable decryption key.
	 * @throws NotteError if decryption does not produce an HTTP(S) URL.
	 * @example
	 * const url = await fn.getUrl({ version: 'v1' });
	 */
	async getUrl(options: FunctionUrlOptions = {}): Promise<string> {
		const { url } = await this.get(options);
		if (isHttpUrl(url)) {
			return url;
		}

		const decryptionKey = options.decryption_key ?? this.decryptionKey;
		if (decryptionKey === undefined) {
			throw new InvalidRequestError(
				"Decryption key is required to decrypt the function download url. Set it when creating the function, i.e. client.NotteFunction({ function_id: '<your-function-id>', decryption_key: '<your-key>' }).",
			);
		}

		let decrypted: string;
		try {
			decrypted = new Encryption(decryptionKey).decrypt(url);
		} catch (error) {
			throw new InvalidRequestError(
				`Failed to decrypt the function download url: ${error instanceof Error ? error.message : String(error)}. Contact support@notte.cc if you need help.`,
			);
		}

		if (!isHttpUrl(decrypted)) {
			throw new NotteError(
				'Failed to decrypt the function download url: the decrypted value is not a URL. Contact support@notte.cc if you need help.',
			);
		}

		return decrypted;
	}

	/**
	 * Download the function code as a python file. Returns the code, and writes
	 * it to `path` when one is provided.
	 *
	 * @param options - Optional version, decryption key, and local `.py` destination path.
	 * @returns The Python source text, including when a local destination is supplied.
	 * @throws InvalidRequestError if the destination does not end in `.py` or the decryption key is invalid.
	 * @throws NotteError if the source download fails. Local filesystem failures also propagate.
	 * @example
	 * const code = await fn.download({ path: './scraper.py' });
	 */
	async download(options: FunctionDownloadOptions = {}): Promise<string> {
		const { path } = options;
		if (path !== undefined) {
			assertPythonPath(path);
		}

		const url = await this.getUrl(options);

		let response: Response;
		try {
			response = await fetchPresigned(url, { signal: AbortSignal.timeout(DOWNLOAD_TIMEOUT_MS) });
		} catch (error) {
			// The url is presigned, so it is deliberately kept out of the message.
			if (error instanceof NotteError) {
				throw new NotteError(`Failed to download function code: ${error.message}`);
			}
			throw new NotteError(
				`Failed to download function code in ${DOWNLOAD_TIMEOUT_MS / 1000} seconds: ${error instanceof Error ? error.message : String(error)}`,
				{ cause: error },
			);
		}

		if (!response.ok) {
			throw new NotteError(`Failed to download function code: ${response.status} ${response.statusText}`);
		}

		const code = await response.text();
		if (path !== undefined) {
			await writeFile(path, code, 'utf8');
		}

		return code;
	}

	/**
	 * Call one of the run endpoints that the OpenAPI spec does not describe
	 * (`FUNCTION_RUN_ENDPOINTS`). The generated client has no operation for
	 * them, so this is the single place where they are hand-rolled; the request
	 * and response shapes are transcribed from `notte_sdk.types`
	 * (`CreateFunctionRunRequest` / `CreateFunctionRunResponse` and
	 * `StartFunctionRunRequest` / `FunctionRunResponse`). Replace the callers
	 * with generated operations once the spec exposes these paths.
	 */
	private async postRunEndpoint<TResponse>(request: FunctionRunEndpointRequest): Promise<TResponse> {
		const response = await this.client.getClient().post<{ 200: TResponse }, unknown, true>({
			url: request.url,
			path: request.path,
			body: request.body,
			headers: { 'Content-Type': 'application/json', ...request.headers },
			parseAs: request.parseAs ?? 'json',
			signal: request.signal,
			throwOnError: true,
		});
		return response.data;
	}
}

function isHttpUrl(value: string): boolean {
	return value.startsWith('https://') || value.startsWith('http://');
}

function assertPythonPath(path: string): void {
	if (!path.endsWith('.py')) {
		throw new InvalidRequestError(`Code file path must end with .py, got '${path}'`);
	}
}

/** Read a local `.py` file into the multipart `file` field the API expects. */
async function readPythonFile(path: string): Promise<File> {
	assertPythonPath(path);
	let bytes: Buffer;
	try {
		bytes = await readFile(path);
	} catch (error) {
		throw new InvalidRequestError(
			`The file '${path}' could not be read: ${error instanceof Error ? error.message : String(error)}`,
		);
	}
	return new File([new Uint8Array(bytes)], basename(path), { type: 'text/x-python' });
}

/**
 * The execution runtime answers authentication failures with its own HTTP
 * envelope (`{ statusCode, headers, body }`) that the API relays with a 200.
 * Surface it as the `NotteAPIError` it really is.
 */
function unwrapRuntimeEnvelope(candidate: Record<string, unknown>, path: string): void {
	const { statusCode, body } = candidate;
	if (typeof statusCode !== 'number' || statusCode < 400 || !('body' in candidate)) {
		return;
	}
	let parsed: unknown = body;
	if (typeof body === 'string') {
		try {
			parsed = JSON.parse(body);
		} catch {
			parsed = body;
		}
	}
	throw NotteAPIError.fromBody(path, statusCode, parsed);
}

/** Validate the shape of a `FunctionRunResponse` returned by the API. */
function parseFunctionRunResult(value: unknown, path: string): FunctionRunResult {
	if (typeof value !== 'object' || value === null) {
		throw new NotteError('Invalid function result: expected an object');
	}
	const candidate = value as Record<string, unknown>;
	unwrapRuntimeEnvelope(candidate, path);
	const status = candidate.status;
	if (
		typeof candidate.function_run_id !== 'string' ||
		typeof candidate.function_id !== 'string' ||
		typeof status !== 'string' ||
		!(FUNCTION_RUN_STATUSES as readonly string[]).includes(status) ||
		!('result' in candidate)
	) {
		throw new NotteError('Invalid function result: missing function_id, function_run_id, status or result');
	}
	const error = candidate.error;
	return {
		function_id: candidate.function_id,
		function_run_id: candidate.function_run_id,
		session_id: typeof candidate.session_id === 'string' ? candidate.session_id : null,
		result: candidate.result,
		status: status as FunctionRunStatus,
		// Kept as the API sent it; absent when the run reported no typed error.
		...(typeof error === 'object' && error !== null && !Array.isArray(error) ? { error: error as FunctionRunError } : {}),
	};
}

/** Consume SSE frames, including frames split across network/UTF-8 boundaries. */
async function readFunctionStream(
	body: ReadableStream<Uint8Array> | null | undefined,
	onLog: (message: string) => void,
	path: string,
	signal?: AbortSignal,
): Promise<FunctionRunResult> {
	if (!body?.getReader) {
		throw new NotteError('Missing function response stream');
	}
	const reader = body.getReader();
	const onAbort = () => {
		reader.cancel(signal?.reason).catch(() => {});
	};
	signal?.addEventListener('abort', onAbort, { once: true });
	const decoder = new TextDecoder();
	let buffer = '';
	let data: string[] = [];
	let result: FunctionRunResult | undefined;
	// Kept only until the first SSE frame arrives, to decode a plain JSON body
	// (for example the runtime's authentication envelope) sent instead of a stream.
	let sawFrame = false;
	let raw = '';
	const dispatch = () => {
		if (!data.length) return;
		const payload = data.join('\n');
		data = [];
		let event: { type?: unknown; message?: unknown };
		try {
			event = JSON.parse(payload) as { type?: unknown; message?: unknown };
		} catch (error) {
			throw new NotteError(`Malformed function stream event: ${payload}`, { cause: error });
		}
		if (event.type === 'log') onLog(String(event.message ?? ''));
		if (event.type === 'error') throw new NotteError(`Function stream error: ${String(event.message ?? '')}`);
		if (event.type === 'result') {
			const value: unknown = typeof event.message === 'string' ? JSON.parse(event.message) : event.message;
			result = parseFunctionRunResult(value, path);
		}
	};
	const line = (value: string) => {
		if (value === '') dispatch();
		else if (value.startsWith('data:')) {
			sawFrame = true;
			data.push(value.slice(5).replace(/^ /, ''));
		}
	};
	try {
		while (true) {
			const { value, done } = await reader.read();
			const text = decoder.decode(value, { stream: !done });
			buffer += text;
			if (!sawFrame) raw += text;
			let end: number;
			while ((end = buffer.indexOf('\n')) !== -1) {
				line(buffer.slice(0, end).replace(/\r$/, ''));
				buffer = buffer.slice(end + 1);
			}
			if (done) break;
		}
		if (buffer) line(buffer.replace(/\r$/, ''));
		dispatch();
		if (!result && !sawFrame && raw.trim().length > 0) {
			let parsed: unknown;
			try {
				parsed = JSON.parse(raw);
			} catch {
				throw new NotteError(`Function stream ended without a result: ${raw.slice(0, 200)}`);
			}
			result = parseFunctionRunResult(parsed, path);
		}
		if (!result) throw new NotteError('Function stream ended without a result');
		return result;
	} finally {
		signal?.removeEventListener('abort', onAbort);
		await reader.cancel().catch(() => {});
		reader.releaseLock();
	}
}
