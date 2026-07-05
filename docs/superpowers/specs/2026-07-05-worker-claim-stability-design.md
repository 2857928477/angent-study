# Worker Claim Stability Design

## Context

The learning assistant platform already supports:

- workspace-isolated document upload and storage
- background document ingestion through FastAPI background tasks
- document parsing, OCR fallback, chunk generation, vector indexing, and preview metadata writeback
- duplicate upload detection, filename-based refresh, document rename, and single-document or workspace reindex

The current gap is minimal background job stability. `run_document_job()` opens a fresh session and skips obviously stale jobs, but it still depends on reading the current document status and then entering the pipeline. The pipeline itself sets the document to `processing` after it starts. That leaves a narrow race where two workers triggered for the same document can both observe `pending` closely enough to begin work, clear chunks twice, and duplicate ingestion effort.

This is still within the current-phase scope from the project report because it is not a new worker system. It is a stability closeout for the existing `document_jobs` path.

## Goal

Ensure a document job is claimed exactly once per `pending` transition so that only one worker instance can process a given document at a time, while preserving the current upload, rename, reindex, and MCP call contracts.

## Scope

This design covers:

- adding an atomic claim step before a worker runs document ingestion
- moving `processing` state ownership out of the pipeline entry and into the worker claim flow
- keeping current API and MCP entry points unchanged while making duplicate background triggers safe
- adding direct regression tests for claim behavior and current caller flows

This design does not cover:

- a new task queue
- distributed locking
- a new database table
- worker retries, dead-letter handling, or monitoring
- product changes to chat, summary, recommendation, or advanced UI behavior

## Alternatives Considered

### 1. Worker-Side Atomic Claim

Claim the document with a conditional database update before entering the pipeline. Only the worker that successfully changes the row from `pending` to `processing` continues.

Pros:

- fixes the race at the narrowest stable boundary
- keeps all existing callers unchanged
- matches the current-phase requirement for a minimal background task stability closeout

Cons:

- only addresses single-document claim stability, not broader queue features

### 2. API-Side De-Duped Scheduling

Try to prevent duplicate background scheduling from upload, rename, and reindex endpoints.

Pros:

- simpler at call sites

Cons:

- does not protect against duplicate worker execution from any other trigger path
- leaves the core worker race unresolved

### 3. External Queue or Lock Service

Introduce a dedicated queue or lock layer.

Pros:

- broader concurrency control

Cons:

- clearly out of current scope
- adds infrastructure the project report explicitly postpones

## Recommended Approach

Use worker-side atomic claim.

Add a helper that performs a conditional update such as:

- match `document_id`
- require `status == pending`
- set `status = processing`
- refresh `updated_at`

If the update affects zero rows, the worker treats the job as already claimed or stale and returns without side effects. If the update succeeds, the worker loads the document in the same session and passes control to the existing processing pipeline.

This approach is preferred because it stabilizes the current worker path without changing the public behavior of upload, rename, reindex, or MCP import flows.

## Architecture Changes

### Document State Helper

Add a helper in the document service layer for atomic claiming, for example:

- `claim_pending_document(session, document_id) -> Document | None`

Behavior:

- return the refreshed `Document` if the row was successfully claimed
- return `None` if the document is missing or no longer `pending`

This keeps state transition logic in the service layer instead of spreading it across API and worker modules.

### Worker Flow

Update `backend/app/workers/document_jobs.py` so:

1. `run_document_job()` still builds runtime dependencies and opens a fresh session.
2. `process_document_job()` first calls the claim helper.
3. If claim fails, return `None`.
4. If claim succeeds, call the pipeline.

The worker remains the only place responsible for moving a queued document from `pending` to `processing`.

### Processing Pipeline

Update `backend/app/services/pipeline.py` so `process_document()` no longer performs the initial `pending -> processing` transition itself.

The pipeline should assume:

- the document exists
- the document has already been claimed for processing

The rest of the pipeline remains the same:

- clear existing chunks for the document
- read file bytes
- choose extractor or OCR path
- build ingestion result
- write new chunks
- write success metadata and `completed`
- or write failure metadata and `failed`

### Caller Contracts

No public caller contract changes are needed.

These existing flows should keep their current behavior:

- upload returns `pending` when a new processing run is enqueued
- reindex returns `pending` when a new processing run is enqueued
- rename returns `pending` when a new processing run is enqueued
- duplicate uploads and stale jobs still skip unnecessary processing

The difference is only that duplicate worker execution becomes safe at runtime.

## Data Flow

### Normal Claimed Job

1. API or MCP path sets a document to `pending` and triggers `run_document_job()`.
2. Worker opens a fresh session.
3. Worker atomically claims the row from `pending` to `processing`.
4. Claim succeeds, so the pipeline runs.
5. Pipeline writes chunks and metadata.
6. Document ends as `completed` or `failed`.

### Duplicate Trigger for the Same Document

1. Two worker invocations start for the same `document_id`.
2. Both attempt the conditional claim.
3. Only one update succeeds.
4. The winning worker continues into the pipeline.
5. The losing worker returns `None` immediately.
6. No duplicate chunk clearing or duplicate ingestion occurs.

## Error Handling

- Missing document at claim time returns `None`.
- Non-`pending` document at claim time returns `None`.
- Pipeline exceptions still produce the current `failed` state and error metadata behavior.
- Claim failure is not an error condition; it is a normal stale-job outcome.

## Testing

Add or update backend tests for:

- claiming a `pending` document succeeds exactly once
- a second worker invocation for the same document returns `None` without running the pipeline
- non-`pending` documents still skip processing
- `run_document_job()` with a fresh session still processes a normal pending document successfully
- upload, rename, and reindex behavior remain unchanged from the caller perspective

The regression tests should specifically prove that duplicate worker execution does not call the pipeline twice.

## File Targets

- Modify: `backend/app/services/documents.py`
- Modify: `backend/app/services/pipeline.py`
- Modify: `backend/app/workers/document_jobs.py`
- Test: `backend/tests/test_pipeline_worker.py`
- Test: `backend/tests/test_documents_api.py`

## Constraints

- keep the current public API and MCP contracts unchanged
- do not introduce new infrastructure or background queue technology
- do not add new tables
- stay within current-phase scope: minimal background task stability only
- preserve existing document status values: `pending`, `processing`, `completed`, `failed`

## Acceptance Criteria

- only one worker can claim a given `pending` document processing run
- duplicate worker triggers for the same document return without running the pipeline
- the pipeline still completes normal ingestion and failure writeback correctly after a successful claim
- upload, rename, and reindex flows remain behaviorally compatible for callers
