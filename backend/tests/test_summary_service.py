from pathlib import Path

from sqlmodel import Session

from backend.app.models.document import Document, DocumentStatus
from backend.app.services.embeddings import HashEmbeddingProvider
from backend.app.services.summary import summarize_document
from backend.app.services.vector_index import InMemoryVectorIndex, VectorChunk


class StubChatProvider:
    def __init__(self, response: str) -> None:
        self.response = response
        self.prompts: list[str] = []

    def complete(self, prompt: str) -> str:
        self.prompts.append(prompt)
        return self.response


def _create_document(
    session: Session,
    *,
    status: DocumentStatus = DocumentStatus.completed,
) -> Document:
    document = Document(
        workspace_id=1,
        owner_user_id=1,
        filename="notes.md",
        file_extension="md",
        file_hash="hash-notes",
        storage_path="workspace_1/notes.md",
        mime_type="text/markdown",
        page_count=1,
        file_size=128,
        status=status,
        extra_metadata={"extracted_text": "# Chapter 4\nRetrieval practice strengthens memory."},
    )
    session.add(document)
    session.commit()
    session.refresh(document)
    return document


def _index_document(vector_index: InMemoryVectorIndex, document: Document) -> None:
    embedder = HashEmbeddingProvider(dimension=64)
    text = "# Chapter 4\nRetrieval practice strengthens long-term memory."
    vector_index.upsert_chunks(
        workspace_id=document.workspace_id,
        chunks=[
            VectorChunk(
                chunk_id=f"doc-{document.id}-chunk-0",
                document_id=document.id,
                workspace_id=document.workspace_id,
                text=text,
                embedding=embedder.embed_text(text),
                metadata={"document_path": document.storage_path},
            )
        ],
    )


def test_summarize_document_returns_grounded_summary_with_citations(engine):
    vector_index = InMemoryVectorIndex()
    chat_provider = StubChatProvider(
        "Summary: Retrieval practice helps learners remember material by recalling it.\n"
        "Key points:\n"
        "- Retrieval practice strengthens memory.\n"
        "- The evidence comes from Chapter 4."
    )

    with Session(engine) as session:
        document = _create_document(session)
        _index_document(vector_index, document)

        result = summarize_document(
            session=session,
            workspace_id=1,
            document=document,
            vector_index=vector_index,
            chat_provider=chat_provider,
            base_dir=Path("."),
        )

    assert result["grounded"] is True
    assert result["reason"] is None
    assert "Retrieval practice helps learners remember" in result["summary"]
    assert result["key_points"] == [
        "Retrieval practice strengthens memory.",
        "The evidence comes from Chapter 4.",
    ]
    assert result["citations"][0]["filename"] == "notes.md"
    assert "Evidence:" in chat_provider.prompts[0]


def test_summarize_document_refuses_without_indexed_chunks(engine):
    vector_index = InMemoryVectorIndex()
    chat_provider = StubChatProvider("This should not be used.")

    with Session(engine) as session:
        document = _create_document(session)

        result = summarize_document(
            session=session,
            workspace_id=1,
            document=document,
            vector_index=vector_index,
            chat_provider=chat_provider,
            base_dir=None,
        )

    assert result["grounded"] is False
    assert result["reason"] == "insufficient_evidence"
    assert result["summary"] == ""
    assert result["key_points"] == []
    assert result["citations"] == []
    assert chat_provider.prompts == []


def test_summarize_document_limits_chunks_and_excerpt_length(engine):
    vector_index = InMemoryVectorIndex()
    chat_provider = StubChatProvider("Summary: Bounded summary\nKey points:\n- Bounded evidence")

    with Session(engine) as session:
        document = _create_document(session)
        embedder = HashEmbeddingProvider(dimension=64)
        chunks = []
        for index in range(7):
            text = f"Chunk {index} " + ("evidence " * 150)
            chunks.append(
                VectorChunk(
                    chunk_id=f"doc-{document.id}-chunk-{index}",
                    document_id=document.id,
                    workspace_id=document.workspace_id,
                    text=text,
                    embedding=embedder.embed_text(text),
                    metadata={"document_path": document.storage_path},
                )
            )
        vector_index.upsert_chunks(workspace_id=document.workspace_id, chunks=chunks)

        result = summarize_document(
            session=session,
            workspace_id=1,
            document=document,
            vector_index=vector_index,
            chat_provider=chat_provider,
            base_dir=None,
        )

    assert result["grounded"] is True
    assert len(result["citations"]) == 5
    assert all(len(citation["excerpt"]) <= 803 for citation in result["citations"])
    assert "Chunk 5" not in chat_provider.prompts[0]
