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


def test_qa_ask_rejects_overlong_question(client):
    login = client.post(
        "/api/auth/login",
        json={"email": "admin@example.com", "password": "Password123!"},
    ).json()
    headers = {"Authorization": f"Bearer {login['access_token']}"}
    workspace_id = login["current_workspace"]["id"]

    response = client.post(
        f"/api/workspaces/{workspace_id}/qa/ask",
        headers=headers,
        json={"question": "x" * 501},
    )

    assert response.status_code == 422


def test_qa_ask_rejects_question_without_searchable_text(client):
    login = client.post(
        "/api/auth/login",
        json={"email": "admin@example.com", "password": "Password123!"},
    ).json()
    headers = {"Authorization": f"Bearer {login['access_token']}"}
    workspace_id = login["current_workspace"]["id"]

    response = client.post(
        f"/api/workspaces/{workspace_id}/qa/ask",
        headers=headers,
        json={"question": "???"},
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
