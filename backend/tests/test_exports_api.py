from sqlmodel import Session

from backend.app.models.document import Document, DocumentStatus
from backend.app.services.conversations import create_conversation, save_conversation_turn


class ForbiddenChatProvider:
    def complete(self, prompt: str) -> str:
        raise AssertionError("exports must not call the model")


def _login(client, email="admin@example.com", password="Password123!"):
    payload = client.post("/api/auth/login", json={"email": email, "password": password}).json()
    return payload, {"Authorization": f"Bearer {payload['access_token']}"}


def _create_document(client, *, workspace_id: int, owner_user_id: int, cached: bool) -> int:
    citation = {
        "chunk_id": "doc-1-chunk-0",
        "document_id": 1,
        "workspace_id": workspace_id,
        "filename": "notes.md",
        "storage_path": f"workspace_{workspace_id}/notes.md",
        "excerpt": "Retrieval practice strengthens memory.",
        "score": 1.0,
        "section_heading": "Chapter 4",
        "section_index": 0,
        "metadata": {},
    }
    metadata = {"extracted_text": "Retrieval practice strengthens memory."}
    if cached:
        metadata["summary_cache"] = {
            "key": "v1:hash:provider:model",
            "result": {
                "document_id": 1,
                "summary": "Retrieval practice strengthens memory.",
                "key_points": ["Recall improves retention."],
                "section_summaries": [
                    {"heading": "Chapter 4", "summary": "Recall supports memory.", "citations": [citation]}
                ],
                "keywords": [{"text": "retrieval practice", "citations": [citation]}],
                "review_outline": [{"text": "Review Chapter 4", "citations": [citation]}],
                "study_questions": [
                    {
                        "question": "What supports memory?",
                        "answer": "Retrieval practice.",
                        "citations": [citation],
                    }
                ],
                "grounded": True,
                "reason": None,
                "citations": [citation],
            },
        }
    with Session(client.app.state.engine) as session:
        document = Document(
            workspace_id=workspace_id,
            owner_user_id=owner_user_id,
            filename="notes.md",
            file_extension="md",
            file_hash="hash",
            storage_path=f"workspace_{workspace_id}/notes.md",
            status=DocumentStatus.completed,
            extra_metadata=metadata,
        )
        session.add(document)
        session.commit()
        session.refresh(document)
        return int(document.id)


def test_cached_document_summary_exports_markdown_without_model_call(client):
    login, headers = _login(client)
    workspace_id = login["current_workspace"]["id"]
    document_id = _create_document(
        client,
        workspace_id=workspace_id,
        owner_user_id=login["user"]["id"],
        cached=True,
    )
    client.app.state.services.chat_provider = ForbiddenChatProvider()

    response = client.get(
        f"/api/workspaces/{workspace_id}/documents/{document_id}/summary/export",
        headers=headers,
    )

    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/markdown")
    assert "attachment" in response.headers["content-disposition"]
    assert "# notes.md" in response.text
    assert "## 复习提纲" in response.text
    assert "workspace_" in response.text


def test_document_summary_export_requires_cache_and_workspace_access(client):
    login, headers = _login(client)
    workspace_id = login["current_workspace"]["id"]
    document_id = _create_document(
        client,
        workspace_id=workspace_id,
        owner_user_id=login["user"]["id"],
        cached=False,
    )
    other = client.post(
        "/api/auth/register",
        json={"email": "exporter@example.com", "password": "Password123!"},
    ).json()
    other_headers = {"Authorization": f"Bearer {other['access_token']}"}

    missing_cache = client.get(
        f"/api/workspaces/{workspace_id}/documents/{document_id}/summary/export",
        headers=headers,
    )
    forbidden = client.get(
        f"/api/workspaces/{other['current_workspace']['id']}/documents/{document_id}/summary/export",
        headers=other_headers,
    )

    assert missing_cache.status_code == 409
    assert forbidden.status_code == 404


def test_conversation_export_contains_questions_answers_and_sources_without_model_call(client):
    login, headers = _login(client)
    workspace_id = login["current_workspace"]["id"]
    with Session(client.app.state.engine) as session:
        conversation = create_conversation(
            session,
            workspace_id=workspace_id,
            owner_user_id=login["user"]["id"],
            title="Exam review",
        )
        save_conversation_turn(
            session,
            conversation=conversation,
            question="What supports memory?",
            answer="Retrieval practice.",
            grounded=True,
            reason=None,
            citations=[
                {
                    "filename": "notes.md",
                    "section_heading": "Chapter 4",
                    "storage_path": f"workspace_{workspace_id}/notes.md",
                    "excerpt": "Retrieval practice strengthens memory.",
                }
            ],
        )
        conversation_id = int(conversation.id)
    client.app.state.services.chat_provider = ForbiddenChatProvider()

    response = client.get(
        f"/api/workspaces/{workspace_id}/conversations/{conversation_id}/export",
        headers=headers,
    )

    assert response.status_code == 200
    assert "# Exam review" in response.text
    assert "What supports memory?" in response.text
    assert "Retrieval practice." in response.text
    assert "notes.md / Chapter 4" in response.text
