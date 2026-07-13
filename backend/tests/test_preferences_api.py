def _login(client, email="admin@example.com", password="Password123!"):
    payload = client.post("/api/auth/login", json={"email": email, "password": password}).json()
    return payload, {"Authorization": f"Bearer {payload['access_token']}"}


def test_preferences_have_defaults_and_persist_updates_per_user(client):
    _, headers = _login(client)

    defaults = client.get("/api/preferences", headers=headers)
    updated = client.patch(
        "/api/preferences",
        headers=headers,
        json={
            "default_search_mode": "keyword",
            "answer_language": "en",
            "default_qa_scope": "current_document",
        },
    )
    loaded = client.get("/api/preferences", headers=headers)

    assert defaults.status_code == 200
    assert defaults.json()["default_search_mode"] == "hybrid"
    assert defaults.json()["answer_language"] == "zh-CN"
    assert defaults.json()["default_qa_scope"] == "workspace"
    assert updated.status_code == 200
    assert loaded.json() == updated.json()

    other = client.post(
        "/api/auth/register",
        json={"email": "preferences@example.com", "password": "Password123!"},
    ).json()
    other_headers = {"Authorization": f"Bearer {other['access_token']}"}
    other_preferences = client.get("/api/preferences", headers=other_headers)
    assert other_preferences.json()["default_search_mode"] == "hybrid"


def test_preferences_reject_invalid_values_and_require_authentication(client):
    _, headers = _login(client)

    invalid = client.patch(
        "/api/preferences",
        headers=headers,
        json={"default_search_mode": "recommended"},
    )
    anonymous = client.get("/api/preferences")

    assert invalid.status_code == 422
    assert anonymous.status_code == 401
