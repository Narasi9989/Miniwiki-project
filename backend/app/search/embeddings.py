"""Semantic vectors from a local Ollama embedding model, cached per article in the database.

Vectors are recomputed only when an article's title/tags/content hash or the model changes. When
Ollama is unreachable the caller falls back to lexical similarity; a short back-off avoids paying
the connection timeout on every search while Ollama is down.
"""

from __future__ import annotations

import hashlib
import json
import math
import threading
import time
from collections.abc import Sequence

import httpx
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.logging_config import get_logger
from app.models.system import ArticleEmbedding
from app.search.engine import IndexedDoc

logger = get_logger(__name__)

BATCH_SIZE = 16
MAX_EMBED_CHARS = 6000
FAILURE_BACKOFF_SECONDS = 60.0

_failure_lock = threading.Lock()
_last_failure: float = 0.0


class EmbeddingUnavailable(Exception):
    pass


def _in_backoff() -> bool:
    with _failure_lock:
        return time.monotonic() - _last_failure < FAILURE_BACKOFF_SECONDS


def _record_failure() -> None:
    global _last_failure
    with _failure_lock:
        _last_failure = time.monotonic()


def embeddings_enabled() -> bool:
    return settings.embeddings_available and not _in_backoff()


def _embed(texts: Sequence[str], transport: httpx.BaseTransport | None = None) -> list[list[float]]:
    if not texts:
        return []
    try:
        with httpx.Client(
            base_url=settings.OLLAMA_BASE_URL.rstrip("/"),
            timeout=settings.EMBEDDING_TIMEOUT_SECONDS,
            transport=transport,
            trust_env=settings.OLLAMA_USE_SYSTEM_PROXY,
        ) as client:
            response = client.post("/api/embed", json={"model": settings.OLLAMA_EMBED_MODEL, "input": list(texts)})
    except httpx.HTTPError as exc:
        _record_failure()
        logger.warning("Ollama embeddings unavailable (%s); using lexical similarity", exc)
        raise EmbeddingUnavailable(str(exc)) from exc
    if response.status_code >= 400:
        _record_failure()
        logger.warning(
            "Ollama embedding model %r failed (HTTP %s). Run: ollama pull %s",
            settings.OLLAMA_EMBED_MODEL,
            response.status_code,
            settings.OLLAMA_EMBED_MODEL,
        )
        raise EmbeddingUnavailable(f"HTTP {response.status_code}")
    vectors = response.json().get("embeddings") or []
    if len(vectors) != len(texts):
        _record_failure()
        raise EmbeddingUnavailable("embedding count mismatch")
    return vectors


def _norm(vector: Sequence[float]) -> float:
    return math.sqrt(sum(v * v for v in vector)) or 1.0


def doc_text(doc: IndexedDoc) -> str:
    return f"{doc.title}\nTags: {', '.join(doc.tags)}\n{doc.plain}"[:MAX_EMBED_CHARS]


def content_hash(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


class EmbeddingStore:
    def __init__(self, db: Session) -> None:
        self.db = db
        self.model = settings.OLLAMA_EMBED_MODEL

    def vectors_for(self, docs: Sequence[IndexedDoc]) -> dict[int, tuple[list[float], float]]:
        """Return {article_id: (vector, norm)}, embedding any missing/outdated article first."""
        if not docs:
            return {}
        ids = [d.id for d in docs]
        stored = {
            e.article_id: e
            for e in self.db.scalars(
                select(ArticleEmbedding).where(ArticleEmbedding.article_id.in_(ids), ArticleEmbedding.model == self.model)
            ).all()
        }
        texts = {d.id: doc_text(d) for d in docs}
        hashes = {i: content_hash(t) for i, t in texts.items()}
        missing = [i for i in ids if i not in stored or stored[i].content_hash != hashes[i]]

        for start in range(0, len(missing), BATCH_SIZE):
            batch = missing[start : start + BATCH_SIZE]
            vectors = _embed([texts[i] for i in batch])
            for article_id, vector in zip(batch, vectors, strict=True):
                row = stored.get(article_id)
                if row is None:
                    row = ArticleEmbedding(article_id=article_id, model=self.model, content_hash="", vector="[]")
                    self.db.add(row)
                    stored[article_id] = row
                row.content_hash = hashes[article_id]
                row.vector = json.dumps(vector)
                row.norm = _norm(vector)
        if missing:
            self.db.commit()
            logger.info("Embedded %d article(s) with %s", len(missing), self.model)
        return {i: (json.loads(stored[i].vector), stored[i].norm) for i in ids if i in stored}

    @staticmethod
    def embed_query(text: str) -> tuple[list[float], float]:
        vector = _embed([text[:MAX_EMBED_CHARS]])[0]
        return vector, _norm(vector)

    @staticmethod
    def cosine(a: tuple[list[float], float], b: tuple[list[float], float]) -> float:
        return sum(x * y for x, y in zip(a[0], b[0], strict=False)) / (a[1] * b[1])
