"""Every write route is checked for every non-admin role: the backend itself must refuse what a role may not do.

A route a role is *not* refused on (anything but 401/403) must be in that role's allow-list below, so a new
route that forgets its permission dependency fails this test instead of silently opening up.
Requests use placeholder ids and empty bodies: we only care whether the permission check let them through.
"""

import re

from fastapi.testclient import TestClient

from app.main import app

# Personal and read-like actions every signed-in user has.
SHARED = {
    ("POST", "/api/ai/ask"),
    ("POST", "/api/ai/assistant/ask"),
    ("POST", "/api/ai/articles/{article_id}/summarize"),
    ("POST", "/api/articles/{article_id}/comments"),  # also gated by the workspace "viewers can comment" setting
    ("PATCH", "/api/comments/{comment_id}"),  # service allows only the author to edit text
    ("DELETE", "/api/comments/{comment_id}"),  # service allows only the author (or an admin)
    ("POST", "/api/articles/{article_id}/report-outdated"),
    ("POST", "/api/notifications/read-all"),
    ("POST", "/api/notifications/{notification_id}/read"),
    ("POST", "/api/notifications/{notification_id}/unread"),
    ("DELETE", "/api/notifications/{notification_id}"),
    ("PUT", "/api/bookmarks/articles/{article_id}"),
    ("DELETE", "/api/bookmarks/articles/{article_id}"),
    ("PUT", "/api/bookmarks/collections/{collection_id}"),
    ("DELETE", "/api/bookmarks/collections/{collection_id}"),
}

# Editors also write and review knowledge pages (never users, categories, trash or workspace settings).
EDITOR = SHARED | {
    ("POST", "/api/articles"),
    ("PUT", "/api/articles/{article_id}"),
    ("POST", "/api/articles/{article_id}/versions/{version_id}/restore"),
    ("POST", "/api/collections"),
    ("PATCH", "/api/collections/{collection_id}"),
    ("DELETE", "/api/collections/{collection_id}"),
    ("PUT", "/api/collections/{collection_id}/articles/{article_id}"),
    ("POST", "/api/collections/{collection_id}/articles/{article_id}"),
    ("DELETE", "/api/collections/{collection_id}/articles/{article_id}"),
    ("POST", "/api/articles/{article_id}/reviews"),
    ("POST", "/api/reviews/{review_id}/approve"),
    ("POST", "/api/reviews/{review_id}/request-changes"),
    ("POST", "/api/reviews/{review_id}/cancel"),  # the requester withdraws their own request
    ("POST", "/api/ai/suggest-metadata"),
    ("POST", "/api/ai/write"),
    ("POST", "/api/ai/draft"),
    ("POST", "/api/ai/knowledge-gaps"),
    ("POST", "/api/knowledge-health/scan"),
}


def _not_refused(client: TestClient, headers: dict[str, str]) -> set[tuple[str, str]]:
    allowed = set()
    for route, ops in app.openapi()["paths"].items():
        if route.startswith("/api/auth"):
            continue
        for method in (m.upper() for m in ops if m not in ("get", "head")):
            response = client.request(method, re.sub(r"\{[^}]+\}", "999999", route), headers=headers, json={})
            if response.status_code not in (401, 403):
                allowed.add((method, route))
    return allowed


def test_viewer_is_refused_every_editing_and_management_route(client: TestClient, viewer: dict) -> None:
    unexpected = _not_refused(client, viewer) - SHARED
    assert not unexpected, f"viewer reached: {sorted(unexpected)}"


def test_editor_is_refused_admin_routes(client: TestClient, editor: dict) -> None:
    unexpected = _not_refused(client, editor) - EDITOR
    assert not unexpected, f"editor reached admin-only routes: {sorted(unexpected)}"


def test_anonymous_requests_are_refused(client: TestClient) -> None:
    unexpected = _not_refused(client, {})
    assert not unexpected, f"anonymous reached: {sorted(unexpected)}"
