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


def test_search_filters_by_tags_and_file_extension(client):
    login = client.post(
        "/api/auth/login",
        json={"email": "admin@example.com", "password": "Password123!"},
    ).json()
    headers = {"Authorization": f"Bearer {login['access_token']}"}
    workspace_id = login["current_workspace"]["id"]

    first = client.post(
        f"/api/workspaces/{workspace_id}/documents/upload",
        headers=headers,
        files={"files": ("notes.txt", b"retrieval notes", "text/plain")},
    ).json()["documents"][0]
    second = client.post(
        f"/api/workspaces/{workspace_id}/documents/upload",
        headers=headers,
        files={"files": ("outline.md", b"retrieval outline", "text/markdown")},
    ).json()["documents"][0]

    client.patch(
        f"/api/workspaces/{workspace_id}/documents/{first['id']}",
        headers=headers,
        json={"tags": ["study"]},
    )
    client.patch(
        f"/api/workspaces/{workspace_id}/documents/{second['id']}",
        headers=headers,
        json={"tags": ["review"]},
    )

    response = client.get(
        f"/api/workspaces/{workspace_id}/search",
        headers=headers,
        params={
            "q": "retrieval",
            "tags": ["review"],
            "file_extension": "md",
        },
    )

    assert response.status_code == 200
    payload = response.json()
    assert len(payload["items"]) == 1
    assert payload["items"][0]["filename"] == "outline.md"


def test_search_returns_section_heading_for_source_location(client):
    login = client.post(
        "/api/auth/login",
        json={"email": "admin@example.com", "password": "Password123!"},
    ).json()
    headers = {"Authorization": f"Bearer {login['access_token']}"}
    workspace_id = login["current_workspace"]["id"]

    client.post(
        f"/api/workspaces/{workspace_id}/documents/upload",
        headers=headers,
        files={
            "files": (
                "notes.md",
                b"# Chapter 4\nRetrieval practice is a strong study method.",
                "text/markdown",
            )
        },
    )

    response = client.get(
        f"/api/workspaces/{workspace_id}/search",
        headers=headers,
        params={"q": "retrieval"},
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["items"]
    assert payload["items"][0]["section_heading"] == "Chapter 4"
