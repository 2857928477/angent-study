# Single Document Summary v1 Design

## Context

The project report remains the only scope authority for the learning assistant project. The fixed product line is:

`local document knowledge base -> retrieval -> source tracing -> question answering -> summary -> expansion`

The report also keeps summary inside the final product range while explicitly forbidding summary productization in the current stage. This means the next allowed move is the smallest traceable summary slice, not a summary product surface.

The current codebase already has the foundation needed for that slice:

- workspace-scoped authentication and document isolation
- completed document ingestion with extracted text stored in document metadata
- chunked vector indexing for each document
- chunk identifiers generated in the ingestion pipeline as `{document_id}:{index}`
- source tracing that maps excerpts back to storage path and section location
- a grounded QA flow that already reuses `chat_provider` and returns citations
- a dashboard detail drawer that can already open traceable source excerpts

At the moment:

- the system can answer grounded questions with citations
- the system cannot generate a traceable summary for a single document
- the frontend has no summary action inside the document detail flow
- there is no backend summary contract for a completed document

This design adds only the first summary slice:

- one backend single-document summary service
- one backend summary endpoint
- one minimal summary action and result section in the document detail flow
- traceable citations for the chunks used to generate the summary

This design does not introduce a summary center, summary history, chapter summaries, or study-report productization.

## Goal

Add a minimal single-document summary flow that:

- generates one grounded summary for one completed document
- uses only the document's indexed chunks as evidence
- returns traceable citations for the chunks used
- exposes the result from the existing document detail workflow

## Scope

This design covers:

- one backend summary service for completed documents
- one backend API endpoint for generating a summary for a single document
- response schemas for summary text, refusal state, and citations
- one summary action in the existing frontend document detail flow
- one summary result section with clickable citations
- targeted backend and frontend tests

This design does not cover:

- chapter summaries
- key-point extraction
- outline generation
- summary templates or multiple summary styles
- summary export
- summary history
- multi-document summary
- summary-specific MCP tools
- a dedicated summary page or route

## Alternatives Considered

### 1. Direct Full-Text Summary

Read the document's full extracted text and send it straight to the provider for summarization.

Pros:

- smallest short-term implementation
- thin service surface

Cons:

- weakest traceability
- harder to map the summary back to specific evidence blocks
- less aligned with the current chunk-based indexing architecture

### 2. Chunk-Grounded Single-Document Summary

Read the indexed chunks for the target document, order them deterministically, build a bounded evidence window, and summarize only from those chunks.

Pros:

- strongest alignment with the current traceability model
- reuses current chunk storage, provider abstraction, and citation structure
- keeps the first summary slice small and auditable

Cons:

- needs one more orchestration layer than the full-text approach

### 3. Hierarchical Map-Reduce Summary

Generate partial summaries over chunk groups and then summarize the summaries again.

Pros:

- scales better to very long documents

Cons:

- too large for the approved first summary slice
- pushes the project into summary-system design instead of a minimal closed loop

## Recommended Approach

Use the chunk-grounded single-document summary approach.

The existing pipeline already stores the evidence in the exact form the summary slice should use:

- indexed chunks already exist for completed documents
- chunk ids already encode order as `{document_id}:{index}`
- source tracing already reconstructs path and section location from chunk text
- the QA flow already proves the runtime can generate grounded text with citations

The cleanest next step is to add a narrow summary orchestration layer that:

1. validates one completed document inside one workspace
2. loads only that document's chunks from the current vector index
3. orders and truncates them into a stable evidence window
4. asks the configured `chat_provider` to summarize only from those chunks
5. returns both the summary text and the exact chunks used as citations

This keeps summary grounded, traceable, and clearly smaller than a summary product.

## Behavior Design

### API Contract

Add a new endpoint:

- `POST /api/workspaces/{workspace_id}/documents/{document_id}/summary`

The first version should not require a request body.

Suggested response fields:

- `document_id: int`
- `summary: str`
- `grounded: bool`
- `reason: str | null`
- `citations: list[QACitationResponse]`

The citation shape should reuse the existing QA citation structure instead of defining a second source-tracing contract.

### Document Readiness Rules

The summary endpoint should only work when:

- the current user owns the target workspace
- the target document exists inside that workspace
- the target document status is `completed`

If the document exists but is not ready, the API should return a state error rather than pretending the document is missing.

Recommended behavior:

- `404` when the workspace or document is not found inside the authorized scope
- `409` when the document exists but is not ready for summary because it is `pending`, `processing`, or `failed`

### Chunk Selection Rules

The summary flow should not use cross-document retrieval.

It should:

1. load all chunks for the workspace through `vector_index.list_chunks(workspace_id=...)`
2. keep only chunks whose `document_id` matches the requested document
3. drop empty or whitespace-only chunk text
4. order chunks by the numeric suffix in the existing `{document_id}:{index}` chunk id
5. fall back to lexical `chunk_id` ordering if parsing fails
6. keep only a small bounded window such as the first `5` usable chunks

This is intentionally simple and deterministic. The first summary slice should not add reranking, chapter bucketing, or map-reduce orchestration.

### Summary Generation Rules

The provider prompt should explicitly constrain the output:

- summarize only from the provided chunks
- do not add facts that are not present in the evidence
- keep the result concise
- return a fixed refusal marker when the evidence is insufficient

The summary result should be a single summary paragraph for v1.

### Refusal Rules

The summary service should refuse when:

- the document has no usable indexed chunks
- all available chunks are empty after filtering
- the provider returns an empty result
- the provider returns the refusal marker

Refusal response rules:

- `grounded=false`
- `reason='insufficient_evidence'`
- `summary` returns a short refusal message
- `citations` keeps the selected evidence chunks when they exist, so the refusal remains traceable

## Component and Code Boundaries

### Backend API

Add a new API module:

- `backend/app/api/summary.py`

Responsibilities:

- authentication
- workspace and document ownership checks
- document readiness checks
- response wiring
- HTTP error mapping

The API layer should not contain chunk ordering or prompt-building logic.

### Backend Schemas

Add a new schema module:

- `backend/app/schemas/summary.py`

Suggested models:

- `DocumentSummaryResult`

If the implementation needs a small request model for future compatibility, keep it optional and minimal. The first version should prefer no request body unless the framework wiring becomes awkward.

### Backend Service

Add a new service module:

- `backend/app/services/summary.py`

Responsibilities:

- load and filter document chunks
- order chunks deterministically
- select the bounded evidence window
- build the provider prompt
- generate refusal or grounded summary
- assemble citations using the existing source-location helper

This service should stay separate from `backend/app/services/qa.py`. QA and summary both use providers and citations, but they solve different orchestration problems.

### Frontend API Layer

Extend:

- `frontend/src/api.ts`

Responsibilities:

- define frontend summary response types
- add one helper for the summary endpoint

### Frontend Detail Flow

Modify:

- `frontend/src/views/DashboardView.vue`

Responsibilities:

- expose one `Generate summary` action inside the existing document detail flow
- render loading, success, refusal, and request-failure states
- render citations
- reuse the current source-opening behavior when a citation is clicked

This round should not create a new route, page, or store.

## Data Flow

### Successful Summary

1. User opens a completed document in the detail drawer.
2. User clicks `Generate summary`.
3. Frontend calls the summary endpoint for that document.
4. Backend validates workspace access and document readiness.
5. Backend loads and orders the document's chunks.
6. Backend selects the bounded evidence window.
7. Backend builds a grounded summary prompt and calls `chat_provider`.
8. Backend returns the summary and the exact citations used.
9. Frontend renders the summary and clickable citations in the detail flow.

### Refusal

1. User requests a summary.
2. Backend finds no usable evidence or the provider refuses.
3. Backend returns `grounded=false`, a stable `reason`, a refusal summary, and citations when available.
4. Frontend renders the refusal in the same summary result surface.

### Citation Navigation

1. User clicks a summary citation.
2. Frontend converts the citation into the same source-opening shape already used by search and QA citation flows.
3. The detail drawer stays in the current traceability flow and highlights the source context as far as current code allows.

## Error Handling

- unauthorized requests follow existing auth behavior
- missing workspace or cross-workspace document access returns `404`
- non-completed documents return `409`
- provider exceptions should resolve to a safe refusal rather than a speculative summary when possible
- malformed chunk ordering data should fall back to lexical `chunk_id` ordering

The endpoint should prefer safe refusal over weak or untraceable output.

## Testing

### Backend Unit Tests

Add focused tests for:

- successful summary generation for a completed document
- refusal when no usable chunks exist
- refusal when provider output is empty
- deterministic chunk ordering based on existing chunk id format
- citation payload assembly with storage path and section location

### Backend API Tests

Add endpoint tests for:

- authorized summary request for a completed document
- unauthorized access rejection
- cross-workspace document access rejection
- `409` for non-completed documents
- refusal payload structure when evidence is insufficient

### Frontend Tests

Add focused tests in `frontend/tests/dashboard-view.spec.ts` for:

- generating a summary from the detail flow
- rendering a refusal summary
- clicking a summary citation to open source context
- clearing summary state on workspace change

### Regression Verification

Re-run:

- the focused summary tests
- the full frontend suite
- the existing backend QA API tests

The summary slice should not regress the current document detail, QA, or source-tracing behavior.

## Constraints

- keep the first summary slice single-document only
- keep it traceable through citations
- keep it inside the existing document detail flow
- do not create summary history
- do not create a dedicated summary page
- do not add chapter summaries, key points, or outlines in this round
- do not add summary export or summary-specific MCP tools
- do not collapse summary logic into the QA service

## Acceptance Criteria

- a workspace-scoped user can request one summary for one completed document
- the summary uses only that document's indexed chunks as evidence
- the summary result includes traceable citations
- the system refuses safely when usable evidence is insufficient
- the frontend exposes the summary action from the current document detail flow
- clicking a summary citation reuses the existing source-tracing behavior
- the first summary slice does not introduce summary productization features
