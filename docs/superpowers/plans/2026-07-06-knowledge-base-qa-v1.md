# Knowledge Base QA v1 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add a backend-only knowledge-base QA v1 flow that answers from retrieved workspace evidence, refuses when evidence is insufficient, and returns traceable citations.

**Architecture:** Keep this round backend-only and layered on top of the existing retrieval stack. Add a focused QA orchestration service, expose it through a dedicated FastAPI endpoint, reuse the current runtime provider abstraction, and lock the behavior down with targeted pytest coverage before broad regression verification.

**Tech Stack:** FastAPI, Pydantic v2, SQLModel, pytest, Chroma, existing runtime model providers

---

## File Structure

- `backend/app/services/qa.py`
  Responsibility: orchestrate retrieval, optional rerank, grounded prompt building, refusal handling, and citation assembly.
- `backend/app/schemas/qa.py`
  Responsibility: define request and response payloads for the QA endpoint.
- `backend/app/api/qa.py`
  Responsibility: auth, workspace access checks, request validation, and response wiring for `POST /api/workspaces/{workspace_id}/qa/ask`.
- `backend/app/main.py`
  Responsibility: register the new QA router.
- `backend/tests/test_qa_service.py`
  Responsibility: unit coverage for grounded answers, refusal behavior, rerank fallback, and citation assembly.
- `backend/tests/test_qa_api.py`
  Responsibility: endpoint coverage for auth, workspace isolation, validation, successful answer payloads, and refusal payloads.

### Task 1: Build the Core QA Service

**Files:**
- Create: `backend/tests/test_qa_service.py`
- Create: `backend/app/services/qa.py`

- [ ] **Step 1: Write the failing tests**

```python
from pathlib import Path

from sqlmodel import Session

from backend.app.models.document import Document, DocumentStatus
from backend.app.services.embeddings import HashEmbeddingProvider
from backend.app.services.qa import ask_workspace_question
from backend.app.services.vector_index import InMemoryVectorIndex, VectorChunk


class StubChatProvider:
    def __init__(self, response: str) -> None:
        self.response = response

    def complete(self, prompt: str) -> str:
        return self.response


class StubRerankProvider:
    def rerank(self, query: str, candidates: list[str]) -> list[int]:
        return list(range(len(candidates)))


def _create_document(session: Session, *, workspace_id: int, owner_user_id: int, filename: str, text: str) -> Document:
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


def _index_document(vector_index: InMemoryVectorIndex, embedder: HashEmbeddingProvider, document: Document, text: str) -> None:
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
        _index_document(vector_index, embedder, document, "# Chapter 4\nRetrieval practice strengthens long-term memory.")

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
    assert "evidence" in result["answer"].lower()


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
        _index_document(vector_index, embedder, document, "# Chapter 4\nRetrieval practice strengthens long-term memory.")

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
```

- [ ] **Step 2: Run the targeted tests to verify they fail**

Run: `python -m pytest backend/tests/test_qa_service.py -q`

Expected: FAIL with `ModuleNotFoundError` for `backend.app.services.qa` or import failures because the QA service does not exist yet.

- [ ] **Step 3: Write the minimal implementation**

```python
from __future__ import annotations

import re
from pathlib import Path
from typing import Any, Literal

from sqlmodel import Session

from backend.app.models.document import Document
from backend.app.services.documents import list_documents
from backend.app.services.search import combine_search_candidates, filter_search_results, rank_keyword_candidates
from backend.app.services.search_service import build_excerpt_location
from backend.app.services.vector_index import SearchResult

QAMode = Literal["semantic", "keyword", "hybrid"]

_TOKEN_PATTERN = re.compile(r"[a-z0-9]+", re.IGNORECASE)
_REFUSAL_REASON = "insufficient_evidence"
_REFUSAL_ANSWER = "No sufficient evidence to answer this question."
_SEARCH_LIMIT = 20
_EVIDENCE_LIMIT = 5


def ask_workspace_question(
    *,
    session: Session,
    workspace_id: int,
    question: str,
    mode: QAMode,
    document_id: int | None,
    tags: list[str] | None,
    file_extension: str | None,
    vector_index,
    embedder,
    chat_provider,
    rerank_provider,
    base_dir: Path | None,
) -> dict[str, Any]:
    normalized_question = question.strip()
    if not normalized_question:
        raise ValueError("Question is required")

    documents = list_documents(session, workspace_id=workspace_id)
    documents_by_id = {document.id: document for document in documents}
    results = _retrieve_candidates(
        workspace_id=workspace_id,
        question=normalized_question,
        mode=mode,
        document_id=document_id,
        tags=tags,
        file_extension=file_extension,
        vector_index=vector_index,
        embedder=embedder,
        documents_by_id=documents_by_id,
    )
    if not results:
        return _build_refusal(question=normalized_question, citations=[])

    selected = _select_evidence(
        question=normalized_question,
        results=results,
        rerank_provider=rerank_provider,
    )
    if not selected:
        return _build_refusal(question=normalized_question, citations=[])

    citations = [
        _citation_payload(
            document=documents_by_id.get(result.document_id),
            result=result,
            base_dir=base_dir,
        )
        for result in selected
    ]
    prompt = _build_grounded_prompt(question=normalized_question, evidence=selected)
    answer = chat_provider.complete(prompt).strip()
    if not answer or answer == "INSUFFICIENT_EVIDENCE":
        return _build_refusal(question=normalized_question, citations=[])

    return {
        "question": normalized_question,
        "answer": answer,
        "grounded": True,
        "reason": None,
        "citations": citations,
    }


def _retrieve_candidates(
    *,
    workspace_id: int,
    question: str,
    mode: QAMode,
    document_id: int | None,
    tags: list[str] | None,
    file_extension: str | None,
    vector_index,
    embedder,
    documents_by_id: dict[int, Document],
) -> list[SearchResult]:
    semantic_results: list[SearchResult] = []
    if mode in {"semantic", "hybrid"}:
        semantic_results = vector_index.search(
            workspace_id=workspace_id,
            query_embedding=embedder.embed_text(question),
            top_k=_SEARCH_LIMIT,
        )

    keyword_results: list[SearchResult] = []
    if mode in {"keyword", "hybrid"}:
        keyword_results = rank_keyword_candidates(
            workspace_id=workspace_id,
            query=question,
            candidates=vector_index.list_chunks(workspace_id=workspace_id),
        )

    if mode == "semantic":
        ranked = semantic_results
    elif mode == "keyword":
        ranked = keyword_results
    else:
        ranked = combine_search_candidates(
            semantic_results=semantic_results,
            keyword_results=keyword_results,
            top_k=_SEARCH_LIMIT,
        )

    filtered = filter_search_results(
        results=[result for result in ranked if result.score > 0],
        documents_by_id=documents_by_id,
        document_id=document_id,
        tags=tags,
        file_extension=file_extension,
    )
    return filtered[:_SEARCH_LIMIT]


def _select_evidence(*, question: str, results: list[SearchResult], rerank_provider) -> list[SearchResult]:
    if not results:
        return []
    window = results[:_EVIDENCE_LIMIT]
    ranking = rerank_provider.rerank(question, [item.text for item in window])
    if ranking:
        window = [window[index] for index in ranking if 0 <= index < len(window)]

    selected: list[SearchResult] = []
    seen_texts: set[str] = set()
    for result in window:
        normalized = " ".join(result.text.split())
        if not normalized or normalized in seen_texts:
            continue
        seen_texts.add(normalized)
        selected.append(result)
    return selected


def _build_grounded_prompt(*, question: str, evidence: list[SearchResult]) -> str:
    sections = ["You answer only from the provided evidence.", "If the evidence is insufficient, return INSUFFICIENT_EVIDENCE.", f"Question: {question}", "Evidence:"]
    for index, item in enumerate(evidence, start=1):
        sections.append(f"[{index}] {item.text}")
    return "\n".join(sections)


def _citation_payload(*, document: Document | None, result: SearchResult, base_dir: Path | None) -> dict[str, Any]:
    location = build_excerpt_location(
        document=document,
        excerpt=result.text,
        metadata=result.metadata,
        base_dir=base_dir,
    )
    return {
        "chunk_id": result.chunk_id,
        "document_id": result.document_id,
        "workspace_id": result.workspace_id,
        "filename": document.filename if document is not None else "",
        "storage_path": location["storage_path"],
        "excerpt": result.text,
        "score": result.score,
        "section_heading": location["section_heading"],
        "section_index": location["section_index"],
        "metadata": result.metadata,
    }


def _build_refusal(*, question: str, citations: list[dict[str, Any]]) -> dict[str, Any]:
    return {
        "question": question,
        "answer": _REFUSAL_ANSWER,
        "grounded": False,
        "reason": _REFUSAL_REASON,
        "citations": citations,
    }
```

- [ ] **Step 4: Run the targeted tests to verify they pass**

Run: `python -m pytest backend/tests/test_qa_service.py -q`

Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add backend/app/services/qa.py backend/tests/test_qa_service.py
git commit -m "feat: add knowledge base qa service"
```

### Task 2: Expose the QA Endpoint and Schemas

**Files:**
- Create: `backend/tests/test_qa_api.py`
- Create: `backend/app/schemas/qa.py`
- Create: `backend/app/api/qa.py`
- Modify: `backend/app/main.py`

- [ ] **Step 1: Write the failing tests**

```python
class StubChatProvider:
    def __init__(self, response: str) -> None:
        self.response = response

    def complete(self, prompt: str) -> str:
        return self.response


def test_qa_ask_returns_grounded_answer_with_citations(client):
    login = client.post(
        "/api/auth/login",
        json={"email": "admin@example.com", "password": "Password123!"},
    ).json()
    headers = {"Authorization": f"Bearer {login['access_token']}"}
    workspace_id = login["current_workspace"]["id"]
    client.app.state.services.chat_provider = StubChatProvider("Retrieval practice strengthens long-term memory.")

    client.post(
        f"/api/workspaces/{workspace_id}/documents/upload",
        headers=headers,
        files={
            "files": (
                "notes.md",
                b"# Chapter 4\nRetrieval practice strengthens long-term memory.",
                "text/markdown",
            )
        },
    )

    response = client.post(
        f"/api/workspaces/{workspace_id}/qa/ask",
        headers=headers,
        json={"question": "What does the document say about retrieval practice?", "mode": "hybrid"},
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["grounded"] is True
    assert payload["reason"] is None
    assert payload["citations"][0]["filename"] == "notes.md"
    assert payload["citations"][0]["section_heading"] == "Chapter 4"


def test_qa_ask_rejects_blank_question(client):
    login = client.post(
        "/api/auth/login",
        json={"email": "admin@example.com", "password": "Password123!"},
    ).json()
    headers = {"Authorization": f"Bearer {login['access_token']}"}
    workspace_id = login["current_workspace"]["id"]

    response = client.post(
        f"/api/workspaces/{workspace_id}/qa/ask",
        headers=headers,
        json={"question": "   "},
    )

    assert response.status_code == 422


def test_qa_ask_requires_authentication(client):
    response = client.post(
        "/api/workspaces/1/qa/ask",
        json={"question": "What does the document say?"},
    )

    assert response.status_code == 401


def test_qa_ask_respects_workspace_isolation(client):
    admin = client.post(
        "/api/auth/login",
        json={"email": "admin@example.com", "password": "Password123!"},
    ).json()
    admin_headers = {"Authorization": f"Bearer {admin['access_token']}"}

    user = client.post(
        "/api/auth/register",
        json={"email": "reader@example.com", "password": "Password123!"},
    ).json()
    other_workspace_id = user["current_workspace"]["id"]

    response = client.post(
        f"/api/workspaces/{other_workspace_id}/qa/ask",
        headers=admin_headers,
        json={"question": "What does the document say?"},
    )

    assert response.status_code == 404
    assert response.json()["detail"] == "Workspace not found"


def test_qa_ask_returns_refusal_payload_when_evidence_is_insufficient(client):
    login = client.post(
        "/api/auth/login",
        json={"email": "admin@example.com", "password": "Password123!"},
    ).json()
    headers = {"Authorization": f"Bearer {login['access_token']}"}
    workspace_id = login["current_workspace"]["id"]

    response = client.post(
        f"/api/workspaces/{workspace_id}/qa/ask",
        headers=headers,
        json={"question": "What does the document say about spaced repetition?", "mode": "hybrid"},
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["grounded"] is False
    assert payload["reason"] == "insufficient_evidence"
```

- [ ] **Step 2: Run the targeted tests to verify they fail**

Run: `python -m pytest backend/tests/test_qa_api.py -q`

Expected: FAIL with `404 Not Found` because the QA endpoint is not registered yet.

- [ ] **Step 3: Write the minimal implementation**

```python
from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field, field_validator


class QAAskRequest(BaseModel):
    question: str = Field(min_length=1)
    mode: Literal["semantic", "keyword", "hybrid"] = "hybrid"
    document_id: int | None = None
    tags: list[str] = Field(default_factory=list)
    file_extension: str | None = None

    @field_validator("question")
    @classmethod
    def validate_question(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("Question is required")
        return value


class QACitationResponse(BaseModel):
    chunk_id: str
    document_id: int
    workspace_id: int
    filename: str
    storage_path: str
    excerpt: str
    score: float
    section_heading: str
    section_index: int
    metadata: dict[str, Any]


class QAAskResponse(BaseModel):
    question: str
    answer: str
    grounded: bool
    reason: str | None
    citations: list[QACitationResponse]
```

```python
from __future__ import annotations

from fastapi import APIRouter, HTTPException, Request, status
from sqlmodel import Session

from backend.app.api.deps import require_current_user
from backend.app.schemas.qa import QAAskRequest, QAAskResponse
from backend.app.services.qa import ask_workspace_question
from backend.app.services.workspaces import get_workspace_for_owner

router = APIRouter()


@router.post("/workspaces/{workspace_id}/qa/ask", response_model=QAAskResponse)
def ask_workspace_question_endpoint(
    workspace_id: int,
    request: Request,
    payload: QAAskRequest,
) -> QAAskResponse:
    user = require_current_user(request)
    with Session(request.app.state.engine) as session:
        workspace = get_workspace_for_owner(session, workspace_id=workspace_id, owner_user_id=user.id)
        if workspace is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Workspace not found")
        try:
            result = ask_workspace_question(
                session=session,
                workspace_id=workspace.id,
                question=payload.question,
                mode=payload.mode,
                document_id=payload.document_id,
                tags=payload.tags,
                file_extension=payload.file_extension,
                vector_index=request.app.state.services.vector_index,
                embedder=request.app.state.services.embedder,
                chat_provider=request.app.state.services.chat_provider,
                rerank_provider=request.app.state.services.rerank_provider,
                base_dir=request.app.state.settings.data_dir,
            )
        except ValueError as exc:
            raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)) from exc
        return QAAskResponse(**result)
```

```python
from backend.app.api.qa import router as qa_router
```

```python
app.include_router(qa_router, prefix="/api", tags=["qa"])
```

- [ ] **Step 4: Run the targeted tests to verify they pass**

Run: `python -m pytest backend/tests/test_qa_api.py -q`

Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add backend/app/schemas/qa.py backend/app/api/qa.py backend/app/main.py backend/tests/test_qa_api.py
git commit -m "feat: add knowledge base qa endpoint"
```

### Task 3: Harden Refusal Traceability and Rerank Fallback

**Files:**
- Modify: `backend/tests/test_qa_service.py`
- Modify: `backend/app/services/qa.py`

- [ ] **Step 1: Write the failing tests**

```python
class BrokenRerankProvider:
    def rerank(self, query: str, candidates: list[str]) -> list[int]:
        return [99, -1]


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
        _index_document(vector_index, embedder, document, "# Chapter 4\nRetrieval practice strengthens long-term memory.")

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
        _index_document(vector_index, embedder, document, "# Chapter 4\nRetrieval practice strengthens long-term memory.")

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
```

- [ ] **Step 2: Run the targeted tests to verify they fail**

Run: `python -m pytest backend/tests/test_qa_service.py -q`

Expected: FAIL because the current QA service drops citations on refusal and trusts rerank output without validating indexes.

- [ ] **Step 3: Write the minimal implementation**

```python
def ask_workspace_question(
    *,
    session: Session,
    workspace_id: int,
    question: str,
    mode: QAMode,
    document_id: int | None,
    tags: list[str] | None,
    file_extension: str | None,
    vector_index,
    embedder,
    chat_provider,
    rerank_provider,
    base_dir: Path | None,
) -> dict[str, Any]:
    normalized_question = question.strip()
    if not normalized_question:
        raise ValueError("Question is required")

    documents = list_documents(session, workspace_id=workspace_id)
    documents_by_id = {document.id: document for document in documents}
    results = _retrieve_candidates(
        workspace_id=workspace_id,
        question=normalized_question,
        mode=mode,
        document_id=document_id,
        tags=tags,
        file_extension=file_extension,
        vector_index=vector_index,
        embedder=embedder,
        documents_by_id=documents_by_id,
    )
    if not results:
        return _build_refusal(question=normalized_question, citations=[])

    selected = _select_evidence(
        question=normalized_question,
        results=results,
        rerank_provider=rerank_provider,
    )
    citations = [
        _citation_payload(
            document=documents_by_id.get(result.document_id),
            result=result,
            base_dir=base_dir,
        )
        for result in selected
    ]
    if not selected:
        return _build_refusal(question=normalized_question, citations=[])

    prompt = _build_grounded_prompt(question=normalized_question, evidence=selected)
    answer = chat_provider.complete(prompt).strip()
    if not answer or answer == "INSUFFICIENT_EVIDENCE":
        return _build_refusal(question=normalized_question, citations=citations)

    return {
        "question": normalized_question,
        "answer": answer,
        "grounded": True,
        "reason": None,
        "citations": citations,
    }


def _select_evidence(*, question: str, results: list[SearchResult], rerank_provider) -> list[SearchResult]:
    if not results:
        return []
    window = results[:_EVIDENCE_LIMIT]
    ranking = rerank_provider.rerank(question, [item.text for item in window])
    if not _is_valid_ranking(ranking=ranking, candidate_count=len(window)):
        ranking = list(range(len(window)))
    window = [window[index] for index in ranking]

    selected: list[SearchResult] = []
    seen_texts: set[str] = set()
    for result in window:
        normalized = " ".join(result.text.split())
        if not normalized or normalized in seen_texts:
            continue
        seen_texts.add(normalized)
        selected.append(result)
    return selected


def _is_valid_ranking(*, ranking: list[int], candidate_count: int) -> bool:
    if len(ranking) != candidate_count:
        return False
    return sorted(ranking) == list(range(candidate_count))
```

- [ ] **Step 4: Run the targeted tests to verify they pass**

Run: `python -m pytest backend/tests/test_qa_service.py -q`

Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add backend/app/services/qa.py backend/tests/test_qa_service.py
git commit -m "fix: harden qa refusal citations and rerank fallback"
```

### Task 4: Verify the QA Regression Surface

**Files:**
- Modify: `backend/app/services/qa.py` (only if a regression fix is required)
- Modify: `backend/app/api/qa.py` (only if a regression fix is required)
- Modify: `backend/tests/test_qa_service.py` (only if a regression expectation must be tightened)
- Modify: `backend/tests/test_qa_api.py` (only if a regression expectation must be tightened)

- [ ] **Step 1: Run the focused QA suite**

Run: `python -m pytest backend/tests/test_qa_service.py backend/tests/test_qa_api.py -q`

Expected: PASS

- [ ] **Step 2: Run the adjacent retrieval regressions**

Run: `python -m pytest backend/tests/test_search_api.py backend/tests/test_search_service.py backend/tests/test_mcp_tools.py -q`

Expected: PASS

- [ ] **Step 3: Run the backend regression bundle for runtime and end-to-end wiring**

Run: `python -m pytest backend/tests/test_runtime_services.py backend/tests/test_runtime_backends.py backend/tests/test_mcp_integration.py -q`

Expected: PASS

- [ ] **Step 4: If verification fails, return to the relevant earlier task instead of expanding scope**

If any command in Steps 1-3 fails:

- return to Task 1 if the failure is about missing answers, refusal basics, or candidate selection
- return to Task 2 if the failure is about schema validation, auth, or router registration
- return to Task 3 if the failure is about refusal citations or rerank fallback
- do not add frontend QA, session memory, summaries, or new MCP tools during verification cleanup

- [ ] **Step 5: Commit**

```bash
git add backend/app/services/qa.py backend/app/api/qa.py backend/tests/test_qa_service.py backend/tests/test_qa_api.py
git commit -m "test: verify knowledge base qa regression surface"
```

Only create this final commit if Task 4 required a small regression fix after the main feature commits. If all verification passes immediately after Tasks 1-3, skip this commit.
