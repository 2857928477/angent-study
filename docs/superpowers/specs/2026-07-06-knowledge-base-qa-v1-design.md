# Knowledge Base QA v1 Design

## Context

The project report remains the only scope authority for the learning assistant project. The fixed product line is:

`local document knowledge base -> retrieval -> source tracing -> question answering -> summary -> expansion`

The project has already completed the current document-ingestion and retrieval foundation:

- workspace-scoped users, authentication, and document isolation
- document upload, storage, metadata, OCR, parsing, chunking, and vector indexing
- keyword, semantic, and hybrid retrieval
- source location lookup with document path and section tracing
- runtime model-provider abstraction with OpenAI-compatible and local fallback paths

The next approved phase is not a chat product. It is the smallest question-answering closeout that turns the existing retrieval loop into a grounded knowledge-base answer flow.

At the moment:

- the system can retrieve evidence and locate matching excerpts
- the system cannot yet organize retrieved evidence into an answer response
- there is no backend contract for grounded answers with citations
- there is no explicit refusal rule when the evidence is insufficient

This design starts only the first question-answering slice:

- backend question-answering API
- grounded answer generation from retrieved evidence
- citation return for source tracing

This design does not include frontend chat pages, multi-turn conversation, summary generation, or productized answer experiences.

## Goal

Add a minimal knowledge-base QA v1 backend that:

- accepts a user question inside a workspace
- reuses the existing retrieval pipeline to gather evidence
- produces an answer only when the retrieved evidence is sufficient
- refuses to answer when evidence is missing or weak
- returns structured citations that point back to the original document and section

## Scope

This design covers:

- one new backend QA service that orchestrates retrieval, prompt assembly, and grounded answering
- one new backend QA API endpoint for single-turn ask-and-answer requests
- request and response schemas for grounded answers and citations
- explicit refusal behavior for insufficient evidence
- backend tests for authorization, retrieval wiring, refusal behavior, and citation structure

This design does not cover:

- frontend QA page or chat UI
- multi-turn memory or session storage
- summary, key-point extraction, or study-outline generation
- feedback, evaluation, recommendation, or personalization features
- new MCP tools
- async job orchestration for answers

## Alternatives Considered

### 1. Dedicated QA Service and API

Create a dedicated `qa_service` that reuses retrieval and runtime dependencies, then expose it through a dedicated `POST` API endpoint.

Pros:

- keeps retrieval and answering responsibilities separate
- matches the existing service-oriented backend structure
- gives a stable backend seam for later frontend integration
- is easy to test in isolation

Cons:

- adds a new backend service and schema surface

### 2. Inline QA Logic Inside Search API

Extend the current search endpoint to optionally return an answer along with search hits.

Pros:

- small short-term edit surface

Cons:

- mixes search and answering concerns
- makes future testing and extension harder
- blurs the contract between evidence retrieval and answer generation

### 3. Async Answer Task Pipeline

Treat questions as background jobs and fetch the answer later.

Pros:

- more scalable for long-running model calls

Cons:

- pushes the project into deeper worker and task-platform design
- is too large for the approved v1 QA slice

## Recommended Approach

Use the dedicated QA service and API.

The project already has the required building blocks:

- retrieval modes and source-location helpers
- workspace authorization patterns
- runtime-managed embedding, rerank, and chat providers
- structured chunk metadata and document traceability

The cleanest next step is to add a narrow orchestration layer that:

1. gathers evidence from the current retrieval stack
2. filters or reranks the top candidates
3. asks the configured chat provider to answer only from that evidence
4. returns both answer text and structured citations

This keeps the first QA slice minimal while preserving a clean path toward a later UI.

## Behavior Design

### API Contract

Add a new endpoint:

- `POST /workspaces/{workspace_id}/qa/ask`

Suggested request fields:

- `question: str`
- `mode: "semantic" | "keyword" | "hybrid"` with default `hybrid`
- `document_id: int | null`
- `tags: list[str] | null`
- `file_extension: str | null`

Suggested response fields:

- `question: str`
- `answer: str`
- `grounded: bool`
- `reason: str | null`
- `citations: list[QACitationResponse]`

Suggested citation fields:

- `chunk_id`
- `document_id`
- `workspace_id`
- `filename`
- `storage_path`
- `excerpt`
- `score`
- `section_heading`
- `section_index`
- `metadata`

### Retrieval-to-Answer Flow

The QA flow should be fixed as:

1. authenticate the current user
2. verify workspace ownership
3. validate a non-empty question
4. retrieve candidate chunks from the existing retrieval stack using the selected mode
5. apply existing document filters such as `document_id`, `tags`, and `file_extension`
6. keep only completed documents
7. optionally use the configured rerank provider on a small candidate window
8. select a small evidence set, ideally `3-5` non-duplicate chunks
9. build a grounded prompt that includes:
   - the user question
   - the evidence chunks
   - an instruction to refuse when evidence is insufficient
10. call the configured chat provider
11. return the answer together with the exact evidence chunks used as citations

### Grounded Answer Rules

The service should answer only from retrieved evidence.

Rules:

- the answer must be based on the selected evidence chunks only
- the service must not invent facts that do not appear in the evidence
- the service should keep the answer concise and factual
- the service may synthesize across multiple chunks when they are all part of the returned citation set

### Refusal Rules

The service should refuse to answer when the evidence is not strong enough.

Refusal should happen when:

- no retrieval candidates survive filtering
- retrieved chunks have no meaningful score or content
- the top chunks do not address the key facts in the question
- the provider output is empty or clearly drifts beyond the evidence

Refusal response rules:

- `grounded` becomes `false`
- `reason` uses a stable machine-friendly value such as `insufficient_evidence`
- `answer` returns a short user-facing refusal message
- `citations` returns either an empty list or only the evidence that was considered but judged insufficient

For v1, prefer returning the top considered evidence even on refusal when it helps preserve traceability, as long as it was truly retrieved.

## Component and Code Boundaries

### Backend API

Add a new API module:

- `backend/app/api/qa.py`

Responsibilities:

- request parsing
- auth and workspace checks
- response-model wiring
- mapping service-level errors to HTTP responses

The API layer should not contain retrieval or prompt-building logic.

### Backend Schemas

Add a new schema module:

- `backend/app/schemas/qa.py`

Suggested models:

- `QAAskRequest`
- `QACitationResponse`
- `QAAskResponse`

### Backend Service

Add a new service module:

- `backend/app/services/qa.py`

Responsibilities:

- candidate retrieval and filtering orchestration
- optional rerank step
- prompt construction
- provider invocation
- refusal enforcement
- citation assembly

This service should reuse existing helpers from:

- `backend/app/services/search.py`
- `backend/app/services/search_service.py`
- `backend/app/services/documents.py`
- `backend/app/services/runtime.py`

### Runtime and Provider Layer

No new provider abstraction is required for v1.

The QA service should reuse:

- `chat_provider` for answer generation
- `rerank_provider` only as an optional refinement step

If no remote key is configured, the local fallback remains allowed, but the refusal logic still applies. Fallback output should not bypass evidence checks.

## Data Flow

### Successful Grounded Answer

1. User submits a workspace question.
2. QA API validates the request and workspace access.
3. QA service retrieves top candidate chunks.
4. QA service filters and optionally reranks them.
5. QA service selects the final evidence set.
6. QA service builds a grounded prompt and calls `chat_provider`.
7. QA service validates the returned answer against the evidence policy.
8. API returns `grounded=true`, answer text, and citations.

### Refusal

1. User submits a question.
2. Retrieval returns no strong evidence, or the generated answer fails grounding checks.
3. QA service converts the result into a refusal response.
4. API returns `grounded=false`, a short refusal answer, a stable `reason`, and traceable citations if any were considered.

## Error Handling

- empty or whitespace-only questions return `422`
- missing or unauthorized workspace returns the existing workspace error behavior
- invalid `document_id` filter outside the workspace returns no evidence rather than cross-workspace leakage
- provider exceptions do not crash the endpoint; they fall back to refusal when a safe grounded answer cannot be produced
- malformed rerank output falls back to the original candidate order
- missing section metadata falls back to empty `section_heading` and `-1` section index while keeping the citation valid

The endpoint should prefer safe refusal over partial or speculative answers.

## Testing

### Backend Unit Tests

Add focused tests for the QA service to cover:

- successful grounded answer using mocked retrieval and mocked provider output
- refusal when no evidence is found
- refusal when provider output is empty
- citation assembly includes document path and section location
- rerank fallback when rerank output is invalid

### Backend API Tests

Add API tests to cover:

- authorized ask request returns grounded answer structure
- unauthorized requests are rejected
- cross-workspace access is rejected
- empty question returns `422`
- filtered single-document ask respects workspace isolation
- refusal response structure is stable

### Regression Coverage

Ensure existing retrieval and source-location behavior remains valid by re-running:

- QA tests
- search API tests
- MCP excerpt-location tests if QA shares the same source-location helpers

## Constraints

- keep the first QA slice backend-only
- do not introduce session memory
- do not add summary behavior
- do not change document ingestion contracts
- do not add new storage tables unless implementation proves they are necessary
- keep citation fields aligned with existing retrieval and source-location data wherever possible

## Acceptance Criteria

- a workspace-scoped user can submit a single question to the backend QA endpoint
- the system answers only when grounded evidence is available
- the system refuses when evidence is insufficient
- every successful answer returns structured citations that point back to the source document and section when available
- the endpoint preserves workspace isolation and does not leak cross-workspace data
- the first QA slice is backend-only and does not introduce chat-product features
