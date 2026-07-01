def test_search_returns_uploaded_document(client):
    login = client.post(
        "/api/auth/login",
        json={"email": "admin@example.com", "password": "Password123!"},
    ).json()
    headers = {"Authorization": f"Bearer {login['access_token']}"}
    workspace_id = login["current_workspace"]["id"]

    client.post(
        f"/api/workspaces/{workspace_id}/documents/upload",
        headers=headers,
        files={"files": ("notes.txt", b"Machine learning notes about embeddings", "text/plain")},
    )

    response = client.get(
        f"/api/workspaces/{workspace_id}/search",
        headers=headers,
        params={"q": "embeddings"},
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["items"][0]["filename"] == "notes.txt"
    assert payload["items"][0]["score"] > 0

