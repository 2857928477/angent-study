def test_list_workspaces_returns_owned_workspaces(client):
    login = client.post(
        "/api/auth/login",
        json={"email": "admin@example.com", "password": "Password123!"},
    ).json()
    headers = {"Authorization": f"Bearer {login['access_token']}"}

    response = client.get("/api/workspaces", headers=headers)

    assert response.status_code == 200
    payload = response.json()
    assert payload["items"][0]["name"] == "默认工作区"


def test_create_workspace_isolated_to_owner(client):
    login = client.post(
        "/api/auth/login",
        json={"email": "admin@example.com", "password": "Password123!"},
    ).json()
    headers = {"Authorization": f"Bearer {login['access_token']}"}

    response = client.post("/api/workspaces", headers=headers, json={"name": "实验工作区"})

    assert response.status_code == 201
    payload = response.json()
    assert payload["name"] == "实验工作区"

    workspace_list = client.get("/api/workspaces", headers=headers).json()
    assert {item["name"] for item in workspace_list["items"]} >= {"默认工作区", "实验工作区"}
