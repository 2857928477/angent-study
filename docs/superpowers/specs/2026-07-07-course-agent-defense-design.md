# Course Agent Defense Design

## Context

The learning assistant project already has a substantial platform foundation:

- workspace-scoped authentication and document isolation
- document upload, storage, OCR, parsing, chunking, and vector indexing
- keyword, semantic, and hybrid retrieval
- grounded QA with citations
- two MCP tools for import scanning and excerpt location
- a dashboard that already exposes document library, retrieval, and QA surfaces

That foundation is useful, but it also created the main delivery problem: the project drifted toward a knowledge-base platform instead of a course-sized Agent demo.

The course implementation plan is much narrower. The score-critical story is:

`upload local study material -> retrieve evidence -> answer with an LLM -> call MCP tools -> continue the conversation -> show one summary`

The next move is therefore not more platform work. It is a defense-oriented closeout that reshapes the current project into the smallest complete course Agent slice.

## Goal

Turn the existing project into a defense-ready course Agent that can clearly demonstrate:

- local document upload and indexing
- RAG-backed grounded question answering
- real LLM-compatible provider usage
- two MCP tools in the Agent loop
- multi-turn conversation with basic state management
- one minimal single-document summary flow

## Scope

This design covers:

- one minimal conversation state layer for multi-turn QA
- one minimal single-document summary flow
- one dashboard refinement pass that makes the Agent workflow the primary surface
- real-provider-ready runtime and demo configuration guidance
- targeted backend and frontend tests for the new course requirements

This design does not cover:

- new infrastructure subsystems
- new MCP tools
- summary productization, summary history, or export
- chat productization, chat routes, or rich session management
- expanded workspace, permissions, or collaboration features
- worker, OCR, Chroma, or search-platform expansion beyond stability fixes

## Hard Constraints

These are explicit course-defense constraints derived from earlier project mistakes.

### 1. Do Not Productize Further

This phase must not introduce any new platform-style subsystem. The existing stack stays:

- FastAPI
- Vue dashboard
- SQLite
- current vector index abstraction
- current MCP server and two existing tools

No new orchestration layer, no new queue system, no new generalized provider framework, and no new product surfaces beyond what is needed for the course demonstration.

### 2. Do Not Optimize Before Closing the Agent Loop

The build order is fixed:

1. upload and index a document
2. retrieve evidence
3. generate a grounded answer
4. trace the answer back to the source
5. continue the conversation with preserved context
6. summarize the current document

Anything that does not directly improve one of those six demo steps is out of scope for this slice.

### 3. Keep Defensive Engineering Narrow

Existing validation, fallback, and isolation logic stays. New defensive work is allowed only when it is required for:

- conversation ownership and workspace isolation
- summary readiness checks
- bounded prompt size for multi-turn and summary prompts

This phase must not trigger another round of broad hardening across worker, OCR, search tuning, or index governance.

### 4. Reuse the Existing Base

The implementation must extend the current QA and dashboard flow instead of replacing it. The project already has the expensive pieces:

- ingestion
- retrieval
- source tracing
- provider wiring
- tests

The course-defense version should be a thin layer on top of that base.

## Alternatives Considered

### 1. Minimal Extension of the Existing Dashboard and QA Flow

Keep the current dashboard, add conversation state and single-document summary, and visually downplay platform-oriented controls.

Pros:

- fastest path
- least regression risk
- reuses current QA, citations, source tracing, and tests
- keeps the defense demo inside one familiar surface

Cons:

- some platform flavor remains in the UI

### 2. Build a Separate Defense-Only Frontend Page

Create a new slim page that only shows upload, QA, follow-up, and summary.

Pros:

- most focused defense presentation

Cons:

- larger frontend rewrite
- duplicates existing behavior
- higher chance of spending time on layout instead of score-critical features

### 3. Backend-Only Closeout

Add conversation and summary APIs, keep the current UI mostly unchanged, and rely on manual demo narration.

Pros:

- lowest edit surface

Cons:

- weaker defense presentation
- harder to demonstrate the closed loop smoothly

## Recommended Approach

Use the minimal extension approach.

It aligns with the strongest project assets already in place:

- the document workflow is already built
- retrieval and citations already exist
- the dashboard already hosts search and QA
- the runtime already supports real and local provider paths

The right move is to add only two missing course features on top:

- basic multi-turn state
- minimal single-document summary

Everything else should stay stable and quiet.

## User-Facing Story

The defense story should become:

1. upload one study document
2. ask one grounded question
3. inspect the citation and open the traced source
4. ask a follow-up question in the same conversation
5. generate a summary for the current document
6. explain that MCP tools support import scanning and source location

That story should be visible directly from the existing dashboard without requiring the user to understand platform internals.

## Behavior Design

### Multi-Turn Conversation

The first conversation slice is intentionally thin.

Rules:

- a conversation belongs to one workspace and one owner
- a conversation stores a small ordered list of turns
- each turn stores:
  - user question
  - answer
  - grounded flag
  - refusal reason
  - returned citations
- follow-up questions may include a `conversation_id`
- when a `conversation_id` is present, the QA flow loads only a small recent window of prior turns
- that recent window is converted into compressed textual context and appended to the grounded prompt
- the current question still runs a fresh retrieval pass over the workspace

This is not a chat product. It is basic stateful follow-up support.

### Conversation Boundaries

This slice must not include:

- rich chat history UI
- conversation titles generated by the model
- saved session management beyond basic listing if strictly needed
- long-history replay
- cross-workspace conversations

If a feature would make the dashboard feel like a general chat product, it is out of scope.

### Summary Behavior

Summary is deliberately limited to one document at a time.

Rules:

- summary works only for a completed document in the active workspace
- summary uses only that document's indexed chunks
- summary does not use cross-document retrieval
- summary uses a bounded chunk window
- summary returns:
  - one concise summary paragraph
  - a short `key_points` list
  - citations for the evidence used

This slice must not include:

- summary history
- multi-document summary
- export
- chapter-by-chapter summary
- separate summary page

### Real LLM Demonstration

The runtime already supports OpenAI-compatible provider paths. This phase should preserve the local fallback path in code while making the real-provider demo path explicit.

Rules:

- the code must continue to run without an external key
- the defense workflow must be testable with a real OpenAI-compatible key
- the demo docs and runtime defaults should make it obvious how to switch from local fallback to real provider mode

This preserves engineering safety without letting the fallback story replace the real-LLM course requirement.

## API Design

### Extend Existing QA Endpoint

Keep:

- `POST /api/workspaces/{workspace_id}/qa/ask`

Add request field:

- `conversation_id: int | null`

Add response field:

- `conversation_id: int | null`

Behavior:

- if `conversation_id` is omitted, the request behaves like a single-turn QA call
- if `conversation_id` is present, the service verifies ownership and workspace alignment, loads recent turns, builds bounded conversation context, and stores the new turn after answering

### Add Conversation Endpoints

Add minimal endpoints:

- `POST /api/workspaces/{workspace_id}/conversations`
- `GET /api/workspaces/{workspace_id}/conversations/{conversation_id}`

The conversation API should stay narrow:

- create an empty or optionally seeded conversation
- read its recent turns for the current user

If the frontend can avoid a conversation list page, do not add one in this phase.

### Add Summary Endpoint

Add:

- `POST /api/workspaces/{workspace_id}/documents/{document_id}/summary`

Return:

- `document_id`
- `summary`
- `key_points`
- `grounded`
- `reason`
- `citations`

The summary citation shape should reuse the current QA citation structure instead of inventing a second traceability contract.

## Data Model

### Conversation

Add one conversation model with:

- `id`
- `workspace_id`
- `owner_user_id`
- `title`
- `created_at`
- `updated_at`

The title can remain simple and non-model-generated in this phase. It may default to a timestamped or generic value.

### Conversation Turn

Add one turn model with:

- `id`
- `conversation_id`
- `question`
- `answer`
- `grounded`
- `reason`
- `citations`
- `created_at`

`citations` can be stored as JSON, following the current document metadata style.

## Component Boundaries

### Backend

Add:

- `backend/app/models/conversation.py`
- `backend/app/schemas/conversation.py`
- `backend/app/services/conversations.py`
- `backend/app/api/conversations.py`
- `backend/app/schemas/summary.py`
- `backend/app/services/summary.py`
- `backend/app/api/summary.py`

Modify:

- `backend/app/models/__init__.py`
- `backend/app/schemas/__init__.py`
- `backend/app/main.py`
- `backend/app/api/qa.py`
- `backend/app/services/qa.py`
- `backend/app/db/database.py` only as needed for table creation through existing SQLModel import patterns

Responsibilities:

- `conversations.py` owns creation, lookup, recent-turn loading, and turn persistence
- `summary.py` owns single-document summary orchestration
- `qa.py` continues to own grounded answer orchestration, now with optional conversation context input

### Frontend

Modify:

- `frontend/src/api.ts`
- `frontend/src/views/DashboardView.vue`
- relevant frontend tests under `frontend/tests/`

Responsibilities:

- `api.ts` adds request and response types for conversations and summary
- `DashboardView.vue` keeps the current document-library shell but promotes the Agent workflow
- the QA area becomes capable of continuing one active conversation
- the current document area gains one summary action and one result surface

## Prompt and Token Boundaries

The project already learned the cost of unconstrained prompts. This phase must keep prompts small and stable.

Rules:

- conversation context uses only a recent small window of prior turns
- context stores only:
  - recent question text
  - recent answer text
  - compact citation hints
- summary uses only a bounded ordered chunk window from the target document
- neither follow-up QA nor summary may send full document text by default

This keeps the new features aligned with the existing bounded-evidence QA strategy instead of reopening the earlier prompt-growth problem.

## Error Handling

### QA

- preserve the current refusal payload for insufficient evidence
- return `404` when a referenced conversation does not exist in the authorized workspace
- if a conversation has no stored turns, treat the request as a normal first question

### Summary

- return `404` when the workspace or document is not accessible
- return `409` when the document exists but is not in `completed` state
- return a refusal-style payload when the document has no usable evidence chunks

### Conversations

- enforce workspace and owner isolation exactly like current workspace-scoped document access
- do not add cross-user or shared conversation logic

## Testing

### Backend Tests

Add targeted tests for:

- conversation creation authorization and workspace isolation
- follow-up QA with `conversation_id`
- recent-turn context injection behavior
- turn persistence after grounded and refusal answers
- single-document summary success path
- single-document summary refusal path
- summary readiness errors for non-completed documents

### Frontend Tests

Add targeted tests for:

- creating or continuing a conversation from the QA panel
- preserving `conversation_id` across follow-up asks
- rendering summary output for the current document
- opening summary or QA citations back into the detail view

### Out of Scope for This Phase

Do not expand:

- OCR coverage
- worker orchestration coverage
- Chroma governance tests
- large new search regression matrices

Those areas only receive fixes if the new course features directly break them.

## Risks and Guardrails

### Risk: The Dashboard Still Feels Like a Platform

Mitigation:

- keep the current page
- visually prioritize upload, QA, citations, follow-up, and summary
- demote advanced maintenance controls in layout emphasis and defense narrative

### Risk: Multi-Turn Turns into Chat Product Scope

Mitigation:

- no chat page
- no session product design
- no long-history tooling
- one active conversation in the existing QA area is enough

### Risk: Summary Scope Expands Too Fast

Mitigation:

- one document only
- one endpoint
- one summary paragraph plus key points
- no export, no history, no chapter summaries

### Risk: Real LLM Requirement Gets Lost Behind Fallback

Mitigation:

- keep fallback in code
- make the real OpenAI-compatible demo path explicit in docs and runtime behavior
- verify the defense setup against a real configured provider before claiming completion

## Success Criteria

This course-defense slice is complete when:

- a user can upload and index study documents as before
- a user can ask one grounded question and see citations
- a user can ask a follow-up question in the same conversation and get a contextual answer
- a user can generate a summary for the current document and see traceable evidence
- the existing two MCP tools still work unchanged
- backend and frontend tests for the new features pass
- the dashboard tells a clear course-Agent story without introducing another platform layer
