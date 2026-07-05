# Chroma Index Stability Design

## Context

The learning assistant platform already supports:

- document upload, parsing, OCR, and chunk generation
- Chroma-backed vector persistence and restart recovery
- document deletion, single-document reindex, and workspace reindex
- workspace-isolated search and MCP source-location lookup

The current gap is minimal Chroma index governance stability. The vector index implementation uses `get_or_create_collection()` for all read and write paths, which means read-only calls can create empty workspace collections as a side effect. The current test coverage also does not explicitly lock down repeated upsert behavior or cross-workspace isolation at the Chroma layer.

## Goal

Tighten `ChromaVectorIndex` so read-only operations are side-effect free for unknown workspaces, while preserving current APIs and strengthening the persistence/isolation guarantees already relied on by document ingestion and search.

## Scope

This design covers:

- separating Chroma collection lookup for read paths versus write paths
- making empty-workspace `search`, `list_chunks`, and `delete_document` safe no-op operations
- locking down repeated `upsert_chunks()` behavior so a reused `chunk_id` does not leave stale chunk data
- locking down cross-workspace isolation with direct Chroma tests

This design does not cover:

- new index service layers
- collection cleanup policies beyond current document delete behavior
- ranking changes, rerank logic, or search product features
- new background job systems or worker orchestration

## Recommended Approach

Use two internal collection access paths inside `ChromaVectorIndex`:

1. a write path that creates a collection when chunks are inserted
2. a read path that returns `None` when a workspace collection does not exist

Then update `search`, `list_chunks`, and `delete_document` to use the read path so they return empty results or no-op without creating empty collections. Keep `upsert_chunks()` on the write path so current ingestion behavior stays unchanged.

This approach is preferred because it fixes the governance gap at the narrowest stable boundary: the vector index adapter itself. No callers need to change, and the rest of the document ingestion/search flow keeps using the same interface.

## Architecture Changes

### Vector Index Adapter

Update `backend/app/services/vector_index.py` so `ChromaVectorIndex` has:

- a private helper for write access, for example `_ensure_collection(workspace_id)`
- a private helper for read access, for example `_get_collection(workspace_id)`

Behavior expectations:

- `upsert_chunks()` uses `_ensure_collection()`
- `search()` uses `_get_collection()` and returns `[]` if the collection is missing
- `list_chunks()` uses `_get_collection()` and returns `[]` if the collection is missing
- `delete_document()` uses `_get_collection()` and returns without side effects if the collection is missing

This keeps collection creation intentional and limited to actual writes.

### Chunk Replacement Semantics

No public API change is needed. Chroma already treats repeated ids as updates, but the tests should now explicitly prove that behavior at our adapter boundary:

- upserting the same `chunk_id` again replaces text/metadata for that chunk
- listing and searching after replacement should only expose the latest data

### Workspace Isolation

Workspace isolation remains collection-name based (`workspace_<id>`). The adapter does not change naming, but tests should explicitly prove:

- searching workspace `1` cannot return chunks from workspace `2`
- listing chunks for an empty workspace remains empty even when another workspace has data

## Data Flow

For a workspace with no indexed chunks yet:

1. search request calls `vector_index.search()`
2. adapter checks for an existing collection
3. no collection is found
4. adapter returns `[]` without creating a new collection

For normal ingestion:

1. pipeline builds chunks
2. `upsert_chunks()` ensures the workspace collection exists
3. chunks are written to Chroma
4. later read operations query the existing collection normally

## Error Handling

- Missing workspace collection on read paths is not an error; it is treated as empty state.
- Missing workspace collection on delete paths is not an error; it is treated as a no-op.
- Existing Chroma exceptions from actual read/write failures should continue to surface unchanged.

## Testing

Add direct Chroma tests for:

- `search()` on a never-written workspace returns `[]`
- `list_chunks()` on a never-written workspace returns `[]`
- `delete_document()` on a never-written workspace succeeds without creating a collection
- re-upserting the same `chunk_id` replaces previous text/metadata instead of leaving stale data
- data written to one workspace is not visible through another workspace's `search()` or `list_chunks()`

The tests should continue to close the index and remove the temp persistence directory to preserve the existing restart/release verification pattern.

## File Targets

- Modify: `backend/app/services/vector_index.py`
- Test: `backend/tests/test_vector_index.py`

## Constraints

- keep the current `ChromaVectorIndex` public interface unchanged
- do not add a new service layer or new storage system
- keep behavior aligned with the current document ingestion, reindex, search, and MCP callers
- stay within current-stage scope: index governance stability only

## Acceptance Criteria

- read-only access to an unknown workspace returns empty results without creating a new Chroma collection
- deleting chunks for an unknown workspace is a safe no-op
- repeated upsert of the same chunk id exposes only the latest chunk data
- chunks remain isolated by workspace collection across search and chunk listing
