# Single Document Summary v1 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add a minimal single-document summary flow that generates one grounded summary for one completed document, returns traceable citations, and exposes the result from the existing document detail drawer.

**Architecture:** Keep the summary slice narrow and grounded. Add one backend summary service that reads the target document's indexed chunks in deterministic order, one backend API endpoint that maps workspace access and document readiness to HTTP responses, and one small frontend detail-panel action that reuses the existing citation tracing behavior instead of creating a summary page or store.

**Tech Stack:** FastAPI, SQLModel, Pydantic v2, Vue 3, TypeScript, Axios, Vitest, pytest

---

## File Structure

- `backend/app/services/summary.py`
  Responsibility: validate one document inside one workspace, load that document's chunks from the current vector index, select a bounded evidence window, build the summary prompt, return a grounded or refusal summary payload, and assemble citations with existing source-location logic.
- `backend/app/schemas/summary.py`
  Responsibility: define the single-document summary response model and reuse the existing QA citation schema.
- `backend/app/api/summary.py`
  Responsibility: handle authentication, workspace ownership checks, document readiness errors, and response-model wiring for the summary endpoint.
- `backend/app/main.py`
  Responsibility: register the new summary router without changing existing auth, search, document, or QA wiring.
- `backend/tests/test_summary_service.py`
  Responsibility: verify deterministic chunk ordering, grounded summary generation, refusal behavior, and citation payload assembly.
- `backend/tests/test_summary_api.py`
  Responsibility: verify the HTTP contract, authentication, workspace isolation, and `409` behavior for non-completed documents.
- `frontend/src/api.ts`
  Responsibility: define the frontend summary response type and expose one helper for `POST /workspaces/{workspace_id}/documents/{document_id}/summary`.
- `frontend/src/views/DashboardView.vue`
  Responsibility: add one summary action and result section inside the existing document detail drawer, reuse current citation tracing, and reset summary state when the detail context changes.
- `frontend/tests/dashboard-view.spec.ts`
  Responsibility: verify summary request wiring, refusal rendering, citation tracing reuse, and summary-state reset behavior in the current dashboard detail flow.

### Task 1: Add the Backend Summary Service and Deterministic Evidence Selection

**Files:**
- Create: `backend/tests/test_summary_service.py`
- Create: `backend/app/services/summary.py`

- [ ] **Step 1: Write the failing tests**

```python
from pathlib import Path

from sqlmodel import Session

from backend.app.models.document import Document, DocumentStatus
from backend.app.services.embeddings import HashEmbeddingProvider
from backend.app.services.summary import summarize_workspace_document
from backend.app.services.vector_index import InMemoryVectorIndex, VectorChunk


class StubChatProvider:
    def __init__(self, response: str) -> None:
        self.response = response

    def complete(self, prompt: str) -> str:
        return self.response


def _create_document(
    session: Session,
    *,
    workspace_id: int,
    owner_user_id: int,
    filename: str,
    status: DocumentStatus = DocumentStatus.completed,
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
        status=status,
        extra_metadata={"extracted_text": text},
    )
    session.add(document)
    session.commit()
    session.refresh(document)
    return document


def _index_chunks(
    *,
    vector_index: InMemoryVectorIndex,
    embedder: HashEmbeddingProvider,
    document: Document,
    chunks: list[tuple[str, str]],
) -> None:
    vector_index.upsert_chunks(
        workspace_id=document.workspace_id,
        chunks=[
            VectorChunk(
                chunk_id=chunk_id,
                document_id=document.id,
                workspace_id=document.workspace_id,
                text=text,
                embedding=embedder.embed_text(text),
                metadata={"document_path": document.storage_path},
            )
            for chunk_id, text in chunks
        ],
    )


def test_summarize_workspace_document_returns_grounded_summary_with_citations(engine):
    embedder = HashEmbeddingProvider(dimension=64)
    vector_index = InMemoryVectorIndex()
    with Session(engine) as session:
        document = _create_document(
            session,
            workspace_id=1,
            owner_user_id=1,
            filename="notes.md",
            text="# Chapter 1\\nRetrieval practice strengthens long-term memory.",
        )
        _index_chunks(
            vector_index=vector_index,
            embedder=embedder,
            document=document,
            chunks=[
                (f"{document.id}:0", "Retrieval practice strengthens long-term memory."),
                (f"{document.id}:1", "The chapter recommends active recall."),
            ],
        )

        result = summarize_workspace_document(
            session=session,
            workspace_id=1,
            document_id=document.id,
            vector_index=vector_index,
            chat_provider=StubChatProvider(
                "The document says retrieval practice and active recall improve retention."
            ),
            base_dir=None,
        )

    assert result["document_id"] == document.id
    assert result["grounded"] is True
    assert result["reason"] is None
    assert result["summary"] == "The document says retrieval practice and active recall improve retention."
    assert [citation["chunk_id"] for citation in result["citations"]] == [f"{document.id}:0", f"{document.id}:1"]
    assert result["citations"][0]["section_heading"] == "Chapter 1"


def test_summarize_workspace_document_refuses_when_no_usable_chunks_exist(engine):
    vector_index = InMemoryVectorIndex()
    with Session(engine) as session:
        document = _create_document(
            session,
            workspace_id=1,
            owner_user_id=1,
            filename="notes.md",
            text="# Chapter 1\\n",
        )

        result = summarize_workspace_document(
            session=session,
            workspace_id=1,
            document_id=document.id,
            vector_index=vector_index,
            chat_provider=StubChatProvider("This should not be used."),
            base_dir=None,
        )

    assert result["grounded"] is False
    assert result["reason"] == "insufficient_evidence"
    assert result["citations"] == []


def test_summarize_workspace_document_refuses_when_provider_returns_empty_text(engine):
    embedder = HashEmbeddingProvider(dimension=64)
    vector_index = InMemoryVectorIndex()
    with Session(engine) as session:
        document = _create_document(
            session,
            workspace_id=1,
            owner_user_id=1,
            filename="notes.md",
            text="# Chapter 1\\nRetrieval practice strengthens long-term memory.",
        )
        _index_chunks(
            vector_index=vector_index,
            embedder=embedder,
            document=document,
            chunks=[(f"{document.id}:0", "Retrieval practice strengthens long-term memory.")],
        )

        result = summarize_workspace_document(
            session=session,
            workspace_id=1,
            document_id=document.id,
            vector_index=vector_index,
            chat_provider=StubChatProvider(""),
            base_dir=None,
        )

    assert result["grounded"] is False
    assert result["reason"] == "insufficient_evidence"
    assert len(result["citations"]) == 1


def test_summarize_workspace_document_orders_chunks_by_existing_chunk_suffix(engine):
    embedder = HashEmbeddingProvider(dimension=64)
    vector_index = InMemoryVectorIndex()
    with Session(engine) as session:
        document = _create_document(
            session,
            workspace_id=1,
            owner_user_id=1,
            filename="notes.md",
            text="# Chapter 1\\nOne\\n# Chapter 2\\nTwo\\n# Chapter 3\\nThree",
        )
        _index_chunks(
            vector_index=vector_index,
            embedder=embedder,
            document=document,
            chunks=[
                (f"{document.id}:2", "Third chunk"),
                (f"{document.id}:0", "First chunk"),
                (f"{document.id}:1", "Second chunk"),
            ],
        )

        result = summarize_workspace_document(
            session=session,
            workspace_id=1,
            document_id=document.id,
            vector_index=vector_index,
            chat_provider=StubChatProvider("Ordered summary."),
            base_dir=None,
        )

    assert [citation["chunk_id"] for citation in result["citations"]] == [
        f"{document.id}:0",
        f"{document.id}:1",
        f"{document.id}:2",
    ]
```

- [ ] **Step 2: Run the targeted test to verify it fails**

Run: `python -m pytest backend/tests/test_summary_service.py -q`

Expected: FAIL because `backend.app.services.summary` does not exist yet.

- [ ] **Step 3: Write the minimal implementation**

```python
from __future__ import annotations

from pathlib import Path
from typing import Any

from sqlmodel import Session

from backend.app.models.document import Document, DocumentStatus
from backend.app.services.search_service import build_excerpt_location
from backend.app.services.vector_index import VectorChunk

_REFUSAL_REASON = "insufficient_evidence"
_REFUSAL_SUMMARY = "The available evidence is not sufficient to summarize this document."
_REFUSAL_MARKER = "INSUFFICIENT_EVIDENCE"
_EVIDENCE_LIMIT = 5


class SummaryDocumentNotFoundError(LookupError):
    pass


class SummaryDocumentNotReadyError(RuntimeError):
    pass


def summarize_workspace_document(
    *,
    session: Session,
    workspace_id: int,
    document_id: int,
    vector_index,
    chat_provider,
    base_dir: Path | None,
) -> dict[str, Any]:
    document = session.get(Document, document_id)
    if document is None or document.workspace_id != workspace_id:
        raise SummaryDocumentNotFoundError("Document not found")
    if document.status != DocumentStatus.completed:
        raise SummaryDocumentNotReadyError("Document is not ready for summary")

    chunks = _select_document_chunks(
        chunks=vector_index.list_chunks(workspace_id=workspace_id),
        document_id=document_id,
    )
    citations = [_citation_payload(document=document, chunk=chunk, base_dir=base_dir) for chunk in chunks]
    if not chunks:
        return _build_refusal(document_id=document_id, citations=[])

    prompt = _build_summary_prompt(chunks=chunks)
    try:
        summary = chat_provider.complete(prompt).strip()
    except Exception:
        summary = _REFUSAL_MARKER
    if not summary or summary == _REFUSAL_MARKER:
        return _build_refusal(document_id=document_id, citations=citations)

    return {
        "document_id": document_id,
        "summary": summary,
        "grounded": True,
        "reason": None,
        "citations": citations,
    }


def _select_document_chunks(*, chunks: list[VectorChunk], document_id: int) -> list[VectorChunk]:
    usable = [
        chunk
        for chunk in chunks
        if chunk.document_id == document_id and chunk.text.strip()
    ]
    usable.sort(key=lambda chunk: _chunk_order_key(document_id=document_id, chunk_id=chunk.chunk_id))
    return usable[:_EVIDENCE_LIMIT]


def _chunk_order_key(*, document_id: int, chunk_id: str) -> tuple[int, int | str]:
    prefix = f"{document_id}:"
    if chunk_id.startswith(prefix):
        suffix = chunk_id[len(prefix) :]
        if suffix.isdigit():
            return (0, int(suffix))
    return (1, chunk_id)


def _build_summary_prompt(*, chunks: list[VectorChunk]) -> str:
    parts = [
        "Summarize only from the provided evidence.",
        "If the evidence is insufficient, return INSUFFICIENT_EVIDENCE.",
        "Keep the summary concise and factual.",
        "Evidence:",
    ]
    for index, chunk in enumerate(chunks, start=1):
        parts.append(f"[{index}] {chunk.text}")
    return "\\n".join(parts)


def _citation_payload(*, document: Document, chunk: VectorChunk, base_dir: Path | None) -> dict[str, Any]:
    location = build_excerpt_location(
        document=document,
        excerpt=chunk.text,
        metadata=chunk.metadata,
        base_dir=base_dir,
    )
    return {
        "chunk_id": chunk.chunk_id,
        "document_id": chunk.document_id,
        "workspace_id": chunk.workspace_id,
        "filename": document.filename,
        "storage_path": location["storage_path"],
        "excerpt": chunk.text,
        "score": 1.0,
        "section_heading": location["section_heading"],
        "section_index": location["section_index"],
        "metadata": chunk.metadata,
    }


def _build_refusal(*, document_id: int, citations: list[dict[str, Any]]) -> dict[str, Any]:
    return {
        "document_id": document_id,
        "summary": _REFUSAL_SUMMARY,
        "grounded": False,
        "reason": _REFUSAL_REASON,
        "citations": citations,
    }
```

- [ ] **Step 4: Run the targeted test to verify it passes**

Run: `python -m pytest backend/tests/test_summary_service.py -q`

Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add backend/app/services/summary.py backend/tests/test_summary_service.py
git commit -m "feat: add single document summary service"
```

### Task 2: Add the Backend Summary API Contract

**Files:**
- Create: `backend/tests/test_summary_api.py`
- Create: `backend/app/schemas/summary.py`
- Create: `backend/app/api/summary.py`
- Modify: `backend/app/main.py`

- [ ] **Step 1: Write the failing tests**

```python
from pathlib import Path

from sqlmodel import Session

from backend.app.models.document import Document, DocumentStatus


class StubChatProvider:
    def __init__(self, response: str) -> None:
        self.response = response

    def complete(self, prompt: str) -> str:
        return self.response


def _create_document(
    session: Session,
    *,
    workspace_id: int,
    owner_user_id: int,
    filename: str,
    status: DocumentStatus,
    text: str,
) -> Document:
    document = Document(
        workspace_id=workspace_id,
        owner_user_id=owner_user_id,
        filename=filename,
        file_extension=Path(filename).suffix.lstrip("."),
        file_hash=f"hash-{filename}-{status.value}",
        storage_path=f"workspace_{workspace_id}/{filename}",
        mime_type="text/markdown",
        page_count=1,
        file_size=len(text.encode("utf-8")),
        status=status,
        extra_metadata={"extracted_text": text},
    )
    session.add(document)
    session.commit()
    session.refresh(document)
    return document


def test_document_summary_endpoint_returns_grounded_summary(client):
    login = client.post(
        "/api/auth/login",
        json={"email": "admin@example.com", "password": "Password123!"},
    ).json()
    headers = {"Authorization": f"Bearer {login['access_token']}"}
    workspace_id = login["current_workspace"]["id"]
    client.app.state.services.chat_provider = StubChatProvider(
        "The document says retrieval practice strengthens long-term memory."
    )

    upload = client.post(
        f"/api/workspaces/{workspace_id}/documents/upload",
        headers=headers,
        files={
            "files": (
                "notes.md",
                b"# Chapter 4\nRetrieval practice strengthens long-term memory.",
                "text/markdown",
            )
        },
    ).json()
    document_id = upload["documents"][0]["id"]

    response = client.post(
        f"/api/workspaces/{workspace_id}/documents/{document_id}/summary",
        headers=headers,
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["document_id"] == document_id
    assert payload["grounded"] is True
    assert payload["reason"] is None
    assert payload["citations"][0]["filename"] == "notes.md"


def test_document_summary_endpoint_returns_refusal_payload_when_indexed_evidence_is_missing(client):
    login = client.post(
        "/api/auth/login",
        json={"email": "admin@example.com", "password": "Password123!"},
    ).json()
    headers = {"Authorization": f"Bearer {login['access_token']}"}
    workspace_id = login["current_workspace"]["id"]

    with Session(client.app.state.engine) as session:
        document = _create_document(
            session,
            workspace_id=workspace_id,
            owner_user_id=login["user"]["id"],
            filename="notes.md",
            status=DocumentStatus.completed,
            text="# Chapter 4\nRetrieval practice strengthens long-term memory.",
        )

    response = client.post(
        f"/api/workspaces/{workspace_id}/documents/{document.id}/summary",
        headers=headers,
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["grounded"] is False
    assert payload["reason"] == "insufficient_evidence"
    assert payload["citations"] == []


def test_document_summary_endpoint_requires_authentication(client):
    response = client.post("/api/workspaces/1/documents/9/summary")
    assert response.status_code == 401


def test_document_summary_endpoint_respects_workspace_isolation(client):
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
        f"/api/workspaces/{other_workspace_id}/documents/9/summary",
        headers=admin_headers,
    )

    assert response.status_code == 404
    assert response.json()["detail"] == "Workspace not found"


def test_document_summary_endpoint_returns_409_for_non_completed_document(client):
    login = client.post(
        "/api/auth/login",
        json={"email": "admin@example.com", "password": "Password123!"},
    ).json()
    headers = {"Authorization": f"Bearer {login['access_token']}"}
    workspace_id = login["current_workspace"]["id"]

    with Session(client.app.state.engine) as session:
        document = _create_document(
            session,
            workspace_id=workspace_id,
            owner_user_id=login["user"]["id"],
            filename="pending-notes.md",
            status=DocumentStatus.pending,
            text="# Chapter 4\nRetrieval practice strengthens long-term memory.",
        )

    response = client.post(
        f"/api/workspaces/{workspace_id}/documents/{document.id}/summary",
        headers=headers,
    )

    assert response.status_code == 409
    assert response.json()["detail"] == "Document is not ready for summary"
```

- [ ] **Step 2: Run the targeted test to verify it fails**

Run: `python -m pytest backend/tests/test_summary_api.py -q`

Expected: FAIL because the summary route and response schema do not exist yet.

- [ ] **Step 3: Write the minimal implementation**

```python
from __future__ import annotations

from backend.app.schemas.qa import QACitationResponse
from pydantic import BaseModel


class DocumentSummaryResponse(BaseModel):
    document_id: int
    summary: str
    grounded: bool
    reason: str | None
    citations: list[QACitationResponse]
```

```python
from __future__ import annotations

from fastapi import APIRouter, HTTPException, Request, status
from sqlmodel import Session

from backend.app.api.deps import require_current_user
from backend.app.schemas.summary import DocumentSummaryResponse
from backend.app.services.summary import (
    SummaryDocumentNotFoundError,
    SummaryDocumentNotReadyError,
    summarize_workspace_document,
)
from backend.app.services.workspaces import get_workspace_for_owner

router = APIRouter()


@router.post(
    "/workspaces/{workspace_id}/documents/{document_id}/summary",
    response_model=DocumentSummaryResponse,
)
def summarize_document_endpoint(
    workspace_id: int,
    document_id: int,
    request: Request,
) -> DocumentSummaryResponse:
    user = require_current_user(request)
    with Session(request.app.state.engine) as session:
        workspace = get_workspace_for_owner(session, workspace_id=workspace_id, owner_user_id=user.id)
        if workspace is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Workspace not found")
        try:
            result = summarize_workspace_document(
                session=session,
                workspace_id=workspace.id,
                document_id=document_id,
                vector_index=request.app.state.services.vector_index,
                chat_provider=request.app.state.services.chat_provider,
                base_dir=request.app.state.settings.data_dir,
            )
        except SummaryDocumentNotFoundError as exc:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
        except SummaryDocumentNotReadyError as exc:
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc
        return DocumentSummaryResponse(**result)
```

```python
from backend.app.api.summary import router as summary_router

app.include_router(summary_router, prefix="/api", tags=["summary"])
```

- [ ] **Step 4: Run the targeted test to verify it passes**

Run: `python -m pytest backend/tests/test_summary_api.py -q`

Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add backend/app/api/summary.py backend/app/main.py backend/app/schemas/summary.py backend/tests/test_summary_api.py
git commit -m "feat: add document summary endpoint"
```

### Task 3: Add the Dashboard Summary Action and Traceable Result Rendering

**Files:**
- Modify: `frontend/tests/dashboard-view.spec.ts`
- Modify: `frontend/src/api.ts`
- Modify: `frontend/src/views/DashboardView.vue`

- [ ] **Step 1: Write the failing tests**

```ts
vi.mock('../src/api', () => {
  const mockedApi = {
    get: vi.fn(),
    post: vi.fn(),
    patch: vi.fn(),
    delete: vi.fn(),
  }

  return {
    api: mockedApi,
    askWorkspaceQuestion: vi.fn(
      async (workspaceId: number, payload: unknown, accessToken: string) => {
        const response = await mockedApi.post(
          `/workspaces/${workspaceId}/qa/ask`,
          payload,
          { headers: { Authorization: `Bearer ${accessToken}` } },
        )
        return response.data
      },
    ),
    generateDocumentSummary: vi.fn(
      async (workspaceId: number, documentId: number, accessToken: string) => {
        const response = await mockedApi.post(
          `/workspaces/${workspaceId}/documents/${documentId}/summary`,
          undefined,
          { headers: { Authorization: `Bearer ${accessToken}` } },
        )
        return response.data
      },
    ),
  }
})

function createSummaryResponse(overrides: Partial<Record<string, unknown>> = {}) {
  return {
    document_id: 9,
    summary: 'The document highlights retrieval practice and active recall.',
    grounded: true,
    reason: null,
    citations: [createQACitation()],
    ...overrides,
  }
}

test('generates a single-document summary from the detail drawer', async () => {
  mockedApi.get
    .mockResolvedValueOnce({
      data: { items: [createWorkspace()] },
    })
    .mockResolvedValueOnce({
      data: {
        items: [createDocumentSummary()],
      },
    })
    .mockResolvedValueOnce({
      data: {
        ...createDocumentSummary(),
        document_kind: 'text',
        ocr_required: false,
        preview_excerpt: '# Chapter 4\\nRetrieval practice strengthens long-term memory.',
        preview_sections: ['Chapter 4'],
      },
    })
  mockedApi.post.mockResolvedValueOnce({
    data: createSummaryResponse(),
  })

  const wrapper = mountDashboard()
  await flushPromises()
  await (wrapper.vm as any).openDocumentDetail(9)
  await flushPromises()
  await (wrapper.vm as any).generateDocumentSummary()
  await flushPromises()

  expect(mockedApi.post).toHaveBeenCalledWith(
    '/workspaces/1/documents/9/summary',
    undefined,
    expect.objectContaining({
      headers: expect.objectContaining({
        Authorization: 'Bearer token',
      }),
    }),
  )
  expect((wrapper.vm as any).documentSummaryResult.summary).toBe(
    'The document highlights retrieval practice and active recall.',
  )
  expect(wrapper.text()).toContain('The document highlights retrieval practice and active recall.')
  expect(wrapper.text()).toContain('notes.md')
})

test('renders refusal summary and preserves citations returned by the backend', async () => {
  mockedApi.get
    .mockResolvedValueOnce({
      data: { items: [createWorkspace()] },
    })
    .mockResolvedValueOnce({
      data: {
        items: [createDocumentSummary()],
      },
    })
    .mockResolvedValueOnce({
      data: {
        ...createDocumentSummary(),
        document_kind: 'text',
        ocr_required: false,
        preview_excerpt: '# Chapter 4\\nRetrieval practice strengthens long-term memory.',
        preview_sections: ['Chapter 4'],
      },
    })
  mockedApi.post.mockResolvedValueOnce({
    data: createSummaryResponse({
      summary: 'The available evidence is not sufficient to summarize this document.',
      grounded: false,
      reason: 'insufficient_evidence',
    }),
  })

  const wrapper = mountDashboard()
  await flushPromises()
  await (wrapper.vm as any).openDocumentDetail(9)
  await flushPromises()
  await (wrapper.vm as any).generateDocumentSummary()
  await flushPromises()

  expect((wrapper.vm as any).documentSummaryResult.grounded).toBe(false)
  expect(wrapper.text()).toContain('The available evidence is not sufficient to summarize this document.')
  expect(wrapper.text()).toContain('notes.md')
})

test('opens the cited source from the summary result', async () => {
  mockedApi.get
    .mockResolvedValueOnce({
      data: { items: [createWorkspace()] },
    })
    .mockResolvedValueOnce({
      data: {
        items: [createDocumentSummary()],
      },
    })
    .mockResolvedValueOnce({
      data: {
        ...createDocumentSummary(),
        document_kind: 'text',
        ocr_required: false,
        preview_excerpt: '# Chapter 4\\nRetrieval practice strengthens long-term memory.',
        preview_sections: ['Chapter 4'],
      },
    })
  mockedApi.post.mockResolvedValueOnce({
    data: createSummaryResponse(),
  })

  const wrapper = mountDashboard()
  await flushPromises()
  await (wrapper.vm as any).openDocumentDetail(9)
  await flushPromises()
  await (wrapper.vm as any).generateDocumentSummary()
  await flushPromises()
  await (wrapper.vm as any).openQaCitation(createQACitation())
  await flushPromises()

  expect((wrapper.vm as any).isDetailOpen).toBe(true)
  expect((wrapper.vm as any).activeSearchResult.section_heading).toBe('Chapter 4')
})

test('shows the latest summary request error when the summary request fails', async () => {
  mockedApi.get
    .mockResolvedValueOnce({
      data: { items: [createWorkspace()] },
    })
    .mockResolvedValueOnce({
      data: {
        items: [createDocumentSummary()],
      },
    })
    .mockResolvedValueOnce({
      data: {
        ...createDocumentSummary(),
        document_kind: 'text',
        ocr_required: false,
        preview_excerpt: '# Chapter 4\\nRetrieval practice strengthens long-term memory.',
        preview_sections: ['Chapter 4'],
      },
    })
  mockedApi.post.mockRejectedValueOnce({
    response: {
      data: {
        detail: 'Summary backend unavailable',
      },
    },
  })

  const wrapper = mountDashboard()
  await flushPromises()
  await (wrapper.vm as any).openDocumentDetail(9)
  await flushPromises()
  await (wrapper.vm as any).generateDocumentSummary()
  await flushPromises()

  expect((wrapper.vm as any).documentSummaryErrorMessage).toBe('Summary backend unavailable')
  expect(wrapper.text()).toContain('Summary backend unavailable')
})

test('clears summary state after switching workspace', async () => {
  mockedApi.get
    .mockResolvedValueOnce({
      data: { items: [createWorkspace(), createSecondWorkspace()] },
    })
    .mockResolvedValueOnce({
      data: {
        items: [createDocumentSummary()],
      },
    })
    .mockResolvedValueOnce({
      data: {
        items: [
          createDocumentSummary({
            id: 21,
            workspace_id: 2,
            filename: 'guide.pdf',
            file_extension: 'pdf',
            storage_path: 'workspaces/2/documents/21/original/guide.pdf',
          }),
        ],
      },
    })

  const wrapper = mountDashboard()
  await flushPromises()

  ;(wrapper.vm as any).documentSummaryResult = createSummaryResponse()
  ;(wrapper.vm as any).documentSummaryErrorMessage = 'Old summary error'

  const workspaceSelect = wrapper.findAllComponents({ name: 'ElSelect' })[0]
  workspaceSelect.vm.$emit('update:modelValue', 2)
  workspaceSelect.vm.$emit('change', 2)
  await flushPromises()

  expect((wrapper.vm as any).documentSummaryResult).toBeNull()
  expect((wrapper.vm as any).documentSummaryErrorMessage).toBe('')
})
```

- [ ] **Step 2: Run the targeted test to verify it fails**

Run: `npm test -- tests/dashboard-view.spec.ts`

Expected: FAIL because the frontend has no summary request helper, no summary drawer state, and no summary result section.

- [ ] **Step 3: Write the minimal implementation**

```ts
export type DocumentSummaryResult = {
  document_id: number
  summary: string
  grounded: boolean
  reason: string | null
  citations: QACitation[]
}

export async function generateDocumentSummary(
  workspaceId: number,
  documentId: number,
  accessToken: string,
) {
  const { data } = await api.post<DocumentSummaryResult>(
    `/workspaces/${workspaceId}/documents/${documentId}/summary`,
    undefined,
    {
      headers: {
        Authorization: `Bearer ${accessToken}`,
      },
    },
  )
  return data
}
```

```vue
<section class="detail-section">
  <div class="detail-section__header">
    <div>
      <h3>单文档摘要</h3>
      <p class="section-hint">只基于当前文档已入库 chunk 生成可追溯摘要。</p>
    </div>
    <el-button
      type="primary"
      plain
      :disabled="documentDetail?.status !== 'completed'"
      :loading="isGeneratingSummary"
      @click="generateDocumentSummary"
    >
      生成摘要
    </el-button>
  </div>
  <p v-if="documentSummaryErrorMessage" class="section-hint error-hint">
    {{ documentSummaryErrorMessage }}
  </p>
  <article v-if="documentSummaryResult" class="qa-result-card">
    <p class="qa-result-status" :data-grounded="documentSummaryResult.grounded">
      {{ documentSummaryResult.grounded ? 'Grounded summary' : 'Insufficient evidence' }}
    </p>
    <pre class="excerpt">{{ documentSummaryResult.summary }}</pre>
    <div v-if="documentSummaryResult.citations.length" class="citation-list">
      <button
        v-for="citation in documentSummaryResult.citations"
        :key="citation.chunk_id"
        class="citation-card"
        type="button"
        @click="openQaCitation(citation)"
      >
        <strong>{{ citation.filename }}</strong>
        <p class="search-location">
          {{ citation.section_heading || 'Unsectioned excerpt' }}
          <span>·</span>
          {{ citation.storage_path }}
        </p>
        <pre class="excerpt">{{ citation.excerpt }}</pre>
      </button>
    </div>
  </article>
  <p v-else class="section-hint">在当前文档详情中生成一段可追溯摘要。</p>
</section>
```

```ts
import {
  api,
  askWorkspaceQuestion as requestWorkspaceQuestion,
  generateDocumentSummary as requestDocumentSummary,
  type DocumentDetail,
  type DocumentSummary,
  type DocumentSummaryResult,
  type QACitation,
  type QAAskResponse,
  type SearchResultItem,
  type UploadDocumentsResponse,
  type UploadSummary,
  type Workspace,
} from '../api'

const isGeneratingSummary = ref(false)
const documentSummaryResult = ref<DocumentSummaryResult | null>(null)
const documentSummaryErrorMessage = ref('')

function clearDocumentSummaryState() {
  documentSummaryResult.value = null
  documentSummaryErrorMessage.value = ''
}

async function generateDocumentSummary() {
  if (!selectedWorkspaceId.value || !documentDetail.value || documentDetail.value.status !== 'completed') {
    return
  }

  isGeneratingSummary.value = true
  documentSummaryErrorMessage.value = ''
  try {
    documentSummaryResult.value = await requestDocumentSummary(
      selectedWorkspaceId.value,
      documentDetail.value.id,
      session.accessToken,
    )
  } catch (error) {
    documentSummaryErrorMessage.value = extractErrorMessage(
      error,
      'Unable to summarize the current document right now.',
    )
  } finally {
    isGeneratingSummary.value = false
  }
}

async function openDocumentDetail(documentId: number) {
  activeSearchResult.value = null
  clearDocumentSummaryState()
  await loadDocumentDetail(documentId, { open: true })
}
```

```ts
async function handleWorkspaceChange(workspaceId: number | null) {
  session.currentWorkspace = workspaces.value.find((item) => item.id === workspaceId) ?? null
  clearStatusPolling()
  activeSearchResult.value = null
  documentDetail.value = null
  clearDocumentSummaryState()
  filenameDraft.value = ''
  tagDraft.value = ''
  lastUploadSummary.value = null
  uploadErrorMessage.value = ''
  searchKeyword.value = ''
  documentTagFilter.value = ''
  documentExtensionFilter.value = ''
  statusFilter.value = 'all'
  knowledgeQuery.value = ''
  searchResults.value = []
  knowledgeTagFilter.value = ''
  knowledgeExtensionFilter.value = ''
  limitKnowledgeSearchToCurrentDocument.value = false
  clearQaState()
  isDetailOpen.value = false
  await loadDocuments()
}

watch(isDetailOpen, (open) => {
  if (open) {
    syncStatusPolling()
    return
  }
  activeSearchResult.value = null
  documentDetail.value = null
  clearDocumentSummaryState()
  filenameDraft.value = ''
  tagDraft.value = ''
  limitKnowledgeSearchToCurrentDocument.value = false
  limitQaToCurrentDocument.value = false
  syncStatusPolling()
})
```

```ts
defineExpose({
  documentSummaryErrorMessage,
  documentSummaryResult,
  generateDocumentSummary,
  isGeneratingSummary,
  // keep the existing exposed fields below this line
})
```

```css
.detail-section__header {
  display: flex;
  justify-content: space-between;
  gap: 16px;
  align-items: flex-start;
}
```

- [ ] **Step 4: Run the targeted test to verify it passes**

Run: `npm test -- tests/dashboard-view.spec.ts`

Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add frontend/src/api.ts frontend/src/views/DashboardView.vue frontend/tests/dashboard-view.spec.ts
git commit -m "feat: add document summary detail panel"
```

### Task 4: Verify the Summary Slice Without Expanding Scope

**Files:**
- Modify: `backend/app/services/summary.py` (only if a regression fix is required)
- Modify: `backend/app/api/summary.py` (only if a regression fix is required)
- Modify: `frontend/src/api.ts` (only if a regression fix is required)
- Modify: `frontend/src/views/DashboardView.vue` (only if a regression fix is required)
- Modify: `backend/tests/test_summary_service.py` (only if a regression fix is required)
- Modify: `backend/tests/test_summary_api.py` (only if a regression fix is required)
- Modify: `frontend/tests/dashboard-view.spec.ts` (only if a regression fix is required)

- [ ] **Step 1: Run the focused backend summary tests**

Run: `python -m pytest backend/tests/test_summary_service.py backend/tests/test_summary_api.py -q`

Expected: PASS

- [ ] **Step 2: Run the existing backend QA regression surface**

Run: `python -m pytest backend/tests/test_qa_api.py -q`

Expected: PASS

- [ ] **Step 3: Run the focused dashboard suite and the full frontend suite**

Run: `npm test -- tests/dashboard-view.spec.ts`

Expected: PASS

Run: `npm test`

Expected: PASS

- [ ] **Step 4: If verification fails, return only to the owning task instead of expanding scope**

If any command above fails:

- return to Task 1 for chunk ordering, refusal payloads, or citation assembly
- return to Task 2 for auth, routing, or `409` readiness behavior
- return to Task 3 for drawer rendering, summary state reset, or citation click-through
- do not add chapter summaries, summary history, summary export, new routes, new stores, or summary-specific MCP tools during regression cleanup

- [ ] **Step 5: Commit only if a small regression fix was required during verification**

```bash
git add backend/app/services/summary.py backend/app/api/summary.py frontend/src/api.ts frontend/src/views/DashboardView.vue backend/tests/test_summary_service.py backend/tests/test_summary_api.py frontend/tests/dashboard-view.spec.ts
git commit -m "test: verify single document summary regression surface"
```

Skip this commit when Steps 1-3 pass without additional source changes.
