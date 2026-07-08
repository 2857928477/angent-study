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
