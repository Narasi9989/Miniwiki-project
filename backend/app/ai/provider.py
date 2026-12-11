"""AI provider adapters.

This is the only module that talks to an AI service: the Anthropic API (Claude), Google Gemini
or a local Ollama server. Everything else depends on the small ``AIProvider`` protocol, so tests can
substitute a fake provider.
"""

import time
from functools import lru_cache
from typing import Literal, Protocol, TypeVar

import anthropic
import httpx
from pydantic import BaseModel, ValidationError

from app.core.config import settings
from app.core.exceptions import AIServiceException
from app.core.logging_config import get_logger

logger = get_logger(__name__)

OutputT = TypeVar("OutputT", bound=BaseModel)
Effort = Literal["low", "medium", "high"]


class AIProvider(Protocol):
    def generate(
        self,
        *,
        system: str,
        prompt: str,
        output: type[OutputT],
        effort: Effort = "medium",
        max_tokens: int = 4000,
    ) -> OutputT:
        """Run one request and return the response validated against ``output``."""
        ...


class AnthropicProvider:
    """Calls Claude through the official SDK and returns structured (validated) output."""

    def __init__(self, api_key: str, model: str, timeout: float) -> None:
        self.model = model
        self.client = anthropic.Anthropic(api_key=api_key, timeout=timeout, max_retries=2)

    def generate(
        self,
        *,
        system: str,
        prompt: str,
        output: type[OutputT],
        effort: Effort = "medium",
        max_tokens: int = 4000,
    ) -> OutputT:
        try:
            response = self.client.beta.messages.parse(
                model=self.model,
                max_tokens=max_tokens,
                system=system,
                messages=[{"role": "user", "content": prompt}],
                output_format=output,
                output_config={"effort": effort},
                # If the model declines on safety grounds, let the API retry on its recommended fallback model.
                betas=["server-side-fallback-2026-07-01"],
                fallbacks="default",
            )
        except anthropic.AuthenticationError as exc:
            logger.error("AI authentication failed - check ANTHROPIC_API_KEY (request id: %s)", exc.request_id)
            raise AIServiceException("The AI service is not configured correctly.") from exc
        except anthropic.RateLimitError as exc:
            logger.warning("AI provider rate limit reached (request id: %s)", exc.request_id)
            raise AIServiceException("The AI service is busy. Please try again in a moment.") from exc
        except anthropic.APITimeoutError as exc:
            logger.warning("AI request timed out")
            raise AIServiceException("The AI service took too long to respond. Please try again.") from exc
        except anthropic.APIStatusError as exc:
            logger.error("AI request failed with HTTP %s (request id: %s)", exc.status_code, exc.request_id)
            raise AIServiceException("The AI service could not complete the request.") from exc
        except anthropic.APIConnectionError as exc:
            logger.error("Could not reach the AI service: %s", exc)
            raise AIServiceException("Unable to reach the AI service.") from exc

        if response.stop_reason == "refusal":
            logger.info("AI declined a request (request id: %s)", response._request_id)
            raise AIServiceException("The AI declined to answer this request.")
        if response.stop_reason == "max_tokens" or response.parsed_output is None:
            logger.warning(
                "AI response unusable (stop_reason=%s, request id: %s)", response.stop_reason, response._request_id
            )
            raise AIServiceException("The AI response was incomplete. Try a shorter input.")
        return response.parsed_output


class OllamaProvider:
    """Runs a free, local model through Ollama (https://ollama.com). No API key; data stays on the machine.

    Uses Ollama's /api/chat endpoint with a JSON schema in ``format`` (structured outputs).
    ``effort`` has no Ollama equivalent and is ignored.
    """

    def __init__(
        self, base_url: str, model: str, timeout: float, transport: httpx.BaseTransport | None = None
    ) -> None:
        self.model = model
        self.client = httpx.Client(
            base_url=base_url.rstrip("/"),
            timeout=timeout,
            transport=transport,
            trust_env=settings.OLLAMA_USE_SYSTEM_PROXY,
        )

    def generate(
        self,
        *,
        system: str,
        prompt: str,
        output: type[OutputT],
        effort: Effort = "medium",
        max_tokens: int = 4000,
    ) -> OutputT:
        payload = {
            "model": self.model,
            "messages": [{"role": "system", "content": system}, {"role": "user", "content": prompt}],
            "format": output.model_json_schema(),
            "stream": False,
            "options": {"temperature": 0, "num_predict": max_tokens},
        }
        try:
            response = self.client.post("/api/chat", json=payload)
        except httpx.TimeoutException as exc:
            logger.warning("Ollama request timed out")
            raise AIServiceException(
                "The local AI model took too long to respond. Try again or raise AI_TIMEOUT_SECONDS."
            ) from exc
        except httpx.HTTPError as exc:
            logger.error("Could not reach Ollama at %s: %s", self.client.base_url, exc)
            raise AIServiceException("Unable to reach Ollama. Make sure the Ollama app is running.") from exc

        if response.status_code == 404:
            logger.error("Ollama model %r not found - run: ollama pull %s", self.model, self.model)
            raise AIServiceException(f"The AI model '{self.model}' is not installed. Run: ollama pull {self.model}")
        if response.status_code >= 400:
            logger.error("Ollama request failed with HTTP %s: %s", response.status_code, response.text[:300])
            raise AIServiceException("The local AI model could not complete the request.")

        data = response.json()
        if data.get("done_reason") == "length":
            raise AIServiceException("The AI response was incomplete. Try a shorter input.")
        try:
            return output.model_validate_json(data.get("message", {}).get("content", ""))
        except ValidationError as exc:
            logger.warning("Ollama returned output that does not match %s", output.__name__)
            raise AIServiceException("The local AI model returned an unexpected response. Please try again.") from exc


GEMINI_API_BASE = "https://generativelanguage.googleapis.com/v1beta"


class GeminiProvider:
    """Google Gemini through its REST generateContent endpoint, with JSON-schema structured output.

    ``effort`` has no direct Gemini equivalent here and is ignored.
    """

    def __init__(
        self, api_key: str, model: str, timeout: float, transport: httpx.BaseTransport | None = None
    ) -> None:
        self.model = model
        self.client = httpx.Client(
            base_url=GEMINI_API_BASE,
            timeout=timeout,
            transport=transport,
            headers={"x-goog-api-key": api_key},  # header, so the key never appears in URLs or logs
        )

    RETRY_STATUSES = (500, 503)
    RETRY_DELAYS = (1.0, 3.0)  # seconds; Google's "high demand" errors are usually brief

    def _post(self, payload: dict) -> httpx.Response:
        for attempt in range(len(self.RETRY_DELAYS) + 1):
            try:
                response = self.client.post(f"/models/{self.model}:generateContent", json=payload)
            except httpx.TimeoutException as exc:
                logger.warning("Gemini request timed out")
                raise AIServiceException("The AI service took too long to respond. Please try again.") from exc
            except httpx.HTTPError as exc:
                logger.error("Could not reach Gemini: %s", exc)
                raise AIServiceException("Unable to reach the AI service.") from exc
            if response.status_code not in self.RETRY_STATUSES or attempt == len(self.RETRY_DELAYS):
                return response
            logger.info("Gemini busy (HTTP %s), retrying", response.status_code)
            time.sleep(self.RETRY_DELAYS[attempt])
        return response

    def generate(
        self,
        *,
        system: str,
        prompt: str,
        output: type[OutputT],
        effort: Effort = "medium",
        max_tokens: int = 4000,
    ) -> OutputT:
        payload = {
            "systemInstruction": {"parts": [{"text": system}]},
            "contents": [{"role": "user", "parts": [{"text": prompt}]}],
            "generationConfig": {
                "responseMimeType": "application/json",
                "responseJsonSchema": output.model_json_schema(),
                "maxOutputTokens": max_tokens,
                "temperature": 0,
            },
        }
        response = self._post(payload)

        if response.status_code in (401, 403):
            logger.error("Gemini rejected the API key (HTTP %s) - check GEMINI_API_KEY", response.status_code)
            raise AIServiceException("The AI service is not configured correctly (check GEMINI_API_KEY).")
        if response.status_code == 404:
            logger.error("Gemini model %r not found - check GEMINI_MODEL", self.model)
            raise AIServiceException(f"The AI model '{self.model}' was not found. Check GEMINI_MODEL.")
        if response.status_code == 429:
            logger.warning("Gemini quota or rate limit reached")
            raise AIServiceException("The AI service's free quota is used up for now. Please try again later.")
        if response.status_code == 503:
            logger.warning("Gemini model %r overloaded (HTTP 503) after retries", self.model)
            raise AIServiceException("The AI model is busy right now (high demand). Please try again in a minute.")
        if response.status_code >= 400:
            logger.error("Gemini request failed with HTTP %s: %s", response.status_code, response.text[:300])
            raise AIServiceException("The AI service could not complete the request.")

        data = response.json()
        if data.get("promptFeedback", {}).get("blockReason"):
            raise AIServiceException("The AI declined to answer this request.")
        candidates = data.get("candidates") or []
        if not candidates:
            raise AIServiceException("The AI returned an empty response. Please try again.")
        candidate = candidates[0]
        finish = candidate.get("finishReason", "STOP")
        if finish == "MAX_TOKENS":
            raise AIServiceException("The AI response was incomplete. Try a shorter input.")
        if finish not in ("STOP", "FINISH_REASON_UNSPECIFIED"):
            logger.info("Gemini stopped with finishReason=%s", finish)
            raise AIServiceException("The AI declined to answer this request.")

        text = "".join(part.get("text", "") for part in candidate.get("content", {}).get("parts", []))
        try:
            return output.model_validate_json(text)
        except ValidationError as exc:
            logger.warning("Gemini returned output that does not match %s", output.__name__)
            raise AIServiceException("The AI returned an unexpected response. Please try again.") from exc


@lru_cache
def _gemini_provider() -> GeminiProvider:
    return GeminiProvider(
        api_key=settings.GEMINI_API_KEY.get_secret_value().strip(),
        model=settings.GEMINI_MODEL,
        timeout=settings.AI_TIMEOUT_SECONDS,
    )


@lru_cache
def _anthropic_provider() -> AnthropicProvider:
    return AnthropicProvider(
        api_key=settings.ANTHROPIC_API_KEY.get_secret_value().strip(),
        model=settings.AI_MODEL,
        timeout=settings.AI_TIMEOUT_SECONDS,
    )


@lru_cache
def _ollama_provider() -> OllamaProvider:
    return OllamaProvider(
        base_url=settings.OLLAMA_BASE_URL, model=settings.OLLAMA_MODEL, timeout=settings.AI_TIMEOUT_SECONDS
    )


def get_ai_provider() -> AIProvider | None:
    """FastAPI dependency: the configured provider, or ``None`` when AI is disabled."""
    if not settings.ai_available:
        return None
    if settings.AI_PROVIDER == "ollama":
        return _ollama_provider()
    if settings.AI_PROVIDER == "gemini":
        return _gemini_provider()
    return _anthropic_provider()
