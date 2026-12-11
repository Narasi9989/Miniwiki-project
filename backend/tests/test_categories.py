"""Category CRUD and permissions."""

from fastapi.testclient import TestClient


def test_seeded_categories_have_counts(client: TestClient, viewer: dict) -> None:
    categories = client.get("/api/categories", headers=viewer).json()
    names = {c["name"]: c["article_count"] for c in categories}
    assert names["DevOps"] == 3
    assert names["Engineering"] == 3


def test_only_admin_manages_categories(client: TestClient, editor: dict, viewer: dict) -> None:
    assert client.post("/api/categories", headers=editor, json={"name": "Nope"}).status_code == 403
    assert client.post("/api/categories", headers=viewer, json={"name": "Nope"}).status_code == 403


def test_category_crud(client: TestClient, admin: dict) -> None:
    created = client.post("/api/categories", headers=admin, json={"name": "  Finance  ", "description": "Money"})
    assert created.status_code == 201
    category = created.json()
    assert category["name"] == "Finance"
    assert category["article_count"] == 0

    assert client.post("/api/categories", headers=admin, json={"name": "finance"}).status_code == 409

    updated = client.put(f"/api/categories/{category['id']}", headers=admin, json={"description": "Budgets"})
    assert updated.json()["description"] == "Budgets"
    assert updated.json()["name"] == "Finance"

    assert client.get(f"/api/categories/{category['id']}", headers=admin).status_code == 200
    assert client.delete(f"/api/categories/{category['id']}", headers=admin).status_code == 204
    assert client.get(f"/api/categories/{category['id']}", headers=admin).status_code == 404


def test_cannot_delete_category_with_articles(client: TestClient, admin: dict, article: dict) -> None:
    category_id = article["category"]["id"]
    assert client.delete(f"/api/categories/{category_id}", headers=admin).status_code == 409

    # After the article is soft deleted the category can be removed.
    assert client.delete(f"/api/articles/{article['id']}", headers=admin).status_code == 204
    assert client.delete(f"/api/categories/{category_id}", headers=admin).status_code == 204
