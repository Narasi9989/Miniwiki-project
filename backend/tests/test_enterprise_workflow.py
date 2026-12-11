"""Article lifecycle & approval workflow, comments/mentions, notifications, bookmarks, activity, admin."""

import uuid
from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient


def _me(client: TestClient, headers: dict) -> dict:
    return client.get("/api/auth/me", headers=headers).json()


def _new_article(client: TestClient, headers: dict, status: str = "DRAFT", **extra) -> dict:
    body = {
        "title": f"Workflow {uuid.uuid4().hex[:8]}",
        "content": "## Steps\n1. Do the thing",
        "status": status,
        "tags": ["workflow"],
        **extra,
    }
    response = client.post("/api/articles", headers=headers, json=body)
    assert response.status_code == 201, response.text
    return response.json()


def _notifications(client: TestClient, headers: dict) -> list[dict]:
    return client.get("/api/notifications?size=100", headers=headers).json()["items"]


@pytest.fixture
def strict_workspace(client: TestClient, admin: dict) -> Iterator[None]:
    response = client.put("/api/admin/settings", headers=admin, json={"require_review_to_publish": True})
    assert response.status_code == 200, response.text
    yield
    client.put("/api/admin/settings", headers=admin, json={"require_review_to_publish": False})


# ------------------------------------------------------------------ reviews
def test_review_request_approve_publishes(client: TestClient, editor: dict, admin: dict) -> None:
    article = _new_article(client, editor)
    admin_user = _me(client, admin)

    created = client.post(
        f"/api/articles/{article['id']}/reviews",
        headers=editor,
        json={"reviewer_ids": [admin_user["id"]], "message": "Please check"},
    )
    assert created.status_code == 201, created.text
    [review] = created.json()
    assert review["status"] == "PENDING"
    assert client.get(f"/api/articles/{article['id']}", headers=editor).json()["status"] == "IN_REVIEW"

    queue = client.get("/api/reviews?scope=assigned&status=PENDING", headers=admin).json()
    assert any(r["id"] == review["id"] for r in queue["items"])
    assert any(
        n["type"] == "REVIEW_REQUESTED" and n["article_id"] == article["id"] for n in _notifications(client, admin)
    )

    approved = client.post(f"/api/reviews/{review['id']}/approve", headers=admin, json={"note": "LGTM"})
    assert approved.status_code == 200, approved.text
    assert approved.json()["status"] == "APPROVED"
    assert client.get(f"/api/articles/{article['id']}", headers=editor).json()["status"] == "PUBLISHED"
    assert any(n["type"] == "REVIEW_APPROVED" for n in _notifications(client, editor))

    history = client.get(f"/api/articles/{article['id']}/reviews", headers=editor).json()
    assert [h["status"] for h in history] == ["APPROVED"]
    # Deciding twice is a conflict
    assert client.post(f"/api/reviews/{review['id']}/approve", headers=admin, json={}).status_code == 409


def test_request_changes_returns_to_draft(client: TestClient, editor: dict, admin: dict) -> None:
    article = _new_article(client, editor)
    admin_id = _me(client, admin)["id"]
    [review] = client.post(
        f"/api/articles/{article['id']}/reviews", headers=editor, json={"reviewer_ids": [admin_id]}
    ).json()

    assert client.post(f"/api/reviews/{review['id']}/request-changes", headers=admin, json={}).status_code == 400
    response = client.post(
        f"/api/reviews/{review['id']}/request-changes", headers=admin, json={"note": "Add rollback steps"}
    )
    assert response.status_code == 200
    assert response.json()["decision_note"] == "Add rollback steps"
    assert client.get(f"/api/articles/{article['id']}", headers=editor).json()["status"] == "DRAFT"


def test_review_permissions(client: TestClient, editor: dict, admin: dict, viewer: dict) -> None:
    article = _new_article(client, editor)
    editor_id, viewer_id, admin_id = _me(client, editor)["id"], _me(client, viewer)["id"], _me(client, admin)["id"]
    url = f"/api/articles/{article['id']}/reviews"

    assert client.post(url, headers=viewer, json={"reviewer_ids": [admin_id]}).status_code == 403
    assert client.post(url, headers=editor, json={"reviewer_ids": [viewer_id]}).status_code == 400  # viewer reviewer
    assert client.post(url, headers=editor, json={"reviewer_ids": [editor_id]}).status_code == 400  # self review

    [review] = client.post(url, headers=editor, json={"reviewer_ids": [admin_id]}).json()
    assert client.post(url, headers=editor, json={"reviewer_ids": [admin_id]}).status_code == 409  # duplicate
    # The requester (not the assigned reviewer) cannot approve their own request.
    assert client.post(f"/api/reviews/{review['id']}/approve", headers=editor, json={}).status_code == 403

    cancelled = client.post(f"/api/reviews/{review['id']}/cancel", headers=editor)
    assert cancelled.status_code == 200 and cancelled.json()["status"] == "CANCELLED"
    assert client.get(f"/api/articles/{article['id']}", headers=editor).json()["status"] == "DRAFT"


def test_require_review_to_publish(client: TestClient, editor: dict, admin: dict, strict_workspace: None) -> None:
    blocked = client.post(
        "/api/articles", headers=editor, json={"title": "Direct publish", "content": "x", "status": "PUBLISHED"}
    )
    assert blocked.status_code == 403

    article = _new_article(client, editor)
    assert (
        client.put(f"/api/articles/{article['id']}", headers=editor, json={"status": "PUBLISHED"}).status_code == 403
    )
    # Admins can still publish directly, and an approved review publishes for editors.
    admin_id = _me(client, admin)["id"]
    [review] = client.post(
        f"/api/articles/{article['id']}/reviews", headers=editor, json={"reviewer_ids": [admin_id]}
    ).json()
    client.post(f"/api/reviews/{review['id']}/approve", headers=admin, json={})
    assert client.get(f"/api/articles/{article['id']}", headers=editor).json()["status"] == "PUBLISHED"


# ------------------------------------------------------------------ comments, mentions, notifications
def test_comments_mentions_and_notifications(client: TestClient, editor: dict, admin: dict, viewer: dict) -> None:
    article = _new_article(client, editor, status="PUBLISHED")
    url = f"/api/articles/{article['id']}/comments"

    directory = client.get("/api/directory/users", headers=viewer).json()
    handles = {u["handle"] for u in directory}
    assert "narasimha.admin" in handles and "sonal.editor" in handles

    created = client.post(url, headers=viewer, json={"body": "Is this current? @narasimha.admin"})
    assert created.status_code == 201, created.text
    comment = created.json()
    assert [m["name"] for m in comment["mentions"]] == ["Narasimha Choppa"]

    reply = client.post(url, headers=editor, json={"body": "Yes, updated last week.", "parent_id": comment["id"]})
    assert reply.status_code == 201

    threads = client.get(url, headers=viewer).json()
    assert len(threads) == 1 and len(threads[0]["replies"]) == 1

    admin_notes = _notifications(client, admin)
    mention = next(n for n in admin_notes if n["type"] == "MENTION" and n["article_id"] == article["id"])
    assert mention["is_read"] is False
    # The author was told about the new comment; the commenter about the reply.
    assert any(n["type"] == "COMMENT" and n["article_id"] == article["id"] for n in _notifications(client, editor))
    assert any(n["type"] == "COMMENT" and n["article_id"] == article["id"] for n in _notifications(client, viewer))

    before = client.get("/api/notifications/unread-count", headers=admin).json()["unread_count"]
    assert client.post(f"/api/notifications/{mention['id']}/read", headers=admin).json()["is_read"] is True
    assert client.get("/api/notifications/unread-count", headers=admin).json()["unread_count"] == before - 1
    client.post("/api/notifications/read-all", headers=admin)
    assert client.get("/api/notifications/unread-count", headers=admin).json()["unread_count"] == 0
    # Notifications are private
    assert client.post(f"/api/notifications/{mention['id']}/read", headers=viewer).status_code == 404

    # Only the author (or an admin) may edit/delete
    assert client.patch(f"/api/comments/{comment['id']}", headers=editor, json={"body": "hijack"}).status_code == 403
    assert client.delete(f"/api/comments/{comment['id']}", headers=editor).status_code == 403
    assert client.delete(f"/api/comments/{comment['id']}", headers=viewer).status_code == 204


def test_viewer_cannot_comment_on_drafts(client: TestClient, editor: dict, viewer: dict) -> None:
    draft = _new_article(client, editor)
    url = f"/api/articles/{draft['id']}/comments"
    assert client.get(url, headers=viewer).status_code == 404
    assert client.post(url, headers=viewer, json={"body": "hello"}).status_code == 404


def test_update_notifies_bookmarkers(client: TestClient, editor: dict, admin: dict, viewer: dict) -> None:
    article = _new_article(client, editor, status="PUBLISHED")
    assert client.put(f"/api/bookmarks/articles/{article['id']}", headers=viewer).status_code == 204
    client.put(f"/api/articles/{article['id']}", headers=admin, json={"content": "Rewritten steps"})
    notes = _notifications(client, viewer)
    assert any(n["type"] == "ARTICLE_UPDATED" and n["article_id"] == article["id"] for n in notes)
    # Last-modified metadata
    detail = client.get(f"/api/articles/{article['id']}", headers=viewer).json()
    assert detail["last_editor"]["name"] == "Narasimha Choppa"


# ------------------------------------------------------------------ bookmarks & recent views
def test_bookmarks_favorites_recent(client: TestClient, editor: dict, viewer: dict) -> None:
    article = _new_article(client, editor, status="PUBLISHED")
    collection = client.post(
        "/api/collections", headers=editor, json={"name": f"Fav {uuid.uuid4().hex[:6]}", "kind": "RUNBOOK"}
    ).json()
    assert collection["kind"] == "RUNBOOK"

    assert client.put(f"/api/bookmarks/articles/{article['id']}", headers=viewer).status_code == 204
    assert client.put(f"/api/bookmarks/articles/{article['id']}", headers=viewer).status_code == 204  # idempotent
    assert client.put(f"/api/bookmarks/collections/{collection['id']}", headers=viewer).status_code == 204
    client.get(f"/api/articles/{article['id']}", headers=viewer)  # records a view

    ids = client.get("/api/bookmarks/ids", headers=viewer).json()
    assert article["id"] in ids["article_ids"] and collection["id"] in ids["collection_ids"]
    overview = client.get("/api/bookmarks", headers=viewer).json()
    assert any(s["article"]["id"] == article["id"] for s in overview["articles"])
    assert any(c["id"] == collection["id"] for c in overview["collections"])
    assert overview["recent"][0]["article"]["id"] == article["id"]

    client.delete(f"/api/bookmarks/articles/{article['id']}", headers=viewer)
    assert article["id"] not in client.get("/api/bookmarks/ids", headers=viewer).json()["article_ids"]

    # Drafts cannot be bookmarked by viewers
    draft = _new_article(client, editor)
    assert client.put(f"/api/bookmarks/articles/{draft['id']}", headers=viewer).status_code == 404


def test_report_outdated(client: TestClient, editor: dict, viewer: dict) -> None:
    article = _new_article(client, editor, status="PUBLISHED")
    response = client.post(
        f"/api/articles/{article['id']}/report-outdated", headers=viewer, json={"reason": "The portal URL changed"}
    )
    assert response.status_code == 200
    assert any(
        n["type"] == "OUTDATED_REPORT" and n["article_id"] == article["id"] for n in _notifications(client, editor)
    )


# ------------------------------------------------------------------ activity
def test_activity_feed_respects_visibility(client: TestClient, editor: dict, viewer: dict) -> None:
    draft = _new_article(client, editor)
    published = _new_article(client, editor, status="PUBLISHED")

    editor_feed = client.get("/api/activity?size=100", headers=editor).json()["items"]
    assert any(e["article_id"] == draft["id"] and e["action"] == "article.created" for e in editor_feed)

    viewer_feed = client.get("/api/activity?size=100", headers=viewer).json()["items"]
    assert not any(e["article_id"] == draft["id"] for e in viewer_feed)
    assert any(e["article_id"] == published["id"] for e in viewer_feed)

    timeline = client.get(f"/api/articles/{published['id']}/activity", headers=viewer).json()
    assert timeline["items"][0]["article_title"] == published["title"]
    assert client.get(f"/api/articles/{draft['id']}/activity", headers=viewer).status_code == 404


# ------------------------------------------------------------------ admin
def test_admin_settings_permissions_overview(client: TestClient, admin: dict, editor: dict) -> None:
    assert client.get("/api/admin/settings", headers=editor).status_code == 403
    assert client.put("/api/admin/settings", headers=editor, json={"stale_after_days": 30}).status_code == 403
    assert client.put("/api/admin/settings", headers=admin, json={"stale_after_days": 1}).status_code == 422

    updated = client.put("/api/admin/settings", headers=admin, json={"workspace_name": "Acme Knowledge"})
    assert updated.status_code == 200 and updated.json()["workspace_name"] == "Acme Knowledge"
    assert client.get("/api/workspace", headers=editor).json()["workspace_name"] == "Acme Knowledge"
    client.put("/api/admin/settings", headers=admin, json={"workspace_name": "Mini Wiki"})

    matrix = client.get("/api/admin/permissions", headers=admin).json()
    assert {r["role"] for r in matrix["roles"]} == {"ADMIN", "EDITOR", "VIEWER"}
    publish = next(p for p in matrix["permissions"] if p["key"] == "publish_direct")
    assert publish["configurable"] is True and "EDITOR" in publish["roles"]

    overview = client.get("/api/admin/overview", headers=admin).json()
    assert overview["users_total"] >= 4 and overview["schema_version"] == "0003"
    assert overview["ai_enabled"] is False


def test_templates(client: TestClient, viewer: dict) -> None:
    templates = client.get("/api/templates", headers=viewer).json()
    assert {t["key"] for t in templates} == {"runbook", "sop", "troubleshooting", "onboarding", "architecture"}
    runbook = client.get("/api/templates/runbook", headers=viewer).json()
    assert "## Rollback" in runbook["content"]
    assert client.get("/api/templates/nope", headers=viewer).status_code == 404


def test_default_collections_and_dashboard(client: TestClient, viewer: dict, admin: dict) -> None:
    collections = {c["name"]: c for c in client.get("/api/collections", headers=viewer).json()}
    for name, kind in (
        ("Engineering Playbooks", "PLAYBOOK"),
        ("Onboarding Hub", "ONBOARDING"),
        ("Policies", "POLICY"),
        ("Runbooks", "RUNBOOK"),
    ):
        assert collections[name]["kind"] == kind
        assert collections[name]["article_count"] > 0

    stats = client.get("/api/dashboard/stats", headers=admin).json()
    assert len(stats["weekly_activity"]) == 8
    assert stats["health_grade"] in {"A", "B", "C", "D", "F"}
    assert stats["my_pending_reviews"] >= 1  # seeded review waiting for the admin
