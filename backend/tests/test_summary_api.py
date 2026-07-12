import json

from sqlmodel import Session

from backend.app.models.document import Document, DocumentStatus
from backend.app.services.embeddings import HashEmbeddingProvider
from backend.app.services.vector_index import VectorChunk


class StubChatProvider:
    def __init__(self, response: str) -> None:
        self.response = response

    def complete(self, prompt: str) -> str:
        lines = [line.strip() for line in self.response.splitlines() if line.strip()]
        summary = lines[0].split(":", 1)[-1].strip()
        points = [line.lstrip("-").strip() for line in lines if line.startswith("-")]
        citation_indexes = [
            index
            for index, line in enumerate(
                [line for line in prompt.splitlines() if line.startswith("[")],
                start=1,
            )
        ]
        return json.dumps(
            {
                "summary": summary,
                "summary_citation_indexes": citation_indexes,
                "key_points": [
                    {"text": point, "citation_indexes": citation_indexes}
                    for point in points
                ],
                "section_summaries": [],
                "keywords": [{"text": "retrieval practice", "citation_indexes": citation_indexes}],
                "review_outline": [{"text": "Review Chapter 4", "citation_indexes": citation_indexes}],
                "study_questions": [],
                "insufficient_evidence": False,
            }
        )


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
            file_hash=f"hash-{workspace_id}-{status.value}",
            storage_path=f"workspace_{workspace_id}/notes.md",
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
                metadata={"document_path": f"workspace_{workspace_id}/notes.md"},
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
        owner_user_id=login["user"]["id"],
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
    assert payload["keywords"][0]["text"] == "retrieval practice"
    assert payload["review_outline"][0]["citations"]
    assert payload["citations"][0]["filename"] == "notes.md"


def test_summary_endpoint_rejects_processing_document(client):
    login, headers = _login(client)
    workspace_id = login["current_workspace"]["id"]
    document_id = _create_document(
        client,
        workspace_id=workspace_id,
        owner_user_id=login["user"]["id"],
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
        owner_user_id=other["user"]["id"],
        status=DocumentStatus.completed,
    )

    response = client.post(
        f"/api/workspaces/{admin_workspace_id}/documents/{document_id}/summary",
        headers=admin_headers,
    )

    assert response.status_code == 404
    assert response.json()["detail"] == "Document not found"
