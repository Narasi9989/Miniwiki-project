"""Dashboard statistics: new widgets added for the enterprise dashboard upgrade."""

from fastapi.testclient import TestClient


def test_dashboard_stats_include_new_widgets(client: TestClient, admin: dict) -> None:
    response = client.get("/api/dashboard/stats", headers=admin)
    assert response.status_code == 200, response.text
    data = response.json()

    for field in (
        "total_articles",
        "draft_articles",
        "in_review_articles",
        "published_articles",
        "needs_update_articles",
        "archived_articles",
        "contributors",
        "collections_count",
        "ai_usage_count",
        "knowledge_health_score",
        "stale_articles",
    ):
        assert field in data, f"missing dashboard field: {field}"

    assert 0 <= data["knowledge_health_score"] <= 100
    assert data["contributors"] >= 1
    assert data["collections_count"] >= 0
    assert data["ai_usage_count"] >= 0


def test_article_can_be_set_to_new_lifecycle_statuses(client: TestClient, editor: dict, article: dict) -> None:
    for status in ("IN_REVIEW", "NEEDS_UPDATE"):
        response = client.put(f"/api/articles/{article['id']}", headers=editor, json={"status": status})
        assert response.status_code == 200, response.text
        assert response.json()["status"] == status
