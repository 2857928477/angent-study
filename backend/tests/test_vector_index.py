from backend.app.services.embeddings import HashEmbeddingProvider
from backend.app.services.vector_index import InMemoryVectorIndex, VectorChunk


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

