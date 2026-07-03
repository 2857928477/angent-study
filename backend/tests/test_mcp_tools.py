from backend.app.mcp_tools import locate_document_excerpt, scan_import_documents
from backend.app.services.embeddings import HashEmbeddingProvider
from backend.app.services.vector_index import InMemoryVectorIndex, VectorChunk


def test_scan_import_documents_tool_returns_summary() -> None:
    result = scan_import_documents({"root": "data"})

    assert "scanned" in result["status"]


def test_locate_document_excerpt_tool_returns_located_excerpt() -> None:
    embedder = HashEmbeddingProvider()
    vector_index = InMemoryVectorIndex()
    vector_index.upsert_chunks(
        workspace_id=1,
        chunks=[
            VectorChunk(
                chunk_id="chunk-1",
                workspace_id=1,
                document_id=7,
                text="Chapter 3 focuses on retrieval practice for exam prep.",
                embedding=embedder.embed_text("Chapter 3 focuses on retrieval practice for exam prep."),
                metadata={"document_path": "workspaces/1/documents/7/original/notes.md"},
            )
        ],
    )

    result = locate_document_excerpt(
        {
            "document_id": 7,
            "workspace_id": 1,
            "query": "chapter 3",
            "vector_index": vector_index,
            "embedder": embedder,
        }
    )

    assert result["document_id"] == 7
    assert result["query"] == "chapter 3"
    assert result["matched"] is True
    assert "retrieval practice" in result["excerpt"].lower()
    assert result["location"]["storage_path"].endswith("notes.md")
    assert result["location"]["section_heading"] == ""
