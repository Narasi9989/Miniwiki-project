"""Articles: CRUD, RBAC, filtering, sorting, pagination, search and soft delete."""

from fastapi.testclient import TestClient


def test_viewer_sees_only_published(client: TestClient, admin: dict, viewer: dict) -> None:
    all_items = client.get("/api/articles", headers=admin, params={"size": 100}).json()["items"]
    viewer_items = client.get("/api/articles", headers=viewer, params={"size": 100}).json()["items"]
    assert {a["status"] for a in viewer_items} == {"PUBLISHED"}
    assert len(all_items) > len(viewer_items)


def test_create_normalizes_tags(article: dict) -> None:
    assert article["tags"] == ["finance", "howto"]
    assert article["status"] == "PUBLISHED"
    assert article["version_count"] == 0
    assert article["author"]["role"] == "EDITOR"


def test_create_permissions(client: TestClient, editor: dict, viewer: dict) -> None:
    payload = {"title": "Some title", "content": "x"}
    assert client.post("/api/articles", headers=viewer, json=payload).status_code == 403
    archived = client.post("/api/articles", headers=editor, json={**payload, "status": "ARCHIVED"})
    assert archived.status_code == 403


def test_create_validation(client: TestClient, editor: dict) -> None:
    response = client.post("/api/articles", headers=editor, json={"title": "ab", "content": ""})
    assert response.status_code == 422
    fields = {e["field"] for e in response.json()["errors"]}
    assert {"title", "content"} <= fields

    bad_category = client.post("/api/articles", headers=editor, json={"title": "Valid", "content": "x", "category_id": 9999})
    assert bad_category.status_code == 404

    bad_tag = client.post("/api/articles", headers=editor, json={"title": "Valid", "content": "x", "tags": ["bad/tag"]})
    assert bad_tag.status_code == 422


def test_filter_by_status_and_category(client: TestClient, admin: dict) -> None:
    drafts = client.get("/api/articles", headers=admin, params={"status": "DRAFT"}).json()
    assert drafts["total"] >= 2
    assert all(a["status"] == "DRAFT" for a in drafts["items"])

    categories = client.get("/api/categories", headers=admin).json()
    devops = next(c for c in categories if c["name"] == "DevOps")
    in_devops = client.get("/api/articles", headers=admin, params={"category_id": devops["id"]}).json()
    assert in_devops["total"] == devops["article_count"]
    assert all(a["category"]["name"] == "DevOps" for a in in_devops["items"])


def test_sorting(client: TestClient, admin: dict) -> None:
    items = client.get("/api/articles", headers=admin, params={"sort_by": "title", "sort_order": "asc", "size": 100}).json()["items"]
    titles = [a["title"].lower() for a in items]
    assert titles == sorted(titles)

    invalid = client.get("/api/articles", headers=admin, params={"sort_by": "password"})
    assert invalid.status_code == 422


def test_pagination(client: TestClient, admin: dict) -> None:
    page1 = client.get("/api/articles", headers=admin, params={"page": 1, "size": 5}).json()
    page2 = client.get("/api/articles", headers=admin, params={"page": 2, "size": 5}).json()
    assert len(page1["items"]) == 5
    assert page1["pages"] == -(-page1["total"] // 5)
    assert not {a["id"] for a in page1["items"]} & {a["id"] for a in page2["items"]}
    assert client.get("/api/articles", headers=admin, params={"size": 1000}).status_code == 422


def test_search(client: TestClient, viewer: dict, admin: dict) -> None:
    def total(headers: dict, **params: str) -> int:
        response = client.get("/api/articles/search", headers=headers, params=params)
        assert response.status_code == 200, response.text
        return response.json()["total"]

    assert total(viewer, keyword="vpn") >= 1
    assert total(viewer, tag="runbook") == 2
    assert total(viewer, title="policy") == 2
    assert total(admin, category="devops", status="PUBLISHED") == 2
    assert total(viewer, keyword="%") == 0  # wildcard characters are escaped
    assert total(viewer, keyword="zzz-no-match") == 0


def test_get_missing_article(client: TestClient, viewer: dict) -> None:
    assert client.get("/api/articles/99999", headers=viewer).status_code == 404


def test_archive_and_soft_delete(client: TestClient, admin: dict, editor: dict, viewer: dict, article: dict) -> None:
    article_id = article["id"]
    assert client.put(f"/api/articles/{article_id}", headers=editor, json={"status": "ARCHIVED"}).status_code == 403
    assert client.put(f"/api/articles/{article_id}", headers=admin, json={"status": "ARCHIVED"}).status_code == 200

    # Editors cannot touch archived articles; viewers cannot see them.
    assert client.put(f"/api/articles/{article_id}", headers=editor, json={"title": "Edit attempt"}).status_code == 403
    assert client.get(f"/api/articles/{article_id}", headers=viewer).status_code == 404

    assert client.delete(f"/api/articles/{article_id}", headers=editor).status_code == 403
    assert client.delete(f"/api/articles/{article_id}", headers=admin).status_code == 204
    assert client.get(f"/api/articles/{article_id}", headers=admin).status_code == 404


def test_trash_lists_and_restores_deleted_articles(client: TestClient, admin: dict, editor: dict, article: dict) -> None:
    article_id = article["id"]
    in_trash = lambda: [a["id"] for a in client.get("/api/articles/trash", headers=admin).json()]  # noqa: E731
    assert article_id not in in_trash()
    assert client.delete(f"/api/articles/{article_id}", headers=admin).status_code == 204

    # Only admins see or empty the trash.
    assert client.get("/api/articles/trash", headers=editor).status_code == 403
    assert client.post(f"/api/articles/{article_id}/restore", headers=editor).status_code == 403
    assert article_id in in_trash()

    restored = client.post(f"/api/articles/{article_id}/restore", headers=admin)
    assert restored.status_code == 200
    assert restored.json()["title"] == article["title"]
    assert client.get(f"/api/articles/{article_id}", headers=admin).status_code == 200
    assert article_id not in in_trash()
    # Restoring something that is not in the trash is a 404.
    assert client.post(f"/api/articles/{article_id}/restore", headers=admin).status_code == 404
