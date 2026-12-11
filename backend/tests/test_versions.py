"""Automatic versioning, version APIs, compare and restore."""

from fastapi.testclient import TestClient


def test_update_creates_versions(client: TestClient, admin: dict, editor: dict, article: dict) -> None:
    article_id = article["id"]

    first = client.put(
        f"/api/articles/{article_id}",
        headers=editor,
        json={"content": "line1\nline2 changed\nline3", "change_summary": "edit 1"},
    )
    assert first.json()["version_count"] == 1

    second = client.put(f"/api/articles/{article_id}", headers=admin, json={"title": "Budget guide", "content": "line1\nline3"})
    assert second.json()["version_count"] == 2

    # A no-op update must not create a version.
    noop = client.put(f"/api/articles/{article_id}", headers=editor, json={"title": "Budget guide"})
    assert noop.json()["version_count"] == 2

    versions = client.get(f"/api/articles/{article_id}/versions", headers=editor).json()
    assert [v["version_no"] for v in versions] == [2, 1]
    assert versions[1]["change_summary"] == "edit 1"
    assert versions[1]["updated_by"]["role"] == "EDITOR"
    assert versions[0]["change_summary"] == "Updated title, content"
    assert versions[0]["updated_by"]["role"] == "ADMIN"

    v1 = client.get(f"/api/articles/{article_id}/versions/{versions[1]['id']}", headers=editor).json()
    assert v1["content_snapshot"] == "line1\nline2"  # previous content is stored
    assert v1["title_snapshot"] == "Budget how-to"


def test_viewer_cannot_see_versions(client: TestClient, viewer: dict, article: dict) -> None:
    assert client.get(f"/api/articles/{article['id']}/versions", headers=viewer).status_code == 403
    assert client.get(f"/api/articles/{article['id']}/compare", headers=viewer, params={"from": 1}).status_code == 403


def test_compare(client: TestClient, editor: dict, admin: dict, article: dict) -> None:
    article_id = article["id"]
    client.put(f"/api/articles/{article_id}", headers=editor, json={"content": "line1\nline2 changed\nline3"})
    client.put(f"/api/articles/{article_id}", headers=admin, json={"title": "New title", "content": "line1\nline3"})

    diff = client.get(f"/api/articles/{article_id}/compare", headers=editor, params={"from": 1, "to": 2}).json()
    assert diff["added"] == 2
    assert diff["removed"] == 1
    assert diff["title_changed"] is False
    assert {line["type"] for line in diff["lines"]} == {"unchanged", "added", "removed"}

    current = client.get(f"/api/articles/{article_id}/compare", headers=editor, params={"from": 1}).json()
    assert current["to_version"]["label"] == "Current"
    assert current["title_changed"] is True

    missing = client.get(f"/api/articles/{article_id}/compare", headers=editor, params={"from": 1, "to": 9})
    assert missing.status_code == 404
    same = client.get(f"/api/articles/{article_id}/compare", headers=editor, params={"from": 1, "to": 1})
    assert same.status_code == 400


def test_restore(client: TestClient, editor: dict, article: dict) -> None:
    article_id = article["id"]
    client.put(f"/api/articles/{article_id}", headers=editor, json={"content": "rewritten"})
    v1 = client.get(f"/api/articles/{article_id}/versions", headers=editor).json()[0]

    restored = client.post(f"/api/articles/{article_id}/versions/{v1['id']}/restore", headers=editor).json()
    assert restored["content"] == "line1\nline2"
    assert restored["version_count"] == 2

    latest = client.get(f"/api/articles/{article_id}/versions", headers=editor).json()[0]
    assert latest["change_summary"] == "Restored content from version 1"


def test_dashboard_and_tags(client: TestClient, viewer: dict) -> None:
    stats = client.get("/api/dashboard/stats", headers=viewer).json()
    assert stats["total_articles"] == (
        stats["draft_articles"]
        + stats["in_review_articles"]
        + stats["published_articles"]
        + stats["needs_update_articles"]
        + stats["archived_articles"]
    )
    assert all(a["status"] == "PUBLISHED" for a in stats["recent_updates"])

    tags = client.get("/api/tags", headers=viewer, params={"limit": 5}).json()
    counts = [t["article_count"] for t in tags]
    assert counts == sorted(counts, reverse=True)
