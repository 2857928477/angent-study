def test_login_returns_token_and_user(client):
    response = client.post(
        "/api/auth/login",
        json={"email": "admin@example.com", "password": "Password123!"},
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["access_token"]
    assert payload["token_type"] == "bearer"
    assert payload["user"]["email"] == "admin@example.com"
    assert payload["current_workspace"]["name"] == "默认工作区"


def test_register_creates_new_user_and_workspace(client):
    response = client.post(
        "/api/auth/register",
        json={"email": "student@example.com", "password": "Password123!"},
    )

    assert response.status_code == 201
    payload = response.json()
    assert payload["user"]["email"] == "student@example.com"
    assert payload["current_workspace"]["name"] == "默认工作区"
    assert payload["access_token"]
