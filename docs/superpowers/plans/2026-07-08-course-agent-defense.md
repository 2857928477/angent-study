# Course Agent Defense Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Convert the existing learning assistant into a defense-ready course Agent by adding minimal multi-turn QA state, single-document summary, and demo-facing UI/docs.

**Architecture:** Reuse the existing FastAPI, SQLModel, vector index, QA, and Vue dashboard surfaces. Add a narrow conversation persistence layer and summary orchestration service, then wire both into the current QA/dashboard flow without creating a new chat product or platform subsystem.

**Tech Stack:** FastAPI, SQLModel, Pydantic v2, pytest, Vue 3, Pinia, Element Plus, Vitest, existing runtime model providers, existing vector index abstraction

---

## File Structure

- `backend/app/models/conversation.py`
  Responsibility: SQLModel tables for conversations and turns.
- `backend/app/models/__init__.py`
  Responsibility: import all table models so `SQLModel.metadata.create_all()` creates conversation tables.
- `backend/app/schemas/conversation.py`
  Responsibility: request/response payloads for minimal conversation create/read endpoints.
- `backend/app/services/conversations.py`
  Responsibility: create conversations, enforce owner/workspace lookup, load recent turns, save turns, and build compact prompt context.
- `backend/app/api/conversations.py`
  Responsibility: workspace auth and HTTP routing for conversation create/read.
- `backend/app/schemas/qa.py`
  Responsibility: add optional `conversation_id` to QA request/response.
- `backend/app/api/qa.py`
  Responsibility: verify conversation ownership, inject recent context, persist turns, and keep the existing QA endpoint shape.
- `backend/app/services/qa.py`
  Responsibility: accept optional recent conversation context and include it in the grounded prompt.
- `backend/app/schemas/summary.py`
  Responsibility: response payload for single-document summary.
- `backend/app/services/summary.py`
  Responsibility: summarize one completed document from indexed chunks and return citations in the existing QA citation shape.
- `backend/app/api/summary.py`
  Responsibility: workspace/document auth, document readiness checks, and summary endpoint routing.
- `backend/app/main.py`
  Responsibility: register new conversation and summary routers.
- `backend/tests/test_conversations_service.py`
  Responsibility: unit coverage for conversation ownership, recent-turn loading, and prompt-context formatting.
- `backend/tests/test_conversations_api.py`
  Responsibility: endpoint coverage for conversation create/read/auth/isolation.
- `backend/tests/test_qa_service.py`
  Responsibility: add coverage for bounded recent conversation context in QA prompts.
- `backend/tests/test_qa_api.py`
  Responsibility: add coverage for conversation-aware QA persistence and isolation.
- `backend/tests/test_summary_service.py`
  Responsibility: service coverage for summary success and refusal.
- `backend/tests/test_summary_api.py`
  Responsibility: endpoint coverage for summary auth, readiness checks, success, and refusal.
- `frontend/src/api.ts`
  Responsibility: add conversation and summary types/API helpers; extend QA request/response types.
- `frontend/src/views/DashboardView.vue`
  Responsibility: keep one active conversation in the QA panel and add one current-document summary action/result.
- `frontend/tests/dashboard-view.spec.ts`
  Responsibility: verify conversation id reuse, summary rendering, and citation opening.
- `README.md`
  Responsibility: add a concise course-defense demo checklist and real-provider reminder.

### Task 1: Add Conversation Model and Service

**Files:**
- Create: `backend/tests/test_conversations_service.py`
- Create: `backend/app/models/conversation.py`
- Create: `backend/app/services/conversations.py`
- Modify: `backend/app/models/__init__.py`

- [ ] **Step 1: Write the failing service tests**

```python
from sqlmodel import Session

from backend.app.services.conversations import (
    build_recent_turn_context,
    create_conversation,
    get_conversation_for_owner,
    list_recent_turns,
    save_conversation_turn,
)


def test_create_conversation_sets_workspace_owner_and_default_title(engine):
    with Session(engine) as session:
        conversation = create_conversation(
            session,
            workspace_id=1,
            owner_user_id=1,
        )

    assert conversation.id is not None
    assert conversation.workspace_id == 1
    assert conversation.owner_user_id == 1
    assert conversation.title == "Learning conversation"


def test_get_conversation_for_owner_rejects_wrong_workspace_or_owner(engine):
    with Session(engine) as session:
        conversation = create_conversation(
            session,
            workspace_id=1,
            owner_user_id=1,
            title="Chapter review",
        )

        assert get_conversation_for_owner(
            session,
            conversation_id=conversation.id,
            workspace_id=1,
            owner_user_id=1,
        ) is not None
        assert get_conversation_for_owner(
            session,
            conversation_id=conversation.id,
            workspace_id=2,
            owner_user_id=1,
        ) is None
        assert get_conversation_for_owner(
            session,
            conversation_id=conversation.id,
            workspace_id=1,
            owner_user_id=2,
        ) is None


def test_recent_turns_are_ordered_and_limited(engine):
    with Session(engine) as session:
        conversation = create_conversation(session, workspace_id=1, owner_user_id=1)
        for index in range(5):
            save_conversation_turn(
                session,
                conversation=conversation,
                question=f"Question {index}",
                answer=f"Answer {index}",
                grounded=True,
                reason=None,
                citations=[{"chunk_id": f"chunk-{index}", "filename": "notes.md"}],
            )

        turns = list_recent_turns(session, conversation_id=conversation.id, limit=3)

    assert [turn.question for turn in turns] == ["Question 2", "Question 3", "Question 4"]


def test_recent_turn_context_is_compact_and_bounded(engine):
    with Session(engine) as session:
        conversation = create_conversation(session, workspace_id=1, owner_user_id=1)
        save_conversation_turn(
            session,
            conversation=conversation,
            question="What is retrieval practice?",
            answer="Retrieval practice strengthens long-term memory by recalling learned material.",
            grounded=True,
            reason=None,
            citations=[{"filename": "notes.md", "section_heading": "Chapter 4"}],
        )
        turns = list_recent_turns(session, conversation_id=conversation.id, limit=3)

    context = build_recent_turn_context(turns)

    assert "Recent conversation:" in context
    assert "User: What is retrieval practice?" in context
    assert "Assistant: Retrieval practice strengthens long-term memory" in context
    assert "Source: notes.md / Chapter 4" in context
```

- [ ] **Step 2: Run the tests and confirm they fail**

Run: `python -m pytest backend/tests/test_conversations_service.py -q`

Expected: FAIL with `ModuleNotFoundError` for `backend.app.services.conversations`.

- [ ] **Step 3: Add the conversation model**

Create `backend/app/models/conversation.py`:

```python
from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Optional

from sqlalchemy import Column, JSON
from sqlmodel import Field, SQLModel


class Conversation(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    workspace_id: int = Field(index=True, foreign_key="workspace.id")
    owner_user_id: int = Field(index=True, foreign_key="user.id")
    title: str = "Learning conversation"
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    updated_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class ConversationTurn(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    conversation_id: int = Field(index=True, foreign_key="conversation.id")
    question: str
    answer: str
    grounded: bool = False
    reason: str | None = None
    citations: list[dict[str, Any]] = Field(default_factory=list, sa_column=Column(JSON))
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
```

Modify `backend/app/models/__init__.py`:

```python
"""Database models."""

from backend.app.models.conversation import Conversation, ConversationTurn
from backend.app.models.document import Document
from backend.app.models.user import User
from backend.app.models.workspace import Workspace

__all__ = [
    "Conversation",
    "ConversationTurn",
    "Document",
    "User",
    "Workspace",
]
```

- [ ] **Step 4: Add the conversation service**

Create `backend/app/services/conversations.py`:

```python
from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from sqlmodel import Session, select

from backend.app.models.conversation import Conversation, ConversationTurn

_RECENT_TURN_LIMIT = 3
_CONTEXT_TEXT_LIMIT = 600


def create_conversation(
    session: Session,
    *,
    workspace_id: int,
    owner_user_id: int,
    title: str | None = None,
) -> Conversation:
    conversation = Conversation(
        workspace_id=workspace_id,
        owner_user_id=owner_user_id,
        title=(title or "Learning conversation").strip() or "Learning conversation",
    )
    session.add(conversation)
    session.commit()
    session.refresh(conversation)
    return conversation


def get_conversation_for_owner(
    session: Session,
    *,
    conversation_id: int,
    workspace_id: int,
    owner_user_id: int,
) -> Conversation | None:
    statement = select(Conversation).where(
        Conversation.id == conversation_id,
        Conversation.workspace_id == workspace_id,
        Conversation.owner_user_id == owner_user_id,
    )
    return session.exec(statement).first()


def list_recent_turns(
    session: Session,
    *,
    conversation_id: int,
    limit: int = _RECENT_TURN_LIMIT,
) -> list[ConversationTurn]:
    statement = (
        select(ConversationTurn)
        .where(ConversationTurn.conversation_id == conversation_id)
        .order_by(ConversationTurn.id.desc())
        .limit(limit)
    )
    return list(reversed(session.exec(statement).all()))


def save_conversation_turn(
    session: Session,
    *,
    conversation: Conversation,
    question: str,
    answer: str,
    grounded: bool,
    reason: str | None,
    citations: list[dict[str, Any]],
) -> ConversationTurn:
    turn = ConversationTurn(
        conversation_id=conversation.id,
        question=question,
        answer=answer,
        grounded=grounded,
        reason=reason,
        citations=citations,
    )
    conversation.updated_at = datetime.now(timezone.utc)
    session.add(conversation)
    session.add(turn)
    session.commit()
    session.refresh(turn)
    session.refresh(conversation)
    return turn


def build_recent_turn_context(turns: list[ConversationTurn]) -> str:
    if not turns:
        return ""
    parts = ["Recent conversation:"]
    for turn in turns:
        question = _compact_text(turn.question)
        answer = _compact_text(turn.answer)
        parts.append(f"User: {question}")
        parts.append(f"Assistant: {answer}")
        source = _first_source_label(turn.citations)
        if source:
            parts.append(f"Source: {source}")
    return "\n".join(parts)


def _compact_text(value: str) -> str:
    normalized = " ".join(value.split())
    if len(normalized) <= _CONTEXT_TEXT_LIMIT:
        return normalized
    return normalized[:_CONTEXT_TEXT_LIMIT].rstrip() + "..."


def _first_source_label(citations: list[dict[str, Any]]) -> str:
    if not citations:
        return ""
    citation = citations[0]
    filename = str(citation.get("filename") or "").strip()
    section = str(citation.get("section_heading") or "").strip()
    if filename and section:
        return f"{filename} / {section}"
    return filename or section
```

- [ ] **Step 5: Run the service tests**

Run: `python -m pytest backend/tests/test_conversations_service.py -q`

Expected: PASS.

- [ ] **Step 6: Commit**

```bash
git add backend/app/models/conversation.py backend/app/models/__init__.py backend/app/services/conversations.py backend/tests/test_conversations_service.py
git commit -m "feat: add course agent conversations"
```

### Task 2: Add Conversation API and QA Schema Fields

**Files:**
- Create: `backend/tests/test_conversations_api.py`
- Create: `backend/app/schemas/conversation.py`
- Create: `backend/app/api/conversations.py`
- Modify: `backend/app/schemas/qa.py`
- Modify: `backend/app/main.py`

- [ ] **Step 1: Write the failing API tests**

```python
def _login(client, email="admin@example.com", password="Password123!"):
    login = client.post("/api/auth/login", json={"email": email, "password": password}).json()
    return login, {"Authorization": f"Bearer {login['access_token']}"}


def test_create_conversation_returns_empty_turns(client):
    login, headers = _login(client)
    workspace_id = login["current_workspace"]["id"]

    response = client.post(
        f"/api/workspaces/{workspace_id}/conversations",
        headers=headers,
        json={"title": "Exam review"},
    )

    assert response.status_code == 201
    payload = response.json()
    assert payload["id"] > 0
    assert payload["workspace_id"] == workspace_id
    assert payload["title"] == "Exam review"
    assert payload["turns"] == []


def test_get_conversation_requires_owner_workspace_access(client):
    admin, admin_headers = _login(client)
    workspace_id = admin["current_workspace"]["id"]
    created = client.post(
        f"/api/workspaces/{workspace_id}/conversations",
        headers=admin_headers,
        json={},
    ).json()

    other = client.post(
        "/api/auth/register",
        json={"email": "reader@example.com", "password": "Password123!"},
    ).json()
    other_headers = {"Authorization": f"Bearer {other['access_token']}"}
    other_workspace_id = other["current_workspace"]["id"]

    response = client.get(
        f"/api/workspaces/{other_workspace_id}/conversations/{created['id']}",
        headers=other_headers,
    )

    assert response.status_code == 404
    assert response.json()["detail"] == "Conversation not found"


def test_create_conversation_requires_authentication(client):
    response = client.post("/api/workspaces/1/conversations", json={})

    assert response.status_code == 401
```

- [ ] **Step 2: Run the tests and confirm they fail**

Run: `python -m pytest backend/tests/test_conversations_api.py -q`

Expected: FAIL with `404 Not Found` because the conversation routes are not registered.

- [ ] **Step 3: Add conversation schemas**

Create `backend/app/schemas/conversation.py`:

```python
from __future__ import annotations

from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field


class ConversationCreateRequest(BaseModel):
    title: str | None = Field(default=None, max_length=120)


class ConversationTurnResponse(BaseModel):
    id: int
    question: str
    answer: str
    grounded: bool
    reason: str | None
    citations: list[dict[str, Any]]
    created_at: datetime


class ConversationResponse(BaseModel):
    id: int
    workspace_id: int
    owner_user_id: int
    title: str
    created_at: datetime
    updated_at: datetime
    turns: list[ConversationTurnResponse]
```

- [ ] **Step 4: Add the conversation router**

Create `backend/app/api/conversations.py`:

```python
from __future__ import annotations

from fastapi import APIRouter, HTTPException, Request, status
from sqlmodel import Session

from backend.app.api.deps import require_current_user
from backend.app.schemas.conversation import (
    ConversationCreateRequest,
    ConversationResponse,
    ConversationTurnResponse,
)
from backend.app.services.conversations import (
    create_conversation,
    get_conversation_for_owner,
    list_recent_turns,
)
from backend.app.services.workspaces import get_workspace_for_owner

router = APIRouter()


def _conversation_payload(conversation, turns) -> ConversationResponse:
    return ConversationResponse(
        id=conversation.id,
        workspace_id=conversation.workspace_id,
        owner_user_id=conversation.owner_user_id,
        title=conversation.title,
        created_at=conversation.created_at,
        updated_at=conversation.updated_at,
        turns=[
            ConversationTurnResponse(
                id=turn.id,
                question=turn.question,
                answer=turn.answer,
                grounded=turn.grounded,
                reason=turn.reason,
                citations=turn.citations,
                created_at=turn.created_at,
            )
            for turn in turns
        ],
    )


@router.post(
    "/workspaces/{workspace_id}/conversations",
    response_model=ConversationResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_workspace_conversation(
    workspace_id: int,
    request: Request,
    payload: ConversationCreateRequest,
) -> ConversationResponse:
    user = require_current_user(request)
    with Session(request.app.state.engine) as session:
        workspace = get_workspace_for_owner(session, workspace_id=workspace_id, owner_user_id=user.id)
        if workspace is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Workspace not found")
        conversation = create_conversation(
            session,
            workspace_id=workspace.id,
            owner_user_id=user.id,
            title=payload.title,
        )
        return _conversation_payload(conversation, [])


@router.get(
    "/workspaces/{workspace_id}/conversations/{conversation_id}",
    response_model=ConversationResponse,
)
def get_workspace_conversation(
    workspace_id: int,
    conversation_id: int,
    request: Request,
) -> ConversationResponse:
    user = require_current_user(request)
    with Session(request.app.state.engine) as session:
        workspace = get_workspace_for_owner(session, workspace_id=workspace_id, owner_user_id=user.id)
        if workspace is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Workspace not found")
        conversation = get_conversation_for_owner(
            session,
            conversation_id=conversation_id,
            workspace_id=workspace.id,
            owner_user_id=user.id,
        )
        if conversation is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Conversation not found")
        turns = list_recent_turns(session, conversation_id=conversation.id)
        return _conversation_payload(conversation, turns)
```

- [ ] **Step 5: Register the conversation router**

Modify `backend/app/main.py` imports:

```python
from backend.app.api.conversations import router as conversations_router
```

Modify router registration:

```python
app.include_router(conversations_router, prefix="/api", tags=["conversations"])
```

- [ ] **Step 6: Extend QA schemas without changing QA behavior yet**

Modify `backend/app/schemas/qa.py`:

```python
class QAAskRequest(BaseModel):
    question: str = Field(min_length=1, max_length=QA_QUESTION_MAX_LENGTH)
    mode: Literal["semantic", "keyword", "hybrid"] = "hybrid"
    document_id: int | None = None
    conversation_id: int | None = None
    tags: list[str] = Field(default_factory=list)
    file_extension: str | None = None
```

Modify `QAAskResponse`:

```python
class QAAskResponse(BaseModel):
    question: str
    answer: str
    grounded: bool
    reason: str | None
    citations: list[QACitationResponse]
    conversation_id: int | None = None
```

- [ ] **Step 7: Run conversation and current QA API tests**

Run: `python -m pytest backend/tests/test_conversations_api.py backend/tests/test_qa_api.py -q`

Expected: PASS.

- [ ] **Step 8: Commit**

```bash
git add backend/app/api/conversations.py backend/app/main.py backend/app/schemas/conversation.py backend/app/schemas/qa.py backend/tests/test_conversations_api.py
git commit -m "feat: expose course agent conversations"
```

### Task 3: Wire Multi-Turn Context into QA

**Files:**
- Modify: `backend/tests/test_qa_service.py`
- Modify: `backend/tests/test_qa_api.py`
- Modify: `backend/app/services/qa.py`
- Modify: `backend/app/api/qa.py`

- [ ] **Step 1: Add failing QA service test for context injection**

Append to `backend/tests/test_qa_service.py`:

```python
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
```

- [ ] **Step 2: Add failing QA API tests for turn persistence and isolation**

Append to `backend/tests/test_qa_api.py`:

```python
def test_qa_ask_with_conversation_id_persists_turn(client):
    login = client.post(
        "/api/auth/login",
        json={"email": "admin@example.com", "password": "Password123!"},
    ).json()
    headers = {"Authorization": f"Bearer {login['access_token']}"}
    workspace_id = login["current_workspace"]["id"]
    client.app.state.services.chat_provider = StubChatProvider("Retrieval practice strengthens memory.")

    conversation = client.post(
        f"/api/workspaces/{workspace_id}/conversations",
        headers=headers,
        json={"title": "Demo follow-up"},
    ).json()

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
        json={
            "question": "What does the document say about retrieval practice?",
            "mode": "hybrid",
            "conversation_id": conversation["id"],
        },
    )

    assert response.status_code == 200
    assert response.json()["conversation_id"] == conversation["id"]

    loaded = client.get(
        f"/api/workspaces/{workspace_id}/conversations/{conversation['id']}",
        headers=headers,
    ).json()
    assert len(loaded["turns"]) == 1
    assert loaded["turns"][0]["question"] == "What does the document say about retrieval practice?"
    assert loaded["turns"][0]["grounded"] is True


def test_qa_ask_rejects_conversation_outside_current_owner_workspace(client):
    admin = client.post(
        "/api/auth/login",
        json={"email": "admin@example.com", "password": "Password123!"},
    ).json()
    admin_headers = {"Authorization": f"Bearer {admin['access_token']}"}
    admin_workspace_id = admin["current_workspace"]["id"]

    other = client.post(
        "/api/auth/register",
        json={"email": "reader@example.com", "password": "Password123!"},
    ).json()
    other_headers = {"Authorization": f"Bearer {other['access_token']}"}
    other_workspace_id = other["current_workspace"]["id"]
    foreign_conversation = client.post(
        f"/api/workspaces/{other_workspace_id}/conversations",
        headers=other_headers,
        json={},
    ).json()

    response = client.post(
        f"/api/workspaces/{admin_workspace_id}/qa/ask",
        headers=admin_headers,
        json={
            "question": "What does the document say?",
            "conversation_id": foreign_conversation["id"],
        },
    )

    assert response.status_code == 404
    assert response.json()["detail"] == "Conversation not found"
```

- [ ] **Step 3: Run the focused QA tests and confirm they fail**

Run: `python -m pytest backend/tests/test_qa_service.py::test_ask_workspace_question_includes_recent_conversation_context backend/tests/test_qa_api.py::test_qa_ask_with_conversation_id_persists_turn backend/tests/test_qa_api.py::test_qa_ask_rejects_conversation_outside_current_owner_workspace -q`

Expected: FAIL because `ask_workspace_question()` does not accept `conversation_context`, and the API does not persist turns.

- [ ] **Step 4: Extend QA prompt building**

Modify the `ask_workspace_question()` signature in `backend/app/services/qa.py`:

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
    conversation_context: str | None = None,
    vector_index,
    embedder,
    chat_provider,
    rerank_provider,
    base_dir: Path | None,
) -> dict[str, Any]:
```

Change the prompt call:

```python
prompt = _build_grounded_prompt(
    question=normalized_question,
    evidence=selected,
    conversation_context=conversation_context,
)
```

Replace `_build_grounded_prompt()`:

```python
def _build_grounded_prompt(
    *,
    question: str,
    evidence: list[SearchResult],
    conversation_context: str | None = None,
) -> str:
    parts = [
        "You answer only from the provided evidence.",
        "Use the recent conversation only to understand references in the current question.",
        "If the evidence is insufficient, return INSUFFICIENT_EVIDENCE.",
    ]
    if conversation_context:
        parts.extend(["", conversation_context.strip()])
    parts.extend([f"Current question: {question}", "Evidence:"])
    for index, item in enumerate(evidence, start=1):
        parts.append(f"[{index}] {_evidence_excerpt(item.text)}")
    return "\n".join(parts)
```

- [ ] **Step 5: Wire conversation lookup/context/persistence into the QA endpoint**

Modify imports in `backend/app/api/qa.py`:

```python
from backend.app.services.conversations import (
    build_recent_turn_context,
    get_conversation_for_owner,
    list_recent_turns,
    save_conversation_turn,
)
```

Inside `ask_workspace_question_endpoint()`, after workspace lookup:

```python
conversation = None
conversation_context = ""
if payload.conversation_id is not None:
    conversation = get_conversation_for_owner(
        session,
        conversation_id=payload.conversation_id,
        workspace_id=workspace.id,
        owner_user_id=user.id,
    )
    if conversation is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Conversation not found")
    recent_turns = list_recent_turns(session, conversation_id=conversation.id)
    conversation_context = build_recent_turn_context(recent_turns)
```

Pass `conversation_context` into `ask_workspace_question()`:

```python
conversation_context=conversation_context,
```

After `result = ask_workspace_question(...)`, persist the turn:

```python
if conversation is not None:
    save_conversation_turn(
        session,
        conversation=conversation,
        question=result["question"],
        answer=result["answer"],
        grounded=result["grounded"],
        reason=result["reason"],
        citations=result["citations"],
    )
return QAAskResponse(**result, conversation_id=conversation.id if conversation is not None else None)
```

- [ ] **Step 6: Run the focused QA tests**

Run: `python -m pytest backend/tests/test_qa_service.py::test_ask_workspace_question_includes_recent_conversation_context backend/tests/test_qa_api.py::test_qa_ask_with_conversation_id_persists_turn backend/tests/test_qa_api.py::test_qa_ask_rejects_conversation_outside_current_owner_workspace -q`

Expected: PASS.

- [ ] **Step 7: Run all QA and conversation tests**

Run: `python -m pytest backend/tests/test_conversations_service.py backend/tests/test_conversations_api.py backend/tests/test_qa_service.py backend/tests/test_qa_api.py -q`

Expected: PASS.

- [ ] **Step 8: Commit**

```bash
git add backend/app/api/qa.py backend/app/services/qa.py backend/tests/test_qa_api.py backend/tests/test_qa_service.py
git commit -m "feat: add multi-turn grounded qa"
```

### Task 4: Add Single-Document Summary Backend

**Files:**
- Create: `backend/tests/test_summary_service.py`
- Create: `backend/tests/test_summary_api.py`
- Create: `backend/app/schemas/summary.py`
- Create: `backend/app/services/summary.py`
- Create: `backend/app/api/summary.py`
- Modify: `backend/app/main.py`

- [ ] **Step 1: Write failing summary service tests**

Create `backend/tests/test_summary_service.py`:

```python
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


def _create_document(session: Session, *, status: DocumentStatus = DocumentStatus.completed) -> Document:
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
```

- [ ] **Step 2: Write failing summary API tests**

Create `backend/tests/test_summary_api.py`:

```python
from sqlmodel import Session

from backend.app.models.document import Document, DocumentStatus
from backend.app.services.embeddings import HashEmbeddingProvider
from backend.app.services.vector_index import VectorChunk


class StubChatProvider:
    def __init__(self, response: str) -> None:
        self.response = response

    def complete(self, prompt: str) -> str:
        return self.response


def _login(client):
    login = client.post(
        "/api/auth/login",
        json={"email": "admin@example.com", "password": "Password123!"},
    ).json()
    return login, {"Authorization": f"Bearer {login['access_token']}"}


def _create_document(client, *, workspace_id: int, owner_user_id: int, status: DocumentStatus):
    with Session(client.app.state.engine) as session:
        document = Document(
            workspace_id=workspace_id,
            owner_user_id=owner_user_id,
            filename="notes.md",
            file_extension="md",
            file_hash=f"hash-{status.value}",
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
        return document.id


def _index_document(client, *, workspace_id: int, document_id: int):
    embedder = HashEmbeddingProvider(dimension=64)
    text = "# Chapter 4\nRetrieval practice strengthens long-term memory."
    client.app.state.services.vector_index.upsert_chunks(
        workspace_id=workspace_id,
        chunks=[
            VectorChunk(
                chunk_id=f"doc-{document_id}-chunk-0",
                document_id=document_id,
                workspace_id=workspace_id,
                text=text,
                embedding=embedder.embed_text(text),
                metadata={"document_path": "workspace_1/notes.md"},
            )
        ],
    )


def test_summary_endpoint_returns_grounded_summary(client):
    login, headers = _login(client)
    workspace_id = login["current_workspace"]["id"]
    client.app.state.services.chat_provider = StubChatProvider(
        "Summary: Retrieval practice helps memory.\nKey points:\n- Retrieval practice strengthens memory."
    )
    document_id = _create_document(
        client,
        workspace_id=workspace_id,
        owner_user_id=1,
        status=DocumentStatus.completed,
    )
    _index_document(client, workspace_id=workspace_id, document_id=document_id)

    response = client.post(
        f"/api/workspaces/{workspace_id}/documents/{document_id}/summary",
        headers=headers,
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["document_id"] == document_id
    assert payload["grounded"] is True
    assert payload["key_points"] == ["Retrieval practice strengthens memory."]
    assert payload["citations"][0]["filename"] == "notes.md"


def test_summary_endpoint_rejects_processing_document(client):
    login, headers = _login(client)
    workspace_id = login["current_workspace"]["id"]
    document_id = _create_document(
        client,
        workspace_id=workspace_id,
        owner_user_id=1,
        status=DocumentStatus.processing,
    )

    response = client.post(
        f"/api/workspaces/{workspace_id}/documents/{document_id}/summary",
        headers=headers,
    )

    assert response.status_code == 409
    assert response.json()["detail"] == "Document is not ready for summary"


def test_summary_endpoint_requires_workspace_access(client):
    admin, admin_headers = _login(client)
    admin_workspace_id = admin["current_workspace"]["id"]

    other = client.post(
        "/api/auth/register",
        json={"email": "reader@example.com", "password": "Password123!"},
    ).json()
    other_workspace_id = other["current_workspace"]["id"]
    document_id = _create_document(
        client,
        workspace_id=other_workspace_id,
        owner_user_id=2,
        status=DocumentStatus.completed,
    )

    response = client.post(
        f"/api/workspaces/{admin_workspace_id}/documents/{document_id}/summary",
        headers=admin_headers,
    )

    assert response.status_code == 404
    assert response.json()["detail"] == "Document not found"
```

- [ ] **Step 3: Run summary tests and confirm they fail**

Run: `python -m pytest backend/tests/test_summary_service.py backend/tests/test_summary_api.py -q`

Expected: FAIL with missing `backend.app.services.summary` and `404 Not Found` for the endpoint.

- [ ] **Step 4: Add summary schemas**

Create `backend/app/schemas/summary.py`:

```python
from __future__ import annotations

from pydantic import BaseModel

from backend.app.schemas.qa import QACitationResponse


class DocumentSummaryResponse(BaseModel):
    document_id: int
    summary: str
    key_points: list[str]
    grounded: bool
    reason: str | None
    citations: list[QACitationResponse]
```

- [ ] **Step 5: Add summary service**

Create `backend/app/services/summary.py`:

```python
from __future__ import annotations

from pathlib import Path
from typing import Any

from sqlmodel import Session

from backend.app.models.document import Document
from backend.app.services.search_service import build_excerpt_location
from backend.app.services.vector_index import SearchResult

_SUMMARY_CHUNK_LIMIT = 5
_SUMMARY_EXCERPT_CHAR_LIMIT = 800
_REFUSAL_REASON = "insufficient_evidence"


def summarize_document(
    *,
    session: Session,
    workspace_id: int,
    document: Document,
    vector_index,
    chat_provider,
    base_dir: Path | None,
) -> dict[str, Any]:
    chunks = [
        chunk
        for chunk in vector_index.list_chunks(workspace_id=workspace_id)
        if chunk.document_id == document.id
    ][:_SUMMARY_CHUNK_LIMIT]
    if not chunks:
        return _build_refusal(document_id=document.id)

    evidence = [
        SearchResult(
            chunk_id=chunk.chunk_id,
            document_id=chunk.document_id,
            workspace_id=chunk.workspace_id,
            text=chunk.text,
            score=1.0,
            metadata=chunk.metadata,
        )
        for chunk in chunks
    ]
    prompt = _build_summary_prompt(document=document, evidence=evidence)
    raw_answer = chat_provider.complete(prompt).strip()
    if not raw_answer or raw_answer == "INSUFFICIENT_EVIDENCE":
        return _build_refusal(document_id=document.id)

    summary, key_points = _parse_summary_response(raw_answer)
    if not summary:
        return _build_refusal(document_id=document.id)

    citations = [
        _citation_payload(document=document, result=result, base_dir=base_dir)
        for result in evidence
    ]
    return {
        "document_id": document.id,
        "summary": summary,
        "key_points": key_points,
        "grounded": True,
        "reason": None,
        "citations": citations,
    }


def _build_summary_prompt(*, document: Document, evidence: list[SearchResult]) -> str:
    parts = [
        "Summarize the document only from the provided evidence.",
        "Return one line starting with 'Summary:' and then a 'Key points:' list.",
        "If the evidence is insufficient, return INSUFFICIENT_EVIDENCE.",
        f"Document: {document.filename}",
        "Evidence:",
    ]
    for index, item in enumerate(evidence, start=1):
        parts.append(f"[{index}] {_evidence_excerpt(item.text)}")
    return "\n".join(parts)


def _parse_summary_response(value: str) -> tuple[str, list[str]]:
    summary_lines: list[str] = []
    key_points: list[str] = []
    in_key_points = False
    for raw_line in value.splitlines():
        line = raw_line.strip()
        if not line:
            continue
        lowered = line.lower()
        if lowered.startswith("summary:"):
            summary_lines.append(line.split(":", 1)[1].strip())
            in_key_points = False
            continue
        if lowered.startswith("key points:"):
            in_key_points = True
            continue
        if in_key_points and line.startswith("-"):
            point = line.lstrip("-").strip()
            if point:
                key_points.append(point)
            continue
        if not in_key_points:
            summary_lines.append(line)
    return " ".join(summary_lines).strip(), key_points[:5]


def _citation_payload(*, document: Document, result: SearchResult, base_dir: Path | None) -> dict[str, Any]:
    excerpt = _evidence_excerpt(result.text)
    location = build_excerpt_location(
        document=document,
        excerpt=excerpt,
        metadata=result.metadata,
        base_dir=base_dir,
    )
    return {
        "chunk_id": result.chunk_id,
        "document_id": result.document_id,
        "workspace_id": result.workspace_id,
        "filename": document.filename,
        "storage_path": location["storage_path"],
        "excerpt": excerpt,
        "score": result.score,
        "section_heading": location["section_heading"],
        "section_index": location["section_index"],
        "metadata": result.metadata,
    }


def _evidence_excerpt(text: str) -> str:
    normalized = " ".join(text.split())
    if len(normalized) <= _SUMMARY_EXCERPT_CHAR_LIMIT:
        return normalized
    return normalized[:_SUMMARY_EXCERPT_CHAR_LIMIT].rstrip() + "..."


def _build_refusal(*, document_id: int) -> dict[str, Any]:
    return {
        "document_id": document_id,
        "summary": "",
        "key_points": [],
        "grounded": False,
        "reason": _REFUSAL_REASON,
        "citations": [],
    }
```

- [ ] **Step 6: Add summary API**

Create `backend/app/api/summary.py`:

```python
from __future__ import annotations

from fastapi import APIRouter, HTTPException, Request, status
from sqlmodel import Session

from backend.app.api.deps import require_current_user
from backend.app.models.document import DocumentStatus
from backend.app.schemas.summary import DocumentSummaryResponse
from backend.app.services.documents_detail import get_document_with_access
from backend.app.services.summary import summarize_document
from backend.app.services.workspaces import get_workspace_for_owner

router = APIRouter()


@router.post(
    "/workspaces/{workspace_id}/documents/{document_id}/summary",
    response_model=DocumentSummaryResponse,
)
def summarize_workspace_document(
    workspace_id: int,
    document_id: int,
    request: Request,
) -> DocumentSummaryResponse:
    user = require_current_user(request)
    with Session(request.app.state.engine) as session:
        workspace = get_workspace_for_owner(session, workspace_id=workspace_id, owner_user_id=user.id)
        if workspace is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Workspace not found")
        document = get_document_with_access(session, document_id=document_id, workspace_id=workspace.id)
        if document is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document not found")
        if document.status != DocumentStatus.completed:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Document is not ready for summary",
            )
        result = summarize_document(
            session=session,
            workspace_id=workspace.id,
            document=document,
            vector_index=request.app.state.services.vector_index,
            chat_provider=request.app.state.services.chat_provider,
            base_dir=request.app.state.settings.data_dir,
        )
        return DocumentSummaryResponse(**result)
```

Modify `backend/app/main.py` imports:

```python
from backend.app.api.summary import router as summary_router
```

Modify router registration:

```python
app.include_router(summary_router, prefix="/api", tags=["summary"])
```

- [ ] **Step 7: Run summary tests**

Run: `python -m pytest backend/tests/test_summary_service.py backend/tests/test_summary_api.py -q`

Expected: PASS.

- [ ] **Step 8: Run adjacent backend tests**

Run: `python -m pytest backend/tests/test_documents_api.py backend/tests/test_document_detail_api.py backend/tests/test_search_service.py -q`

Expected: PASS.

- [ ] **Step 9: Commit**

```bash
git add backend/app/api/summary.py backend/app/main.py backend/app/schemas/summary.py backend/app/services/summary.py backend/tests/test_summary_api.py backend/tests/test_summary_service.py
git commit -m "feat: add document summary endpoint"
```

### Task 5: Add Dashboard Conversation and Summary Flow

**Files:**
- Modify: `frontend/src/api.ts`
- Modify: `frontend/src/views/DashboardView.vue`
- Modify: `frontend/tests/dashboard-view.spec.ts`

- [ ] **Step 1: Add failing frontend tests**

In `frontend/tests/dashboard-view.spec.ts`, update the API mock return object to include the new helpers:

```ts
createConversation: vi.fn(async (workspaceId: number, accessToken: string) => {
  const response = await mockedApi.post(
    `/workspaces/${workspaceId}/conversations`,
    {},
    {
      headers: {
        Authorization: `Bearer ${accessToken}`,
      },
    },
  )
  return response.data
}),
summarizeDocument: vi.fn(async (workspaceId: number, documentId: number, accessToken: string) => {
  const response = await mockedApi.post(
    `/workspaces/${workspaceId}/documents/${documentId}/summary`,
    undefined,
    {
      headers: {
        Authorization: `Bearer ${accessToken}`,
      },
    },
  )
  return response.data
}),
```

Add helper responses:

```ts
function createConversationResponse(overrides: Partial<Record<string, unknown>> = {}) {
  return {
    id: 33,
    workspace_id: 1,
    owner_user_id: 1,
    title: 'Learning conversation',
    created_at: '2026-07-01T00:00:00Z',
    updated_at: '2026-07-01T00:00:00Z',
    turns: [],
    ...overrides,
  }
}

function createDocumentSummaryResponse(overrides: Partial<Record<string, unknown>> = {}) {
  return {
    document_id: 9,
    summary: 'Retrieval practice helps learners remember material by recalling it.',
    key_points: ['Retrieval practice strengthens memory.'],
    grounded: true,
    reason: null,
    citations: [createQACitation()],
    ...overrides,
  }
}
```

Update `createQAResponse()` to include `conversation_id`:

```ts
conversation_id: 33,
```

Add tests:

```ts
test('creates a conversation before the first QA ask and reuses it for follow-up', async () => {
  const wrapper = mountDashboard()
  await flushPromises()

  mockedApi.post.mockImplementation(async (url: string, payload?: unknown) => {
    if (url === '/workspaces/1/conversations') {
      return { data: createConversationResponse() }
    }
    if (url === '/workspaces/1/qa/ask') {
      return { data: createQAResponse({ question: (payload as any).question }) }
    }
    throw new Error(`Unexpected POST ${url}`)
  })

  ;(wrapper.vm as any).qaQuestion = 'What is retrieval practice?'
  await (wrapper.vm as any).askDashboardQuestion()
  ;(wrapper.vm as any).qaQuestion = 'How should I review with it?'
  await (wrapper.vm as any).askDashboardQuestion()

  expect(mockedApi.post).toHaveBeenCalledWith(
    '/workspaces/1/conversations',
    {},
    expect.objectContaining({ headers: expect.any(Object) }),
  )
  expect(mockedApi.post).toHaveBeenCalledWith(
    '/workspaces/1/qa/ask',
    expect.objectContaining({
      question: 'How should I review with it?',
      conversation_id: 33,
    }),
    expect.objectContaining({ headers: expect.any(Object) }),
  )
  expect((wrapper.vm as any).activeConversationId).toBe(33)
})


test('summarizes the current document and opens summary citations', async () => {
  const wrapper = mountDashboard()
  await flushPromises()
  mockedApi.get.mockResolvedValueOnce({
    data: {
      ...createDocumentSummary(),
      document_kind: 'text',
      ocr_required: false,
      preview_excerpt: 'Preview text',
      preview_sections: ['Chapter 4'],
    },
  })
  mockedApi.post.mockResolvedValueOnce({ data: createDocumentSummaryResponse() })

  await (wrapper.vm as any).openDocumentDetail(9)
  await (wrapper.vm as any).summarizeCurrentDocument()
  await (wrapper.vm as any).openSummaryCitation(createQACitation())

  expect(mockedApi.post).toHaveBeenCalledWith(
    '/workspaces/1/documents/9/summary',
    undefined,
    expect.objectContaining({ headers: expect.any(Object) }),
  )
  expect((wrapper.vm as any).documentSummaryResult.summary).toContain('Retrieval practice helps')
  expect((wrapper.vm as any).documentDetail.filename).toBe('notes.md')
})
```

- [ ] **Step 2: Run focused frontend tests and confirm they fail**

Run:

```bash
cd frontend
npm test -- dashboard-view.spec.ts
```

Expected: FAIL because API helpers and Dashboard state/functions do not exist.

- [ ] **Step 3: Extend frontend API types and helpers**

Modify `frontend/src/api.ts`:

```ts
export type ConversationTurn = {
  id: number
  question: string
  answer: string
  grounded: boolean
  reason: string | null
  citations: Record<string, unknown>[]
  created_at: string
}

export type ConversationResponse = {
  id: number
  workspace_id: number
  owner_user_id: number
  title: string
  created_at: string
  updated_at: string
  turns: ConversationTurn[]
}
```

Extend `QAAskRequest`:

```ts
conversation_id?: number
```

Extend `QAAskResponse`:

```ts
conversation_id: number | null
```

Add summary type:

```ts
export type DocumentSummaryResponse = {
  document_id: number
  summary: string
  key_points: string[]
  grounded: boolean
  reason: string | null
  citations: QACitation[]
}
```

Add helpers:

```ts
export async function createConversation(workspaceId: number, accessToken: string) {
  const { data } = await api.post<ConversationResponse>(
    `/workspaces/${workspaceId}/conversations`,
    {},
    {
      headers: {
        Authorization: `Bearer ${accessToken}`,
      },
    },
  )
  return data
}

export async function summarizeDocument(
  workspaceId: number,
  documentId: number,
  accessToken: string,
) {
  const { data } = await api.post<DocumentSummaryResponse>(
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

- [ ] **Step 4: Add Dashboard state and imports**

Modify imports in `frontend/src/views/DashboardView.vue`:

```ts
  createConversation,
  summarizeDocument,
  type DocumentSummaryResponse,
```

Add state near the QA refs:

```ts
const activeConversationId = ref<number | null>(null)
const documentSummaryResult = ref<DocumentSummaryResponse | null>(null)
const isSummarizingDocument = ref(false)
const summaryErrorMessage = ref('')
```

Extend `clearQaState()`:

```ts
activeConversationId.value = null
```

Add summary clearing when switching workspace or closing/deleting detail:

```ts
documentSummaryResult.value = null
summaryErrorMessage.value = ''
```

- [ ] **Step 5: Update Dashboard QA and summary methods**

Add helper:

```ts
async function ensureActiveConversation() {
  if (!selectedWorkspaceId.value) return null
  if (activeConversationId.value) return activeConversationId.value
  const conversation = await createConversation(selectedWorkspaceId.value, session.accessToken)
  activeConversationId.value = conversation.id
  return conversation.id
}
```

Modify `askDashboardQuestion()` payload building:

```ts
const conversationId = await ensureActiveConversation()
if (!conversationId) return
qaResult.value = await requestWorkspaceQuestion(
  selectedWorkspaceId.value,
  {
    question,
    mode: searchMode.value,
    conversation_id: conversationId,
    ...(limitQaToCurrentDocument.value && documentDetail.value
      ? { document_id: documentDetail.value.id }
      : {}),
  },
  session.accessToken,
)
activeConversationId.value = qaResult.value.conversation_id ?? conversationId
```

Add:

```ts
function startNewConversation() {
  activeConversationId.value = null
  qaResult.value = null
  qaErrorMessage.value = ''
  qaQuestion.value = ''
}

async function summarizeCurrentDocument() {
  if (!selectedWorkspaceId.value || !documentDetail.value) return
  summaryErrorMessage.value = ''
  documentSummaryResult.value = null
  isSummarizingDocument.value = true
  try {
    documentSummaryResult.value = await summarizeDocument(
      selectedWorkspaceId.value,
      documentDetail.value.id,
      session.accessToken,
    )
  } catch (error) {
    summaryErrorMessage.value = extractErrorMessage(
      error,
      'Unable to summarize the current document right now.',
    )
  } finally {
    isSummarizingDocument.value = false
  }
}

async function openSummaryCitation(citation: QACitation) {
  activeSearchResult.value = buildQaCitationResult(citation)
  await loadDocumentDetail(citation.document_id, { open: true })
}
```

Expose new state/functions in the `defineExpose()` block:

```ts
activeConversationId,
documentSummaryResult,
isSummarizingDocument,
summaryErrorMessage,
startNewConversation,
summarizeCurrentDocument,
openSummaryCitation,
```

- [ ] **Step 6: Update Dashboard template minimally**

In the QA header controls, add a small reset action:

```vue
<el-button plain :disabled="isAskingQuestion" @click="startNewConversation">
  New conversation
</el-button>
```

Below the QA result status, add conversation id text:

```vue
<p v-if="activeConversationId" class="section-hint">
  Conversation #{{ activeConversationId }}
</p>
```

In the document detail action area, add:

```vue
<el-button
  plain
  :disabled="documentDetail.status !== 'completed'"
  :loading="isSummarizingDocument"
  @click="summarizeCurrentDocument"
>
  Summary
</el-button>
```

Below the document preview block, add:

```vue
<p v-if="summaryErrorMessage" class="panel-hint error-hint">{{ summaryErrorMessage }}</p>
<section v-if="documentSummaryResult" class="summary-result">
  <p class="qa-result-status" :data-grounded="documentSummaryResult.grounded">
    {{ documentSummaryResult.grounded ? 'Grounded summary' : 'Insufficient evidence' }}
  </p>
  <pre class="excerpt">{{ documentSummaryResult.summary }}</pre>
  <ul v-if="documentSummaryResult.key_points.length" class="summary-points">
    <li v-for="point in documentSummaryResult.key_points" :key="point">{{ point }}</li>
  </ul>
  <div v-if="documentSummaryResult.citations.length" class="citation-list">
    <button
      v-for="citation in documentSummaryResult.citations"
      :key="citation.chunk_id"
      class="citation-card"
      type="button"
      @click="openSummaryCitation(citation)"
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
</section>
```

Add compact CSS:

```css
.summary-result {
  display: grid;
  gap: 12px;
}

.summary-points {
  margin: 0;
  padding-left: 18px;
  color: #334155;
  line-height: 1.7;
}
```

- [ ] **Step 7: Run focused frontend tests**

Run:

```bash
cd frontend
npm test -- dashboard-view.spec.ts
```

Expected: PASS.

- [ ] **Step 8: Commit**

```bash
git add frontend/src/api.ts frontend/src/views/DashboardView.vue frontend/tests/dashboard-view.spec.ts
git commit -m "feat: add course agent dashboard flow"
```

### Task 6: Add Defense Checklist and Final Verification

**Files:**
- Modify: `README.md`

- [ ] **Step 1: Add a course-defense checklist to README**

Add this section after the provider setup block in `README.md`:

````markdown
## Course Agent Defense Checklist

Demo path:

1. Start backend and frontend.
2. Log in with the initial admin account.
3. Upload one study document and wait until its status is completed.
4. Ask a grounded question in the QA panel and open one citation.
5. Ask a follow-up question in the same conversation.
6. Open the document detail panel and generate a grounded summary.
7. Mention the existing MCP tools: import scan and excerpt/source location.

Real LLM mode for defense:

```bash
OPENAI_API_KEY=your-compatible-key
OPENAI_BASE_URL=https://api.deepseek.com
CHAT_PROVIDER=openai
RERANK_PROVIDER=openai
EMBEDDING_PROVIDER=hash
```

The local fallback remains available for development, but the defense run should use `CHAT_PROVIDER=openai` so the project clearly satisfies the LLM API requirement.
````

- [ ] **Step 2: Run focused backend tests**

Run:

```bash
python -m pytest backend/tests/test_conversations_service.py backend/tests/test_conversations_api.py backend/tests/test_qa_service.py backend/tests/test_qa_api.py backend/tests/test_summary_service.py backend/tests/test_summary_api.py -q
```

Expected: PASS.

- [ ] **Step 3: Run full backend tests**

Run:

```bash
python -m pytest backend/tests -q
```

Expected: PASS.

- [ ] **Step 4: Run frontend tests and build**

Run:

```bash
cd frontend
npm test
npm run build
```

Expected: PASS for tests; build succeeds. Vite chunk-size warnings are acceptable if they match the existing project behavior.

- [ ] **Step 5: Commit**

```bash
git add README.md
git commit -m "docs: add course agent defense checklist"
```

## Self-Review

Spec coverage:

- Multi-turn conversation with basic state: Tasks 1, 2, and 3.
- QA follow-up with recent context: Task 3.
- Single-document summary: Task 4.
- Dashboard course-Agent story: Task 5.
- Real-provider demo guidance: Task 6.
- No new platform subsystem: all tasks extend existing FastAPI, SQLModel, QA, vector index, and Dashboard flows.

Placeholder scan:

- The plan contains exact files, test commands, expected outcomes, implementation snippets, and commit commands.
- Deferred platform features such as conversation lists, summary history, export, new MCP tools, worker changes, OCR expansion, and new provider abstractions are intentionally absent.

Type consistency:

- `conversation_id` is `int | None` in backend schemas and `number | null` in frontend response types.
- Summary citations reuse `QACitationResponse` and frontend `QACitation`.
- Conversation turn citations are stored as `list[dict[str, Any]]` and exposed as `Record<string, unknown>[]` in frontend types.
