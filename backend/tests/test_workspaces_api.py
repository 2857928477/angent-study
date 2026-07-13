def _login_headers(client, *, email="admin@example.com", password="Password123!"):
    payload = client.post(
        "/api/auth/login",
        json={"email": email, "password": password},
    ).json()
    return {"Authorization": f"Bearer {payload['access_token']}"}, payload


def test_list_workspaces_returns_owned_workspaces(client):
    headers, _ = _login_headers(client)

    response = client.get("/api/workspaces", headers=headers)

    assert response.status_code == 200
    payload = response.json()
    assert payload["items"][0]["name"] == "默认工作区"


def test_create_workspace_isolated_to_owner(client):
    headers, _ = _login_headers(client)

    response = client.post("/api/workspaces", headers=headers, json={"name": "实验工作区"})

    assert response.status_code == 201
    payload = response.json()
    assert payload["name"] == "实验工作区"

    workspace_list = client.get("/api/workspaces", headers=headers).json()
    assert {item["name"] for item in workspace_list["items"]} >= {"默认工作区", "实验工作区"}


def test_workspace_names_are_trimmed_and_validated(client):
    headers, _ = _login_headers(client)

    created = client.post("/api/workspaces", headers=headers, json={"name": "  课程复习  "})

    assert created.status_code == 201
    assert created.json()["name"] == "课程复习"
    assert client.post("/api/workspaces", headers=headers, json={"name": "   "}).status_code == 422
    assert (
        client.post("/api/workspaces", headers=headers, json={"name": "x" * 121}).status_code
        == 422
    )


def test_owner_can_rename_workspace_but_another_user_cannot(client):
    headers, _ = _login_headers(client)
    workspace = client.post("/api/workspaces", headers=headers, json={"name": "旧名称"}).json()

    renamed = client.patch(
        f"/api/workspaces/{workspace['id']}",
        headers=headers,
        json={"name": "  新名称  "},
    )

    assert renamed.status_code == 200
    assert renamed.json()["name"] == "新名称"

    registered = client.post(
        "/api/auth/register",
        json={"email": "other@example.com", "password": "Password123!"},
    ).json()
    other_headers = {"Authorization": f"Bearer {registered['access_token']}"}
    denied = client.patch(
        f"/api/workspaces/{workspace['id']}",
        headers=other_headers,
        json={"name": "越权"},
    )

    assert denied.status_code == 404
    assert denied.json()["detail"] == "Workspace not found"


def test_delete_workspace_rejects_last_and_non_empty_workspaces(client):
    headers, login = _login_headers(client)
    last_id = login["current_workspace"]["id"]

    last_response = client.delete(f"/api/workspaces/{last_id}", headers=headers)

    assert last_response.status_code == 409
    assert last_response.json()["detail"] == "Cannot delete the last workspace"

    extra = client.post("/api/workspaces", headers=headers, json={"name": "资料库"}).json()
    conversation = client.post(
        f"/api/workspaces/{extra['id']}/conversations",
        headers=headers,
        json={"title": "复习"},
    )
    assert conversation.status_code == 201

    blocked = client.delete(f"/api/workspaces/{extra['id']}", headers=headers)

    assert blocked.status_code == 409
    assert blocked.json()["detail"] == "Workspace is not empty"
    assert (
        client.get(f"/api/workspaces/{extra['id']}/conversations", headers=headers).status_code
        == 200
    )


def test_delete_workspace_rejects_documents_without_removing_them(client):
    headers, _ = _login_headers(client)
    extra = client.post("/api/workspaces", headers=headers, json={"name": "文档资料"}).json()
    uploaded = client.post(
        f"/api/workspaces/{extra['id']}/documents/upload",
        headers=headers,
        files=[("files", ("notes.txt", b"retrieval practice", "text/plain"))],
    )
    assert uploaded.status_code == 202

    blocked = client.delete(f"/api/workspaces/{extra['id']}", headers=headers)

    assert blocked.status_code == 409
    assert blocked.json()["detail"] == "Workspace is not empty"
    documents = client.get(f"/api/workspaces/{extra['id']}/documents", headers=headers).json()
    assert len(documents["items"]) == 1


def test_owner_can_delete_an_empty_workspace(client):
    headers, _ = _login_headers(client)
    workspace = client.post("/api/workspaces", headers=headers, json={"name": "临时"}).json()

    response = client.delete(f"/api/workspaces/{workspace['id']}", headers=headers)

    assert response.status_code == 204
    ids = {item["id"] for item in client.get("/api/workspaces", headers=headers).json()["items"]}
    assert workspace["id"] not in ids
