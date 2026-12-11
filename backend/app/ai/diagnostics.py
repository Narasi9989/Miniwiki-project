"""Connection check for the configured AI provider (used by the Admin panel's "Check connection").

For Ollama it asks the local server which models are installed (GET /api/tags) and reports, in
plain words, whether the server is reachable and the configured chat and embedding models exist.
It never sends wiki content anywhere.
"""

from typing import Any

import httpx

from app.core.config import settings
from app.core.logging_config import get_logger

logger = get_logger(__name__)

CHECK_TIMEOUT_SECONDS = 5.0


def _installed(model: str, names: list[str]) -> bool:
    """Ollama lists models with a tag ("llama3.2:latest"); a configured name may omit it."""
    model = model.strip()
    if not model:
        return False
    if ":" in model:
        return model in names
    return any(name == model or name.startswith(f"{model}:") for name in names)


def check_ai_connection(transport: httpx.BaseTransport | None = None) -> dict[str, Any]:
    result: dict[str, Any] = {
        "provider": settings.AI_PROVIDER,
        "enabled": settings.AI_ENABLED,
        "available": settings.ai_available,
        "base_url": settings.OLLAMA_BASE_URL if settings.AI_PROVIDER == "ollama" else None,
        "model": settings.OLLAMA_MODEL if settings.AI_PROVIDER == "ollama" else settings.AI_MODEL,
        "reachable": None,
        "model_installed": None,
        "embed_model": settings.OLLAMA_EMBED_MODEL if settings.AI_PROVIDER == "ollama" else None,
        "embed_model_installed": None,
        "installed_models": [],
        "ok": False,
        "message": "",
    }
    if settings.AI_PROVIDER != "ollama":
        result["message"] = (
            "The connection check covers Ollama only. Set AI_PROVIDER=ollama in backend/.env to use your local model."
        )
        result["ok"] = settings.ai_available
        return result

    try:
        with httpx.Client(
            base_url=settings.OLLAMA_BASE_URL.rstrip("/"),
            timeout=CHECK_TIMEOUT_SECONDS,
            transport=transport,
            trust_env=settings.OLLAMA_USE_SYSTEM_PROXY,
        ) as client:
            response = client.get("/api/tags")
        response.raise_for_status()
        names = sorted(m.get("name", "") for m in response.json().get("models", []) if m.get("name"))
    except (httpx.HTTPError, ValueError) as exc:
        logger.warning("Ollama connection check failed for %s: %s", settings.OLLAMA_BASE_URL, exc.__class__.__name__)
        result["reachable"] = False
        result["message"] = (
            f"Cannot reach Ollama at {settings.OLLAMA_BASE_URL}. Start the Ollama app (or run 'ollama serve') "
            "and check OLLAMA_BASE_URL in backend/.env."
        )
        return result

    result["reachable"] = True
    result["installed_models"] = names[:30]
    result["model_installed"] = _installed(settings.OLLAMA_MODEL, names)
    result["embed_model_installed"] = _installed(settings.OLLAMA_EMBED_MODEL, names)
    problems = []
    if not result["model_installed"]:
        problems.append(f"The chat model '{settings.OLLAMA_MODEL}' is not installed. Run: ollama pull {settings.OLLAMA_MODEL}")
    if settings.SEMANTIC_SEARCH_ENABLED and not result["embed_model_installed"]:
        problems.append(
            f"Optional: the embedding model '{settings.OLLAMA_EMBED_MODEL}' is not installed, so semantic search "
            f"uses the built-in fallback. Run: ollama pull {settings.OLLAMA_EMBED_MODEL}"
        )
    if not settings.AI_ENABLED:
        problems.append("Ollama is reachable, but AI features are off. Set AI_ENABLED=true in backend/.env and restart.")
    result["ok"] = bool(result["model_installed"]) and settings.AI_ENABLED
    result["message"] = " ".join(problems) if problems else f"Connected to Ollama. Using model '{settings.OLLAMA_MODEL}'."
    return result
