import json


class AcceptanceChatProvider:
    is_available = True
    model = "acceptance-stub"

    def complete(self, prompt: str) -> str:
        if "Summarize the document" in prompt:
            return json.dumps(
                {
                    "summary": "Retrieval practice strengthens long-term memory.",
                    "summary_citation_indexes": [1],
                    "key_points": [
                        {"text": "Active recall supports retention.", "citation_indexes": [1]}
                    ],
                    "section_summaries": [
                        {
                            "heading": "Chapter 4",
                            "summary": "Retrieval practice supports memory.",
                            "citation_indexes": [1],
                        }
                    ],
                    "keywords": [
                        {"text": "retrieval practice", "citation_indexes": [1]}
                    ],
                    "review_outline": [
                        {"text": "Review active recall", "citation_indexes": [1]}
                    ],
                    "study_questions": [
                        {
                            "question": "What supports retention?",
                            "answer": "Retrieval practice.",
                            "citation_indexes": [1],
                        }
                    ],
                    "insufficient_evidence": False,
                }
            )
        return json.dumps(
            {
                "answer": "Retrieval practice strengthens long-term memory.",
                "citation_indexes": [1],
                "insufficient_evidence": False,
            }
        )


def test_personal_knowledge_base_functional_acceptance_flow(client):
    credentials = {"email": "acceptance@example.com", "password": "Password123!"}
    registered = client.post("/api/auth/register", json=credentials)
    assert registered.status_code == 201
    login = client.post("/api/auth/login", json=credentials)
    assert login.status_code == 200
    auth = login.json()
    headers = {"Authorization": f"Bearer {auth['access_token']}"}
    workspace_id = auth["current_workspace"]["id"]
    client.app.state.services.chat_provider = AcceptanceChatProvider()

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
    )
    assert upload.status_code == 202
    document = upload.json()["documents"][0]
    detail = client.get(
        f"/api/workspaces/{workspace_id}/documents/{document['id']}",
        headers=headers,
    )
    assert detail.status_code == 200
    assert detail.json()["status"] == "completed"

    search = client.get(
        f"/api/workspaces/{workspace_id}/search",
        headers=headers,
        params={"q": "retrieval practice", "mode": "hybrid"},
    )
    assert search.status_code == 200
    assert search.json()["items"][0]["document_id"] == document["id"]
    assert search.json()["items"][0]["storage_path"]

    conversation = client.post(
        f"/api/workspaces/{workspace_id}/conversations",
        headers=headers,
        json={"title": "Acceptance review"},
    )
    assert conversation.status_code == 201
    conversation_id = conversation.json()["id"]

    answer = client.post(
        f"/api/workspaces/{workspace_id}/qa/ask",
        headers=headers,
        json={
            "question": "What strengthens long-term memory?",
            "conversation_id": conversation_id,
        },
    )
    assert answer.status_code == 200
    assert answer.json()["grounded"] is True
    assert answer.json()["citations"][0]["document_id"] == document["id"]

    summary = client.post(
        f"/api/workspaces/{workspace_id}/documents/{document['id']}/summary",
        headers=headers,
    )
    assert summary.status_code == 200
    assert summary.json()["section_summaries"][0]["citations"]
    assert summary.json()["study_questions"][0]["citations"]

    preferences = client.patch(
        "/api/preferences",
        headers=headers,
        json={
            "default_search_mode": "hybrid",
            "answer_language": "en",
            "default_qa_scope": "workspace",
        },
    )
    assert preferences.status_code == 200
    assert preferences.json()["answer_language"] == "en"

    summary_export = client.get(
        f"/api/workspaces/{workspace_id}/documents/{document['id']}/summary/export",
        headers=headers,
    )
    conversation_export = client.get(
        f"/api/workspaces/{workspace_id}/conversations/{conversation_id}/export",
        headers=headers,
    )
    assert summary_export.status_code == 200
    assert "## 来源" in summary_export.text
    assert conversation_export.status_code == 200
    assert "Acceptance review" in conversation_export.text
