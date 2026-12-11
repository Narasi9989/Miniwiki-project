"""Gemini provider: request format, parsing and error handling (no real Google API calls)."""

import json

import httpx
import pytest

from app.ai.provider import GeminiProvider, get_ai_provider
from app.core.config import settings
from app.core.exceptions import AIServiceException
from app.schemas.ai import AnswerOutput


def _provider(handler) -> GeminiProvider:
    return GeminiProvider("test-key", "gemini-4-hydrogen", 5, transport=httpx.MockTransport(handler))


def _reply(text: str, finish: str = "STOP") -> httpx.Response:
    return httpx.Response(
        200, json={"candidates": [{"content": {"parts": [{"text": text}]}, "finishReason": finish}]}
    )


def test_gemini_request_and_parsing() -> None:
    seen: dict = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["url"] = str(request.url)
        seen["key"] = request.headers.get("x-goog-api-key")
        seen["body"] = json.loads(request.content)
        return _reply(json.dumps({"answered": True, "answer": "Yes", "source_ids": [4]}))

    result = _provider(handler).generate(system="sys", prompt="q", output=AnswerOutput, max_tokens=300)
    assert result == AnswerOutput(answered=True, answer="Yes", source_ids=[4])

    assert seen["url"] == (
        "https://generativelanguage.googleapis.com/v1beta/models/gemini-4-hydrogen:generateContent"
    )
    assert seen["key"] == "test-key"  # sent as a header, never in the URL
    body = seen["body"]
    assert body["systemInstruction"] == {"parts": [{"text": "sys"}]}
    assert body["contents"] == [{"role": "user", "parts": [{"text": "q"}]}]
    config = body["generationConfig"]
    assert config["responseMimeType"] == "application/json"
    assert config["responseJsonSchema"]["properties"].keys() == {"answered", "answer", "source_ids"}
    assert config["maxOutputTokens"] == 300


@pytest.mark.parametrize(
    ("response", "message"),
    [
        (httpx.Response(403, json={"error": {"message": "API key not valid"}}), "GEMINI_API_KEY"),
        (httpx.Response(404, json={"error": {"message": "not found"}}), "GEMINI_MODEL"),
        (httpx.Response(429, json={"error": {"message": "quota"}}), "free quota"),
        (httpx.Response(400, json={}), "could not complete"),
        (httpx.Response(503, json={}), "busy right now"),
        (httpx.Response(200, json={"promptFeedback": {"blockReason": "SAFETY"}}), "declined"),
        (_reply("", finish="SAFETY"), "declined"),
        (_reply('{"answered": tr', finish="MAX_TOKENS"), "incomplete"),
        (_reply("not json"), "unexpected response"),
        (httpx.Response(200, json={"candidates": []}), "empty response"),
    ],
)
def test_gemini_errors(response: httpx.Response, message: str, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("app.ai.provider.time.sleep", lambda _seconds: None)
    with pytest.raises(AIServiceException, match=message):
        _provider(lambda _request: response).generate(system="s", prompt="q", output=AnswerOutput)


def test_gemini_selection(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(settings, "AI_ENABLED", True)
    monkeypatch.setattr(settings, "AI_PROVIDER", "gemini")
    assert settings.ai_available is False  # no key yet

    from pydantic import SecretStr

    monkeypatch.setattr(settings, "GEMINI_API_KEY", SecretStr("test-key"))
    assert settings.ai_available is True
    assert isinstance(get_ai_provider(), GeminiProvider)


def test_gemini_retries_when_busy(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("app.ai.provider.time.sleep", lambda _seconds: None)
    responses = iter([httpx.Response(503, json={}), _reply(json.dumps({"answered": False, "answer": "No", "source_ids": []}))])
    result = _provider(lambda _request: next(responses)).generate(system="s", prompt="q", output=AnswerOutput)
    assert result.answer == "No"
