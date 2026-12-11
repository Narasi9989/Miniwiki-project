"""Authentication and user management."""

from fastapi.testclient import TestClient


def test_health(client: TestClient) -> None:
    assert client.get("/api/health").json() == {"status": "ok"}


def test_login_and_me(client: TestClient, admin: dict) -> None:
    me = client.get("/api/auth/me", headers=admin)
    assert me.status_code == 200
    assert me.json()["role"] == "ADMIN"


def test_me_requires_token(client: TestClient) -> None:
    response = client.get("/api/auth/me")
    assert response.status_code == 401
    assert response.headers["www-authenticate"] == "Bearer"


def test_invalid_token_rejected(client: TestClient) -> None:
    response = client.get("/api/auth/me", headers={"Authorization": "Bearer not-a-jwt"})
    assert response.status_code == 401


def test_wrong_password(client: TestClient) -> None:
    response = client.post("/api/auth/login", json={"email": "narasimha.admin@miniwiki.com", "password": "wrong"})
    assert response.status_code == 401
    assert response.json()["error"] == "UNAUTHORIZED"


def test_register_creates_viewer_and_rejects_duplicates(client: TestClient) -> None:
    payload = {"name": "New Person", "email": "New.Person@corp.io", "password": "Secret123"}
    first = client.post("/api/auth/register", json=payload)
    assert first.status_code == 201
    body = first.json()
    assert body["user"]["role"] == "VIEWER"
    assert body["user"]["email"] == "new.person@corp.io"
    assert body["access_token"]

    duplicate = client.post("/api/auth/register", json={**payload, "email": "new.person@corp.io"})
    assert duplicate.status_code == 409


def test_register_validation(client: TestClient) -> None:
    weak = client.post("/api/auth/register", json={"name": "X Y", "email": "a@corp.io", "password": "onlyletters"})
    assert weak.status_code == 422
    assert weak.json()["errors"][0]["field"] == "password"

    bad_email = client.post("/api/auth/register", json={"name": "X Y", "email": "nope", "password": "Secret123"})
    assert bad_email.status_code == 422


def test_users_admin_only(client: TestClient, admin: dict, editor: dict, viewer: dict) -> None:
    assert client.get("/api/users", headers=admin).status_code == 200
    assert client.get("/api/users", headers=editor).status_code == 403
    assert client.get("/api/users", headers=viewer).status_code == 403


def test_user_lifecycle(client: TestClient, admin: dict) -> None:
    created = client.post(
        "/api/users",
        headers=admin,
        json={"name": "Temp User", "email": "temp@corp.io", "password": "Secret123", "role": "EDITOR"},
    )
    assert created.status_code == 201
    user_id = created.json()["id"]

    fetched = client.get(f"/api/users/{user_id}", headers=admin)
    assert fetched.json()["role"] == "EDITOR"

    updated = client.patch(f"/api/users/{user_id}", headers=admin, json={"role": "VIEWER"})
    assert updated.json()["role"] == "VIEWER"

    search = client.get("/api/users", headers=admin, params={"search": "temp@"})
    assert search.json()["total"] == 1

    assert client.delete(f"/api/users/{user_id}", headers=admin).status_code == 204
    assert client.get(f"/api/users/{user_id}", headers=admin).status_code == 404


def test_user_can_view_self_but_not_others(client: TestClient, viewer: dict) -> None:
    me = client.get("/api/auth/me", headers=viewer).json()
    assert client.get(f"/api/users/{me['id']}", headers=viewer).status_code == 200
    assert client.get("/api/users/1", headers=viewer).status_code == 403


def test_admin_cannot_demote_or_delete_self(client: TestClient, admin: dict) -> None:
    me = client.get("/api/auth/me", headers=admin).json()
    assert client.patch(f"/api/users/{me['id']}", headers=admin, json={"role": "VIEWER"}).status_code == 400
    assert client.delete(f"/api/users/{me['id']}", headers=admin).status_code == 400


def test_cannot_delete_user_with_content(client: TestClient, admin: dict, editor: dict) -> None:
    editor_id = client.get("/api/auth/me", headers=editor).json()["id"]
    assert client.delete(f"/api/users/{editor_id}", headers=admin).status_code == 409
