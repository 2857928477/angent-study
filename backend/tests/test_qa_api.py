import json

from backend.app.services.embeddings import HashEmbeddingProvider


class StubChatProvider:
    def __init__(self, response: str) -> None:
        self.response = response

    def complete(self, prompt: str) -> str:
        return json.dumps(
            {
                "answer": self.response,
                "citation_indexes": [1],
                "insufficient_evidence": False,
            }
        )


class CapturingEmbeddingProvider:
    def __init__(self) -> None:
        self.delegate = HashEmbeddingProvider(dimension=64)
        self.inputs: list[str] = []

    def embed_text(self, text: str) -> list[float]:
        self.inputs.append(text)
        return self.delegate.embed_text(text)


class CapturingChatProvider(StubChatProvider):
    def __init__(self, response: str) -> None:
        super().__init__(response)
        self.prompts: list[str] = []

    def complete(self, prompt: str) -> str:
        self.prompts.append(prompt)
        return super().complete(prompt)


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
    assert payload["answer"] == "根据当前资料，没有找到足够依据回答这个问题。"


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


def test_qa_follow_up_retrieval_reuses_recent_question_and_source(client):
    login = client.post(
        "/api/auth/login",
        json={"email": "admin@example.com", "password": "Password123!"},
    ).json()
    headers = {"Authorization": f"Bearer {login['access_token']}"}
    workspace_id = login["current_workspace"]["id"]
    embedder = CapturingEmbeddingProvider()
    client.app.state.services.embedder = embedder
    client.app.state.services.chat_provider = StubChatProvider("Retrieval practice strengthens memory.")
    conversation = client.post(
        f"/api/workspaces/{workspace_id}/conversations",
        headers=headers,
        json={},
    ).json()
    client.post(
        f"/api/workspaces/{workspace_id}/documents/upload",
        headers=headers,
        files={
            "files": (
                "notes.md",
                b"# Chapter 4\nRetrieval practice has two benefits for memory.",
                "text/markdown",
            )
        },
    )
    first_question = "What are the benefits of retrieval practice?"
    client.post(
        f"/api/workspaces/{workspace_id}/qa/ask",
        headers=headers,
        json={"question": first_question, "conversation_id": conversation["id"]},
    )
    embedder.inputs.clear()

    response = client.post(
        f"/api/workspaces/{workspace_id}/qa/ask",
        headers=headers,
        json={"question": "What is the second point?", "conversation_id": conversation["id"]},
    )

    assert response.status_code == 200
    assert first_question in embedder.inputs[-1]
    assert "notes.md / Chapter 4" in embedder.inputs[-1]
    assert "What is the second point?" in embedder.inputs[-1]


def test_qa_uses_saved_answer_language_without_extra_model_calls(client):
    login = client.post(
        "/api/auth/login",
        json={"email": "admin@example.com", "password": "Password123!"},
    ).json()
    headers = {"Authorization": f"Bearer {login['access_token']}"}
    workspace_id = login["current_workspace"]["id"]
    chat_provider = CapturingChatProvider("Retrieval practice strengthens memory.")
    client.app.state.services.chat_provider = chat_provider
    client.patch("/api/preferences", headers=headers, json={"answer_language": "en"})
    client.post(
        f"/api/workspaces/{workspace_id}/documents/upload",
        headers=headers,
        files={"files": ("notes.md", b"Retrieval practice strengthens memory.", "text/markdown")},
    )

    response = client.post(
        f"/api/workspaces/{workspace_id}/qa/ask",
        headers=headers,
        json={"question": "What strengthens memory?"},
    )

    assert response.status_code == 200
    assert len(chat_provider.prompts) == 1
    assert "Answer language: en" in chat_provider.prompts[0]
