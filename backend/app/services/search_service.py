"""Advanced search: full-text (BM25), semantic (embeddings) and hybrid ranking with facets.

Visibility is enforced on the candidate set before ranking, so viewers never see (or get facet
counts for) unpublished articles.
"""

import time
from collections import Counter
from dataclasses import dataclass, field

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.logging_config import get_logger
from app.models.article import Article
from app.models.collection import collection_articles
from app.models.engagement import SearchLog
from app.models.enums import ArticleStatus
from app.models.user import User
from app.schemas.article import ArticleListItem
from app.schemas.search import (
    FacetCount,
    RelatedArticle,
    SearchFacets,
    SearchHit,
    SearchMode,
    SearchResultsOut,
    SearchSort,
    SearchSuggestion,
)
from app.search.embeddings import EmbeddingStore, EmbeddingUnavailable, embeddings_enabled
from app.search.engine import IndexedDoc, SearchIndex, get_index
from app.services.article_service import ArticleService
from app.utils.time import utcnow

logger = get_logger(__name__)

SEMANTIC_MIN_COSINE = 0.45
LEXICAL_SEMANTIC_MIN = 0.08
FACET_LIMIT = 12
STATUS_LABELS = {s: s.value.replace("_", " ").title() for s in ArticleStatus}


@dataclass(slots=True)
class SearchParams:
    q: str = ""
    mode: SearchMode = "fulltext"
    tags: list[str] = field(default_factory=list)
    category_id: int | None = None
    status: ArticleStatus | None = None
    author_id: int | None = None
    collection_id: int | None = None
    updated_within_days: int | None = None
    sort: SearchSort = "relevance"
    page: int = 1
    size: int = 10


class SearchService:
    def __init__(self, db: Session) -> None:
        self.db = db

    # ------------------------------------------------------------------ candidates
    def _candidates(self, index: SearchIndex, params: SearchParams, user: User) -> list[IndexedDoc]:
        allowed = ArticleService.visible_statuses(user)
        in_collection: set[int] | None = None
        if params.collection_id:
            in_collection = set(
                self.db.scalars(
                    select(collection_articles.c.article_id).where(
                        collection_articles.c.collection_id == params.collection_id
                    )
                ).all()
            )
        wanted_tags = {t.strip().lower() for t in params.tags if t.strip()}
        since = None
        if params.updated_within_days:
            from datetime import timedelta

            since = utcnow() - timedelta(days=params.updated_within_days)

        result = []
        for doc in index.docs.values():
            if allowed and doc.status not in allowed:
                continue
            if params.status and doc.status != params.status:
                continue
            if params.category_id and doc.category_id != params.category_id:
                continue
            if params.author_id and doc.author_id != params.author_id:
                continue
            if wanted_tags and not wanted_tags.issubset(set(doc.tags)):
                continue
            if in_collection is not None and doc.id not in in_collection:
                continue
            if since and doc.updated_at < since:
                continue
            result.append(doc)
        return result

    # ------------------------------------------------------------------ ranking
    def _semantic_scores(
        self, index: SearchIndex, query: str, docs: list[IndexedDoc]
    ) -> tuple[dict[int, float], str]:
        """Cosine similarity per doc and the engine used ("semantic" or "lexical-similarity")."""
        if embeddings_enabled():
            try:
                store = EmbeddingStore(self.db)
                vectors = store.vectors_for(docs)
                q = store.embed_query(query)
                return {i: store.cosine(q, v) for i, v in vectors.items()}, "semantic"
            except EmbeddingUnavailable:
                pass
        ids = {d.id for d in docs}
        return dict(index.similar_to_text(query, limit=len(ids) or 1, candidate_ids=ids)), "lexical-similarity"

    def _rank(
        self, index: SearchIndex, params: SearchParams, docs: list[IndexedDoc]
    ) -> tuple[list[tuple[int, float, list[str]]], str, str | None]:
        query = params.q.strip()
        ids = {d.id for d in docs}
        bm25 = index.bm25(query, candidate_ids=ids)
        bm25_map = {h.id: h for h in bm25}
        top = bm25[0].score if bm25 else 1.0

        if params.mode == "fulltext":
            return [(h.id, h.score, h.matched_terms) for h in bm25], "fulltext", None

        semantic, engine = self._semantic_scores(index, query, docs)
        note = None
        if engine != "semantic":
            note = (
                "Semantic embeddings are unavailable (enable Ollama and pull "
                "the embedding model), so similarity ranking was used instead."
            )
        threshold = SEMANTIC_MIN_COSINE if engine == "semantic" else LEXICAL_SEMANTIC_MIN

        ranked: list[tuple[int, float, list[str]]] = []
        for doc_id in ids:
            sem = semantic.get(doc_id, 0.0)
            hit = bm25_map.get(doc_id)
            lex = (hit.score / top) if hit and top else 0.0
            if params.mode == "semantic":
                if sem < threshold and not hit:
                    continue
                score = 0.8 * sem + 0.2 * lex
            else:  # hybrid
                if sem < threshold and not hit:
                    continue
                score = 0.5 * lex + 0.5 * sem
            ranked.append((doc_id, round(score, 4), hit.matched_terms if hit else []))
        ranked.sort(key=lambda r: (-r[1], -index.docs[r[0]].updated_at.timestamp()))
        mode_used = engine if params.mode == "semantic" else f"hybrid ({engine})"
        return ranked, mode_used, note

    @staticmethod
    def _sort(index: SearchIndex, ranked: list[tuple[int, float, list[str]]], sort: SearchSort) -> None:
        if sort == "updated_at":
            ranked.sort(key=lambda r: index.docs[r[0]].updated_at, reverse=True)
        elif sort == "created_at":
            ranked.sort(key=lambda r: index.docs[r[0]].created_at, reverse=True)
        elif sort == "title":
            ranked.sort(key=lambda r: index.docs[r[0]].title.lower())

    # ------------------------------------------------------------------ facets
    def _facets(self, index: SearchIndex, ids: list[int]) -> SearchFacets:
        docs = [index.docs[i] for i in ids]
        tags = Counter(t for d in docs for t in d.tags)
        categories = Counter((d.category_id, d.category_name) for d in docs if d.category_id)
        statuses = Counter(d.status for d in docs)
        authors = Counter(d.author_id for d in docs)
        names = dict(self.db.execute(select(User.id, User.name).where(User.id.in_(list(authors)))).all()) if authors else {}
        return SearchFacets(
            tags=[FacetCount(value=t, label=t, count=c) for t, c in tags.most_common(FACET_LIMIT)],
            categories=[
                FacetCount(value=str(cid), label=name, count=c) for (cid, name), c in categories.most_common(FACET_LIMIT)
            ],
            statuses=[FacetCount(value=s.value, label=STATUS_LABELS[s], count=c) for s, c in statuses.most_common()],
            authors=[
                FacetCount(value=str(a), label=names.get(a, f"User {a}"), count=c) for a, c in authors.most_common(FACET_LIMIT)
            ],
        )

    # ------------------------------------------------------------------ public API
    def search(self, params: SearchParams, user: User, *, log: bool = True) -> SearchResultsOut:
        started = time.perf_counter()
        index = get_index(self.db)
        docs = self._candidates(index, params, user)
        query = params.q.strip()
        note = None

        if query:
            ranked, mode_used, note = self._rank(index, params, docs)
            if params.sort != "relevance":
                self._sort(index, ranked, params.sort)
        else:
            ranked = [(d.id, 0.0, []) for d in docs]
            self._sort(index, ranked, "updated_at" if params.sort == "relevance" else params.sort)
            mode_used = "browse"

        total = len(ranked)
        start = (params.page - 1) * params.size
        page_rows = ranked[start : start + params.size]
        articles = self._load([r[0] for r in page_rows])
        items = [
            SearchHit(
                article=ArticleListItem.model_validate(articles[doc_id]),
                score=score,
                snippet=index.snippet(doc_id, query),
                matched_terms=terms,
            )
            for doc_id, score, terms in page_rows
            if doc_id in articles
        ]
        if log and query and params.page == 1:
            self.log_search(user, query, total, source="search", mode=params.mode)

        return SearchResultsOut(
            items=items,
            total=total,
            page=params.page,
            size=params.size,
            pages=(total + params.size - 1) // params.size if params.size else 0,
            query=query,
            mode=params.mode,
            mode_used=mode_used,
            note=note,
            facets=self._facets(index, [r[0] for r in ranked]),
            took_ms=int((time.perf_counter() - started) * 1000),
        )

    def _load(self, ids: list[int]) -> dict[int, Article]:
        if not ids:
            return {}
        rows = self.db.scalars(select(Article).where(Article.id.in_(ids))).unique().all()
        return {a.id: a for a in rows}

    def related(self, article_id: int, user: User, limit: int = 5) -> list[RelatedArticle]:
        """Similar articles the user may read (content, tags, title and category similarity)."""
        ArticleService(self.db).get_visible_article(article_id, user)  # 404 when not readable
        index = get_index(self.db)
        allowed = ArticleService.visible_statuses(user)
        candidates = {
            d.id for d in index.docs.values() if d.id != article_id and (not allowed or d.status in allowed)
        }
        # Archived content is rarely a useful suggestion.
        candidates = {i for i in candidates if index.docs[i].status != ArticleStatus.ARCHIVED} or candidates
        similar = index.similar_to(article_id, limit=limit, candidate_ids=candidates)
        source = index.docs.get(article_id)
        articles = self._load([i for i, _ in similar])
        results = []
        for doc_id, score in similar:
            if doc_id not in articles:
                continue
            other = index.docs[doc_id]
            shared = sorted(set(source.tags) & set(other.tags)) if source else []
            if shared:
                reason = f"Shares tags: {', '.join(shared[:3])}"
            elif source and source.category_id and source.category_id == other.category_id:
                reason = f"Same category: {other.category_name}"
            else:
                reason = "Similar content"
            results.append(
                RelatedArticle(article=ArticleListItem.model_validate(articles[doc_id]), score=score, reason=reason)
            )
        return results

    def retrieve_for_question(self, question: str, user: User, limit: int = 5) -> list[tuple[int, float]]:
        """RAG retrieval helper: hybrid-ranked readable article ids for a natural-language question."""
        params = SearchParams(q=question, mode="hybrid", size=limit)
        index = get_index(self.db)
        docs = [d for d in self._candidates(index, params, user) if d.status != ArticleStatus.ARCHIVED]
        if not docs:
            return []
        ranked, _mode, _note = self._rank(index, params, docs)
        return [(doc_id, score) for doc_id, score, _terms in ranked[:limit]]

    # ------------------------------------------------------------------ logs & suggestions
    def log_search(self, user: User | None, query: str, results: int, *, source: str, mode: str | None = None) -> None:
        normalized = " ".join(query.lower().split())[:300]
        try:
            self.db.add(
                SearchLog(
                    user_id=user.id if user else None,
                    query=query[:300],
                    normalized_query=normalized,
                    results_count=results,
                    source=source,
                    mode=mode,
                )
            )
            self.db.commit()
        except Exception:  # noqa: BLE001 - analytics must never break search
            self.db.rollback()
            logger.warning("Failed to record search log", exc_info=True)

    def suggestions(self, prefix: str, limit: int = 8) -> list[SearchSuggestion]:
        """Popular past queries starting with ``prefix`` (search box autocomplete).

        An empty prefix returns the most popular successful queries overall."""
        term = " ".join(prefix.lower().split())
        if len(term) == 1:
            return []
        rows = self.db.execute(
            select(SearchLog.normalized_query, func.count(SearchLog.id))
            .where(
                SearchLog.normalized_query.startswith(term, autoescape=True),
                SearchLog.results_count > 0,
                SearchLog.source == "search",
            )
            .group_by(SearchLog.normalized_query)
            .order_by(func.count(SearchLog.id).desc())
            .limit(limit)
        ).all()
        return [SearchSuggestion(query=q, count=c) for q, c in rows]
