"""Ollama provider: request format, structured output parsing and error handling (no real Ollama needed)."""

import json

import httpx
import pytest

from app.ai.provider import OllamaProvider, get_ai_provider
from app.core.config import settings
from app.core.exceptions import AIServiceException
from app.schemas.ai import AnswerOutput


def _provider(handler) -> OllamaProvider:
    return OllamaProvider("http://ollama.test:11434/", "qwen2.5:7b", 5, transport=httpx.MockTransport(handler))


def _reply(content: str, done_reason: str = "stop") -> httpx.Response:
    return httpx.Response(200, json={"message": {"role": "assistant", "content": content}, "done_reason": done_reason})


def test_ollama_request_and_parsing() -> None:
    seen: dict = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["url"] = str(request.url)
        seen["body"] = json.loads(request.content)
        return _reply(json.dumps({"answered": True, "answer": "Yes", "source_ids": [2]}))

    result = _provider(handler).generate(system="sys", prompt="q", output=AnswerOutput, max_tokens=300)
    assert result == AnswerOutput(answered=True, answer="Yes", source_ids=[2])

    body = seen["body"]
    assert seen["url"] == "http://ollama.test:11434/api/chat"
    assert body["model"] == "qwen2.5:7b" and body["stream"] is False
    assert body["messages"] == [{"role": "system", "content": "sys"}, {"role": "user", "content": "q"}]
    assert body["format"]["properties"].keys() == {"answered", "answer", "source_ids"}
    assert body["options"] == {"temperature": 0, "num_predict": 300}


@pytest.mark.parametrize(
    ("response", "message"),
    [
        (httpx.Response(404, json={"error": "model not found"}), "ollama pull qwen2.5:7b"),
        (httpx.Response(500, json={"error": "boom"}), "could not complete"),
        (_reply("not json at all"), "unexpected response"),
        (_reply('{"answered": true}', done_reason="length"), "incomplete"),
    ],
)
def test_ollama_errors(response: httpx.Response, message: str) -> None:
    with pytest.raises(AIServiceException, match=message):
        _provider(lambda _request: response).generate(system="s", prompt="q", output=AnswerOutput)


def test_ollama_not_running() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("connection refused", request=request)

    with pytest.raises(AIServiceException, match="Make sure the Ollama app is running"):
        _provider(handler).generate(system="s", prompt="q", output=AnswerOutput)


def test_ollama_needs_no_key(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(settings, "AI_ENABLED", True)
    monkeypatch.setattr(settings, "AI_PROVIDER", "ollama")
    assert settings.ai_available is True
    assert isinstance(get_ai_provider(), OllamaProvider)

    monkeypatch.setattr(settings, "AI_ENABLED", False)
    assert get_ai_provider() is None
