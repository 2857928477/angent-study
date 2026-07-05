import shutil

import chromadb
import pytest

from backend.app.services.embeddings import HashEmbeddingProvider
from backend.app.services.vector_index import ChromaVectorIndex, InMemoryVectorIndex, VectorChunk


def _collection_names(index: ChromaVectorIndex) -> list[str]:
    return sorted(collection.name for collection in index._client.list_collections())


def test_in_memory_vector_index_ranks_matching_chunk_first() -> None:
    embedder = HashEmbeddingProvider(dimension=8)
    index = InMemoryVectorIndex()

    matching = VectorChunk(
        chunk_id="chunk-1",
        document_id=1,
        workspace_id=1,
        text="machine learning notes",
        embedding=embedder.embed_text("machine learning notes"),
        metadata={"heading": "chapter"},
    )
    unrelated = VectorChunk(
        chunk_id="chunk-2",
        document_id=2,
        workspace_id=1,
        text="cooking recipe",
        embedding=embedder.embed_text("cooking recipe"),
        metadata={},
    )
    index.upsert_chunks(workspace_id=1, chunks=[matching, unrelated])

    results = index.search(workspace_id=1, query_embedding=embedder.embed_text("learning"), top_k=1)

    assert results[0].document_id == 1


def test_in_memory_vector_index_deletes_chunks_for_document() -> None:
    embedder = HashEmbeddingProvider(dimension=8)
    index = InMemoryVectorIndex()
    index.upsert_chunks(
        workspace_id=1,
        chunks=[
            VectorChunk(
                chunk_id="chunk-1",
                document_id=1,
                workspace_id=1,
                text="machine learning notes",
                embedding=embedder.embed_text("machine learning notes"),
                metadata={},
            )
        ],
    )

    index.delete_document(workspace_id=1, document_id=1)
    results = index.search(workspace_id=1, query_embedding=embedder.embed_text("learning"), top_k=1)

    assert results == []


def test_chroma_vector_index_persists_across_instances_and_releases_files(tmp_path) -> None:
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
                text="machine learning notes",
                embedding=embedder.embed_text("machine learning notes"),
                metadata={"document_path": "workspace-1/notes.md"},
            )
        ],
    )
    index.close()

    restarted = ChromaVectorIndex(str(persist_dir))
    results = restarted.search(workspace_id=1, query_embedding=embedder.embed_text("learning"), top_k=1)
    restarted.close()

    shutil.rmtree(persist_dir)

    assert results[0].document_id == 1
    assert not persist_dir.exists()


def test_chroma_vector_index_deletes_chunks_for_document(tmp_path) -> None:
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
                text="machine learning notes",
                embedding=embedder.embed_text("machine learning notes"),
                metadata={"document_path": "workspace-1/notes.md"},
            )
        ],
    )

    index.delete_document(workspace_id=1, document_id=1)
    results = index.search(workspace_id=1, query_embedding=embedder.embed_text("learning"), top_k=1)
    index.close()

    shutil.rmtree(persist_dir)

    assert results == []
    assert not persist_dir.exists()


def test_chroma_vector_index_search_on_unknown_workspace_returns_empty(tmp_path) -> None:
    persist_dir = tmp_path / "chroma"
    embedder = HashEmbeddingProvider(dimension=8)
    index = ChromaVectorIndex(str(persist_dir))

    assert _collection_names(index) == []

    results = index.search(workspace_id=99, query_embedding=embedder.embed_text("learning"), top_k=3)
    collection_names = _collection_names(index)

    index.close()
    shutil.rmtree(persist_dir)

    assert results == []
    assert collection_names == []


def test_chroma_vector_index_list_chunks_on_unknown_workspace_returns_empty(tmp_path) -> None:
    persist_dir = tmp_path / "chroma"
    index = ChromaVectorIndex(str(persist_dir))

    assert _collection_names(index) == []

    chunks = index.list_chunks(workspace_id=99)
    collection_names = _collection_names(index)

    index.close()
    shutil.rmtree(persist_dir)

    assert chunks == []
    assert collection_names == []


def test_chroma_vector_index_delete_document_on_unknown_workspace_is_noop(tmp_path) -> None:
    persist_dir = tmp_path / "chroma"
    embedder = HashEmbeddingProvider(dimension=8)
    index = ChromaVectorIndex(str(persist_dir))

    assert _collection_names(index) == []

    index.delete_document(workspace_id=99, document_id=123)
    results = index.search(workspace_id=99, query_embedding=embedder.embed_text("learning"), top_k=3)
    collection_names = _collection_names(index)

    index.close()
    shutil.rmtree(persist_dir)

    assert results == []
    assert collection_names == []


def test_chroma_vector_index_unknown_workspace_reads_use_direct_collection_lookup(tmp_path, monkeypatch) -> None:
    persist_dir = tmp_path / "chroma"
    embedder = HashEmbeddingProvider(dimension=8)
    index = ChromaVectorIndex(str(persist_dir))

    def fail_list_collections():
        raise AssertionError("list_collections should not be called on unknown-workspace read paths")

    def raise_not_found(*, name: str):
        raise chromadb.errors.NotFoundError(f"Collection [{name}] does not exist")

    monkeypatch.setattr(index._client, "list_collections", fail_list_collections)
    monkeypatch.setattr(index._client, "get_collection", raise_not_found)

    search_results = index.search(workspace_id=99, query_embedding=embedder.embed_text("learning"), top_k=3)
    chunks = index.list_chunks(workspace_id=99)
    index.delete_document(workspace_id=99, document_id=123)

    index.close()
    shutil.rmtree(persist_dir)

    assert search_results == []
    assert chunks == []


def test_chroma_vector_index_reuses_chunk_id_without_leaving_stale_data(tmp_path) -> None:
    persist_dir = tmp_path / "chroma"
    embedder = HashEmbeddingProvider(dimension=8)
    index = ChromaVectorIndex(str(persist_dir))
    original_embedding = embedder.embed_text("old learning note")
    updated_embedding = embedder.embed_text("updated retrieval practice note")

    index.upsert_chunks(
        workspace_id=1,
        chunks=[
            VectorChunk(
                chunk_id="chunk-1",
                document_id=1,
                workspace_id=1,
                text="old learning note",
                embedding=original_embedding,
                metadata={"document_path": "workspace-1/old.md"},
            ),
            VectorChunk(
                chunk_id="chunk-2",
                document_id=2,
                workspace_id=1,
                text="learning reference guide",
                embedding=embedder.embed_text("learning reference guide"),
                metadata={"document_path": "workspace-1/reference.md"},
            )
        ],
    )

    before_replacement_results = index.search(
        workspace_id=1,
        query_embedding=original_embedding,
        top_k=10,
    )

    index.upsert_chunks(
        workspace_id=1,
        chunks=[
            VectorChunk(
                chunk_id="chunk-1",
                document_id=1,
                workspace_id=1,
                text="updated retrieval practice note",
                embedding=updated_embedding,
                metadata={"document_path": "workspace-1/new.md"},
            )
        ],
    )

    chunks = index.list_chunks(workspace_id=1)
    updated_embedding_results = index.search(
        workspace_id=1,
        query_embedding=updated_embedding,
        top_k=10,
    )
    stale_embedding_results = index.search(
        workspace_id=1,
        query_embedding=original_embedding,
        top_k=10,
    )
    retrieval_results = index.search(workspace_id=1, query_embedding=embedder.embed_text("retrieval"), top_k=10)

    index.close()
    shutil.rmtree(persist_dir)

    before_replacement_chunk = next(item for item in before_replacement_results if item.chunk_id == "chunk-1")
    assert len(chunks) == 2
    assert {chunk.chunk_id for chunk in chunks} == {"chunk-1", "chunk-2"}
    updated_chunk = next(chunk for chunk in chunks if chunk.chunk_id == "chunk-1")
    assert updated_chunk.text == "updated retrieval practice note"
    assert updated_chunk.metadata["document_path"] == "workspace-1/new.md"
    assert updated_chunk.embedding == pytest.approx(updated_embedding)
    assert updated_chunk.embedding != original_embedding

    updated_embedding_chunk = next(item for item in updated_embedding_results if item.chunk_id == "chunk-1")
    stale_embedding_chunk = next(item for item in stale_embedding_results if item.chunk_id == "chunk-1")
    retrieval_chunk = next(item for item in retrieval_results if item.chunk_id == "chunk-1")

    assert before_replacement_chunk.score == pytest.approx(1.0)
    assert updated_embedding_chunk.text == "updated retrieval practice note"
    assert updated_embedding_chunk.score == pytest.approx(1.0)
    assert stale_embedding_chunk.score < 1.0
    assert stale_embedding_chunk.score < before_replacement_chunk.score
    assert retrieval_chunk.text == "updated retrieval practice note"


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
            ),
            VectorChunk(
                chunk_id="chunk-2",
                document_id=3,
                workspace_id=1,
                text="workspace one retrieval practice summary",
                embedding=embedder.embed_text("workspace one retrieval practice summary"),
                metadata={"document_path": "workspace-1/summary.md"},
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
            ),
            VectorChunk(
                chunk_id="chunk-2",
                document_id=4,
                workspace_id=2,
                text="workspace two baking checklist",
                embedding=embedder.embed_text("workspace two baking checklist"),
                metadata={"document_path": "workspace-2/checklist.md"},
            )
        ],
    )

    workspace_one_results = index.search(
        workspace_id=1,
        query_embedding=embedder.embed_text("learning"),
        top_k=10,
    )
    workspace_two_results = index.search(
        workspace_id=2,
        query_embedding=embedder.embed_text("cooking"),
        top_k=10,
    )
    workspace_three_chunks = index.list_chunks(workspace_id=3)

    index.close()
    shutil.rmtree(persist_dir)

    assert {item.document_id for item in workspace_one_results} == {1, 3}
    assert {item.workspace_id for item in workspace_one_results} == {1}
    assert {item.document_id for item in workspace_two_results} == {2, 4}
    assert {item.workspace_id for item in workspace_two_results} == {2}
    assert workspace_three_chunks == []
