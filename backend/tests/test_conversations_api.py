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


def test_list_rename_read_and_delete_conversations(client):
    login, headers = _login(client)
    workspace_id = login["current_workspace"]["id"]
    first = client.post(
        f"/api/workspaces/{workspace_id}/conversations",
        headers=headers,
        json={"title": "First"},
    ).json()
    second = client.post(
        f"/api/workspaces/{workspace_id}/conversations",
        headers=headers,
        json={"title": "Second"},
    ).json()

    listed = client.get(
        f"/api/workspaces/{workspace_id}/conversations",
        headers=headers,
    )
    renamed = client.patch(
        f"/api/workspaces/{workspace_id}/conversations/{second['id']}",
        headers=headers,
        json={"title": "Exam review"},
    )
    deleted = client.delete(
        f"/api/workspaces/{workspace_id}/conversations/{first['id']}",
        headers=headers,
    )
    loaded = client.get(
        f"/api/workspaces/{workspace_id}/conversations/{first['id']}",
        headers=headers,
    )

    assert listed.status_code == 200
    assert {item["title"] for item in listed.json()} == {"First", "Second"}
    assert renamed.status_code == 200
    assert renamed.json()["title"] == "Exam review"
    assert deleted.status_code == 204
    assert loaded.status_code == 404


def test_conversation_mutations_require_owner_workspace_access(client):
    admin, admin_headers = _login(client)
    admin_workspace_id = admin["current_workspace"]["id"]
    created = client.post(
        f"/api/workspaces/{admin_workspace_id}/conversations",
        headers=admin_headers,
        json={"title": "Private"},
    ).json()
    other = client.post(
        "/api/auth/register",
        json={"email": "other@example.com", "password": "Password123!"},
    ).json()
    other_headers = {"Authorization": f"Bearer {other['access_token']}"}
    other_workspace_id = other["current_workspace"]["id"]

    renamed = client.patch(
        f"/api/workspaces/{other_workspace_id}/conversations/{created['id']}",
        headers=other_headers,
        json={"title": "Changed"},
    )
    deleted = client.delete(
        f"/api/workspaces/{other_workspace_id}/conversations/{created['id']}",
        headers=other_headers,
    )

    assert renamed.status_code == 404
    assert deleted.status_code == 404


def test_delete_conversation_does_not_delete_documents(client):
    login, headers = _login(client)
    workspace_id = login["current_workspace"]["id"]
    conversation = client.post(
        f"/api/workspaces/{workspace_id}/conversations",
        headers=headers,
        json={},
    ).json()
    upload = client.post(
        f"/api/workspaces/{workspace_id}/documents/upload",
        headers=headers,
        files={"files": ("notes.md", b"Study notes", "text/markdown")},
    ).json()

    client.delete(
        f"/api/workspaces/{workspace_id}/conversations/{conversation['id']}",
        headers=headers,
    )
    documents = client.get(
        f"/api/workspaces/{workspace_id}/documents",
        headers=headers,
    ).json()

    assert upload["documents"][0]["id"] in {item["id"] for item in documents["items"]}
