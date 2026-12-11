"""Application configuration loaded from environment variables / .env file."""

from functools import lru_cache
from pathlib import Path
from datetime import timedelta
from typing import Literal

from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR: Path = Path(__file__).resolve().parents[2]
DEFAULT_SQLITE_PATH: Path = BACKEND_DIR / "mini_wiki.db"


class Settings(BaseSettings):
    """Strongly typed application settings."""

    model_config = SettingsConfigDict(
        env_file=str(BACKEND_DIR / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    APP_NAME: str = "Mini Wiki API"
    APP_VERSION: str = "1.0.0"
    API_PREFIX: str = "/api"
    DEBUG: bool = False
    LOG_LEVEL: str = "INFO"

    DATABASE_URL: str = ""

    JWT_SECRET_KEY: str = "mini-wiki-development-secret-key-change-me-0123456789"
    JWT_ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 480
    REFRESH_TOKEN_EXPIRE_DAYS: int = 14
    PASSWORD_RESET_TOKEN_EXPIRE_MINUTES: int = 30

    CORS_ORIGINS: str = "http://localhost:5173,http://127.0.0.1:5173"

    SEED_ON_STARTUP: bool = True

    DEFAULT_PAGE_SIZE: int = 10
    MAX_PAGE_SIZE: int = 100

    # AI features. Off unless AI_ENABLED=true and the chosen provider is configured.
    AI_ENABLED: bool = False
    # "anthropic" (Claude API, needs a key), "gemini" (Google, needs a key; has a free tier)
    # or "ollama" (free local models, no key)
    AI_PROVIDER: Literal["anthropic", "gemini", "ollama"] = "ollama"
    ANTHROPIC_API_KEY: SecretStr = SecretStr("")
    AI_MODEL: str = "claude-opus-5-5"
    GEMINI_API_KEY: SecretStr = SecretStr("")
    GEMINI_MODEL: str = "gemini-4-hydrogen"
    OLLAMA_BASE_URL: str = "http://localhost:11434"
    OLLAMA_MODEL: str = "qwen2.5:7b"
    # Requests to Ollama ignore HTTP_PROXY/HTTPS_PROXY by default: on a company laptop those proxy
    # variables would otherwise route calls for localhost through the corporate proxy and fail.
    # Set true only when Ollama runs on another machine that must be reached through the proxy.
    OLLAMA_USE_SYSTEM_PROXY: bool = False
    # Semantic search uses Ollama embeddings (ollama pull nomic-embed-text) when AI_PROVIDER=ollama.
    # Without them, "semantic" mode falls back to TF-IDF similarity with prefix expansion.
    SEMANTIC_SEARCH_ENABLED: bool = True
    OLLAMA_EMBED_MODEL: str = "nomic-embed-text"
    EMBEDDING_TIMEOUT_SECONDS: float = 30.0
    AI_TIMEOUT_SECONDS: float = 60.0
    AI_RATE_LIMIT_PER_MINUTE: int = 10

    @property
    def ai_available(self) -> bool:
        """AI is usable only when explicitly enabled and the provider is configured."""
        if not self.AI_ENABLED:
            return False
        if self.AI_PROVIDER == "ollama":
            return bool(self.OLLAMA_BASE_URL.strip() and self.OLLAMA_MODEL.strip())
        if self.AI_PROVIDER == "gemini":
            return bool(self.GEMINI_API_KEY.get_secret_value().strip())
        return bool(self.ANTHROPIC_API_KEY.get_secret_value().strip())

    @property
    def embeddings_available(self) -> bool:
        return (
            self.ai_available
            and self.SEMANTIC_SEARCH_ENABLED
            and self.AI_PROVIDER == "ollama"
            and bool(self.OLLAMA_EMBED_MODEL.strip())
        )

    @property
    def database_url(self) -> str:
        """Resolved database URL (defaults to a SQLite file inside backend/)."""
        if self.DATABASE_URL.strip():
            return self.DATABASE_URL.strip()
        return f"sqlite:///{DEFAULT_SQLITE_PATH.as_posix()}"

    @property
    def is_sqlite(self) -> bool:
        return self.database_url.startswith("sqlite")

    @property
    def cors_origins(self) -> list[str]:
        return [origin.strip() for origin in self.CORS_ORIGINS.split(",") if origin.strip()]

    @property
    def refresh_token_lifetime(self) -> timedelta:
        return timedelta(days=self.REFRESH_TOKEN_EXPIRE_DAYS)

    @property
    def password_reset_token_lifetime(self) -> timedelta:
        return timedelta(minutes=self.PASSWORD_RESET_TOKEN_EXPIRE_MINUTES)


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings: Settings = get_settings()
