---
title: "Resources"
description: "Low-level resource clients: sessions, profiles, vaults, personas, functions and files."
type: reference
reviewed: 2026-12-08
related:
  - reference/typescript
  - reference/api
  - get-started/code
---
## client.files

Method signatures, arguments, and return types for client.files API operations.

Generated file operations; use Files(sessionId) for local file IO helpers.

These operations use the configured client's authentication and transport. Signatures below preserve positional arguments, optional parameters, and return types. See the [OpenAPI schema](https://api.notte.cc/openapi.json) for HTTP request and response fields.

### delete

deleteSessionFile: /sessions/\{session\_id}/files/\{file\_id}. Returns the API response body.

```typescript
client.files.delete(sessionId: DeleteSessionFileData["path"]["session_id"], fileId: DeleteSessionFileData["path"]["file_id"], requestOptions?: ResourceRequestOptions & { headers?: Omit<NonNullable<DeleteSessionFileData["headers"]>, "x-notte-api-key">; }): Promise<void>;
```

### download

downloadSessionFile: /sessions/\{session\_id}/files/\{file\_id}. Returns the API response body.

```typescript
client.files.download(sessionId: DownloadSessionFileData["path"]["session_id"], fileId: DownloadSessionFileData["path"]["file_id"], requestOptions?: ResourceRequestOptions & { headers?: Omit<NonNullable<DownloadSessionFileData["headers"]>, "x-notte-api-key">; }): Promise<unknown>;
```

### execute

executeSessionFile: /sessions/\{session\_id}/page/execute/file. Returns the API response body.

```typescript
client.files.execute(sessionId: ExecuteSessionFileData["path"]["session_id"], body: ExecuteSessionFileData["body"], query?: ExecuteSessionFileData["query"], requestOptions?: ResourceRequestOptions & { headers?: Omit<NonNullable<ExecuteSessionFileData["headers"]>, "x-notte-api-key">; }): Promise<ApiExecutionResponse>;
```

### list

listSessionFiles: /sessions/\{session\_id}/files. Returns the API response body.

```typescript
client.files.list(sessionId: ListSessionFilesData["path"]["session_id"], query?: ListSessionFilesData["query"], requestOptions?: ResourceRequestOptions & { headers?: Omit<NonNullable<ListSessionFilesData["headers"]>, "x-notte-api-key">; }): Promise<SessionFilesPage>;
```

### upload

uploadSessionFile: /sessions/\{session\_id}/files. Returns the API response body.

```typescript
client.files.upload(sessionId: UploadSessionFileData["path"]["session_id"], body: UploadSessionFileData["body"], requestOptions?: ResourceRequestOptions & { headers?: Omit<NonNullable<UploadSessionFileData["headers"]>, "x-notte-api-key">; }): Promise<SessionFile>;
```

## client.functions

Method signatures, arguments, and return types for client.functions API operations.

Client-bound function API operations. `list()` retains its array return value.

These operations use the configured client's authentication and transport. Signatures below preserve positional arguments, optional parameters, and return types. See the [OpenAPI schema](https://api.notte.cc/openapi.json) for HTTP request and response fields.

### list

```typescript
client.functions.list(options?: FunctionListOptions): Promise<FunctionListItemResponse[]>;
```

### addSchedule

functionSchedulesAdd: /functions/\{function\_id}/schedules. Returns the API response body.

```typescript
client.functions.addSchedule(functionId: FunctionSchedulesAddData["path"]["function_id"], body: FunctionSchedulesAddData["body"], requestOptions?: ResourceRequestOptions & { headers?: Omit<NonNullable<FunctionSchedulesAddData["headers"]>, "x-notte-api-key">; }): Promise<FunctionSchedule>;
```

### create

functionCreate: /functions. Returns the API response body.

```typescript
client.functions.create(body: FunctionCreateData["body"], query?: FunctionCreateData["query"], requestOptions?: ResourceRequestOptions & { headers?: Omit<NonNullable<FunctionCreateData["headers"]>, "x-notte-api-key">; }): Promise<FunctionResponse>;
```

### delete

functionDelete: /functions/\{function\_id}. Returns the API response body.

```typescript
client.functions.delete(functionId: FunctionDeleteData["path"]["function_id"], requestOptions?: ResourceRequestOptions & { headers?: Omit<NonNullable<FunctionDeleteData["headers"]>, "x-notte-api-key">; }): Promise<DeleteFunctionResponse>;
```

### deleteSchedule

functionScheduleDelete: /functions/\{function\_id}/schedule. Returns the API response body.

```typescript
client.functions.deleteSchedule(functionId: FunctionScheduleDeleteData["path"]["function_id"], requestOptions?: ResourceRequestOptions & { headers?: Omit<NonNullable<FunctionScheduleDeleteData["headers"]>, "x-notte-api-key">; }): Promise<ScheduleDeleteResponse>;
```

### downloadRunPayload

downloadRunPayload: /functions/\{function\_id}/runs/\{run\_id}/payloads/\{field}. Returns the API response body.

```typescript
client.functions.downloadRunPayload(functionId: DownloadRunPayloadData["path"]["function_id"], runId: DownloadRunPayloadData["path"]["run_id"], field: DownloadRunPayloadData["path"]["field"], requestOptions?: ResourceRequestOptions & { headers?: Omit<NonNullable<DownloadRunPayloadData["headers"]>, "x-notte-api-key">; }): Promise<unknown>;
```

### downloadUrl

functionDownloadUrl: /functions/\{function\_id}. Returns the API response body.

```typescript
client.functions.downloadUrl(functionId: FunctionDownloadUrlData["path"]["function_id"], query?: FunctionDownloadUrlData["query"], requestOptions?: ResourceRequestOptions & { headers?: Omit<NonNullable<FunctionDownloadUrlData["headers"]>, "x-notte-api-key">; }): Promise<FunctionWithLinkResponse>;
```

### fork

functionFork: /functions/\{function\_id}/fork. Returns the API response body.

```typescript
client.functions.fork(functionId: FunctionForkData["path"]["function_id"], requestOptions?: ResourceRequestOptions & { headers?: Omit<NonNullable<FunctionForkData["headers"]>, "x-notte-api-key">; }): Promise<FunctionResponse>;
```

### listRuns

listFunctionRunsByFunctionId: /functions/\{function\_id}/runs. Returns the API response body.

```typescript
client.functions.listRuns(functionId: ListFunctionRunsByFunctionIdData["path"]["function_id"], query?: ListFunctionRunsByFunctionIdData["query"], requestOptions?: ResourceRequestOptions & { headers?: Omit<NonNullable<ListFunctionRunsByFunctionIdData["headers"]>, "x-notte-api-key">; }): Promise<PaginatedResponseFunctionRunListItemResponse>;
```

### listSchedules

functionSchedulesList: /functions/\{function\_id}/schedules. Returns the API response body.

```typescript
client.functions.listSchedules(functionId: FunctionSchedulesListData["path"]["function_id"], requestOptions?: ResourceRequestOptions & { headers?: Omit<NonNullable<FunctionSchedulesListData["headers"]>, "x-notte-api-key">; }): Promise<FunctionScheduleListResponse>;
```

### metadataUpdate

functionMetadataUpdate: /functions/\{function\_id}. Returns the API response body.

```typescript
client.functions.metadataUpdate(functionId: FunctionMetadataUpdateData["path"]["function_id"], body: FunctionMetadataUpdateData["body"], requestOptions?: ResourceRequestOptions & { headers?: Omit<NonNullable<FunctionMetadataUpdateData["headers"]>, "x-notte-api-key">; }): Promise<FunctionResponse>;
```

### prepareRunPayloadUpload

prepareRunPayloadUpload: /functions/\{function\_id}/runs/\{run\_id}/payloads/\{field}/upload. Returns the API response body.

```typescript
client.functions.prepareRunPayloadUpload(functionId: PrepareRunPayloadUploadData["path"]["function_id"], runId: PrepareRunPayloadUploadData["path"]["run_id"], field: PrepareRunPayloadUploadData["path"]["field"], body: PrepareRunPayloadUploadData["body"], requestOptions?: ResourceRequestOptions & { headers?: Omit<NonNullable<PrepareRunPayloadUploadData["headers"]>, "x-notte-api-key">; }): Promise<RunPayloadUploadResponse>;
```

### removeSchedule

functionSchedulesRemove: /functions/\{function\_id}/schedules/\{schedule\_id}. Returns the API response body.

```typescript
client.functions.removeSchedule(functionId: FunctionSchedulesRemoveData["path"]["function_id"], scheduleId: FunctionSchedulesRemoveData["path"]["schedule_id"], requestOptions?: ResourceRequestOptions & { headers?: Omit<NonNullable<FunctionSchedulesRemoveData["headers"]>, "x-notte-api-key">; }): Promise<ScheduleDeleteResponse>;
```

### resumeSchedules

functionSchedulesResume: /functions/\{function\_id}/schedules/resume. Returns the API response body.

```typescript
client.functions.resumeSchedules(functionId: FunctionSchedulesResumeData["path"]["function_id"], requestOptions?: ResourceRequestOptions & { headers?: Omit<NonNullable<FunctionSchedulesResumeData["headers"]>, "x-notte-api-key">; }): Promise<FunctionScheduleListResponse>;
```

### rollback

functionRollback: /functions/\{function\_id}/rollback. Returns the API response body.

```typescript
client.functions.rollback(functionId: FunctionRollbackData["path"]["function_id"], body: FunctionRollbackData["body"], query?: FunctionRollbackData["query"], requestOptions?: ResourceRequestOptions & { headers?: Omit<NonNullable<FunctionRollbackData["headers"]>, "x-notte-api-key">; }): Promise<FunctionResponse>;
```

### runGetMetadata

functionRunGetMetadata: /functions/\{function\_id}/runs/\{run\_id}. Returns the API response body.

```typescript
client.functions.runGetMetadata(functionId: FunctionRunGetMetadataData["path"]["function_id"], runId: FunctionRunGetMetadataData["path"]["run_id"], requestOptions?: ResourceRequestOptions & { headers?: Omit<NonNullable<FunctionRunGetMetadataData["headers"]>, "x-notte-api-key">; }, query?: FunctionRunGetMetadataData["query"]): Promise<GetFunctionRunResponse>;
```

### runStart

functionRunStart: /functions/\{function\_id}/runs/start. Returns the API response body.

```typescript
client.functions.runStart(functionId: FunctionRunStartData["path"]["function_id"], body: FunctionRunStartData["body"], requestOptions?: ResourceRequestOptions & { headers?: Omit<NonNullable<FunctionRunStartData["headers"]>, "x-notte-api-key">; }): Promise<unknown>;
```

### runStop

functionRunStop: /functions/\{function\_id}/runs/\{run\_id}. Returns the API response body.

```typescript
client.functions.runStop(functionId: FunctionRunStopData["path"]["function_id"], runId: FunctionRunStopData["path"]["run_id"], requestOptions?: ResourceRequestOptions & { headers?: Omit<NonNullable<FunctionRunStopData["headers"]>, "x-notte-api-key">; }): Promise<UpdateFunctionRunResponse>;
```

### runUpdateMetadata

functionRunUpdateMetadata: /functions/\{function\_id}/runs/\{run\_id}. Returns the API response body.

```typescript
client.functions.runUpdateMetadata(functionId: FunctionRunUpdateMetadataData["path"]["function_id"], runId: FunctionRunUpdateMetadataData["path"]["run_id"], body: FunctionRunUpdateMetadataData["body"], requestOptions?: ResourceRequestOptions & { headers?: Omit<NonNullable<FunctionRunUpdateMetadataData["headers"]>, "x-notte-api-key">; }): Promise<UpdateFunctionRunResponse>;
```

### runtimeHealth

functionRuntimeHealth: /functions/health. Returns the API response body.

```typescript
client.functions.runtimeHealth(requestOptions?: ResourceRequestOptions & { headers?: Omit<NonNullable<FunctionRuntimeHealthData["headers"]>, "x-notte-api-key">; }, query?: FunctionRuntimeHealthData["query"]): Promise<FunctionRuntimeHealthResponse>;
```

### setSchedule

functionScheduleSet: /functions/\{function\_id}/schedule. Returns the API response body.

```typescript
client.functions.setSchedule(functionId: FunctionScheduleSetData["path"]["function_id"], body: FunctionScheduleSetData["body"], requestOptions?: ResourceRequestOptions & { headers?: Omit<NonNullable<FunctionScheduleSetData["headers"]>, "x-notte-api-key">; }): Promise<ScheduleResponse>;
```

### update

functionUpdate: /functions/\{function\_id}. Returns the API response body.

```typescript
client.functions.update(functionId: FunctionUpdateData["path"]["function_id"], body: FunctionUpdateData["body"], query?: FunctionUpdateData["query"], requestOptions?: ResourceRequestOptions & { headers?: Omit<NonNullable<FunctionUpdateData["headers"]>, "x-notte-api-key">; }): Promise<FunctionResponse>;
```

### updateSchedule

functionSchedulesUpdate: /functions/\{function\_id}/schedules/\{schedule\_id}. Returns the API response body.

```typescript
client.functions.updateSchedule(functionId: FunctionSchedulesUpdateData["path"]["function_id"], scheduleId: FunctionSchedulesUpdateData["path"]["schedule_id"], body: FunctionSchedulesUpdateData["body"], requestOptions?: ResourceRequestOptions & { headers?: Omit<NonNullable<FunctionSchedulesUpdateData["headers"]>, "x-notte-api-key">; }): Promise<FunctionSchedule>;
```

## client.personas

Method signatures, arguments, and return types for client.personas API operations.

Personas client for listing and managing personas

These operations use the configured client's authentication and transport. Signatures below preserve positional arguments, optional parameters, and return types. See the [OpenAPI schema](https://api.notte.cc/openapi.json) for HTTP request and response fields.

### create

```typescript
client.personas.create(body: PersonaCreateRequest, requestOptions?: (ResourceRequestOptions & { headers?: Omit<NonNullable<PersonaCreateData["headers"]>, "x-notte-api-key">; }) | undefined): Promise<PersonaResponse>;
```

### get

```typescript
client.personas.get(personaId: string, requestOptions?: (ResourceRequestOptions & { headers?: Omit<NonNullable<PersonaGetData["headers"]>, "x-notte-api-key">; }) | undefined): Promise<PersonaResponse>;
```

### update

```typescript
client.personas.update(personaId: string, body: PersonaUpdateRequest, requestOptions?: (ResourceRequestOptions & { headers?: Omit<NonNullable<PersonaUpdateData["headers"]>, "x-notte-api-key">; }) | undefined): Promise<PersonaResponse>;
```

### list

```typescript
client.personas.list(options?: PersonaListOptions): Promise<PersonaResponse[]>;
```

### delete

personaDelete: /personas/\{persona\_id}. Returns the API response body.

```typescript
client.personas.delete(personaId: PersonaDeleteData["path"]["persona_id"], requestOptions?: ResourceRequestOptions & { headers?: Omit<NonNullable<PersonaDeleteData["headers"]>, "x-notte-api-key">; }): Promise<DeletePersonaResponse>;
```

### emailsList

personaEmailsList: /personas/\{persona\_id}/emails. Returns the API response body.

```typescript
client.personas.emailsList(personaId: PersonaEmailsListData["path"]["persona_id"], query?: PersonaEmailsListData["query"], requestOptions?: ResourceRequestOptions & { headers?: Omit<NonNullable<PersonaEmailsListData["headers"]>, "x-notte-api-key">; }): Promise<EmailResponse[]>;
```

### smsList

personaSmsList: /personas/\{persona\_id}/sms. Returns the API response body.

```typescript
client.personas.smsList(personaId: PersonaSmsListData["path"]["persona_id"], query?: PersonaSmsListData["query"], requestOptions?: ResourceRequestOptions & { headers?: Omit<NonNullable<PersonaSmsListData["headers"]>, "x-notte-api-key">; }): Promise<SmsResponse[]>;
```

## client.profiles

Method signatures, arguments, and return types for client.profiles API operations.

Client-bound profile API operations, generated from OpenAPI.

These operations use the configured client's authentication and transport. Signatures below preserve positional arguments, optional parameters, and return types. See the [OpenAPI schema](https://api.notte.cc/openapi.json) for HTTP request and response fields.

### cookiesGet

profileCookiesGet: /profiles/\{profile\_id}/cookies. Returns the API response body.

```typescript
client.profiles.cookiesGet(profileId: ProfileCookiesGetData["path"]["profile_id"], requestOptions?: ResourceRequestOptions & { headers?: Omit<NonNullable<ProfileCookiesGetData["headers"]>, "x-notte-api-key">; }): Promise<GetCookiesResponse>;
```

### cookiesSet

profileCookiesSet: /profiles/\{profile\_id}/cookies. Returns the API response body.

```typescript
client.profiles.cookiesSet(profileId: ProfileCookiesSetData["path"]["profile_id"], body: ProfileCookiesSetData["body"], requestOptions?: ResourceRequestOptions & { headers?: Omit<NonNullable<ProfileCookiesSetData["headers"]>, "x-notte-api-key">; }): Promise<ProfileCookiesImportResponse>;
```

### create

profileCreate: /profiles/create. Returns the API response body.

```typescript
client.profiles.create(body: ProfileCreateData["body"], requestOptions?: ResourceRequestOptions & { headers?: Omit<NonNullable<ProfileCreateData["headers"]>, "x-notte-api-key">; }): Promise<ProfileResponse>;
```

### delete

profileDelete: /profiles/\{profile\_id}. Returns the API response body.

```typescript
client.profiles.delete(profileId: ProfileDeleteData["path"]["profile_id"], requestOptions?: ResourceRequestOptions & { headers?: Omit<NonNullable<ProfileDeleteData["headers"]>, "x-notte-api-key">; }): Promise<ProfileDeleteResponse>;
```

### duplicate

profileDuplicate: /profiles/\{profile\_id}/duplicate. Returns the API response body.

```typescript
client.profiles.duplicate(profileId: ProfileDuplicateData["path"]["profile_id"], body: ProfileDuplicateData["body"], requestOptions?: ResourceRequestOptions & { headers?: Omit<NonNullable<ProfileDuplicateData["headers"]>, "x-notte-api-key">; }): Promise<ProfileResponse>;
```

### get

profileGet: /profiles/\{profile\_id}. Returns the API response body.

```typescript
client.profiles.get(profileId: ProfileGetData["path"]["profile_id"], requestOptions?: ResourceRequestOptions & { headers?: Omit<NonNullable<ProfileGetData["headers"]>, "x-notte-api-key">; }): Promise<ProfileResponse>;
```

### list

profileList: /profiles. Returns the API response body.

```typescript
client.profiles.list(query?: ProfileListData["query"], requestOptions?: ResourceRequestOptions & { headers?: Omit<NonNullable<ProfileListData["headers"]>, "x-notte-api-key">; }): Promise<PaginatedResponseProfileResponse>;
```

### sessionConfigDelete

profileSessionConfigDelete: /profiles/\{profile\_id}/session-config. Returns the API response body.

```typescript
client.profiles.sessionConfigDelete(profileId: ProfileSessionConfigDeleteData["path"]["profile_id"], requestOptions?: ResourceRequestOptions & { headers?: Omit<NonNullable<ProfileSessionConfigDeleteData["headers"]>, "x-notte-api-key">; }): Promise<ProfileSessionConfigResponse>;
```

### sessionConfigGet

profileSessionConfigGet: /profiles/\{profile\_id}/session-config. Returns the API response body.

```typescript
client.profiles.sessionConfigGet(profileId: ProfileSessionConfigGetData["path"]["profile_id"], requestOptions?: ResourceRequestOptions & { headers?: Omit<NonNullable<ProfileSessionConfigGetData["headers"]>, "x-notte-api-key">; }): Promise<ProfileSessionConfigResponse>;
```

### sessionConfigSet

profileSessionConfigSet: /profiles/\{profile\_id}/session-config. Returns the API response body.

```typescript
client.profiles.sessionConfigSet(profileId: ProfileSessionConfigSetData["path"]["profile_id"], body: ProfileSessionConfigSetData["body"], requestOptions?: ResourceRequestOptions & { headers?: Omit<NonNullable<ProfileSessionConfigSetData["headers"]>, "x-notte-api-key">; }): Promise<ProfileSessionConfigResponse>;
```

### stateSet

profileStateSet: /profiles/\{profile\_id}/state. Returns the API response body.

```typescript
client.profiles.stateSet(profileId: ProfileStateSetData["path"]["profile_id"], body: ProfileStateSetData["body"], requestOptions?: ResourceRequestOptions & { headers?: Omit<NonNullable<ProfileStateSetData["headers"]>, "x-notte-api-key">; }): Promise<ProfileStateImportResponse>;
```

## client.sessions

Method signatures, arguments, and return types for client.sessions API operations.

Client-bound session API operations. `list()` retains its array return value.

These operations use the configured client's authentication and transport. Signatures below preserve positional arguments, optional parameters, and return types. See the [OpenAPI schema](https://api.notte.cc/openapi.json) for HTTP request and response fields.

### list

```typescript
client.sessions.list(options?: SessionListOptions): Promise<SessionResponse[]>;
```

### steps

One page of the session's steps (`{ steps, next_cursor }`), from
`GET /sessions/{session_id}/steps`. Each step has the shape of an item of
`status().steps`. Pass `next_cursor` back as `cursor`, as is, for the next
page; it is `null` on the last page. A `NotteAPIError` with status 400 means
the cursor is no longer valid: restart from the first page (no `cursor`).

```typescript
client.sessions.steps(sessionId: string, options?: SessionStepsOptions): Promise<SessionStepsResponse>;
```

### iterSteps

Every step of the session, following `next_cursor` page by page. A cursor
that is no longer valid stops the iteration with the 400 `NotteAPIError`,
after the steps already yielded; start a new iteration to read them again.

```typescript
for await (const step of client.sessions.iterSteps(sessionId, { limit: 50 })) {
  console.log(step);
}
```

```typescript
client.sessions.iterSteps(sessionId: string, options?: SessionStepsIterOptions): AsyncGenerator<SessionStep, void, undefined>;
```

### act

pageAct: /sessions/\{session\_id}/page/act. Returns the API response body.

```typescript
client.sessions.act(sessionId: PageActData["path"]["session_id"], body: PageActData["body"], query?: PageActData["query"], requestOptions?: ResourceRequestOptions & { headers?: Omit<NonNullable<PageActData["headers"]>, "x-notte-api-key">; }): Promise<ActResult>;
```

### authReadiness

sessionAuthReadiness: /sessions/\{session\_id}/auth. Returns the API response body.

```typescript
client.sessions.authReadiness(sessionId: SessionAuthReadinessData["path"]["session_id"], requestOptions?: ResourceRequestOptions & { headers?: Omit<NonNullable<SessionAuthReadinessData["headers"]>, "x-notte-api-key">; }): Promise<ManagedAuthReadiness>;
```

### check

pageCheck: /sessions/\{session\_id}/page/check. Returns the API response body.

```typescript
client.sessions.check(sessionId: PageCheckData["path"]["session_id"], body: PageCheckData["body"], query?: PageCheckData["query"], requestOptions?: ResourceRequestOptions & { headers?: Omit<NonNullable<PageCheckData["headers"]>, "x-notte-api-key">; }): Promise<CheckResponse>;
```

### choose

pageChoose: /sessions/\{session\_id}/page/choose. Returns the API response body.

```typescript
client.sessions.choose(sessionId: PageChooseData["path"]["session_id"], body: PageChooseData["body"], query?: PageChooseData["query"], requestOptions?: ResourceRequestOptions & { headers?: Omit<NonNullable<PageChooseData["headers"]>, "x-notte-api-key">; }): Promise<Choice>;
```

### createPayment

createPayment: /sessions/\{session\_id}/payments. Returns the API response body.

```typescript
client.sessions.createPayment(sessionId: CreatePaymentData["path"]["session_id"], body: CreatePaymentData["body"], query: CreatePaymentData["query"], requestOptions: ResourceRequestOptions & { headers: Omit<NonNullable<CreatePaymentData["headers"]>, "x-notte-api-key">; }): Promise<PaymentResponse>;
```

### debugInfo

sessionDebugInfo: /sessions/\{session\_id}/debug. Returns the API response body.

```typescript
client.sessions.debugInfo(sessionId: SessionDebugInfoData["path"]["session_id"], requestOptions?: ResourceRequestOptions & { headers?: Omit<NonNullable<SessionDebugInfoData["headers"]>, "x-notte-api-key">; }): Promise<SessionDebugResponse>;
```

### deleteSessionFile

deleteSessionFile: /sessions/\{session\_id}/files/\{file\_id}. Returns the API response body.

```typescript
client.sessions.deleteSessionFile(sessionId: DeleteSessionFileData["path"]["session_id"], fileId: DeleteSessionFileData["path"]["file_id"], requestOptions?: ResourceRequestOptions & { headers?: Omit<NonNullable<DeleteSessionFileData["headers"]>, "x-notte-api-key">; }): Promise<void>;
```

### downloadSessionFile

downloadSessionFile: /sessions/\{session\_id}/files/\{file\_id}. Returns the API response body.

```typescript
client.sessions.downloadSessionFile(sessionId: DownloadSessionFileData["path"]["session_id"], fileId: DownloadSessionFileData["path"]["file_id"], requestOptions?: ResourceRequestOptions & { headers?: Omit<NonNullable<DownloadSessionFileData["headers"]>, "x-notte-api-key">; }): Promise<unknown>;
```

### execute

pageExecute: /sessions/\{session\_id}/page/execute. Returns the API response body.

```typescript
client.sessions.execute(sessionId: PageExecuteData["path"]["session_id"], body: PageExecuteData["body"], query?: PageExecuteData["query"], requestOptions?: ResourceRequestOptions & { headers?: Omit<NonNullable<PageExecuteData["headers"]>, "x-notte-api-key">; }): Promise<ApiExecutionResponse>;
```

### executeSessionFile

executeSessionFile: /sessions/\{session\_id}/page/execute/file. Returns the API response body.

```typescript
client.sessions.executeSessionFile(sessionId: ExecuteSessionFileData["path"]["session_id"], body: ExecuteSessionFileData["body"], query?: ExecuteSessionFileData["query"], requestOptions?: ResourceRequestOptions & { headers?: Omit<NonNullable<ExecuteSessionFileData["headers"]>, "x-notte-api-key">; }): Promise<ApiExecutionResponse>;
```

### getCookies

sessionCookiesGet: /sessions/\{session\_id}/cookies. Returns the API response body.

```typescript
client.sessions.getCookies(sessionId: SessionCookiesGetData["path"]["session_id"], query?: SessionCookiesGetData["query"], requestOptions?: ResourceRequestOptions & { headers?: Omit<NonNullable<SessionCookiesGetData["headers"]>, "x-notte-api-key">; }): Promise<GetCookiesResponse>;
```

### getSessionScript

getSessionScript: /sessions/\{session\_id}/workflow/code. Returns the API response body.

```typescript
client.sessions.getSessionScript(sessionId: GetSessionScriptData["path"]["session_id"], query: GetSessionScriptData["query"], requestOptions?: ResourceRequestOptions & { headers?: Omit<NonNullable<GetSessionScriptData["headers"]>, "x-notte-api-key">; }): Promise<AgentFunctionCodeResponse>;
```

### listSessionFiles

listSessionFiles: /sessions/\{session\_id}/files. Returns the API response body.

```typescript
client.sessions.listSessionFiles(sessionId: ListSessionFilesData["path"]["session_id"], query?: ListSessionFilesData["query"], requestOptions?: ResourceRequestOptions & { headers?: Omit<NonNullable<ListSessionFilesData["headers"]>, "x-notte-api-key">; }): Promise<SessionFilesPage>;
```

### mouseReplay

sessionMouseReplay: /sessions/\{session\_id}/replay/mouse. Returns the API response body.

```typescript
client.sessions.mouseReplay(sessionId: SessionMouseReplayData["path"]["session_id"], query?: SessionMouseReplayData["query"], requestOptions?: ResourceRequestOptions & { headers?: Omit<NonNullable<SessionMouseReplayData["headers"]>, "x-notte-api-key">; }): Promise<MouseReplayPage>;
```

### networkLogs

sessionNetworkLogs: /sessions/\{session\_id}/network/logs. Returns the API response body.

```typescript
client.sessions.networkLogs(sessionId: SessionNetworkLogsData["path"]["session_id"], query?: SessionNetworkLogsData["query"], requestOptions?: ResourceRequestOptions & { headers?: Omit<NonNullable<SessionNetworkLogsData["headers"]>, "x-notte-api-key">; }): Promise<NetworkLogsResponse>;
```

### observe

pageObserve: /sessions/\{session\_id}/page/observe. Returns the API response body.

```typescript
client.sessions.observe(sessionId: PageObserveData["path"]["session_id"], body: PageObserveData["body"], query?: PageObserveData["query"], requestOptions?: ResourceRequestOptions & { headers?: Omit<NonNullable<PageObserveData["headers"]>, "x-notte-api-key">; }): Promise<Observation>;
```

### offset

sessionOffset: /sessions/\{session\_id}/offset. Returns the API response body.

```typescript
client.sessions.offset(sessionId: SessionOffsetData["path"]["session_id"], query?: SessionOffsetData["query"], requestOptions?: ResourceRequestOptions & { headers?: Omit<NonNullable<SessionOffsetData["headers"]>, "x-notte-api-key">; }): Promise<SessionOffsetResponse>;
```

### pageScreenshot

pageScreenshot: /sessions/\{session\_id}/page/screenshot. Returns the API response body.

```typescript
client.sessions.pageScreenshot(sessionId: PageScreenshotData["path"]["session_id"], query?: PageScreenshotData["query"], requestOptions?: ResourceRequestOptions & { headers?: Omit<NonNullable<PageScreenshotData["headers"]>, "x-notte-api-key">; }): Promise<unknown>;
```

### profilePreview

sessionProfilePreview: /sessions/\{session\_id}/profile-preview. Returns the API response body.

```typescript
client.sessions.profilePreview(sessionId: SessionProfilePreviewData["path"]["session_id"], query?: SessionProfilePreviewData["query"], requestOptions?: ResourceRequestOptions & { headers?: Omit<NonNullable<SessionProfilePreviewData["headers"]>, "x-notte-api-key">; }): Promise<SessionProfilePreviewResponse>;
```

### replay

sessionReplay: /sessions/\{session\_id}/replay. Returns the API response body.

```typescript
client.sessions.replay(sessionId: SessionReplayData["path"]["session_id"], requestOptions?: ResourceRequestOptions & { headers?: Omit<NonNullable<SessionReplayData["headers"]>, "x-notte-api-key">; }): Promise<ReplayResponse>;
```

### saveProfile

sessionProfileSave: /sessions/\{session\_id}/profile/save. Returns the API response body.

```typescript
client.sessions.saveProfile(sessionId: SessionProfileSaveData["path"]["session_id"], body: SessionProfileSaveData["body"], requestOptions?: ResourceRequestOptions & { headers?: Omit<NonNullable<SessionProfileSaveData["headers"]>, "x-notte-api-key">; }): Promise<ProfileResponse>;
```

### scrape

pageScrape: /sessions/\{session\_id}/page/scrape. Returns the API response body.

```typescript
client.sessions.scrape(sessionId: PageScrapeData["path"]["session_id"], body: PageScrapeData["body"], query?: PageScrapeData["query"], requestOptions?: ResourceRequestOptions & { headers?: Omit<NonNullable<PageScrapeData["headers"]>, "x-notte-api-key">; }): Promise<DataSpace>;
```

### setCookies

sessionCookiesSet: /sessions/\{session\_id}/cookies. Returns the API response body.

```typescript
client.sessions.setCookies(sessionId: SessionCookiesSetData["path"]["session_id"], body: SessionCookiesSetData["body"], query?: SessionCookiesSetData["query"], requestOptions?: ResourceRequestOptions & { headers?: Omit<NonNullable<SessionCookiesSetData["headers"]>, "x-notte-api-key">; }): Promise<ExecutionResponse>;
```

### start

sessionStart: /sessions/start. Returns the API response body.

```typescript
client.sessions.start(body: SessionStartData["body"], requestOptions?: ResourceRequestOptions & { headers?: Omit<NonNullable<SessionStartData["headers"]>, "x-notte-api-key">; }): Promise<SessionResponse>;
```

### status

sessionStatus: /sessions/\{session\_id}. Returns the API response body.

```typescript
client.sessions.status(sessionId: SessionStatusData["path"]["session_id"], requestOptions?: ResourceRequestOptions & { headers?: Omit<NonNullable<SessionStatusData["headers"]>, "x-notte-api-key">; }): Promise<SessionResponse>;
```

### stop

sessionStop: /sessions/\{session\_id}/stop. Returns the API response body.

```typescript
client.sessions.stop(sessionId: SessionStopData["path"]["session_id"], query?: SessionStopData["query"], requestOptions?: ResourceRequestOptions & { headers?: Omit<NonNullable<SessionStopData["headers"]>, "x-notte-api-key">; }): Promise<SessionResponse>;
```

### uploadSessionFile

uploadSessionFile: /sessions/\{session\_id}/files. Returns the API response body.

```typescript
client.sessions.uploadSessionFile(sessionId: UploadSessionFileData["path"]["session_id"], body: UploadSessionFileData["body"], requestOptions?: ResourceRequestOptions & { headers?: Omit<NonNullable<UploadSessionFileData["headers"]>, "x-notte-api-key">; }): Promise<SessionFile>;
```

## client.vaults

Method signatures, arguments, and return types for client.vaults API operations.

Client-bound vault API operations. `list()` retains its array return value.

These operations use the configured client's authentication and transport. Signatures below preserve positional arguments, optional parameters, and return types. See the [OpenAPI schema](https://api.notte.cc/openapi.json) for HTTP request and response fields.

### list

```typescript
client.vaults.list(options?: VaultListOptions): Promise<Vault[]>;
```

### create

vaultCreate: /vaults/create. Returns the API response body.

```typescript
client.vaults.create(body: VaultCreateData["body"], requestOptions?: ResourceRequestOptions & { headers?: Omit<NonNullable<VaultCreateData["headers"]>, "x-notte-api-key">; }): Promise<Vault>;
```

### credentialsAdd

vaultCredentialsAdd: /vaults/\{vault\_id}/credentials. Returns the API response body.

```typescript
client.vaults.credentialsAdd(vaultId: VaultCredentialsAddData["path"]["vault_id"], body: VaultCredentialsAddData["body"], requestOptions?: ResourceRequestOptions & { headers?: Omit<NonNullable<VaultCredentialsAddData["headers"]>, "x-notte-api-key">; }): Promise<AddCredentialsResponse>;
```

### credentialsDelete

vaultCredentialsDelete: /vaults/\{vault\_id}/credentials. Returns the API response body.

```typescript
client.vaults.credentialsDelete(vaultId: VaultCredentialsDeleteData["path"]["vault_id"], query: VaultCredentialsDeleteData["query"], requestOptions?: ResourceRequestOptions & { headers?: Omit<NonNullable<VaultCredentialsDeleteData["headers"]>, "x-notte-api-key">; }): Promise<DeleteCredentialsResponse>;
```

### credentialsGet

vaultCredentialsGet: /vaults/\{vault\_id}/credentials. Returns the API response body.

```typescript
client.vaults.credentialsGet(vaultId: VaultCredentialsGetData["path"]["vault_id"], query: VaultCredentialsGetData["query"], requestOptions?: ResourceRequestOptions & { headers?: Omit<NonNullable<VaultCredentialsGetData["headers"]>, "x-notte-api-key">; }): Promise<GetCredentialsResponse>;
```

### credentialsList

vaultCredentialsList: /vaults/\{vault\_id}. Returns the API response body.

```typescript
client.vaults.credentialsList(vaultId: VaultCredentialsListData["path"]["vault_id"], requestOptions?: ResourceRequestOptions & { headers?: Omit<NonNullable<VaultCredentialsListData["headers"]>, "x-notte-api-key">; }): Promise<ListCredentialsResponse>;
```

### creditCardDelete

vaultCreditCardDelete: /vaults/\{vault\_id}/card. Returns the API response body.

```typescript
client.vaults.creditCardDelete(vaultId: VaultCreditCardDeleteData["path"]["vault_id"], requestOptions?: ResourceRequestOptions & { headers?: Omit<NonNullable<VaultCreditCardDeleteData["headers"]>, "x-notte-api-key">; }): Promise<DeleteCreditCardResponse>;
```

### creditCardGet

vaultCreditCardGet: /vaults/\{vault\_id}/card. Returns the API response body.

```typescript
client.vaults.creditCardGet(vaultId: VaultCreditCardGetData["path"]["vault_id"], requestOptions?: ResourceRequestOptions & { headers?: Omit<NonNullable<VaultCreditCardGetData["headers"]>, "x-notte-api-key">; }): Promise<GetCreditCardResponse>;
```

### creditCardSet

vaultCreditCardSet: /vaults/\{vault\_id}/card. Returns the API response body.

```typescript
client.vaults.creditCardSet(vaultId: VaultCreditCardSetData["path"]["vault_id"], body: VaultCreditCardSetData["body"], requestOptions?: ResourceRequestOptions & { headers?: Omit<NonNullable<VaultCreditCardSetData["headers"]>, "x-notte-api-key">; }): Promise<AddCreditCardResponse>;
```

### delete

vaultDelete: /vaults/\{vault\_id}. Returns the API response body.

```typescript
client.vaults.delete(vaultId: VaultDeleteData["path"]["vault_id"], requestOptions?: ResourceRequestOptions & { headers?: Omit<NonNullable<VaultDeleteData["headers"]>, "x-notte-api-key">; }): Promise<DeleteVaultResponse>;
```

### update

vaultUpdate: /vaults/\{vault\_id}. Returns the API response body.

```typescript
client.vaults.update(vaultId: VaultUpdateData["path"]["vault_id"], body: VaultUpdateData["body"], requestOptions?: ResourceRequestOptions & { headers?: Omit<NonNullable<VaultUpdateData["headers"]>, "x-notte-api-key">; }): Promise<Vault>;
```
