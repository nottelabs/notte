# One source of truth for the API wire models

Status: in progress (branch `v2-openapi-types`). Decided on 2026-10-12.

## Summary

The pydantic models that describe the Notte API's requests and responses live in
**`notte_core.types`**. They are the single source of truth:

```
notte_core.types ──► notte-api (FastAPI) ──► openapi.json ──► node-sdk (generated)
        │
        └──► notte-sdk (`notte_sdk.types` re-exports them), notte-browser
```

- **notte-api** imports these models for its endpoints, and FastAPI renders them into
  `openapi.json`. The API changes a model by changing it in notte (the backend's daily
  dependency bump picks it up), never by subclassing or redeclaring it locally.
- **The Python SDK** uses the same classes, so it can't drift from the API. No models are
  generated for Python; its endpoint layer is (see [sdk-generated-endpoints.md](sdk-generated-endpoints.md)). `notte_sdk.types` stays a public re-export, so imports keep working.
- **The Node SDK** is generated from `openapi.json`, as today.
- **A contract check** catches the remaining drift: the API extending or redeclaring a
  model instead of changing it here.

## Why not generate the Python SDK from `openapi.json`

About 43 notte-api modules import their models from `notte_sdk.types`, so the spec is
built from the SDK's own models. Generating the SDK from the spec would be circular:
`types.py → notte-api → openapi.json → generated types → types.py`. The drift we saw comes from
the backend extending SDK models locally instead of changing them upstream, for example:

```python
class PersonaResponse(_SdkPersonaResponse):
    """Local extension of the SDK's `PersonaResponse` for API-only fields. [...]
    Once the external notte-sdk publishes these fields this class can be deleted [...]"""
    name: str | None = None
    created_at: dt.datetime
```

Moving the models to notte-core and making the API use them as-is removes that loop. The
alternative (the API owns its models in the monorepo, and both SDKs are generated from the
spec) would mean rewriting those backend modules and maintaining a Python code generator.

## Pieces

| Piece | Where |
| --- | --- |
| Wire models | `packages/notte-core/src/notte_core/types.py` (moved from `notte_sdk/types.py`; `notte_sdk.types` re-exports it) |
| Spec snapshot | `openapi/openapi.json` at the repo root, so node-sdk can use the same file |
| Contract check | `scripts/openapi_contract.py --check`: diffs every model against the schema of the same name (fields, required, nullable). Known drift is listed in `openapi/known_drift.txt`; anything new fails. Runs as the `openapi-contract` pre-commit hook, so CI enforces it offline |
| Schema refresh | `.github/workflows/openapi-bump.yml`, started whenever the API's schema changes and 3x/day: read the schema published on the `openapi-schema` branch, skip what the SDKs don't cover yet (`scripts/openapi_auto_skip.py`, below), regenerate both SDKs and TypeScript docs, and open or refresh `chore/bump-openapi`. If the skip step finds a new or newly required request field, or a generator or the contract check fails, the PR is a draft with the failure in its body and the run fails. Runs skip the PR while it has manual commits; `openapi-bump-resume.yml` starts the refresh again once that PR merges or closes, or hourly, while the published schema differs from main's snapshot. Guarded to `nottelabs/notte`; use `make openapi-refresh` locally in v2 |
| Release gate | `make openapi-check-prod` in `pypi-release.yml`: run the contract check against `https://api.notte.cc` before publishing |
| Make targets | `make openapi-check`, `make openapi-refresh [OPENAPI_URL=...]` (fetch + both SDKs), `make openapi-fetch [OPENAPI_URL=...]` (snapshot only), `make openapi-check-prod`; `--update-baseline` records drift on purpose |
| Python SDK endpoints | `scripts/generate_sdk_endpoints.py` generates `notte_sdk/_generated/endpoints.py` (endpoints only, bound to these models by schema name) from the same snapshot; see [sdk-generated-endpoints.md](sdk-generated-endpoints.md) |

## Developer loop

1. Change the model in `notte_core.types` (new field, new request) and merge it in notte.
2. notte-api picks it up (daily dependency bump, or bump it in the same change) and uses
   the model in its endpoint.
3. Once the API change merges, its schema is published on the `openapi-schema` branch and
   `openapi-bump` refreshes the snapshot; the contract and both SDKs are regenerated together. Review the contract report and generated diffs
   before merging the refresh PR.

If the API ships a field without step 1, the refresh records it as known drift when it is
an optional field the model lacks (`<Model>: api-only field <name>`); responses ignore unknown
fields and requests can leave it out. Any other drift (a required API-only field, an SDK-only
field, a required or nullable mismatch) fails the contract check and shows exactly which model
drifted.

### What the refresh skips by itself

So that a schema which only adds things lands without a person, `scripts/openapi_auto_skip.py`
runs before the generators and compares the new snapshot with main's:

| Addition | Skipped as |
| --- | --- |
| Operation with no `openapi/resources.json` entry | `{"exclude": "New in the API; no SDK wrapper yet."}`: no resource method, only the generated low-level call |
| Optional query parameter or body property of a mapped operation | Nothing: it becomes a Python keyword, as without the script. Only when the Python generator cannot express its annotation (for example a `dict` of a constrained string, which datamodel-codegen emits as a type alias) is its name added to the entry's `pythonHiddenKeywords`: no Python keyword |
| Optional field the API has and the wire model lacks | A `<Model>: api-only field <name>` line in `openapi/known_drift.txt` |

To know which new fields the Python keywords cannot express, the script regenerates the Python
models and runs `scripts/generate_sdk_endpoints.py --unsupported-keywords`, which renders the
resources as usual but lists every such field by operation instead of failing on the first one.
It runs once, before the generators; a field that is not new is never hidden, so generation keeps
failing on it, and if the check itself fails nothing is hidden and the PR stays a draft.

The PR body lists everything skipped. A request field or header of a mapped operation that is
new and required, or became required, cannot be skipped (existing SDK calls do not send it), nor
can the first query parameter or request body of a mapped operation (the Node method's arguments
would shift), and an operation the API removed keeps
its entry, which fails both generators; both leave the PR a draft. Supporting a skipped
operation or field later is a normal pull request that removes the `exclude`, the
`pythonHiddenKeywords` name (with a `KEYWORD_ANNOTATIONS` entry in the generator) or the baseline line.

## Known drift (staging, 2026-10-12)

35 entries in `openapi/known_drift.txt` (as of 2026-10-13), mostly:

| Model | Drift |
| --- | --- |
| Function and function-run models | `GetFunctionResponse` lacks 10 API fields (`published`, `required_secrets`, `source`, `schedule_*`, ...), `GetFunctionRunResponse` lacks `function_version`, `payloads`, `payload_urls`, `stopped_at` |
| `RunFunctionRequest` | `callback_url` missing; `variables` optional in the API, required here |
| `ManagedAuthOperation` | API returns required `created_at`, `updated_at` |
| `ReplayResponse` | `expires_at` required in the API, optional here |
| `SessionStartRequest` | API accepts `demonstrate` |
| Removed in v2 | `ScrapeRequest.only_images`, `SessionStartRequest.screenshot_type` (the API still accepts them) |

A property the model reads through an alias is not drift: the check matches each API
property against a field's name, `alias` and `validation_alias` choices. So the legacy
`workflow_id` / `workflow_run_id` the API still returns next to `function_id` /
`function_run_id`, and the `timeout_minutes` key of `SessionResponse`, are compatible.

Fixed while building this: `PersonaCreateRequest.name` (the SDK rejected
`persona.create(name=...)` before sending it) and `PersonaResponse.name` / `created_at`.

## Migration plan

1. **This PR**: move the models to notte-core, add the snapshot, contract check,
   staging refresh and release gate.
2. ~~notte-api: rename `workflow_id` → `function_id` on the wire.~~ Not needed: responses already
   return both names and requests accept either (dropped with monorepo#3307 on 2026-10-13).
3. Shrink the baseline: add the missing fields to the models here, then delete the
   backend's local subclasses (`PersonaResponse`, ...) so it imports `notte_core.types` directly.
4. node-sdk now generates from `openapi/openapi.json` instead of live staging, so both SDKs and
   their CI pin the same spec; the two refresh workflows are consolidated into `openapi-bump`.
5. Split `notte_core.types` by resource (sessions, personas, vaults, functions, files,
   profiles, scrape) once the move has settled.

## Risks

- **Stricter models.** Adding API-required fields (e.g. `PersonaResponse.created_at`)
  breaks code that builds these models by hand (tests, mocks).
- **Staging ahead of production.** The release gate blocks a PyPI release whose models
  production doesn't serve yet.
- **Backend on 1.x.** notte-api still pins notte 1.x, where the models live in
  `notte_sdk.types`. Its move to v2 must switch its imports to `notte_core.types` and
  delete its local model extensions (step 3).
- **`-Input` / `-Output` schemas.** FastAPI splits a model used in both directions into two
  schemas; the contract check matches either name.
