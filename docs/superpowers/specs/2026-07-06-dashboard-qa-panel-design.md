# Dashboard QA Panel Design

## Context

The project report remains the only scope authority for the learning assistant project. The fixed product line is:

`local document knowledge base -> retrieval -> source tracing -> question answering -> summary -> expansion`

The current implementation has already completed the document-ingestion and retrieval foundation, and it now also has a backend-only QA v1 API:

- workspace-scoped authentication and document isolation
- document upload, parsing, OCR, chunking, and indexing
- keyword, semantic, and hybrid retrieval
- source tracing with document path and section location
- backend QA endpoint at `POST /api/workspaces/{workspace_id}/qa/ask`

The next approved slice is not a chat page. It is the smallest frontend closeout that lets a user ask a single grounded question from the existing dashboard and inspect traceable citations.

At the moment:

- the dashboard can search the knowledge base and open matched source excerpts
- the backend can answer grounded questions with citations
- the frontend does not yet expose the QA endpoint
- there is no minimal answer panel inside the document-library flow

This design adds only the first frontend question-answering slice:

- one dashboard QA panel
- one frontend API contract for QA requests
- one answer display with traceable citations
- one optional current-document scope toggle

This design does not include chat-product behavior, answer history, summary entry points, or multi-turn conversation.

## Goal

Add a minimal dashboard QA panel that:

- accepts a single question inside the active workspace
- reuses the existing backend QA endpoint
- optionally limits the question to the currently opened document
- displays the answer, grounding state, and citations
- keeps source tracing aligned with the existing document detail and search flows

## Scope

This design covers:

- adding one QA card to `frontend/src/views/DashboardView.vue`
- extending `frontend/src/api.ts` with QA request and response types
- wiring one `askWorkspaceQuestion` frontend call to the existing backend endpoint
- displaying answer text, refusal text, and citation cards
- allowing an optional current-document scope that sends `document_id`
- frontend tests for the minimal QA panel behavior

This design does not cover:

- a dedicated QA page or chat route
- answer history, saved sessions, or multi-turn memory
- streaming output
- summary, outline, or key-point generation
- feedback, scoring, recommendation, or personalization features
- new MCP tools
- document-filter synchronization beyond the explicit current-document scope

## Alternatives Considered

### 1. Inline QA Card Inside Dashboard

Add a compact QA card directly below the existing knowledge-search section in `DashboardView.vue`.

Pros:

- keeps the first QA UI close to the existing retrieval workflow
- reuses current workspace, search mode, and document-detail state
- smallest edit surface for the approved scope
- avoids premature route, store, and layout expansion

Cons:

- adds more responsibility to an already large dashboard view

### 2. Separate QA Route

Create a dedicated QA page and route, then connect it to the same backend endpoint.

Pros:

- cleaner long-term separation
- more room for future productized QA work

Cons:

- larger scope than the current approved slice
- pushes the project toward chat-page design too early
- requires extra navigation, route, and state decisions

### 3. Reuse Document Detail Drawer as the QA Surface

Put the input and answer area inside the existing document detail drawer.

Pros:

- naturally scoped to a single document

Cons:

- conflicts with the approved workspace-wide default behavior
- turns the detail drawer into a mixed preview-and-chat container
- makes source tracing and answer presentation harder to keep clear

## Recommended Approach

Use the inline QA card inside the dashboard.

The dashboard already hosts the document-library and knowledge-search workflow. The smallest aligned next step is to add a single-turn QA panel under the search section so the user can:

1. ask a question in the current workspace
2. optionally lock the scope to the currently opened document
3. see the answer and citations in the same place where search results already appear
4. open the cited document context through existing detail behavior

This keeps the first QA UI narrow, traceable, and consistent with the current stage boundary.

## UI and Interaction Design

### Placement

Add the QA card below the existing `Knowledge Search` section inside `DashboardView.vue`.

The card should include:

- one question input
- one submit button
- one toggle for "current document" scope
- one answer area
- one citations area
- one request-failure message area

The QA panel should remain visually secondary to document ingestion and retrieval. It is a closeout of the existing flow, not a new product surface.

### Default Behavior

- default scope is the active workspace
- if a document detail drawer is open, the user may enable current-document scope
- if no document is open, the scope toggle remains disabled
- the panel reuses the current `searchMode` value for backend `mode`

This keeps the first question-answering slice aligned with the current retrieval controls without adding new filters.

### Request Payload

When the user asks a question, the frontend should send:

- `question`
- `mode` from the existing `searchMode`
- `document_id` only when current-document scope is enabled and a detail record is present

The first frontend slice should not automatically include:

- tag filters
- file-extension filters
- search-result-derived filters

Those filters remain part of search, not QA, for this stage.

## State and Component Boundaries

### Dashboard State

Keep the first implementation inside `DashboardView.vue` with a small set of new local state:

- `qaQuestion`
- `isAskingQuestion`
- `qaResult`
- `qaErrorMessage`

No new Pinia store is required.

### API Layer

Extend `frontend/src/api.ts` with:

- `QAAskRequest`
- `QACitation`
- `QAAskResponse`

and one helper:

- `askWorkspaceQuestion(workspaceId, payload, headers)` or equivalent existing-style wrapper

The frontend API layer should only define request and response shapes plus the call helper. It should not contain UI state logic.

### Citation Navigation

Each citation card should show at least:

- filename
- section heading when available
- excerpt
- storage path

Selecting a citation should reuse the existing document-opening behavior so the user lands in the detail drawer and can inspect preview text and source context without introducing a separate citation viewer.

## Data Flow

### Successful Grounded Answer

1. User enters a question in the dashboard QA panel.
2. Frontend validates that the question is non-empty.
3. Frontend sends the QA request to `/api/workspaces/{workspace_id}/qa/ask`.
4. Frontend stores the returned answer payload in `qaResult`.
5. The UI shows the answer, grounding state, and citations.
6. If the user opens a citation, the dashboard reuses existing document-detail behavior.

### Refusal

1. User asks a question.
2. Backend returns `grounded=false` with a refusal answer and optional citations.
3. Frontend shows the refusal content as a normal result, not as an exception.
4. Citations still render when the backend returns them.

### Request Failure

1. User asks a question.
2. The request fails due to auth, permission, or transport error.
3. Frontend clears the loading state and stores a user-facing error in `qaErrorMessage`.
4. Previous QA result stays replaceable by the next successful request.

## Reset and Consistency Rules

- switching workspace clears `qaQuestion`, `qaResult`, and `qaErrorMessage`
- closing the detail drawer disables current-document scope
- if the active document disappears or becomes invalid, current-document scope falls back to workspace scope
- opening and closing different search results does not clear the current QA result by itself
- empty questions should not trigger a request

These rules keep QA state aligned with workspace isolation while avoiding unnecessary resets during normal source browsing.

## Error Handling

- empty or whitespace-only question does not send a request
- backend refusal is rendered as a normal QA result
- network, auth, or permission failures surface through `qaErrorMessage`
- missing current document while current-document scope is enabled is handled by silently falling back to workspace scope before request submission

The first QA UI should favor simple, predictable behavior over complex inline validation or recovery flows.

## Testing

Add focused frontend tests in `frontend/tests/dashboard-view.spec.ts` to cover:

- successful QA request displays answer and citations
- refusal response displays refusal text and still keeps citations when provided
- current-document scope sends `document_id`
- switching workspace clears QA state

Do not add:

- browser E2E coverage
- answer-history tests
- streaming tests
- chat-session tests

## Constraints

- keep the QA UI inside the existing dashboard for this slice
- do not add a new route, page, or store
- do not turn the QA panel into a multi-turn chat surface
- do not add summary, export, or feedback actions
- keep request wiring aligned with the existing backend QA contract
- keep source tracing aligned with current document-detail behavior

## Acceptance Criteria

- a logged-in workspace user can ask one question from the dashboard
- the request reaches the existing backend QA endpoint with the selected retrieval mode
- the UI displays grounded answers and refusal answers using the same result surface
- citations are visible and traceable back to the existing document detail flow
- current-document scope is optional and only active when a document is available
- workspace switching clears QA state and preserves isolation
- the first frontend QA slice does not introduce chat-product features
