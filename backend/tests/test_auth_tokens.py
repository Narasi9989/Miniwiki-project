"""Refresh tokens, forgot/reset password, change password and self-service profile update."""

import re

from fastapi.testclient import TestClient


def _register(client: TestClient, email: str, password: str = "Secret123", **extra) -> dict:
    payload = {"name": "Token Test User", "email": email, "password": password, **extra}
    response = client.post("/api/auth/register", json=payload)
    assert response.status_code == 201, response.text
    return response.json()


def test_register_accepts_employee_id_and_department(client: TestClient) -> None:
    body = _register(
        client, "profile.fields@corp.io", employee_id="EMP-9001", department="Engineering"
    )
    assert body["user"]["employee_id"] == "EMP-9001"
    assert body["user"]["department"] == "Engineering"
    assert body["refresh_token"]


def test_register_rejects_mismatched_confirm_password(client: TestClient) -> None:
    response = client.post(
        "/api/auth/register",
        json={
            "name": "Mismatch User",
            "email": "mismatch@corp.io",
            "password": "Secret123",
            "confirm_password": "Different123",
        },
    )
    assert response.status_code == 422


def test_refresh_token_rotates_and_old_token_is_invalid(client: TestClient) -> None:
    body = _register(client, "refresh.flow@corp.io")
    old_refresh = body["refresh_token"]

    refreshed = client.post("/api/auth/refresh", json={"refresh_token": old_refresh})
    assert refreshed.status_code == 200, refreshed.text
    new_body = refreshed.json()
    assert new_body["access_token"]
    assert new_body["refresh_token"] != old_refresh

    reused = client.post("/api/auth/refresh", json={"refresh_token": old_refresh})
    assert reused.status_code == 401


def test_refresh_rejects_garbage_token(client: TestClient) -> None:
    response = client.post("/api/auth/refresh", json={"refresh_token": "not-a-real-token-value"})
    assert response.status_code == 401


def test_logout_revokes_refresh_token(client: TestClient) -> None:
    body = _register(client, "logout.flow@corp.io")
    refresh_token = body["refresh_token"]

    logout = client.post("/api/auth/logout", json={"refresh_token": refresh_token})
    assert logout.status_code == 200

    after_logout = client.post("/api/auth/refresh", json={"refresh_token": refresh_token})
    assert after_logout.status_code == 401


def test_change_password_requires_current_password(client: TestClient) -> None:
    body = _register(client, "change.pw@corp.io", password="Original123")
    headers = {"Authorization": f"Bearer {body['access_token']}"}

    wrong = client.post(
        "/api/auth/change-password",
        headers=headers,
        json={"current_password": "WrongOne123", "new_password": "BrandNew123"},
    )
    assert wrong.status_code == 400

    correct = client.post(
        "/api/auth/change-password",
        headers=headers,
        json={"current_password": "Original123", "new_password": "BrandNew123"},
    )
    assert correct.status_code == 200

    login = client.post("/api/auth/login", json={"email": "change.pw@corp.io", "password": "BrandNew123"})
    assert login.status_code == 200


def test_forgot_password_always_succeeds_and_reset_updates_password(
    client: TestClient, caplog
) -> None:
    _register(client, "forgot.flow@corp.io", password="Original123")

    # Unknown email: identical success response, no account enumeration.
    unknown = client.post("/api/auth/forgot-password", json={"email": "does.not.exist@corp.io"})
    assert unknown.status_code == 200

    with caplog.at_level("INFO"):
        known = client.post("/api/auth/forgot-password", json={"email": "forgot.flow@corp.io"})
    assert known.status_code == 200

    match = re.search(r"token=([\w-]+)", caplog.text)
    assert match, "reset token should be logged for the dev/demo flow"
    raw_token = match.group(1)

    reset = client.post(
        "/api/auth/reset-password", json={"token": raw_token, "new_password": "ResetPass123"}
    )
    assert reset.status_code == 200

    old_login = client.post("/api/auth/login", json={"email": "forgot.flow@corp.io", "password": "Original123"})
    assert old_login.status_code == 401
    new_login = client.post("/api/auth/login", json={"email": "forgot.flow@corp.io", "password": "ResetPass123"})
    assert new_login.status_code == 200

    # The token is single-use.
    reused = client.post(
        "/api/auth/reset-password", json={"token": raw_token, "new_password": "AnotherPass123"}
    )
    assert reused.status_code == 400


def test_reset_password_rejects_invalid_token(client: TestClient) -> None:
    response = client.post(
        "/api/auth/reset-password", json={"token": "totally-invalid-token", "new_password": "WhateverPass123"}
    )
    assert response.status_code == 400


def test_update_own_profile(client: TestClient) -> None:
    body = _register(client, "profile.update@corp.io")
    headers = {"Authorization": f"Bearer {body['access_token']}"}

    updated = client.patch("/api/auth/me", headers=headers, json={"name": "Updated Name", "department": "Product"})
    assert updated.status_code == 200, updated.text
    data = updated.json()
    assert data["name"] == "Updated Name"
    assert data["department"] == "Product"
    assert data["role"] == "VIEWER"  # profile update can never change the role
