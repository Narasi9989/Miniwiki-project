"""Shared fixtures. Tests run against an isolated, freshly seeded SQLite database."""

import os
import tempfile
from collections.abc import Iterator
from pathlib import Path

# Must be set before the app (and its settings) are imported.
_TEST_DB = Path(tempfile.mkdtemp(prefix="miniwiki-tests-")) / "test.db"
os.environ["DATABASE_URL"] = f"sqlite:///{_TEST_DB.as_posix()}"
os.environ["SEED_ON_STARTUP"] = "true"
os.environ["LOG_LEVEL"] = "WARNING"
# Never use the developer's real AI settings or keys from backend/.env: tests opt in with a fake provider.
os.environ["AI_ENABLED"] = "false"
os.environ["AI_PROVIDER"] = "anthropic"
os.environ["GEMINI_API_KEY"] = ""
os.environ["ANTHROPIC_API_KEY"] = ""
os.environ["OLLAMA_BASE_URL"] = "http://localhost:11434"
os.environ["OLLAMA_MODEL"] = "qwen2.5:7b"

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app.main import app  # noqa: E402


@pytest.fixture(scope="session")
def client() -> Iterator[TestClient]:
    with TestClient(app) as test_client:
        yield test_client


def _login(client: TestClient, email: str, password: str) -> dict[str, str]:
    response = client.post("/api/auth/login", json={"email": email, "password": password})
    assert response.status_code == 200, response.text
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


@pytest.fixture(scope="session")
def admin(client: TestClient) -> dict[str, str]:
    return _login(client, "narasimha.admin@miniwiki.com", "Admin@123")


@pytest.fixture(scope="session")
def editor(client: TestClient) -> dict[str, str]:
    return _login(client, "sonal.editor@miniwiki.com", "Editor@123")


@pytest.fixture(scope="session")
def viewer(client: TestClient) -> dict[str, str]:
    return _login(client, "tharun.viewer@miniwiki.com", "Viewer@123")


@pytest.fixture
def category(client: TestClient, admin: dict[str, str]) -> Iterator[dict]:
    import uuid

    response = client.post("/api/categories", headers=admin, json={"name": f"Test {uuid.uuid4().hex[:8]}"})
    assert response.status_code == 201, response.text
    yield response.json()


@pytest.fixture
def article(client: TestClient, editor: dict[str, str], category: dict) -> dict:
    response = client.post(
        "/api/articles",
        headers=editor,
        json={
            "title": "Budget how-to",
            "content": "line1\nline2",
            "category_id": category["id"],
            "tags": ["Finance", "howto", "finance"],
            "status": "PUBLISHED",
        },
    )
    assert response.status_code == 201, response.text
    return response.json()
