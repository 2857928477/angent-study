# Chroma Index Stability Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Make `ChromaVectorIndex` read-only operations side-effect free for unknown workspaces while proving chunk replacement and workspace isolation behavior.

**Architecture:** Keep the current vector index public API unchanged and tighten behavior entirely inside `backend/app/services/vector_index.py`. Split internal collection access into write-time creation and read-time lookup, then add direct Chroma tests that prove empty-workspace reads are safe, repeated chunk upserts replace old data, and cross-workspace data stays isolated.

**Tech Stack:** Python, pytest, ChromaDB

---

## File Structure

- `backend/app/services/vector_index.py`
  Responsibility: implement `ChromaVectorIndex` behavior, including internal collection lookup rules for writes versus reads.
- `backend/tests/test_vector_index.py`
  Responsibility: direct adapter-level tests for Chroma persistence, empty-workspace reads, replacement semantics, and workspace isolation.

### Task 1: Lock Down Empty-Workspace Read Semantics

**Files:**
- Modify: `backend/tests/test_vector_index.py`
- Modify: `backend/app/services/vector_index.py`

- [ ] **Step 1: Write the failing tests**

```python
def test_chroma_vector_index_search_on_unknown_workspace_returns_empty(tmp_path) -> None:
    persist_dir = tmp_path / "chroma"
    embedder = HashEmbeddingProvider(dimension=8)
    index = ChromaVectorIndex(str(persist_dir))

    results = index.search(workspace_id=99, query_embedding=embedder.embed_text("learning"), top_k=3)

    index.close()
    shutil.rmtree(persist_dir)

    assert results == []


def test_chroma_vector_index_list_chunks_on_unknown_workspace_returns_empty(tmp_path) -> None:
    persist_dir = tmp_path / "chroma"
    index = ChromaVectorIndex(str(persist_dir))

    chunks = index.list_chunks(workspace_id=99)

    index.close()
    shutil.rmtree(persist_dir)

    assert chunks == []


def test_chroma_vector_index_delete_document_on_unknown_workspace_is_noop(tmp_path) -> None:
    persist_dir = tmp_path / "chroma"
    embedder = HashEmbeddingProvider(dimension=8)
    index = ChromaVectorIndex(str(persist_dir))

    index.delete_document(workspace_id=99, document_id=123)
    results = index.search(workspace_id=99, query_embedding=embedder.embed_text("learning"), top_k=3)

    index.close()
    shutil.rmtree(persist_dir)

    assert results == []
```

- [ ] **Step 2: Run the targeted tests to verify they fail**

Run: `python -m pytest backend/tests/test_vector_index.py -q`
Expected: FAIL because current `search`, `list_chunks`, or `delete_document` create or query collections through `get_or_create_collection()` on read-only paths.

- [ ] **Step 3: Write the minimal implementation**

```python
class ChromaVectorIndex:
    def __init__(self, persist_dir: str) -> None:
        self._client = chromadb.PersistentClient(path=persist_dir)

    def _collection_name(self, workspace_id: int) -> str:
        return f"workspace_{workspace_id}"

    def _ensure_collection(self, workspace_id: int):
        return self._client.get_or_create_collection(name=self._collection_name(workspace_id))

    def _get_collection(self, workspace_id: int):
        for collection in self._client.list_collections():
            if collection.name == self._collection_name(workspace_id):
                return self._client.get_collection(name=collection.name)
        return None

    def upsert_chunks(self, *, workspace_id: int, chunks: list[VectorChunk]) -> None:
        if not chunks:
            return
        collection = self._ensure_collection(workspace_id)
        collection.upsert(
            ids=[chunk.chunk_id for chunk in chunks],
            documents=[chunk.text for chunk in chunks],
            embeddings=[chunk.embedding for chunk in chunks],
            metadatas=[
                {
                    "document_id": chunk.document_id,
                    "workspace_id": chunk.workspace_id,
                    **{
                        key: value
                        for key, value in chunk.metadata.items()
                        if isinstance(value, (str, int, float, bool))
                    },
                }
                for chunk in chunks
            ],
        )

    def delete_document(self, *, workspace_id: int, document_id: int) -> None:
        collection = self._get_collection(workspace_id)
        if collection is None:
            return
        collection.delete(where={"document_id": document_id})

    def search(self, *, workspace_id: int, query_embedding: list[float], top_k: int = 3) -> list[SearchResult]:
        collection = self._get_collection(workspace_id)
        if collection is None:
            return []
        result = collection.query(query_embeddings=[query_embedding], n_results=top_k)
        ids = result.get("ids", [[]])[0]
        documents = result.get("documents", [[]])[0]
        metadatas = result.get("metadatas", [[]])[0]
        distances = result.get("distances", [[]])[0]
        items: list[SearchResult] = []
        for chunk_id, text, metadata, distance in zip(ids, documents, metadatas, distances):
            payload = metadata or {}
            items.append(
                SearchResult(
                    chunk_id=chunk_id,
                    document_id=int(payload.get("document_id", 0)),
                    workspace_id=int(payload.get("workspace_id", workspace_id)),
                    text=text,
                    score=1.0 / (1.0 + float(distance)),
                    metadata=dict(payload),
                )
            )
        return items

    def list_chunks(self, *, workspace_id: int) -> list[VectorChunk]:
        collection = self._get_collection(workspace_id)
        if collection is None:
            return []
        result = collection.get(include=["documents", "metadatas", "embeddings"])
        ids = result.get("ids", [])
        documents = result.get("documents", [])
        metadatas = result.get("metadatas", [])
        embeddings = result.get("embeddings", [])
        chunks: list[VectorChunk] = []
        for chunk_id, text, metadata, embedding in zip(ids, documents, metadatas, embeddings):
            payload = metadata or {}
            embedding_values = [] if embedding is None else [float(value) for value in embedding]
            chunks.append(
                VectorChunk(
                    chunk_id=chunk_id,
                    document_id=int(payload.get("document_id", 0)),
                    workspace_id=int(payload.get("workspace_id", workspace_id)),
                    text=text,
                    embedding=embedding_values,
                    metadata=dict(payload),
                )
            )
        return chunks
```

- [ ] **Step 4: Run the targeted tests to verify they pass**

Run: `python -m pytest backend/tests/test_vector_index.py -q`
Expected: PASS for the new empty-workspace tests and existing vector index tests.

- [ ] **Step 5: Commit**

```bash
git add backend/tests/test_vector_index.py backend/app/services/vector_index.py
git commit -m "fix: avoid creating empty chroma collections on reads"
```

### Task 2: Lock Down Chunk Replacement and Workspace Isolation

**Files:**
- Modify: `backend/tests/test_vector_index.py`
- Modify: `backend/app/services/vector_index.py` (only if Task 1 behavior is not already sufficient)

- [ ] **Step 1: Write the failing tests**

```python
def test_chroma_vector_index_reuses_chunk_id_without_leaving_stale_data(tmp_path) -> None:
    persist_dir = tmp_path / "chroma"
    embedder = HashEmbeddingProvider(dimension=8)
    index = ChromaVectorIndex(str(persist_dir))

    index.upsert_chunks(
        workspace_id=1,
        chunks=[
            VectorChunk(
                chunk_id="chunk-1",
                document_id=1,
                workspace_id=1,
                text="old learning note",
                embedding=embedder.embed_text("old learning note"),
                metadata={"document_path": "workspace-1/old.md"},
            )
        ],
    )
    index.upsert_chunks(
        workspace_id=1,
        chunks=[
            VectorChunk(
                chunk_id="chunk-1",
                document_id=1,
                workspace_id=1,
                text="updated retrieval practice note",
                embedding=embedder.embed_text("updated retrieval practice note"),
                metadata={"document_path": "workspace-1/new.md"},
            )
        ],
    )

    chunks = index.list_chunks(workspace_id=1)
    results = index.search(workspace_id=1, query_embedding=embedder.embed_text("retrieval"), top_k=3)

    index.close()
    shutil.rmtree(persist_dir)

    assert len(chunks) == 1
    assert chunks[0].text == "updated retrieval practice note"
    assert chunks[0].metadata["document_path"] == "workspace-1/new.md"
    assert results[0].text == "updated retrieval practice note"


def test_chroma_vector_index_keeps_workspaces_isolated(tmp_path) -> None:
    persist_dir = tmp_path / "chroma"
    embedder = HashEmbeddingProvider(dimension=8)
    index = ChromaVectorIndex(str(persist_dir))

    index.upsert_chunks(
        workspace_id=1,
        chunks=[
            VectorChunk(
                chunk_id="chunk-1",
                document_id=1,
                workspace_id=1,
                text="workspace one learning note",
                embedding=embedder.embed_text("workspace one learning note"),
                metadata={"document_path": "workspace-1/notes.md"},
            )
        ],
    )
    index.upsert_chunks(
        workspace_id=2,
        chunks=[
            VectorChunk(
                chunk_id="chunk-1",
                document_id=2,
                workspace_id=2,
                text="workspace two cooking note",
                embedding=embedder.embed_text("workspace two cooking note"),
                metadata={"document_path": "workspace-2/notes.md"},
            )
        ],
    )

    workspace_one_results = index.search(workspace_id=1, query_embedding=embedder.embed_text("learning"), top_k=3)
    workspace_two_results = index.search(workspace_id=2, query_embedding=embedder.embed_text("learning"), top_k=3)
    workspace_three_chunks = index.list_chunks(workspace_id=3)

    index.close()
    shutil.rmtree(persist_dir)

    assert [item.document_id for item in workspace_one_results] == [1]
    assert workspace_two_results == []
    assert workspace_three_chunks == []
```

- [ ] **Step 2: Run the targeted tests to verify they fail**

Run: `python -m pytest backend/tests/test_vector_index.py -q`
Expected: FAIL if repeated upsert or workspace isolation is not fully locked down by the current adapter behavior.

- [ ] **Step 3: Write the minimal implementation**

```python
def upsert_chunks(self, *, workspace_id: int, chunks: list[VectorChunk]) -> None:
    if not chunks:
        return
    collection = self._ensure_collection(workspace_id)
    collection.upsert(
        ids=[chunk.chunk_id for chunk in chunks],
        documents=[chunk.text for chunk in chunks],
        embeddings=[chunk.embedding for chunk in chunks],
        metadatas=[
            {
                "document_id": chunk.document_id,
                "workspace_id": chunk.workspace_id,
                **{
                    key: value
                    for key, value in chunk.metadata.items()
                    if isinstance(value, (str, int, float, bool))
                },
            }
            for chunk in chunks
        ],
    )
```

If Task 1 implementation already makes these tests pass, keep production code unchanged and proceed directly to verification. Do not add extra abstraction.

- [ ] **Step 4: Run the targeted tests to verify they pass**

Run: `python -m pytest backend/tests/test_vector_index.py -q`
Expected: PASS for the new replacement/isolation tests and all prior vector index tests.

- [ ] **Step 5: Commit**

```bash
git add backend/tests/test_vector_index.py backend/app/services/vector_index.py
git commit -m "test: lock down chroma workspace isolation"
```

### Task 3: Run Full Verification for the Current Sub-Project

**Files:**
- Modify: `backend/tests/test_vector_index.py` (only if minor test cleanup is needed)
- Modify: `backend/app/services/vector_index.py` (only if verification exposes a small gap)

- [ ] **Step 1: Run backend vector and integration-adjacent verification**

Run: `python -m pytest backend/tests/test_vector_index.py backend/tests/test_runtime_services.py backend/tests/test_runtime_backends.py backend/tests/test_mcp_integration.py -q`
Expected: PASS and no regression in services that depend on the vector index adapter.

- [ ] **Step 2: Run full backend verification**

Run: `python -m pytest backend/tests -q`
Expected: PASS with the current warning baseline only.

- [ ] **Step 3: Run frontend verification**

Run: `npm test`
Expected: PASS because the public vector index behavior used by the frontend remains unchanged.

- [ ] **Step 4: Commit final verification-only adjustments if needed**

```bash
git add backend/tests/test_vector_index.py backend/app/services/vector_index.py
git commit -m "refactor: tighten chroma index read semantics"
```

Only create this commit if verification required a real follow-up code or test adjustment. If no additional changes were needed, skip this commit.
