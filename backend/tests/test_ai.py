"""AI features: disabled behaviour, authorization, rate limiting and the main flows.

A fake provider replaces the Anthropic client, so these tests never call the real API.
"""

import uuid
from collections.abc import Iterator
from typing import Any

import pytest
from fastapi.testclient import TestClient

from app.ai.provider import get_ai_provider
from app.ai.rate_limit import ai_rate_limiter
from app.core.config import settings
from app.core.exceptions import AIServiceException
from app.main import app
from app.services.ai_service import NO_MATCH_ANSWER, extract_search_terms


class FakeProvider:
    def __init__(self) -> None:
        self.calls: list[dict[str, Any]] = []
        self.responses: dict[str, dict[str, Any]] = {
            "ChangeSummaryOutput": {"summary": "Clarified the second step."},
            "MetadataOutput": {"tags": [], "category": None, "reason": "n/a"},
            "AnswerOutput": {"answered": False, "answer": "Not covered.", "source_ids": []},
            "WritingOutput": {"text": "Rewritten text."},
        }
        self.error: Exception | None = None

    def generate(self, *, system: str, prompt: str, output: type, effort: str = "medium", max_tokens: int = 4000):
        self.calls.append({"system": system, "prompt": prompt, "output": output.__name__, "effort": effort})
        if self.error is not None:
            raise self.error
        return output.model_validate(self.responses[output.__name__])

    def calls_for(self, output_name: str) -> list[dict[str, Any]]:
        return [call for call in self.calls if call["output"] == output_name]


@pytest.fixture(autouse=True)
def _reset_rate_limiter() -> Iterator[None]:
    ai_rate_limiter.reset()
    yield
    ai_rate_limiter.reset()


@pytest.fixture
def fake_ai() -> Iterator[FakeProvider]:
    fake = FakeProvider()
    app.dependency_overrides[get_ai_provider] = lambda: fake
    yield fake
    app.dependency_overrides.pop(get_ai_provider, None)


def _versions(client: TestClient, headers: dict, article_id: int) -> list[dict]:
    return client.get(f"/api/articles/{article_id}/versions", headers=headers).json()


# ------------------------------------------------------------------ disabled AI
def test_ai_disabled_by_default(client: TestClient, editor: dict, viewer: dict) -> None:
    assert settings.ai_available is False  # no AI_ENABLED / key in the test environment
    assert client.get("/api/ai/status", headers=viewer).json() == {"enabled": False}

    for path, body in [
        ("/api/ai/suggest-metadata", {"title": "x", "content": "y"}),
        ("/api/ai/ask", {"question": "How do I request VPN access?"}),
        ("/api/ai/write", {"action": "improve", "text": "hello"}),
    ]:
        response = client.post(path, headers=editor, json=body)
        assert response.status_code == 503, path
        assert response.json()["error"] == "AI_DISABLED"


def test_enabled_without_key_stays_disabled(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(settings, "AI_ENABLED", True)
    assert settings.ai_available is False
    assert get_ai_provider() is None


def test_article_save_unchanged_when_ai_disabled(client: TestClient, editor: dict, article: dict) -> None:
    response = client.put(f"/api/articles/{article['id']}", headers=editor, json={"content": "new body"})
    assert response.status_code == 200
    assert _versions(client, editor, article["id"])[0]["change_summary"] == "Updated content"


# ------------------------------------------------------------------ authorization
def test_status_requires_login(client: TestClient) -> None:
    assert client.get("/api/ai/status").status_code == 401
    assert client.post("/api/ai/ask", json={"question": "anything?"}).status_code == 401


def test_viewer_cannot_use_editor_tools(client: TestClient, viewer: dict, fake_ai: FakeProvider) -> None:
    assert client.get("/api/ai/status", headers=viewer).json() == {"enabled": True}
    suggest = client.post("/api/ai/suggest-metadata", headers=viewer, json={"title": "t", "content": "c"})
    write = client.post("/api/ai/write", headers=viewer, json={"action": "summarize", "text": "c"})
    assert suggest.status_code == 403
    assert write.status_code == 403
    assert fake_ai.calls == []


def test_role_check_happens_before_rate_limit(
    client: TestClient, viewer: dict, monkeypatch: pytest.MonkeyPatch, fake_ai: FakeProvider
) -> None:
    monkeypatch.setattr(settings, "AI_RATE_LIMIT_PER_MINUTE", 1)
    for _ in range(3):
        response = client.post("/api/ai/write", headers=viewer, json={"action": "summarize", "text": "c"})
        assert response.status_code == 403
    # The rejected calls did not use up the viewer's quota for endpoints they may use.
    assert client.post("/api/ai/ask", headers=viewer, json={"question": "zz-nothing-matches"}).status_code == 200


# ------------------------------------------------------------------ rate limiting & errors
def test_rate_limit(client: TestClient, editor: dict, monkeypatch: pytest.MonkeyPatch, fake_ai: FakeProvider) -> None:
    monkeypatch.setattr(settings, "AI_RATE_LIMIT_PER_MINUTE", 2)
    body = {"action": "improve", "text": "hello"}
    assert client.post("/api/ai/write", headers=editor, json=body).status_code == 200
    assert client.post("/api/ai/write", headers=editor, json=body).status_code == 200
    limited = client.post("/api/ai/write", headers=editor, json=body)
    assert limited.status_code == 429
    assert limited.json()["error"] == "RATE_LIMITED"
    assert int(limited.headers["Retry-After"]) >= 1


def test_provider_error_uses_error_envelope(client: TestClient, editor: dict, fake_ai: FakeProvider) -> None:
    fake_ai.error = AIServiceException("The AI service is busy. Please try again in a moment.")
    response = client.post("/api/ai/write", headers=editor, json={"action": "improve", "text": "hello"})
    assert response.status_code == 502
    assert response.json() == {"error": "AI_ERROR", "detail": "The AI service is busy. Please try again in a moment."}


def test_validation(client: TestClient, editor: dict, fake_ai: FakeProvider) -> None:
    bad_action = client.post("/api/ai/write", headers=editor, json={"action": "translate", "text": "x"})
    assert bad_action.status_code == 422
    assert bad_action.json()["errors"][0]["field"] == "action"
    empty = client.post("/api/ai/suggest-metadata", headers=editor, json={"title": "x", "content": "   "})
    assert empty.status_code == 422
    short = client.post("/api/ai/ask", headers=editor, json={"question": " ? "})
    assert short.status_code == 422
    assert fake_ai.calls == []


# ------------------------------------------------------------------ stage 1: change summaries
def test_auto_change_summary(client: TestClient, editor: dict, article: dict, fake_ai: FakeProvider) -> None:
    response = client.put(
        f"/api/articles/{article['id']}", headers=editor, json={"content": "line1\nline2 changed"}
    )
    assert response.status_code == 200
    assert _versions(client, editor, article["id"])[0]["change_summary"] == "Clarified the second step."

    [call] = fake_ai.calls_for("ChangeSummaryOutput")
    assert "- line2" in call["prompt"] and "+ line2 changed" in call["prompt"]
    assert "line1" not in call["prompt"]  # only the changed lines are sent


def test_typed_summary_is_kept(client: TestClient, editor: dict, article: dict, fake_ai: FakeProvider) -> None:
    client.put(
        f"/api/articles/{article['id']}", headers=editor, json={"content": "other", "change_summary": "My words"}
    )
    assert _versions(client, editor, article["id"])[0]["change_summary"] == "My words"
    assert fake_ai.calls == []


def test_metadata_only_change_skips_ai(client: TestClient, editor: dict, article: dict, fake_ai: FakeProvider) -> None:
    client.put(f"/api/articles/{article['id']}", headers=editor, json={"tags": ["finance"]})
    assert _versions(client, editor, article["id"])[0]["change_summary"] == "Updated tags"
    assert fake_ai.calls == []


def test_summary_failure_keeps_default(client: TestClient, editor: dict, article: dict, fake_ai: FakeProvider) -> None:
    fake_ai.error = AIServiceException("down")
    response = client.put(f"/api/articles/{article['id']}", headers=editor, json={"content": "changed"})
    assert response.status_code == 200
    assert _versions(client, editor, article["id"])[0]["change_summary"] == "Updated content"


# ------------------------------------------------------------------ stage 1: tags & category
def test_suggest_metadata_prefers_existing(client: TestClient, editor: dict, fake_ai: FakeProvider) -> None:
    fake_ai.responses["MetadataOutput"] = {
        "tags": ["VPN", "brand new", "bad/tag", "vpn"],
        "category": "devops",
        "reason": "Covers network access.",
    }
    response = client.post(
        "/api/ai/suggest-metadata", headers=editor, json={"title": "VPN setup", "content": "Install the client"}
    )
    assert response.status_code == 200, response.text
    data = response.json()
    assert data["tags"] == [{"name": "vpn", "existing": True}, {"name": "brand new", "existing": False}]
    assert data["category"]["name"] == "DevOps"
    assert data["reason"] == "Covers network access."

    [call] = fake_ai.calls
    assert "DevOps" in call["prompt"] and "vpn" in call["prompt"]  # existing names are offered to the model


def test_suggest_metadata_never_invents_category(client: TestClient, editor: dict, fake_ai: FakeProvider) -> None:
    fake_ai.responses["MetadataOutput"] = {"tags": [], "category": "Space Travel", "reason": "x"}
    data = client.post("/api/ai/suggest-metadata", headers=editor, json={"content": "rockets"}).json()
    assert data["category"] is None


# ------------------------------------------------------------------ stage 2: Ask the Wiki
def test_extract_search_terms() -> None:
    assert extract_search_terms("How do I request VPN access for my laptop?") == ["request", "vpn", "access", "laptop"]


# ------------------------------------------------------------------ deterministic DB-aware answers
def test_ask_counts_category_articles_without_llm(client: TestClient, editor: dict, fake_ai: FakeProvider) -> None:
    response = client.post(
        "/api/ai/ask", headers=editor, json={"question": "How many articles are related to HR?"}
    )
    assert response.status_code == 200, response.text
    data = response.json()
    assert data["answered"] is True
    assert data["grounded_by"] == "database"
    assert "2" in data["answer"]
    assert "Annual Leave & Holidays" in data["answer"]
    assert "Remote Work Policy" in data["answer"]
    titles = {s["title"] for s in data["sources"]}
    assert titles == {"Annual Leave & Holidays", "Remote Work Policy"}
    assert all(s["category"]["name"] == "HR & People" for s in data["sources"])
    assert fake_ai.calls == []  # never reaches the LLM


def test_ask_category_counts_respect_viewer_permissions(client: TestClient, viewer: dict, fake_ai: FakeProvider) -> None:
    # "Annual Leave & Holidays" is a DRAFT in the seed data, so viewers only see the published one.
    data = client.post(
        "/api/ai/ask", headers=viewer, json={"question": "How many HR articles are available?"}
    ).json()
    assert data["answered"] is True
    assert "1" in data["answer"]
    assert "Remote Work Policy" in data["answer"]
    assert "Annual Leave & Holidays" not in data["answer"]
    assert fake_ai.calls == []


def test_ask_lists_category_articles(client: TestClient, editor: dict, fake_ai: FakeProvider) -> None:
    data = client.post("/api/ai/ask", headers=editor, json={"question": "List all HR articles"}).json()
    assert data["answered"] is True
    assert data["grounded_by"] == "database"
    assert "1. " in data["answer"] and "2. " in data["answer"]
    assert fake_ai.calls == []


def test_ask_counts_articles_by_status(client: TestClient, editor: dict, fake_ai: FakeProvider) -> None:
    data = client.post("/api/ai/ask", headers=editor, json={"question": "How many draft articles exist?"}).json()
    assert data["answered"] is True
    assert data["grounded_by"] == "database"
    assert "Draft articles" in data["answer"]
    assert fake_ai.calls == []


def test_ask_counts_non_article_entities_without_llm(client: TestClient, editor: dict, fake_ai: FakeProvider) -> None:
    for question, noun in [
        ("How many categories exist?", "categories"),
        ("How many users exist?", "users"),
        ("How many tags exist?", "tags"),
    ]:
        data = client.post("/api/ai/ask", headers=editor, json={"question": question}).json()
        assert data["answered"] is True, question
        assert data["grounded_by"] == "database", question
        assert noun in data["answer"], question
        assert data["sources"] == []
    assert fake_ai.calls == []


def test_ask_application_knowledge_bypasses_llm(client: TestClient, viewer: dict, fake_ai: FakeProvider) -> None:
    data = client.post("/api/ai/ask", headers=viewer, json={"question": "What is Mini Wiki?"}).json()
    assert data["answered"] is True
    assert data["grounded_by"] == "application"
    assert "knowledge base" in data["answer"].lower()
    assert fake_ai.calls == []

    data = client.post(
        "/api/ai/ask", headers=viewer, json={"question": "What is the difference between Admin and Editor?"}
    ).json()
    assert data["answered"] is True
    assert data["grounded_by"] == "application"
    assert "Admin" in data["answer"] and "Editor" in data["answer"]
    assert fake_ai.calls == []


def test_ask_answers_with_sources(client: TestClient, viewer: dict, fake_ai: FakeProvider) -> None:
    def answer_with_first_candidate(**kwargs: Any) -> Any:
        prompt = kwargs["prompt"]
        first_id = int(prompt.split('<article id="', 1)[1].split('"', 1)[0])
        fake_ai.responses["AnswerOutput"] = {
            "answered": True,
            "answer": "Open the IT portal and request VPN access.",
            "source_ids": [first_id, 999999],
        }
        return FakeProvider.generate(fake_ai, **kwargs)

    fake_ai.generate = answer_with_first_candidate  # type: ignore[method-assign]
    response = client.post("/api/ai/ask", headers=viewer, json={"question": "How do I get VPN access?"})
    assert response.status_code == 200, response.text
    data = response.json()
    assert data["answered"] is True
    assert data["answer"].startswith("Open the IT portal")
    assert len(data["sources"]) == 1  # the unknown id 999999 is dropped
    source = data["sources"][0]
    assert client.get(f"/api/articles/{source['id']}", headers=viewer).status_code == 200
    assert source["title"] and "excerpt" in source


def test_ask_unsupported_question(client: TestClient, viewer: dict, fake_ai: FakeProvider) -> None:
    # Nothing in the wiki matches: answer without calling the model.
    response = client.post("/api/ai/ask", headers=viewer, json={"question": "qwertyzzx plimbozzle?"})
    assert response.json() == {"answered": False, "answer": NO_MATCH_ANSWER, "sources": [], "grounded_by": "articles"}
    assert fake_ai.calls == []

    # Articles match but the model says they don't answer it: no sources are returned.
    fake_ai.responses["AnswerOutput"] = {"answered": False, "answer": "The wiki doesn't cover this.", "source_ids": [1]}
    data = client.post("/api/ai/ask", headers=viewer, json={"question": "What is the VPN budget for 2031?"}).json()
    assert data == {
        "answered": False,
        "answer": "The wiki doesn't cover this.",
        "sources": [],
        "grounded_by": "articles",
    }
    assert len(fake_ai.calls) == 1


def test_ask_respects_viewer_permissions(
    client: TestClient, editor: dict, viewer: dict, fake_ai: FakeProvider
) -> None:
    secret = f"zebra{uuid.uuid4().hex[:8]}"
    created = client.post(
        "/api/articles",
        headers=editor,
        json={"title": f"Draft about {secret}", "content": f"The {secret} code is 1234.", "status": "DRAFT"},
    )
    assert created.status_code == 201

    question = {"question": f"{secret}?"}
    viewer_answer = client.post("/api/ai/ask", headers=viewer, json=question).json()
    assert viewer_answer == {"answered": False, "answer": NO_MATCH_ANSWER, "sources": [], "grounded_by": "articles"}
    assert fake_ai.calls == []  # the draft was never retrieved, so nothing was sent to the model

    # Even when the question also matches published articles, the draft never reaches the prompt.
    client.post("/api/ai/ask", headers=viewer, json={"question": f"What is the {secret} code for VPN?"})
    assert fake_ai.calls  # published VPN articles were sent...
    assert all("code is 1234" not in call["prompt"] for call in fake_ai.calls)  # ...but not the draft

    fake_ai.calls.clear()
    client.post("/api/ai/ask", headers=editor, json=question)
    [call] = fake_ai.calls
    assert f"The {secret} code is 1234." in call["prompt"]  # editors may read drafts


# ------------------------------------------------------------------ stage 3: writing help
@pytest.mark.parametrize(
    ("action", "phrase"), [("summarize", "concise summary"), ("improve", "for clarity"), ("draft", "outline")]
)
def test_writing_actions(client: TestClient, editor: dict, fake_ai: FakeProvider, action: str, phrase: str) -> None:
    response = client.post(
        "/api/ai/write", headers=editor, json={"action": action, "text": "- point one\n- point two", "title": "Topic"}
    )
    assert response.status_code == 200, response.text
    assert response.json() == {"action": action, "text": "Rewritten text."}
    [call] = fake_ai.calls
    assert phrase in call["prompt"] and "<text>\n- point one" in call["prompt"] and "Topic" in call["prompt"]
