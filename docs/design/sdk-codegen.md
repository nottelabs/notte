# SDK generation ownership

Both SDKs generate public resource methods from the committed `openapi/openapi.json`
and shared `openapi/resources.json`. Node's camelCase names are canonical; Python
converts them to snake_case. Every spec operation must be mapped or explicitly
excluded. Both generators reject uncovered or stale mappings. Python's resource
membership is derived from this table, including each entry's `aliases`
(`sessions.upload_session_file` and the other session-file aliases).

Every mapped operation has a factory in `operations.py`, so no client spells out a path
the spec describes. A `pythonImplementation` reason keeps only the entry's primary
method hand-written, where an existing Python method of the same name has another
signature or behavior: `files.upload` / `files.download` (local paths), `functions.update`
(positional `restricted`) and `functions.run_start` (streams the unpublished
`runs/{run_id}` route). Their factories and aliases are still generated.

Python generates multipart bodies (file fields are local paths, sent with
`BaseClient._request_upload`), binary responses with `pythonBinaryResponse`
(`BaseClient._request_bytes`), and the page operations `sessions.scrape`, `observe` and
`execute`, which keep their core request and response types and reuse the core-bound
factories of `endpoints.py`.

`pythonHiddenKeywords` lists request fields (query parameters or body properties) the
Python keywords leave out. The OpenAPI refresh adds an optional field the API adds to a
mapped operation only when the generator cannot express its annotation, as listed by
`generate_sdk_endpoints.py --unsupported-keywords`; other new fields become keywords. A
pull request that adds a `KEYWORD_ANNOTATIONS` entry can remove the name. The generator
rejects a name the operation's request no longer has.

Python's generated methods own API summary/description docstrings, telemetry event
names and list-item unwrapping. `pythonUnwrapItems` preserves the existing Python
list results; function listings keep their page envelopes. Node retains its existing
method names and session-file entry points, and also exposes `client.files`.
The table's Node aliases retain that existing public surface, rather than introduce
deprecated Python aliases. Breaking Python renames are in
`packages/notte-sdk/CHANGELOG.md`.

## Hybrid model ownership

`datamodel-code-generator==0.86.0` generates plain Pydantic models, query models and
inline bodies. Its enum options are `--enum-field-as-literal all`,
`--use-specialized-enum` and `--capitalise-enum-members`; named component enums opt
out of literal generation in temporary generator input. The committed spec is not
modified by generation.

`CORE_MODELS` and `MODEL_OVERRIDES` in `scripts/generate_sdk_endpoints.py` map schema
names to core imports for existing behavior: session requests/responses, proxies,
cookies, profile configuration, credentials, function response aliases and nested
metadata, email links, replay downloads, debug websocket URLs and managed-auth
readiness. Page actions, observations, execution and structured scrape data stay
in core and continue to use `PageClient`, shared with local sessions. Generated
plain copies remain private coverage artifacts and are not substituted at these
public boundaries.

Explicit validated core construction retains its validation. Cloud resource calls
use raw request serialization and send caller fields, including invalid values,
to API validation. Opt-in core `from_raw` construction preserves nested cookie,
profile and proxy objects without running business validators. Known proxy-country
strings become enum members, preserving string equality and `.value`. Unknown
values remain transportable for server rejection. SDK response context bypasses
credential identity business validation while preserving response schema checks.

The existing `scripts/openapi_contract.py --check` guards core/spec drift; the 35
existing entries are unchanged. Core raw serialization additions count as runtime
code in the revision report, even though they are outside the SDK package.

## Handwritten boundaries

Resource clients retain only IO, orchestration and unpublished routes. Stateful
`NottePersona`, `NotteVault`, `RemoteSession`, `NotteFunction` and `RemoteFileStorage`
keep lifecycle, polling, local files and convenience logic. API-only JSON methods
such as vault update, profile duplication/cookies and function schedules are
generated directly from the shared table, without handwritten forwarding methods.

The remaining compatibility module classes have runtime effects:

- Profiles: non-null independently allocated domain lists, required deletion
  status/message, and public list defaults/excluded SDK-only query fields.
- Run payloads: string upload IDs and the nested response reference shape used by
  the integrity-check/upload path.

Matching request defaults are omitted. Retained Python differences are profile
page size 20 (API 10), active-only function run lists, local browser configuration,
and managed-auth wait control. Node keeps its existing all-run list default.

Python's `PageClient` keeps the CAPTCHA polling, structured-data unwrapping and
observe deprecations shared with local sessions, on the generated page factories; the
plain wire calls are also generated as `sessions.scrape`, `observe` and `execute`, like
Node's cloud session resource. Function execution and file transfer have the same canonical method
names but language-specific streaming/file signatures. Node binary downloads force
blob parsing, so text/JSON files retain their bytes.

## Transport boundary

Only `_transport.py`, `_retry.py`, `errors.py` and `endpoints/base.py` import the HTTP
library (`tests/sdk/test_generated_resource_methods.py` enforces it). Generated code and
the stateful layer use `BaseClient` methods (`request`, `request_list`, `_request_upload`,
`_request_bytes`, `_stream_bytes`, `_request_once`, `_stream_lines`) and the `_transport`
helpers for object storage and public downloads, so the transport can change by editing
those modules only.

## Async resources

Each generated `*Operations` class has an `Async*Operations` twin in the same
`resources.py`, rendered by the same `_method` with `async def` and `await`: same names,
signatures, docstrings and telemetry. `AsyncNotteClient` exposes them. The twin leaves out
the generated methods listed in `ASYNC_PENDING` (empty now): a method goes there while the
hand-written sync client overrides it with more than the wire call and has no async override
yet, since a plain async call under the same name would behave differently.
`tests/sdk/test_async_resources.py` pins that list, requires every other generated method
to have an async twin with the same signature (and the reverse), and sends a sample of
calls plus every async method through both clients to compare the requests.

Sessions have their async stateful layer: `AsyncSessionsClient` (with `AsyncPageClient` as
`page`) overrides the generated twins like `SessionsClient` does, and `AsyncNotteClient.Session`
creates an `AsyncRemoteSession`, with the `RemoteSession` methods as coroutines. Operations
that take several requests (session start retries, the authentication wait, replay polling and
the CAPTCHA loop of `execute`) are generators (see `_flow.py`): they yield the client call or
sleep they need, and `run` or `arun` performs it, so the sync and async sessions share every
decision. `tests/sdk/test_async_sessions.py` pins the methods the async session leaves out
(`apage` and `await_for_auth`) and runs each scenario through both sessions to compare requests,
sleeps and results.

`NotteClient.scrape` and `AsyncNotteClient.scrape` open the same session (`_scrape_session`) with
`with` / `async with`, so a failed scrape still stops it, and run the same `_scrape_flow` on it:
the goto, the check of its result and the scrape. `tests/sdk/test_async_client_scrape.py` compares
their signatures, docstrings and requests.

The ported hand-written resource methods (`AsyncPersonasClient.create_number`,
`delete_number`, `AsyncVaultsClient.get`, `AsyncManagedAuthClient`) subclass the async
generated classes next to their sync twins, and build their requests with the same helpers.
`AsyncNottePersona` and `AsyncNotteVault` have every public `NottePersona` / `NotteVault`
method as a coroutine, except those without I/O (`generate_password`, the `BaseVault`
redaction helpers). They inherit `BasePersona` and `BaseVault`, so polling, credential
tracking and placeholder replacement are the same code. Their sync-named coroutines override
the `asyncio.run` wrappers of those bases. An async constructor cannot call the API, so
`AwaitableResource` runs `start()` on `await obj` and `async with obj`, once.
`tests/sdk/test_async_personas_vaults.py` checks the method list and signatures, and runs
each flow, the polling helpers and their time-outs through both clients.

`AsyncFunctionsClient`, `AsyncFileStorageClient`, `AsyncNotteFunction` and
`AsyncRemoteFileStorage` are the hand-written async twins of the functions and files layer,
next to their sync classes. The logic stays in helpers both call: run-stream decoding
(`_RunEvents`), run-payload spooling, checksums and download verification
(`endpoints/run_payloads.py`), and request building. The async side does every local file
read and write in a worker thread. httpx encodes a multipart body synchronously even on
`AsyncClient`, so `AsyncBaseClient._request_upload` reads each upload whole in a thread first.
Object storage has async twins (`aput_object`, `aget_object`, `aget_text`) with the same
rules: a separate client, no API headers, no redirects. `aput_object` streams the payload from
a thread with an explicit `Content-Length`. `tests/sdk/test_async_functions_files.py` runs each
flow through both clients and compares the API and storage requests and results.

`AsyncBaseClient` (in `endpoints/base.py`) mirrors `BaseClient` method for method,
including `_stream_bytes`, `_request_once` and `_stream_lines` for the async stateful layer.
Both inherit `_ClientCore`, which owns headers, paths and every response check; the async
transport in `_transport.py` shares retry decisions (`_RetryBudget`), error translation,
handshake recovery, encoding and line splitting with the sync one. The I/O is hand-written
twice rather than generated from one source: it is small, its sync and async lifecycles
differ (thread lock and fork handling versus event-loop binding and `ResourceWarning`),
and the sync transport stays unchanged. `tests/sdk/test_async_transport.py` runs each
retry, deadline, redirect, error and handshake scenario through both and compares them.

## Unpublished routes

Backend should publish these routes; none is added to the committed spec here:

- `POST` and `DELETE /personas/{id}/sms/number`.
- `GET /sessions/{id}/debug/tab`.
- `POST /functions/{id}/runs/create` and `POST /functions/{id}/runs/{run_id}`.
- `POST /managed-auth/connections/{id}/check`, `/refresh`, `/reauthenticate`.
- `GET /managed-auth/operations/{id}`.
- `GET /sessions/{id}/steps` (`sessions.steps`, `sessions.iter_steps`; Node `sessions.steps`,
  `sessions.iterSteps`); the API is adding it.

## Generation and gates

`make sdk-codegen` generates Python models and endpoints from the committed spec.
`make sdk-codegen-check` verifies freshness and contracts. Node uses `npm run
generate --prefix node-sdk`, typecheck and unit tests. `npm run docs:generate
--prefix node-sdk` updates TypeScript references; `npm run docs:check --prefix
node-sdk` verifies them. Both Python and Node codegen checks enforce naming coverage.

Run pinned all-files pre-commit, `make docs-check`, and `python -m unittest discover
-s docs/src/sniptest -p 'test_*.py'`, plus the offline Python suite and matching
staging integration tests. Docs examples remain paired under `docs/src/testers`.
Keep the spec unchanged for this revision; a later OpenAPI refresh must regenerate
both SDKs and references together.
