# Worker Unexpected Failure Fallback Design

## Context

The project report remains the only scope authority for the learning assistant project. The current allowed stage is still limited to:

- local document knowledge-base foundation
- document import and parsing
- retrieval and source tracing
- engineering and runtime foundation

The report explicitly keeps the current development boundary inside:

- index governance stability
- minimal background task chain stability
- document library experience refinement

The current codebase already has a narrow document-ingestion worker flow:

1. upload or reindex marks a document as `pending`
2. `claim_pending_document(...)` transitions one pending document to `processing`
3. `process_document_job(...)` calls `pipeline.process_document(...)`
4. the pipeline currently handles known extraction failures such as OCR errors and missing storage files by writing `failed`
5. the frontend and document detail flow already render `failed` status and `metadata.ocr_error`

This leaves one stability gap inside the current-stage boundary:

- if `pipeline.process_document(...)` raises an unexpected exception after the document has already been claimed as `processing`, the worker currently lets that exception escape
- that can leave the document stuck in `processing`
- a stuck `processing` document conflicts with the project’s current-stage goal of a stable minimal ingestion chain

This design adds only a worker-level fallback for unexpected pipeline failures. It does not introduce retries, queues, monitoring, or a worker platform.

## Goal

Add a minimal worker fallback so that an unexpected exception during document processing cannot leave a claimed document stuck in `processing`.

The fallback should:

- convert the document to `failed`
- preserve the original file
- clear stale extracted-text metadata
- write a readable error message into existing metadata
- keep recovery inside the current manual `reindex` path

## Scope

This design covers:

- worker-level fallback behavior for unexpected pipeline exceptions
- metadata write-back rules when the fallback runs
- status-transition rules for claimed documents
- focused backend tests for `process_document_job(...)` and `run_document_job(...)`

This design does not cover:

- automatic retry
- retry counters
- task queues
- worker monitoring or alerting
- new database fields
- frontend UI changes
- MCP contract changes
- summary, QA, or chat features

## Alternatives Considered

### 1. Fail Closed Immediately at the Worker Layer

If an unexpected exception escapes the pipeline after the document was claimed, catch it in the worker and write `failed` immediately.

Pros:

- smallest change surface
- prevents stuck `processing` documents
- stays inside the current minimal-worker boundary
- reuses existing `failed` UI and metadata display

Cons:

- uses the existing `ocr_error` metadata slot for non-OCR failures
- does not distinguish transient failures from persistent failures

### 2. Return the Document to `pending`

If an unexpected exception escapes the pipeline, reset the document from `processing` back to `pending`.

Pros:

- keeps the document re-runnable without manual intervention

Cons:

- risks repeated failure loops
- makes runtime state less explicit
- behaves more like retry orchestration, which pushes beyond the current stage

### 3. Mixed Failure Policy

Classify exceptions and choose either `failed` or `pending` depending on exception type.

Pros:

- more flexible

Cons:

- needs exception taxonomy and policy rules the current system does not have
- increases test and implementation complexity
- expands beyond the current minimal stability fix

## Recommended Approach

Use the fail-closed worker fallback.

The project already treats known processing failures as `failed` and already surfaces `failed` documents through existing APIs and the dashboard detail flow. The cleanest current-stage fix is to extend that same failure semantic to unexpected worker-time exceptions.

The fallback should live in the worker layer, not the pipeline layer, because:

- the pipeline already owns known extraction and ingestion failures
- the worker owns the claim-and-run lifecycle
- the worker is the narrowest place to guarantee that a claimed `processing` document never remains orphaned after an uncaught exception

This keeps responsibilities clean:

- pipeline handles expected document-processing failures
- worker handles unexpected execution failures around the pipeline call

## Behavior Design

### Trigger Condition

The fallback applies only when:

- `claim_pending_document(...)` has already succeeded
- the document was claimed into `processing`
- `pipeline.process_document(...)` raises an unexpected exception instead of returning a `ProcessingResult`

If the worker never claimed the document, no fallback should run.

### Fallback Write-Back Rules

When the fallback runs:

1. reload the document from the current session
2. if the document no longer exists, return without a second write
3. if the document status is no longer `processing`, return without overwriting newer state
4. build a new metadata dict from current `extra_metadata`
5. remove `extracted_text`
6. set `ocr_error` to the readable exception string
7. set `ocr_used` to `False` when there is no positive OCR evidence for this unexpected-exception path
8. set document status to `failed`
9. update `updated_at`
10. commit the session

The fallback should not delete the original file.

### Metadata Semantics

This round intentionally reuses the existing metadata slot:

- `metadata.ocr_error`

Even though the name is OCR-specific, reusing the current field is the smallest change that remains compatible with current API payloads and current frontend failure rendering.

This design does not rename the field or introduce a second generic `processing_error` field.

### Recovery Rules

After the fallback marks a document `failed`:

- no automatic retry runs
- no worker re-queue happens
- recovery stays on the current manual path through existing reindex behavior

This preserves the current-stage rule that worker capability remains minimal and non-platformized.

## Component Boundaries

### Worker Layer

Primary change:

- `backend/app/workers/document_jobs.py`

Responsibilities:

- claim pending documents
- call the pipeline
- catch unexpected exceptions after claim
- apply the failure fallback safely

The worker layer should remain the only new fallback owner in this round.

### Pipeline Layer

No responsibility expansion:

- `backend/app/services/pipeline.py`

The pipeline should keep handling known processing failures exactly as it does now. This design does not move worker-fallback logic into the pipeline.

### Model Layer

No schema changes:

- `backend/app/models/document.py`

The existing status enum and JSON metadata column remain unchanged.

## Data Flow

### Successful Path

1. document is marked `pending`
2. worker claims it to `processing`
3. pipeline processes the document successfully
4. pipeline writes `completed` and extracted metadata
5. worker returns normally

### Known Failure Path

1. document is marked `pending`
2. worker claims it to `processing`
3. pipeline hits a known failure such as OCR failure or missing storage file
4. pipeline writes `failed` and error metadata
5. worker returns normally

### Unexpected Failure Path

1. document is marked `pending`
2. worker claims it to `processing`
3. pipeline raises an unexpected exception after claim
4. worker catches the exception
5. worker reloads the document and confirms it is still `processing`
6. worker clears stale extracted text, writes readable error metadata, and sets `failed`
7. worker commits the failure state
8. manual reindex remains the only recovery path

## Error Handling

- if claim fails because the document is missing or no longer pending, the worker returns `None`
- if the document disappears after claim but before fallback write-back, the worker returns without a second write
- if another path has already changed the document status away from `processing`, the worker does not overwrite that newer state
- if the worker fallback itself cannot write the failure state, the original exception should still propagate rather than pretending recovery succeeded

The design should prefer explicit failure over silent inconsistency.

## Testing

### Focused Worker Tests

Add focused tests in:

- `backend/tests/test_pipeline_worker.py`

Required coverage:

- `process_document_job(...)` marks a claimed document `failed` when the pipeline raises an unexpected exception
- fallback clears stale `extracted_text`
- fallback writes the exception string into `metadata.ocr_error`
- fallback writes `ocr_used=False` for this unexpected-exception path
- `run_document_job(...)` with a fresh session applies the same fallback behavior

### Regression Coverage

Existing tests must continue to pass for:

- OCR failure behavior
- scanned PDF OCR failure behavior
- storage-file missing behavior
- completed-document skip behavior
- missing-document skip behavior
- non-pending-document skip behavior

No frontend test additions are required because the frontend already consumes existing `failed` status and `metadata.ocr_error`.

## Constraints

- keep the fix inside the existing worker and test modules
- do not add retry orchestration
- do not add new document states
- do not add new DB columns
- do not add new API fields
- do not change MCP tool contracts
- do not add frontend product surfaces
- do not mix this fix with summary, QA, or search feature work

## Acceptance Criteria

- a document claimed into `processing` cannot remain stuck there after an unexpected pipeline exception
- the worker fallback marks that document `failed`
- the original file remains on disk
- stale `metadata.extracted_text` is removed
- a readable error message is written into existing metadata
- existing known-failure paths still behave as before
- existing skip behavior for stale or missing jobs still behaves as before
- recovery remains manual through the current reindex flow
