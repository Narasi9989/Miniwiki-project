"""Live updates (WebSocket /api/live), edit-conflict protection and the Ollama connection check."""

import httpx
import pytest
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

from app.ai import diagnostics
from app.core.config import settings


def _token(headers: dict[str, str]) -> str:
    return headers["Authorization"].removeprefix("Bearer ")


def _connect(client: TestClient, headers: dict[str, str]):
    ws = client.websocket_connect("/api/live")
    session = ws.__enter__()
    session.send_json({"type": "auth", "token": _token(headers)})
    ready = session.receive_json()
    assert ready["type"] == "ready", ready
    return ws, session


def _receive_until(session, kind: str, limit: int = 10) -> dict:
    for _ in range(limit):
        message = session.receive_json()
        if message["type"] == kind:
            return message
    raise AssertionError(f"no {kind} message received")


# ---------------------------------------------------------------------- websocket
def test_live_rejects_missing_or_bad_token(client: TestClient) -> None:
    with client.websocket_connect("/api/live") as ws:
        ws.send_json({"type": "auth", "token": "not-a-token"})
        assert ws.receive_json()["code"] == "auth"
        with pytest.raises(WebSocketDisconnect) as closed:
            ws.receive_json()
        assert closed.value.code == 4401


def test_presence_and_update_event(client: TestClient, editor: dict, admin: dict, article: dict) -> None:
    ws_a, reader = _connect(client, admin)
    ws_b, writer = _connect(client, editor)
    try:
        reader.send_json({"type": "watch", "article_id": article["id"], "mode": "viewing"})
        watching = _receive_until(reader, "watching")
        assert watching["version_count"] == article["version_count"]
        _receive_until(reader, "presence")

        writer.send_json({"type": "watch", "article_id": article["id"], "mode": "editing"})
        _receive_until(writer, "watching")
        presence = _receive_until(reader, "presence")
        modes = {p["name"]: p["mode"] for p in presence["users"]}
        assert "editing" in modes.values() and "viewing" in modes.values()

        saved = client.put(
            f"/api/articles/{article['id']}",
            headers=editor,
            json={"content": "line1\nline2\nline3", "base_version_count": article["version_count"]},
        )
        assert saved.status_code == 200, saved.text
        event = _receive_until(reader, "article.updated")
        assert event["article_id"] == article["id"]
        assert event["version_count"] == saved.json()["version_count"]
        assert event["by"]["name"]
        assert "content" in event["changed"]

        # The writer leaving is broadcast to the reader.
        writer.send_json({"type": "unwatch"})
        presence = _receive_until(reader, "presence")
        assert all(p["mode"] == "viewing" for p in presence["users"])
    finally:
        ws_a.__exit__(None, None, None)
        ws_b.__exit__(None, None, None)


def test_viewer_cannot_watch_draft(client: TestClient, editor: dict, viewer: dict, category: dict) -> None:
    draft = client.post(
        "/api/articles",
        headers=editor,
        json={"title": "Secret draft", "content": "x", "category_id": category["id"], "status": "DRAFT"},
    ).json()
    ws, session = _connect(client, viewer)
    try:
        session.send_json({"type": "watch", "article_id": draft["id"], "mode": "viewing"})
        message = session.receive_json()
        assert message == {"type": "error", "code": "not_found", "message": "This page is not available."}
        session.send_json({"type": "ping"})
        assert session.receive_json() == {"type": "pong"}
    finally:
        ws.__exit__(None, None, None)


def test_viewer_is_not_told_details_when_page_is_unpublished(
    client: TestClient, editor: dict, admin: dict, viewer: dict, article: dict
) -> None:
    ws, session = _connect(client, viewer)
    try:
        session.send_json({"type": "watch", "article_id": article["id"], "mode": "viewing"})
        _receive_until(session, "watching")
        moved = client.put(f"/api/articles/{article['id']}", headers=admin, json={"status": "NEEDS_UPDATE"})
        assert moved.status_code == 200, moved.text
        assert _receive_until(session, "article.unavailable") == {
            "type": "article.unavailable",
            "article_id": article["id"],
        }
    finally:
        ws.__exit__(None, None, None)


def test_delete_event(client: TestClient, admin: dict, article: dict) -> None:
    ws, session = _connect(client, admin)
    try:
        session.send_json({"type": "watch", "article_id": article["id"], "mode": "viewing"})
        _receive_until(session, "watching")
        assert client.delete(f"/api/articles/{article['id']}", headers=admin).status_code == 204
        assert _receive_until(session, "article.deleted")["article_id"] == article["id"]
    finally:
        ws.__exit__(None, None, None)


# ---------------------------------------------------------------------- edit conflicts
def test_stale_save_is_refused_with_details(client: TestClient, editor: dict, admin: dict, article: dict) -> None:
    base = article["version_count"]
    first = client.put(
        f"/api/articles/{article['id']}", headers=admin, json={"content": "admin edit", "base_version_count": base}
    )
    assert first.status_code == 200, first.text

    stale = client.put(
        f"/api/articles/{article['id']}", headers=editor, json={"content": "editor edit", "base_version_count": base}
    )
    assert stale.status_code == 409, stale.text
    body = stale.json()
    assert body["error"] == "CONFLICT"
    assert body["details"]["reason"] == "edit_conflict"
    assert body["details"]["current_version_count"] == first.json()["version_count"]
    assert body["details"]["last_editor"]["name"]
    # Nothing was overwritten.
    assert client.get(f"/api/articles/{article['id']}", headers=editor).json()["content"] == "admin edit"

    # Saving against the latest version (the "overwrite" choice) succeeds.
    retry = client.put(
        f"/api/articles/{article['id']}",
        headers=editor,
        json={"content": "editor edit", "base_version_count": body["details"]["current_version_count"]},
    )
    assert retry.status_code == 200
    assert retry.json()["content"] == "editor edit"


def test_save_without_base_version_still_works(client: TestClient, editor: dict, article: dict) -> None:
    response = client.put(f"/api/articles/{article['id']}", headers=editor, json={"content": "no base"})
    assert response.status_code == 200


# ---------------------------------------------------------------------- Ollama check
def _tags(*names: str):
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.path == "/api/tags"
        return httpx.Response(200, json={"models": [{"name": n} for n in names]})

    return httpx.MockTransport(handler)


@pytest.fixture
def ollama_settings(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(settings, "AI_PROVIDER", "ollama")
    monkeypatch.setattr(settings, "AI_ENABLED", True)
    monkeypatch.setattr(settings, "OLLAMA_MODEL", "qwen2.5:7b")
    monkeypatch.setattr(settings, "OLLAMA_EMBED_MODEL", "nomic-embed-text")


def test_ollama_check_ok(ollama_settings: None) -> None:
    result = diagnostics.check_ai_connection(_tags("qwen2.5:7b", "nomic-embed-text:latest"))
    assert result["reachable"] and result["model_installed"] and result["embed_model_installed"]
    assert result["ok"] is True
    assert "Connected" in result["message"]


def test_ollama_check_model_missing(ollama_settings: None) -> None:
    result = diagnostics.check_ai_connection(_tags("llama3.2:latest"))
    assert result["reachable"] is True and result["model_installed"] is False and result["ok"] is False
    assert "ollama pull qwen2.5:7b" in result["message"]


def test_ollama_check_unreachable(ollama_settings: None) -> None:
    def refuse(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("refused", request=request)

    result = diagnostics.check_ai_connection(httpx.MockTransport(refuse))
    assert result["reachable"] is False and result["ok"] is False
    assert "Cannot reach Ollama" in result["message"]


def test_diagnostics_endpoint_is_admin_only(client: TestClient, admin: dict, editor: dict) -> None:
    assert client.get("/api/ai/diagnostics", headers=editor).status_code == 403
    response = client.get("/api/ai/diagnostics", headers=admin)
    assert response.status_code == 200
    assert {"provider", "reachable", "model_installed", "message"} <= response.json().keys()


# ---------------------------------------------------------------------- workspace-wide changes
def test_collection_changes_reach_every_connected_user(client: TestClient, admin: dict, viewer: dict) -> None:
    import uuid

    ws, session = _connect(client, viewer)  # watching no article at all
    try:
        created = client.post("/api/collections", headers=admin, json={"name": f"Live {uuid.uuid4().hex[:6]}"})
        assert created.status_code == 201, created.text
        message = _receive_until(session, "workspace.changed")
        assert message["scope"] == "collections"
        assert message["id"] == created.json()["id"]
        assert message["action"] == "created"
        assert message["by"]["name"]
    finally:
        ws.__exit__(None, None, None)


def test_new_drafts_are_announced_to_contributors_only(client: TestClient, admin: dict, editor: dict, viewer: dict) -> None:
    ws_e, editor_session = _connect(client, editor)
    ws_v, viewer_session = _connect(client, viewer)
    try:
        draft = client.post(
            "/api/articles", headers=admin, json={"title": "Live draft notice", "content": "Body text here.", "status": "DRAFT"}
        )
        assert draft.status_code == 201, draft.text
        message = _receive_until(editor_session, "workspace.changed")
        assert (message["scope"], message["id"], message["action"]) == ("articles", draft.json()["id"], "created")
        # The viewer hears nothing about the draft: the next message it gets is the reply to its own ping.
        viewer_session.send_json({"type": "ping"})
        assert viewer_session.receive_json() == {"type": "pong"}
    finally:
        ws_e.__exit__(None, None, None)
        ws_v.__exit__(None, None, None)
