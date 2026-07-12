import json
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
        evidence_count = sum(line.startswith("[") for line in prompt.splitlines())
        return _structured_response(self.response, evidence_count=evidence_count)


class UnavailableChatProvider:
    is_available = False

    def __init__(self) -> None:
        self.prompts: list[str] = []

    def complete(self, prompt: str) -> str:
        self.prompts.append(prompt)
        raise AssertionError("unavailable provider should not be called")


def _structured_response(response: str, *, evidence_count: int) -> str:
    if not response or response == "INSUFFICIENT_EVIDENCE" or response.startswith("{"):
        return response
    lines = [line.strip() for line in response.splitlines() if line.strip()]
    summary = lines[0].split(":", 1)[-1].strip()
    points = [line.lstrip("-").strip() for line in lines if line.startswith("-")]
    citation_indexes = list(range(1, evidence_count + 1))
    return json.dumps(
        {
            "summary": summary,
            "summary_citation_indexes": citation_indexes,
            "key_points": [
                {"text": point, "citation_indexes": citation_indexes}
                for point in points
            ],
            "section_summaries": [
                {
                    "heading": "Chapter 4",
                    "summary": summary,
                    "citation_indexes": citation_indexes,
                }
            ],
            "keywords": [{"text": "retrieval practice", "citation_indexes": citation_indexes}],
            "review_outline": [{"text": "Review Chapter 4", "citation_indexes": citation_indexes}],
            "study_questions": [
                {
                    "question": "What strengthens memory?",
                    "answer": "Retrieval practice.",
                    "citation_indexes": citation_indexes,
                }
            ],
            "insufficient_evidence": False,
        }
    )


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
    assert result["section_summaries"][0]["citations"][0]["chunk_id"].endswith("chunk-0")
    assert result["keywords"][0]["text"] == "retrieval practice"
    assert result["keywords"][0]["citations"]
    assert result["review_outline"][0]["citations"]
    assert result["study_questions"][0]["citations"]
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


def test_summarize_document_batches_long_documents_and_limits_excerpt_length(engine):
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
    assert len(result["citations"]) == 7
    assert all(len(citation["excerpt"]) <= 803 for citation in result["citations"])
    assert len(chat_provider.prompts) == 2
    assert "Chunk 5" not in chat_provider.prompts[0]
    assert "Chunk 5" in chat_provider.prompts[1]


def test_summarize_document_uses_metadata_cache_until_file_hash_changes(engine):
    vector_index = InMemoryVectorIndex()
    chat_provider = StubChatProvider("Summary: Cached summary\nKey points:\n- Cached point")

    with Session(engine) as session:
        document = _create_document(session)
        _index_document(vector_index, document)

        first = summarize_document(
            session=session,
            workspace_id=1,
            document=document,
            vector_index=vector_index,
            chat_provider=chat_provider,
            base_dir=None,
        )
        second = summarize_document(
            session=session,
            workspace_id=1,
            document=document,
            vector_index=vector_index,
            chat_provider=chat_provider,
            base_dir=None,
        )
        document.file_hash = "changed-hash"
        session.add(document)
        session.commit()
        third = summarize_document(
            session=session,
            workspace_id=1,
            document=document,
            vector_index=vector_index,
            chat_provider=chat_provider,
            base_dir=None,
        )

    assert first == second
    assert third["grounded"] is True
    assert len(chat_provider.prompts) == 2


def test_summarize_document_refuses_invalid_item_citations(engine):
    vector_index = InMemoryVectorIndex()
    chat_provider = StubChatProvider(
        json.dumps(
            {
                "summary": "Unsupported summary",
                "summary_citation_indexes": [99],
                "key_points": [],
                "section_summaries": [],
                "keywords": [],
                "review_outline": [],
                "study_questions": [],
                "insufficient_evidence": False,
            }
        )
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
            base_dir=None,
        )

    assert result["grounded"] is False
    assert result["reason"] == "invalid_grounding"
    assert result["citations"] == []


def test_summarize_document_reports_model_unavailable_without_calling_chat(engine):
    vector_index = InMemoryVectorIndex()
    chat_provider = UnavailableChatProvider()

    with Session(engine) as session:
        document = _create_document(session)
        _index_document(vector_index, document)
        result = summarize_document(
            session=session,
            workspace_id=1,
            document=document,
            vector_index=vector_index,
            chat_provider=chat_provider,
            base_dir=None,
        )

    assert result["grounded"] is False
    assert result["reason"] == "model_unavailable"
    assert result["citations"]
    assert chat_provider.prompts == []
