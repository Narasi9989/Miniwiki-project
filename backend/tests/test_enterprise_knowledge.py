"""Advanced search, related articles, knowledge health, analytics, migrations and the AI assistant."""

import sqlite3
import tempfile
import uuid
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, inspect

from app.ai.provider import get_ai_provider
from app.ai.rate_limit import ai_rate_limiter
from app.database.migrations import run_migrations
from app.main import app
from app.search.engine import SearchIndex, stem, tokenize


# ------------------------------------------------------------------ search engine unit tests
def test_tokenizer_and_stemming() -> None:
    assert stem("deployments") == "deployment"
    assert stem("policies") == "policy"
    assert tokenize("How do I request the VPN?") == ["request", "vpn"]


def test_advanced_search_fulltext(client: TestClient, viewer: dict) -> None:
    data = client.get("/api/search", params={"q": "vpn access"}, headers=viewer).json()
    assert data["mode_used"] == "fulltext"
    assert data["total"] >= 1
    top = data["items"][0]
    assert "vpn" in top["article"]["title"].lower()
    assert "vpn" in top["matched_terms"]
    assert top["snippet"]
    assert all(item["article"]["status"] == "PUBLISHED" for item in data["items"])
    assert {f["value"] for f in data["facets"]["statuses"]} == {"PUBLISHED"}


def test_search_prefix_expansion_and_filters(client: TestClient, viewer: dict, editor: dict) -> None:
    # "deploy" matches "deployment" through prefix expansion.
    data = client.get("/api/search", params={"q": "deploy"}, headers=viewer).json()
    assert any("Deployment" in i["article"]["title"] for i in data["items"])

    tagged = client.get("/api/search", params={"q": "", "tags": ["runbook"]}, headers=viewer).json()
    assert tagged["mode_used"] == "browse" and tagged["total"] >= 1
    assert all("runbook" in i["article"]["tags"] for i in tagged["items"])

    drafts = client.get("/api/search", params={"status": "DRAFT"}, headers=editor).json()
    assert drafts["total"] >= 1
    assert client.get("/api/search", params={"status": "DRAFT"}, headers=viewer).json()["total"] == 0


def test_semantic_mode_falls_back_without_embeddings(client: TestClient, viewer: dict) -> None:
    data = client.get("/api/search", params={"q": "connect remotely to company network vpn", "mode": "semantic"}, headers=viewer).json()
    assert data["mode_used"] == "lexical-similarity"
    assert data["note"]
    assert data["total"] >= 1

    hybrid = client.get("/api/search", params={"q": "incident on-call", "mode": "hybrid"}, headers=viewer).json()
    assert hybrid["mode_used"].startswith("hybrid")


def test_search_logging_and_suggestions(client: TestClient, viewer: dict) -> None:
    term = f"zqx{uuid.uuid4().hex[:6]}"
    client.get("/api/search", params={"q": term}, headers=viewer)
    gaps = client.get("/api/analytics/knowledge-gaps", headers=client.headers | _editor_headers(client)).json()
    assert any(g["query"] == term for g in gaps["failed_searches"])
    assert client.get("/api/search/suggestions", params={"q": "vp"}, headers=viewer).status_code == 200


def _editor_headers(client: TestClient) -> dict:
    token = client.post(
        "/api/auth/login", json={"email": "sonal.editor@miniwiki.com", "password": "Editor@123"}
    ).json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


def test_related_articles(client: TestClient, viewer: dict) -> None:
    vpn = client.get("/api/search", params={"q": "Requesting VPN Access"}, headers=viewer).json()["items"][0]["article"]
    related = client.get(f"/api/articles/{vpn['id']}/related", headers=viewer).json()
    assert related, "expected related articles"
    assert all(r["article"]["id"] != vpn["id"] for r in related)
    assert related[0]["reason"]


def test_duplicate_detection_unit() -> None:
    class _A:  # minimal Article stand-in
        def __init__(self, i: int, title: str, content: str) -> None:
            self.id, self.title, self.content = i, title, content
            self.tag_names, self.category, self.category_id, self.created_by = ["x"], None, None, 1
            from datetime import datetime

            self.status, self.created_at, self.updated_at = "PUBLISHED", datetime(2026, 1, 1), datetime(2026, 1, 1)

    body = "Rotate the database credentials every ninety days using the vault command line tool and audit."
    index = SearchIndex(
        [
            SearchIndex.build_doc(_A(1, "Credential rotation", body)),
            SearchIndex.build_doc(_A(2, "Rotating credentials", body + " Done.")),
            SearchIndex.build_doc(_A(3, "Lunch menu", "Pizza on fridays and salad bar")),
        ]
    )
    pairs = index.duplicate_pairs(0.8)
    assert [(a, b) for a, b, _ in pairs] == [(1, 2)]


# ------------------------------------------------------------------ knowledge health
def test_health_report_finds_seeded_issues(client: TestClient, admin: dict, viewer: dict) -> None:
    assert client.get("/api/knowledge-health/report", headers=viewer).status_code == 403

    report = client.get("/api/knowledge-health/report?live=true", headers=admin).json()
    totals = report["totals"]
    assert 0 <= report["score"] <= 100 and report["grade"]
    assert totals["stale"] >= 2  # seeded 120/160-day-old articles
    assert totals["broken_links"] >= 1  # link to /articles/99999
    assert any(b["target"] == "/articles/99999" and b["reason"] == "missing" for b in report["broken_links"])
    assert totals["duplicate_pairs"] >= 1  # copied VPN guide
    assert totals["missing_tags"] >= 1
    assert report["categories"] and report["recommendations"]

    before = len(client.get("/api/knowledge-health/history", headers=admin).json())
    scan = client.post("/api/knowledge-health/scan", headers=admin)
    assert scan.status_code == 200 and scan.json()["id"]
    assert len(client.get("/api/knowledge-health/history", headers=admin).json()) == before + 1


# ------------------------------------------------------------------ analytics
def test_analytics_overview(client: TestClient, admin: dict, viewer: dict) -> None:
    assert client.get("/api/analytics/overview", headers=viewer).status_code == 403
    data = client.get("/api/analytics/overview?days=30", headers=admin).json()
    assert data["totals"]["views"] > 0 and data["totals"]["searches"] > 0
    assert data["most_viewed"][0]["views"] >= data["most_viewed"][-1]["views"]
    assert any(t["query"] == "vpn" for t in data["top_searches"])
    assert data["top_contributors"]
    assert len(data["growth"]) == 12 and data["growth"][-1]["total"] >= data["growth"][0]["total"]
    assert len(data["daily"]) == 30
    assert sum(c["total"] for c in data["categories"]) == sum(data["status_breakdown"].values())

    gaps = client.get("/api/analytics/knowledge-gaps", headers=admin).json()
    assert any(g["query"] == "expense report" for g in gaps["failed_searches"])
    assert gaps["unanswered_questions"]


# ------------------------------------------------------------------ migrations
def test_migrations_upgrade_old_database() -> None:
    path = Path(tempfile.mkdtemp()) / "old.db"
    con = sqlite3.connect(path)
    con.executescript(
        """
        CREATE TABLE users (id INTEGER PRIMARY KEY, name VARCHAR, email VARCHAR, password_hash VARCHAR,
                            role VARCHAR, created_at DATETIME);
        CREATE TABLE articles (id INTEGER PRIMARY KEY, title VARCHAR, content TEXT, status VARCHAR,
                               category_id INTEGER, created_by INTEGER, created_at DATETIME,
                               updated_at DATETIME, is_deleted BOOLEAN);
        CREATE TABLE collections (id INTEGER PRIMARY KEY, name VARCHAR, description TEXT, created_by INTEGER,
                                  created_at DATETIME, updated_at DATETIME);
        INSERT INTO collections (id, name, created_by) VALUES (1, 'Old', 1);
        """
    )
    con.close()
    engine = create_engine(f"sqlite:///{path.as_posix()}")
    assert run_migrations(engine) == ["0001", "0002", "0003"]
    assert run_migrations(engine) == []  # recorded, never re-applied
    inspector = inspect(engine)
    assert "last_edited_by" in {c["name"] for c in inspector.get_columns("articles")}
    assert {"kind", "icon", "color"} <= {c["name"] for c in inspector.get_columns("collections")}
    with engine.connect() as conn:
        assert conn.exec_driver_sql("SELECT kind FROM collections").scalar() == "CUSTOM"
    engine.dispose()


# ------------------------------------------------------------------ AI assistant (fake provider)
class FakeProvider:
    def __init__(self) -> None:
        self.calls: list[dict[str, Any]] = []
        self.responses: dict[str, dict[str, Any]] = {}

    def generate(self, *, system: str, prompt: str, output: type, effort: str = "medium", max_tokens: int = 4000):
        self.calls.append({"system": system, "prompt": prompt, "output": output.__name__})
        return output.model_validate(self.responses[output.__name__])


@pytest.fixture
def fake_ai() -> Iterator[FakeProvider]:
    ai_rate_limiter.reset()
    fake = FakeProvider()
    app.dependency_overrides[get_ai_provider] = lambda: fake
    yield fake
    app.dependency_overrides.pop(get_ai_provider, None)
    ai_rate_limiter.reset()


def test_assistant_endpoints_disabled(client: TestClient, editor: dict) -> None:
    assert client.post("/api/ai/assistant/ask", headers=editor, json={"question": "vpn?"}).status_code == 503
    assert client.post("/api/ai/draft", headers=editor, json={"topic": "Rotating keys"}).status_code == 503


def test_assistant_ask_explains_and_suggests(client: TestClient, viewer: dict, fake_ai: FakeProvider) -> None:
    vpn = client.get("/api/search", params={"q": "Requesting VPN Access"}, headers=viewer).json()["items"][0]["article"]
    fake_ai.responses["ExplainedAnswerOutput"] = {
        "answered": True,
        "answer": "Open the IT portal and request VPN access.",
        "source_ids": [vpn["id"]],
        "explanation": "The VPN article lists these steps.",
    }
    data = client.post(
        "/api/ai/assistant/ask", headers=viewer, json={"question": "How do I request VPN access?"}
    ).json()
    assert data["answered"] is True
    assert data["explanation"] == "The VPN article lists these steps."
    assert data["sources"][0]["id"] == vpn["id"]
    assert data["retrieved"]
    assert all(r["id"] != vpn["id"] for r in data["related"])
    assert "explanation" in fake_ai.calls[-1]["system"]


def test_assistant_summarize_draft_and_gaps(client: TestClient, editor: dict, viewer: dict, fake_ai: FakeProvider) -> None:
    vpn = client.get("/api/search", params={"q": "Requesting VPN Access"}, headers=viewer).json()["items"][0]["article"]
    fake_ai.responses["ArticleSummaryOutput"] = {"summary": "How to get VPN.", "key_points": ["Use the portal", " "]}
    summary = client.post(f"/api/ai/articles/{vpn['id']}/summarize", headers=viewer).json()
    assert summary == {"article_id": vpn["id"], "summary": "How to get VPN.", "key_points": ["Use the portal"]}

    fake_ai.responses["DraftOutput"] = {"title": "Runbook: Rotate keys", "content": "## Overview\n...", "tags": ["Keys"]}
    draft = client.post(
        "/api/ai/draft", headers=editor, json={"topic": "Rotating API keys", "template_key": "runbook"}
    ).json()
    assert draft["title"] == "Runbook: Rotate keys"
    assert draft["tags"][:2] == ["keys", "runbook"] and draft["template_key"] == "runbook"
    assert "## Rollback" in fake_ai.calls[-1]["prompt"]  # template structure was supplied
    assert client.post("/api/ai/draft", headers=viewer, json={"topic": "x y z"}).status_code == 403
    assert client.post("/api/ai/draft", headers=editor, json={"topic": "abc", "template_key": "nope"}).status_code == 400

    fake_ai.responses["GapSuggestionsOutput"] = {
        "suggestions": [
            {"title": "Submitting expense reports", "reason": "Searched 4x", "outline": ["Steps"], "category": "hr & people"}
        ]
    }
    gaps = client.post("/api/ai/knowledge-gaps", headers=editor).json()
    assert gaps["suggestions"][0]["category"]["name"] == "HR & People"
    assert "expense report" in fake_ai.calls[-1]["prompt"]
