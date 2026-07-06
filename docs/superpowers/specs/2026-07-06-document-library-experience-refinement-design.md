# Document Library Experience Refinement Design

## Context

The learning assistant project already has the current-phase document library foundation in place:

- workspace-scoped document upload, duplicate detection, refresh, rename, delete, and reindex
- document detail preview with extracted text, sections, OCR requirement status, and tag editing
- workspace search with keyword, semantic, and hybrid modes
- source location display from search results
- polling-based status refresh for `pending` and `processing` documents

The remaining gap is not a new business capability. It is a closeout pass on the current document library experience so the existing upload, indexing, search, and source-tracing loop feels consistent while staying inside the frozen project scope from the project report.

At the moment:

- failed-state details are only clearly surfaced inside the drawer, not in the list where users first notice the failure
- document list, detail drawer, and active search source context already synchronize partially, but the rules are spread across the view and not fully closed for all status transitions
- opening a search hit shows the active source excerpt, but the corresponding preview section is not visually linked back to the matched section heading

This is still within scope because it only refines the existing document library, retrieval, and source-location loop.

## Goal

Refine the existing document library experience so that:

- failed documents expose a minimal readable error summary in both the list and detail flows
- list state, detail state, and active search-source state stay consistent after rename, reindex, polling refresh, delete, and processing transitions
- opening a search hit makes the related preview section visibly traceable inside the current document detail

## Scope

This design covers:

- surfacing existing failure metadata from `document.metadata.ocr_error` in document list cards and detail view
- making search-source context cleanup and refresh rules explicit and consistent during document state transitions
- highlighting the matched preview section in document detail when a search result is opened and its section heading exists in `preview_sections`
- tightening frontend tests around these behaviors

This design does not cover:

- new backend search fields or new response contracts
- chat, answer generation, summary generation, or multi-turn conversation
- new MCP tools
- recommendation, learning assistance, or personalization features
- a new state-management layer outside the current dashboard view

## Alternatives Considered

### 1. Frontend-Only Experience Closeout

Keep the existing API shape and refine the current `DashboardView` behavior using already available fields such as:

- `status`
- `metadata`
- `preview_excerpt`
- `preview_sections`
- active search result section heading and source path

Pros:

- stays inside the smallest allowed scope
- avoids backend contract churn
- can be verified through existing frontend and API behavior

Cons:

- keeps some view coordination logic in the frontend

### 2. Add Backend-Derived Display Fields

Introduce derived fields such as `failure_message` or `active_section_match` in backend responses.

Pros:

- reduces frontend display logic

Cons:

- changes API contracts without strong need
- larger surface area than the current-phase closeout requires

### 3. Larger Shared Document-State Refactor

Extract a broader shared state layer for document list, detail, and search synchronization.

Pros:

- cleaner long-term structure

Cons:

- too large for the current refinement scope
- risks turning a closeout task into a broader frontend refactor

## Recommended Approach

Use the frontend-only experience closeout.

The project already exposes enough data to complete this refinement:

- failure metadata already lives in `metadata.ocr_error`
- search results already include `section_heading`, `storage_path`, `filename`, and `document_id`
- detail responses already include `preview_sections` and `preview_excerpt`

The work should focus on making the existing signals easier to understand and keeping them synchronized through current document lifecycle actions.

## Behavior Design

### Failure Summary in the Document List

When a document has `status === failed`, the document card should show a short failure summary derived from existing metadata:

- prefer `document.metadata.ocr_error` when it is a non-empty string
- otherwise fall back to the current generic failed-state hint

This keeps failure visibility in the list without introducing a new API field.

### Detail Failure Display

The existing failure block in the drawer remains, but its data source should stay aligned with the same failure-summary rule used by the list:

- detail and list should not show conflicting failure messages
- polling or refresh should replace stale detail content with the latest failure metadata

### Search Source Context Synchronization

The active search source context should follow these rules:

1. When a search result is opened, set it as the active source context and open the related document detail.
2. If a later refresh updates the same document and it remains `completed`, refresh the active source metadata from the latest search result set or document metadata.
3. If the document becomes `pending`, `processing`, or `failed`, clear the active source context because the indexed source is no longer reliable for display.
4. If the document is deleted or disappears from the workspace, clear the active source context and close stale detail state.

These rules make the current behavior explicit instead of leaving it as partial side effects.

### Preview Section Highlighting

When a search result is active and its `section_heading` matches one of the current document `preview_sections`, that section chip should be highlighted as the current source section.

Rules:

- match by exact displayed section heading
- only highlight inside the currently opened document detail
- if there is no matching section heading, keep the current source excerpt block but do not force a section highlight
- if active source context is cleared, remove the highlight immediately

This keeps source tracing lightweight and traceable without adding a richer preview system.

## Component and Code Boundaries

### Backend

No API contract expansion is required.

The backend should remain unchanged unless a tiny bugfix is uncovered while implementing tests. The intended design is to reuse the current responses from:

- `GET /workspaces/{workspace_id}/documents`
- `GET /workspaces/{workspace_id}/documents/{document_id}`
- `GET /workspaces/{workspace_id}/search`

### Frontend

Most changes should stay inside `frontend/src/views/DashboardView.vue`:

- add a shared helper or computed path for failure summary extraction
- derive the currently highlighted preview section from `activeSearchResult` plus `documentDetail.preview_sections`
- render failure summary in failed list cards
- apply a visual modifier class to the matching preview section chip
- keep existing state cleanup and refresh paths, but make them fully consistent

### Tests

Update `frontend/tests/dashboard-view.spec.ts` to cover:

- failed document card shows failure summary
- detail refresh keeps failure summary aligned
- opening a search hit highlights the matched preview section
- changing document state away from `completed` clears the highlight and active source context

## Data Flow

### Failed Document in the List

1. Documents load from the existing list endpoint.
2. A failed document card reads `metadata.ocr_error`.
3. The card displays a short human-readable failure hint.
4. Opening detail shows the same underlying failure reason.

### Search Hit to Detail Trace

1. User runs knowledge search.
2. User opens a search result.
3. The dashboard stores the result as the active source context.
4. The related document detail loads.
5. If `section_heading` matches a preview section, the matching chip is highlighted.
6. If later polling or refresh changes that document to a non-completed state, the active source context and highlight are cleared.

## Error Handling

- Missing or malformed `metadata.ocr_error` falls back to a generic failure summary.
- Search hits without `section_heading` still show source excerpt content but do not attempt section highlight.
- Detail refresh that returns `Document not found` keeps the current behavior: remove stale detail and clear active source context.

## Constraints

- do not add new backend response fields unless an implementation blocker appears
- do not introduce new product surfaces outside the current dashboard
- keep the work limited to current document library, retrieval, and source-tracing behavior
- preserve current upload, rename, reindex, delete, and search contracts

## Acceptance Criteria

- failed documents show a readable failure summary in the list and detail flows using existing metadata
- list, detail, and active search source context stay synchronized after refresh, polling, rename, reindex, delete, and status transitions
- when a search result maps to a visible preview section, the matching section chip is highlighted
- when the active source becomes stale because the document is no longer safely traceable, the UI clears the stale source context
