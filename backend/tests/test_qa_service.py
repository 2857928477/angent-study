import json
from pathlib import Path

import pytest
from sqlmodel import Session

from backend.app.models.document import Document, DocumentStatus
from backend.app.services.embeddings import HashEmbeddingProvider
from backend.app.services.qa import ask_workspace_question
from backend.app.services.vector_index import InMemoryVectorIndex, VectorChunk


class StubChatProvider:
    def __init__(self, response: str) -> None:
        self.response = response

    def complete(self, prompt: str) -> str:
        return _structured_response(self.response)


class CapturingChatProvider:
    def __init__(self, response: str) -> None:
        self.response = response
        self.prompts: list[str] = []

    def complete(self, prompt: str) -> str:
        self.prompts.append(prompt)
        return _structured_response(self.response)


class UnavailableChatProvider:
    is_available = False

    def complete(self, prompt: str) -> str:
        raise AssertionError("unavailable provider should not be called")


class RawChatProvider:
    is_available = True

    def __init__(self, response: str) -> None:
        self.response = response

    def complete(self, prompt: str) -> str:
        return self.response


def _structured_response(response: str) -> str:
    if not response or response == "INSUFFICIENT_EVIDENCE" or response.startswith("{"):
        return response
    return json.dumps(
        {
            "answer": response,
            "citation_indexes": [1],
            "insufficient_evidence": False,
        }
    )


class StubRerankProvider:
    def rerank(self, query: str, candidates: list[str]) -> list[int]:
        return list(range(len(candidates)))


class CapturingRerankProvider:
    def __init__(self) -> None:
        self.candidate_batches: list[list[str]] = []

    def rerank(self, query: str, candidates: list[str]) -> list[int]:
        self.candidate_batches.append(candidates)
        return list(range(len(candidates)))


class ForbiddenEmbeddingProvider:
    def embed_text(self, text: str) -> list[float]:
        raise AssertionError("invalid document filter should skip embedding")


class ForbiddenChatProvider:
    def complete(self, prompt: str) -> str:
        raise AssertionError("invalid document filter should skip chat")


class ForbiddenRerankProvider:
    def rerank(self, query: str, candidates: list[str]) -> list[int]:
        raise AssertionError("single evidence candidate should not call rerank")


class BrokenRerankProvider:
    def rerank(self, query: str, candidates: list[str]) -> list[int]:
        return [99, -1]


def _create_document(
    session: Session,
    *,
    workspace_id: int,
    owner_user_id: int,
    filename: str,
    text: str,
) -> Document:
    document = Document(
        workspace_id=workspace_id,
        owner_user_id=owner_user_id,
        filename=filename,
        file_extension=Path(filename).suffix.lstrip("."),
        file_hash=f"hash-{filename}",
        storage_path=f"workspace_{workspace_id}/{filename}",
        mime_type="text/markdown",
        page_count=1,
        file_size=len(text.encode("utf-8")),
        status=DocumentStatus.completed,
        extra_metadata={"extracted_text": text},
    )
    session.add(document)
    session.commit()
    session.refresh(document)
    return document


def _index_document(
    vector_index: InMemoryVectorIndex,
    embedder: HashEmbeddingProvider,
    document: Document,
    text: str,
) -> None:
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


def test_ask_workspace_question_returns_grounded_answer_with_citations(engine):
    embedder = HashEmbeddingProvider(dimension=64)
    vector_index = InMemoryVectorIndex()
    with Session(engine) as session:
        document = _create_document(
            session,
            workspace_id=1,
            owner_user_id=1,
            filename="notes.md",
            text="# Chapter 4\nRetrieval practice strengthens long-term memory.",
        )
        _index_document(
            vector_index,
            embedder,
            document,
            "# Chapter 4\nRetrieval practice strengthens long-term memory.",
        )

        result = ask_workspace_question(
            session=session,
            workspace_id=1,
            question="What does the document say about retrieval practice?",
            mode="hybrid",
            document_id=None,
            tags=None,
            file_extension=None,
            vector_index=vector_index,
            embedder=embedder,
            chat_provider=StubChatProvider("Retrieval practice strengthens long-term memory."),
            rerank_provider=StubRerankProvider(),
            base_dir=None,
        )

    assert result["grounded"] is True
    assert result["reason"] is None
    assert result["answer"] == "Retrieval practice strengthens long-term memory."
    assert len(result["citations"]) == 1
    assert result["citations"][0]["filename"] == "notes.md"
    assert result["citations"][0]["section_heading"] == "Chapter 4"


def test_ask_workspace_question_refuses_when_no_evidence_is_found(engine):
    embedder = HashEmbeddingProvider(dimension=64)
    vector_index = InMemoryVectorIndex()
    with Session(engine) as session:
        result = ask_workspace_question(
            session=session,
            workspace_id=1,
            question="What does the document say about spaced repetition?",
            mode="hybrid",
            document_id=None,
            tags=None,
            file_extension=None,
            vector_index=vector_index,
            embedder=embedder,
            chat_provider=StubChatProvider("This should not be used."),
            rerank_provider=StubRerankProvider(),
            base_dir=None,
        )

    assert result["grounded"] is False
    assert result["reason"] == "insufficient_evidence"
    assert result["citations"] == []
    assert result["answer"] == "根据当前资料，没有找到足够依据回答这个问题。"


def test_ask_workspace_question_refuses_unknown_document_without_retrieval_or_model_calls(engine):
    vector_index = InMemoryVectorIndex()
    with Session(engine) as session:
        foreign_document = _create_document(
            session,
            workspace_id=2,
            owner_user_id=2,
            filename="foreign.md",
            text="# Other workspace\nPrivate retrieval notes.",
        )

        result = ask_workspace_question(
            session=session,
            workspace_id=1,
            question="What does the document say about retrieval practice?",
            mode="hybrid",
            document_id=foreign_document.id,
            tags=None,
            file_extension=None,
            vector_index=vector_index,
            embedder=ForbiddenEmbeddingProvider(),
            chat_provider=ForbiddenChatProvider(),
            rerank_provider=ForbiddenRerankProvider(),
            base_dir=None,
        )

    assert result["grounded"] is False
    assert result["reason"] == "insufficient_evidence"
    assert result["citations"] == []


@pytest.mark.parametrize(
    ("tags", "file_extension"),
    [
        (["biology"], None),
        (None, "pdf"),
    ],
)
def test_ask_workspace_question_refuses_unmatched_filters_without_retrieval_or_model_calls(
    engine,
    tags: list[str] | None,
    file_extension: str | None,
):
    vector_index = InMemoryVectorIndex()
    with Session(engine) as session:
        document = _create_document(
            session,
            workspace_id=1,
            owner_user_id=1,
            filename="notes.md",
            text="# Chapter 4\nRetrieval practice strengthens long-term memory.",
        )
        document.tags = ["memory"]
        session.add(document)
        session.commit()

        result = ask_workspace_question(
            session=session,
            workspace_id=1,
            question="What does the document say about retrieval practice?",
            mode="hybrid",
            document_id=None,
            tags=tags,
            file_extension=file_extension,
            vector_index=vector_index,
            embedder=ForbiddenEmbeddingProvider(),
            chat_provider=ForbiddenChatProvider(),
            rerank_provider=ForbiddenRerankProvider(),
            base_dir=None,
        )

    assert result["grounded"] is False
    assert result["reason"] == "insufficient_evidence"
    assert result["citations"] == []


def test_ask_workspace_question_rejects_overlong_question(engine):
    embedder = HashEmbeddingProvider(dimension=64)
    vector_index = InMemoryVectorIndex()
    with Session(engine) as session:
        try:
            ask_workspace_question(
                session=session,
                workspace_id=1,
                question="x" * 501,
                mode="hybrid",
                document_id=None,
                tags=None,
                file_extension=None,
                vector_index=vector_index,
                embedder=embedder,
                chat_provider=StubChatProvider("This should not be used."),
                rerank_provider=StubRerankProvider(),
                base_dir=None,
            )
        except ValueError as exc:
            assert str(exc) == "Question must be 500 characters or fewer"
        else:
            raise AssertionError("Expected overlong questions to be rejected")


def test_ask_workspace_question_rejects_question_without_searchable_text(engine):
    vector_index = InMemoryVectorIndex()
    with Session(engine) as session:
        _create_document(
            session,
            workspace_id=1,
            owner_user_id=1,
            filename="notes.md",
            text="# Chapter 4\nRetrieval practice strengthens long-term memory.",
        )

        try:
            ask_workspace_question(
                session=session,
                workspace_id=1,
                question="???",
                mode="hybrid",
                document_id=None,
                tags=None,
                file_extension=None,
                vector_index=vector_index,
                embedder=ForbiddenEmbeddingProvider(),
                chat_provider=ForbiddenChatProvider(),
                rerank_provider=ForbiddenRerankProvider(),
                base_dir=None,
            )
        except ValueError as exc:
            assert str(exc) == "Question must include searchable text"
        else:
            raise AssertionError("Expected punctuation-only questions to be rejected")


def test_ask_workspace_question_refuses_when_provider_returns_empty_text(engine):
    embedder = HashEmbeddingProvider(dimension=64)
    vector_index = InMemoryVectorIndex()
    with Session(engine) as session:
        document = _create_document(
            session,
            workspace_id=1,
            owner_user_id=1,
            filename="notes.md",
            text="# Chapter 4\nRetrieval practice strengthens long-term memory.",
        )
        _index_document(
            vector_index,
            embedder,
            document,
            "# Chapter 4\nRetrieval practice strengthens long-term memory.",
        )

        result = ask_workspace_question(
            session=session,
            workspace_id=1,
            question="What does the document say about retrieval practice?",
            mode="hybrid",
            document_id=None,
            tags=None,
            file_extension=None,
            vector_index=vector_index,
            embedder=embedder,
            chat_provider=StubChatProvider(""),
            rerank_provider=StubRerankProvider(),
            base_dir=None,
        )

    assert result["grounded"] is False
    assert result["reason"] == "insufficient_evidence"


def test_ask_workspace_question_keeps_considered_citations_on_refusal(engine):
    embedder = HashEmbeddingProvider(dimension=64)
    vector_index = InMemoryVectorIndex()
    with Session(engine) as session:
        document = _create_document(
            session,
            workspace_id=1,
            owner_user_id=1,
            filename="notes.md",
            text="# Chapter 4\nRetrieval practice strengthens long-term memory.",
        )
        _index_document(
            vector_index,
            embedder,
            document,
            "# Chapter 4\nRetrieval practice strengthens long-term memory.",
        )

        result = ask_workspace_question(
            session=session,
            workspace_id=1,
            question="What does the document say about retrieval practice?",
            mode="hybrid",
            document_id=None,
            tags=None,
            file_extension=None,
            vector_index=vector_index,
            embedder=embedder,
            chat_provider=StubChatProvider("INSUFFICIENT_EVIDENCE"),
            rerank_provider=StubRerankProvider(),
            base_dir=None,
        )

    assert result["grounded"] is False
    assert result["reason"] == "insufficient_evidence"
    assert len(result["citations"]) == 1
    assert result["citations"][0]["storage_path"] == "workspace_1/notes.md"
    assert result["answer"] == "根据当前资料，没有找到足够依据回答这个问题。"


def test_ask_workspace_question_falls_back_to_original_order_when_rerank_is_invalid(engine):
    embedder = HashEmbeddingProvider(dimension=64)
    vector_index = InMemoryVectorIndex()
    with Session(engine) as session:
        document = _create_document(
            session,
            workspace_id=1,
            owner_user_id=1,
            filename="notes.md",
            text="# Chapter 4\nRetrieval practice strengthens long-term memory.",
        )
        _index_document(
            vector_index,
            embedder,
            document,
            "# Chapter 4\nRetrieval practice strengthens long-term memory.",
        )

        result = ask_workspace_question(
            session=session,
            workspace_id=1,
            question="What does the document say about retrieval practice?",
            mode="hybrid",
            document_id=None,
            tags=None,
            file_extension=None,
            vector_index=vector_index,
            embedder=embedder,
            chat_provider=StubChatProvider("Retrieval practice strengthens long-term memory."),
            rerank_provider=BrokenRerankProvider(),
            base_dir=None,
        )

    assert result["grounded"] is True
    assert result["citations"][0]["chunk_id"] == f"doc-{document.id}-chunk-0"


def test_ask_workspace_question_skips_rerank_for_single_evidence_candidate(engine):
    embedder = HashEmbeddingProvider(dimension=64)
    vector_index = InMemoryVectorIndex()
    with Session(engine) as session:
        document = _create_document(
            session,
            workspace_id=1,
            owner_user_id=1,
            filename="notes.md",
            text="# Chapter 4\nRetrieval practice strengthens long-term memory.",
        )
        _index_document(
            vector_index,
            embedder,
            document,
            "# Chapter 4\nRetrieval practice strengthens long-term memory.",
        )

        result = ask_workspace_question(
            session=session,
            workspace_id=1,
            question="What does the document say about retrieval practice?",
            mode="hybrid",
            document_id=None,
            tags=None,
            file_extension=None,
            vector_index=vector_index,
            embedder=embedder,
            chat_provider=StubChatProvider("Retrieval practice strengthens long-term memory."),
            rerank_provider=ForbiddenRerankProvider(),
            base_dir=None,
        )

    assert result["grounded"] is True
    assert result["citations"][0]["chunk_id"] == f"doc-{document.id}-chunk-0"


def test_ask_workspace_question_limits_evidence_text_sent_to_chat_provider(engine):
    embedder = HashEmbeddingProvider(dimension=64)
    vector_index = InMemoryVectorIndex()
    chat_provider = CapturingChatProvider("Retrieval practice is useful.")
    long_tail = " ".join(f"tail-token-{index}" for index in range(250))
    long_text = f"# Chapter 4\nRetrieval practice is useful. {long_tail} FINAL_SENTINEL"

    with Session(engine) as session:
        first_document = _create_document(
            session,
            workspace_id=1,
            owner_user_id=1,
            filename="notes.md",
            text=long_text,
        )
        _index_document(
            vector_index,
            embedder,
            first_document,
            long_text,
        )
        second_text = f"# Chapter 5\nRetrieval practice is useful for review. {long_tail} SECOND_SENTINEL"
        second_document = _create_document(
            session,
            workspace_id=1,
            owner_user_id=1,
            filename="review.md",
            text=second_text,
        )
        _index_document(
            vector_index,
            embedder,
            second_document,
            second_text,
        )

        result = ask_workspace_question(
            session=session,
            workspace_id=1,
            question="What does the document say about retrieval practice?",
            mode="hybrid",
            document_id=None,
            tags=None,
            file_extension=None,
            vector_index=vector_index,
            embedder=embedder,
            chat_provider=chat_provider,
            rerank_provider=StubRerankProvider(),
            base_dir=None,
        )

    assert result["grounded"] is True
    assert chat_provider.prompts
    assert "Retrieval practice is useful." in chat_provider.prompts[0]
    assert "FINAL_SENTINEL" not in chat_provider.prompts[0]
    assert "FINAL_SENTINEL" not in result["citations"][0]["excerpt"]
    assert result["citations"][0]["excerpt"].endswith("...")


def test_ask_workspace_question_limits_evidence_text_sent_to_rerank_provider(engine):
    embedder = HashEmbeddingProvider(dimension=64)
    vector_index = InMemoryVectorIndex()
    rerank_provider = CapturingRerankProvider()
    long_tail = " ".join(f"tail-token-{index}" for index in range(250))
    long_text = f"# Chapter 4\nRetrieval practice is useful. {long_tail} FINAL_SENTINEL"

    with Session(engine) as session:
        first_document = _create_document(
            session,
            workspace_id=1,
            owner_user_id=1,
            filename="notes.md",
            text=long_text,
        )
        _index_document(
            vector_index,
            embedder,
            first_document,
            long_text,
        )
        second_text = f"# Chapter 5\nRetrieval practice is useful for review. {long_tail} SECOND_SENTINEL"
        second_document = _create_document(
            session,
            workspace_id=1,
            owner_user_id=1,
            filename="review.md",
            text=second_text,
        )
        _index_document(
            vector_index,
            embedder,
            second_document,
            second_text,
        )

        result = ask_workspace_question(
            session=session,
            workspace_id=1,
            question="What does the document say about retrieval practice?",
            mode="hybrid",
            document_id=None,
            tags=None,
            file_extension=None,
            vector_index=vector_index,
            embedder=embedder,
            chat_provider=StubChatProvider("Retrieval practice is useful."),
            rerank_provider=rerank_provider,
            base_dir=None,
        )

    assert result["grounded"] is True
    assert rerank_provider.candidate_batches
    assert len(rerank_provider.candidate_batches[0]) == 2
    assert all("Retrieval practice is useful" in candidate for candidate in rerank_provider.candidate_batches[0])
    assert all("FINAL_SENTINEL" not in candidate for candidate in rerank_provider.candidate_batches[0])
    assert all("SECOND_SENTINEL" not in candidate for candidate in rerank_provider.candidate_batches[0])
    assert all(candidate.endswith("...") for candidate in rerank_provider.candidate_batches[0])


def test_ask_workspace_question_deduplicates_matching_evidence_excerpts(engine):
    embedder = HashEmbeddingProvider(dimension=64)
    vector_index = InMemoryVectorIndex()
    chat_provider = CapturingChatProvider("Retrieval practice is useful.")
    shared_tail = " ".join(f"shared-token-{index}" for index in range(250))
    shared_text = f"# Chapter 4\nRetrieval practice is useful. {shared_tail}"
    first_text = f"{shared_text} FIRST_SENTINEL"
    second_text = f"{shared_text} SECOND_SENTINEL"

    with Session(engine) as session:
        first_document = _create_document(
            session,
            workspace_id=1,
            owner_user_id=1,
            filename="notes.md",
            text=first_text,
        )
        _index_document(
            vector_index,
            embedder,
            first_document,
            first_text,
        )
        second_document = _create_document(
            session,
            workspace_id=1,
            owner_user_id=1,
            filename="review.md",
            text=second_text,
        )
        _index_document(
            vector_index,
            embedder,
            second_document,
            second_text,
        )

        result = ask_workspace_question(
            session=session,
            workspace_id=1,
            question="What does the document say about retrieval practice?",
            mode="hybrid",
            document_id=None,
            tags=None,
            file_extension=None,
            vector_index=vector_index,
            embedder=embedder,
            chat_provider=chat_provider,
            rerank_provider=StubRerankProvider(),
            base_dir=None,
        )

    assert result["grounded"] is True
    assert len(result["citations"]) == 1


def test_ask_workspace_question_includes_recent_conversation_context(engine):
    embedder = HashEmbeddingProvider(dimension=64)
    vector_index = InMemoryVectorIndex()
    chat_provider = CapturingChatProvider("It says retrieval practice helps memory.")

    with Session(engine) as session:
        document = _create_document(
            session,
            workspace_id=1,
            owner_user_id=1,
            filename="notes.md",
            text="# Chapter 4\nRetrieval practice strengthens long-term memory.",
        )
        _index_document(
            vector_index,
            embedder,
            document,
            "# Chapter 4\nRetrieval practice strengthens long-term memory.",
        )

        result = ask_workspace_question(
            session=session,
            workspace_id=1,
            question="What does that imply for review?",
            mode="hybrid",
            document_id=None,
            tags=None,
            file_extension=None,
            conversation_context="Recent conversation:\nUser: What is retrieval practice?\nAssistant: It is recall practice.",
            vector_index=vector_index,
            embedder=embedder,
            chat_provider=chat_provider,
            rerank_provider=StubRerankProvider(),
            base_dir=None,
        )

    assert result["grounded"] is True
    assert chat_provider.prompts
    assert "Recent conversation:" in chat_provider.prompts[0]
    assert "What is retrieval practice?" in chat_provider.prompts[0]
    assert "Current question: What does that imply for review?" in chat_provider.prompts[0]
    assert chat_provider.prompts
    assert "[1]" in chat_provider.prompts[0]
    assert "[2]" not in chat_provider.prompts[0]


def test_ask_workspace_question_skips_rerank_when_duplicate_excerpts_leave_single_candidate(engine):
    embedder = HashEmbeddingProvider(dimension=64)
    vector_index = InMemoryVectorIndex()
    shared_tail = " ".join(f"shared-token-{index}" for index in range(250))
    shared_text = f"# Chapter 4\nRetrieval practice is useful. {shared_tail}"
    first_text = f"{shared_text} FIRST_SENTINEL"
    second_text = f"{shared_text} SECOND_SENTINEL"

    with Session(engine) as session:
        first_document = _create_document(
            session,
            workspace_id=1,
            owner_user_id=1,
            filename="notes.md",
            text=first_text,
        )
        _index_document(
            vector_index,
            embedder,
            first_document,
            first_text,
        )
        second_document = _create_document(
            session,
            workspace_id=1,
            owner_user_id=1,
            filename="review.md",
            text=second_text,
        )
        _index_document(
            vector_index,
            embedder,
            second_document,
            second_text,
        )

        result = ask_workspace_question(
            session=session,
            workspace_id=1,
            question="What does the document say about retrieval practice?",
            mode="hybrid",
            document_id=None,
            tags=None,
            file_extension=None,
            vector_index=vector_index,
            embedder=embedder,
            chat_provider=StubChatProvider("Retrieval practice is useful."),
            rerank_provider=ForbiddenRerankProvider(),
            base_dir=None,
        )

    assert result["grounded"] is True
    assert len(result["citations"]) == 1


def test_ask_workspace_question_returns_only_model_selected_citations(engine):
    embedder = HashEmbeddingProvider(dimension=64)
    vector_index = InMemoryVectorIndex()
    response = json.dumps(
        {
            "answer": "The second source provides the requested detail.",
            "citation_indexes": [2],
            "insufficient_evidence": False,
        }
    )
    with Session(engine) as session:
        first = _create_document(
            session,
            workspace_id=1,
            owner_user_id=1,
            filename="first.md",
            text="Retrieval practice supports memory.",
        )
        second = _create_document(
            session,
            workspace_id=1,
            owner_user_id=1,
            filename="second.md",
            text="Retrieval practice should include delayed review.",
        )
        _index_document(vector_index, embedder, first, "Retrieval practice supports memory.")
        _index_document(
            vector_index,
            embedder,
            second,
            "Retrieval practice should include delayed review.",
        )

        result = ask_workspace_question(
            session=session,
            workspace_id=1,
            question="How should retrieval practice be reviewed?",
            mode="hybrid",
            document_id=None,
            tags=None,
            file_extension=None,
            vector_index=vector_index,
            embedder=embedder,
            chat_provider=RawChatProvider(response),
            rerank_provider=StubRerankProvider(),
            base_dir=None,
        )

    assert result["grounded"] is True
    assert [citation["filename"] for citation in result["citations"]] == ["first.md"]


@pytest.mark.parametrize(
    "response",
    [
        "unstructured answer",
        '{"answer":"answer","citation_indexes":[],"insufficient_evidence":false}',
        '{"answer":"answer","citation_indexes":[99],"insufficient_evidence":false}',
    ],
)
def test_ask_workspace_question_refuses_invalid_grounding_output(engine, response: str):
    embedder = HashEmbeddingProvider(dimension=64)
    vector_index = InMemoryVectorIndex()
    with Session(engine) as session:
        document = _create_document(
            session,
            workspace_id=1,
            owner_user_id=1,
            filename="notes.md",
            text="Retrieval practice supports memory.",
        )
        _index_document(vector_index, embedder, document, "Retrieval practice supports memory.")

        result = ask_workspace_question(
            session=session,
            workspace_id=1,
            question="What supports memory?",
            mode="hybrid",
            document_id=None,
            tags=None,
            file_extension=None,
            vector_index=vector_index,
            embedder=embedder,
            chat_provider=RawChatProvider(response),
            rerank_provider=ForbiddenRerankProvider(),
            base_dir=None,
        )

    assert result["grounded"] is False
    assert result["reason"] == "invalid_grounding"
    assert result["citations"] == []


def test_ask_workspace_question_reports_model_unavailable_without_calling_chat(engine):
    embedder = HashEmbeddingProvider(dimension=64)
    vector_index = InMemoryVectorIndex()
    with Session(engine) as session:
        document = _create_document(
            session,
            workspace_id=1,
            owner_user_id=1,
            filename="notes.md",
            text="Retrieval practice supports memory.",
        )
        _index_document(vector_index, embedder, document, "Retrieval practice supports memory.")

        result = ask_workspace_question(
            session=session,
            workspace_id=1,
            question="What supports memory?",
            mode="hybrid",
            document_id=None,
            tags=None,
            file_extension=None,
            vector_index=vector_index,
            embedder=embedder,
            chat_provider=UnavailableChatProvider(),
            rerank_provider=ForbiddenRerankProvider(),
            base_dir=None,
        )

    assert result["grounded"] is False
    assert result["reason"] == "model_unavailable"
    assert len(result["citations"]) == 1


def test_ask_workspace_question_prioritizes_distinct_documents_before_extra_chunks(engine):
    from backend.app.services.qa import _select_evidence
    from backend.app.services.vector_index import SearchResult

    results = [
        SearchResult("a-1", 1, 1, "first evidence", 0.9, {}),
        SearchResult("a-2", 1, 1, "second evidence", 0.8, {}),
        SearchResult("b-1", 2, 1, "third evidence", 0.7, {}),
        SearchResult("c-1", 3, 1, "fourth evidence", 0.6, {}),
        SearchResult("d-1", 4, 1, "fifth evidence", 0.5, {}),
        SearchResult("e-1", 5, 1, "sixth evidence", 0.4, {}),
    ]

    selected = _select_evidence(
        question="question",
        results=results,
        rerank_provider=StubRerankProvider(),
    )

    assert [result.document_id for result in selected] == [1, 2, 3, 4, 5]
