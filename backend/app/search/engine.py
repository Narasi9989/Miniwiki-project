"""In-process full-text search index (BM25) and TF-IDF similarity over all active articles.

Why in-process: the app targets SQLite *and* Postgres, and a wiki corpus (hundreds to a few
thousand articles) indexes in milliseconds. The index is cached and rebuilt only when the corpus
changes (article count / latest update / category edits), so most searches reuse it.

Used by:
* Advanced Search      - BM25 ranking with field boosts, snippets and matched terms
* Related documents    - TF-IDF cosine similarity between articles
* Knowledge Health     - near-duplicate detection (sparse similarity via an inverted index)
* Ask the Wiki (RAG)   - extra retrieval candidates when keyword matching finds few
"""

from __future__ import annotations

import math
import re
import threading
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from datetime import datetime

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.article import Article
from app.models.category import Category
from app.models.enums import ArticleStatus

_TOKEN = re.compile(r"[a-z0-9][a-z0-9+#]*")
_MARKDOWN_NOISE = re.compile(r"```.*?```|`[^`]*`|!\[[^\]]*\]\([^)]*\)|\]\([^)]*\)|[#>*_~\[\]|]", re.DOTALL)
_SENTENCE_SPLIT = re.compile(r"(?<=[.!?])\s+|\n+")
_WS = re.compile(r"\s+")

STOPWORDS = frozenset(
    """a about after all also am an and any are as at be been before being but by can could did do does
    doing for from get got had has have how i if in into is it its just me my need of on or our should so
    some than that the their them then there these they this those to up us use used using was we were what
    when where which who whom why will with would you your please tell know explain find want via per vs
    etc yes no not""".split()
)

# Field boosts for BM25 term frequencies.
W_TITLE, W_TAG, W_CATEGORY, W_CONTENT = 3.0, 2.0, 1.5, 1.0
BM25_K1, BM25_B = 1.2, 0.75
# Prefix expansion: a query term also matches index terms that start with it (deploy -> deployment).
PREFIX_MIN_LEN = 4
PREFIX_WEIGHT = 0.5
# Terms present in more than this share of documents carry no signal for similarity.
SIMILARITY_MAX_DF = 0.5
# Duplicate detection: compare documents that share enough of their top-weighted body terms.
DUPLICATE_SIGNATURE_TERMS = 25
DUPLICATE_MIN_SHARED = 0.4
DUPLICATE_MAX_POSTINGS = 200


def stem(token: str) -> str:
    """Tiny suffix stripper (no dependencies): enough to unify plurals and common verb forms."""
    if len(token) > 4 and token.endswith("ies"):
        return token[:-3] + "y"
    if len(token) > 5 and token.endswith("ing"):
        return token[:-3]
    if len(token) > 4 and token.endswith("ed"):
        return token[:-2]
    if len(token) > 4 and token.endswith("es") and token[-3] in "sxz":
        return token[:-2]
    if len(token) > 3 and token.endswith("s") and not token.endswith("ss"):
        return token[:-1]
    return token


def tokenize(text: str) -> list[str]:
    return [stem(t) for t in _TOKEN.findall((text or "").lower()) if t not in STOPWORDS and len(t) > 1]


def plain_text(markdown: str) -> str:
    return _WS.sub(" ", _MARKDOWN_NOISE.sub(" ", markdown or "")).strip()


@dataclass(slots=True)
class IndexedDoc:
    id: int
    title: str
    status: ArticleStatus
    category_id: int | None
    category_name: str | None
    author_id: int
    tags: list[str]
    created_at: datetime
    updated_at: datetime
    plain: str
    tf: Counter = field(default_factory=Counter)  # weighted term frequencies
    length: float = 0.0
    vector: dict[str, float] = field(default_factory=dict)  # L2-normalised TF-IDF
    content_tf: Counter = field(default_factory=Counter)  # body only (duplicate detection)
    content_vector: dict[str, float] = field(default_factory=dict)


@dataclass(slots=True)
class Hit:
    id: int
    score: float
    matched_terms: list[str]


class SearchIndex:
    def __init__(self, docs: list[IndexedDoc]) -> None:
        self.docs: dict[int, IndexedDoc] = {d.id: d for d in docs}
        self.df: Counter = Counter()
        self.postings: dict[str, list[int]] = defaultdict(list)
        self.content_postings: dict[str, list[int]] = defaultdict(list)
        for doc in docs:
            for term in doc.tf:
                self.df[term] += 1
                self.postings[term].append(doc.id)
            for term in doc.content_tf:
                self.content_postings[term].append(doc.id)
        self.n = len(docs)
        self.avg_len = (sum(d.length for d in docs) / self.n) if self.n else 0.0
        self._vocab_sorted = sorted(self.df)
        self._build_vectors()

    # ------------------------------------------------------------------ construction
    @staticmethod
    def build_doc(article: Article) -> IndexedDoc:
        plain = plain_text(article.content)
        tf: Counter = Counter()
        for t in tokenize(article.title):
            tf[t] += W_TITLE
        for tag in article.tag_names:
            for t in tokenize(tag):
                tf[t] += W_TAG
        if article.category:
            for t in tokenize(article.category.name):
                tf[t] += W_CATEGORY
        content_tf = Counter(tokenize(plain))
        for t, c in content_tf.items():
            tf[t] += W_CONTENT * c
        return IndexedDoc(
            id=article.id,
            title=article.title,
            status=article.status,
            category_id=article.category_id,
            category_name=article.category.name if article.category else None,
            author_id=article.created_by,
            tags=list(article.tag_names),
            created_at=article.created_at,
            updated_at=article.updated_at,
            plain=plain,
            tf=tf,
            length=sum(tf.values()),
            content_tf=content_tf,
        )

    def idf(self, term: str) -> float:
        df = self.df.get(term, 0)
        return math.log(1 + (self.n - df + 0.5) / (df + 0.5))

    def _build_vectors(self) -> None:
        for doc in self.docs.values():
            vec = {t: (1 + math.log(w)) * self.idf(t) for t, w in doc.tf.items() if w > 0}
            norm = math.sqrt(sum(v * v for v in vec.values())) or 1.0
            doc.vector = {t: v / norm for t, v in vec.items()}
            # Body-only vector: smoothed idf so terms shared by a pair still carry weight in tiny corpora.
            cvec = {t: (1 + math.log(c)) * (1 + self.idf(t)) for t, c in doc.content_tf.items()}
            cnorm = math.sqrt(sum(v * v for v in cvec.values())) or 1.0
            doc.content_vector = {t: v / cnorm for t, v in cvec.items()}

    # ------------------------------------------------------------------ query expansion
    def expand(self, query: str) -> dict[str, float]:
        """Query terms (weight 1) plus vocabulary terms sharing a prefix (weight PREFIX_WEIGHT)."""
        weights: dict[str, float] = {}
        for term in tokenize(query):
            weights[term] = 1.0
        for term in list(weights):
            if len(term) < PREFIX_MIN_LEN:
                continue
            # binary search the sorted vocabulary for the prefix range
            lo, hi = 0, len(self._vocab_sorted)
            while lo < hi:
                mid = (lo + hi) // 2
                if self._vocab_sorted[mid] < term:
                    lo = mid + 1
                else:
                    hi = mid
            i = lo
            while i < len(self._vocab_sorted) and self._vocab_sorted[i].startswith(term):
                candidate = self._vocab_sorted[i]
                if candidate not in weights:
                    weights[candidate] = PREFIX_WEIGHT
                i += 1
        return weights

    # ------------------------------------------------------------------ ranking
    def bm25(self, query: str, candidate_ids: set[int] | None = None) -> list[Hit]:
        terms = self.expand(query)
        scores: dict[int, float] = defaultdict(float)
        matched: dict[int, set[str]] = defaultdict(set)
        for term, qweight in terms.items():
            postings = self.postings.get(term)
            if not postings:
                continue
            idf = self.idf(term)
            for doc_id in postings:
                if candidate_ids is not None and doc_id not in candidate_ids:
                    continue
                doc = self.docs[doc_id]
                tf = doc.tf[term]
                denom = tf + BM25_K1 * (1 - BM25_B + BM25_B * (doc.length / (self.avg_len or 1)))
                scores[doc_id] += qweight * idf * (tf * (BM25_K1 + 1)) / denom
                matched[doc_id].add(term)
        hits = [Hit(doc_id, round(score, 4), sorted(matched[doc_id])) for doc_id, score in scores.items()]
        hits.sort(key=lambda h: (-h.score, -self.docs[h.id].updated_at.timestamp()))
        return hits

    def text_vector(self, text: str) -> dict[str, float]:
        tf = Counter(tokenize(text))
        vec = {t: (1 + math.log(c)) * self.idf(t) for t, c in tf.items() if t in self.df}
        norm = math.sqrt(sum(v * v for v in vec.values())) or 1.0
        return {t: v / norm for t, v in vec.items()}

    @staticmethod
    def cosine(a: dict[str, float], b: dict[str, float]) -> float:
        if len(a) > len(b):
            a, b = b, a
        return sum(w * b.get(t, 0.0) for t, w in a.items())

    def similar_to(self, doc_id: int, limit: int = 5, candidate_ids: set[int] | None = None) -> list[tuple[int, float]]:
        doc = self.docs.get(doc_id)
        if doc is None:
            return []
        return self._similar_vector(doc.vector, limit, exclude=doc_id, candidate_ids=candidate_ids)

    def similar_to_text(self, text: str, limit: int = 5, candidate_ids: set[int] | None = None) -> list[tuple[int, float]]:
        return self._similar_vector(self.text_vector(text), limit, candidate_ids=candidate_ids)

    def _similar_vector(
        self, vec: dict[str, float], limit: int, exclude: int | None = None, candidate_ids: set[int] | None = None
    ) -> list[tuple[int, float]]:
        scores: dict[int, float] = defaultdict(float)
        max_df = max(2, int(self.n * SIMILARITY_MAX_DF))
        for term, weight in vec.items():
            postings = self.postings.get(term, ())
            if len(postings) > max_df:
                continue
            for other in postings:
                if other == exclude or (candidate_ids is not None and other not in candidate_ids):
                    continue
                scores[other] += weight * self.docs[other].vector.get(term, 0.0)
        ranked = sorted(scores.items(), key=lambda kv: -kv[1])
        return [(i, round(s, 4)) for i, s in ranked[:limit] if s > 0.05]

    def duplicate_pairs(self, threshold: float = 0.75) -> list[tuple[int, int, float]]:
        """Article pairs whose *bodies* have TF-IDF cosine >= threshold.

        Titles are ignored: two articles with different titles but the same body are duplicates.
        Candidate pairs come from each body's top-weighted terms (near-duplicates share most of
        them), and exact cosine is computed only for those candidates - near-linear in practice
        instead of comparing every pair.
        """
        signature_size = DUPLICATE_SIGNATURE_TERMS
        by_term: dict[str, list[int]] = defaultdict(list)
        for doc in self.docs.values():
            top = sorted(doc.content_vector.items(), key=lambda kv: -kv[1])[:signature_size]
            for term, _weight in top:
                by_term[term].append(doc.id)
        shared: Counter = Counter()
        for ids in by_term.values():
            if len(ids) < 2 or len(ids) > DUPLICATE_MAX_POSTINGS:
                continue
            for i, a in enumerate(ids):
                for b in ids[i + 1 :]:
                    shared[(a, b) if a < b else (b, a)] += 1
        found = []
        for (a, b), count in shared.items():
            va, vb = self.docs[a].content_vector, self.docs[b].content_vector
            needed = max(1, int(min(signature_size, len(va), len(vb)) * DUPLICATE_MIN_SHARED))
            if count < needed:
                continue
            sim = self.cosine(va, vb)
            if sim >= threshold:
                found.append((a, b, round(sim, 3)))
        found.sort(key=lambda p: -p[2])
        return found

    # ------------------------------------------------------------------ snippets
    def snippet(self, doc_id: int, query: str, length: int = 220) -> str:
        doc = self.docs.get(doc_id)
        if doc is None:
            return ""
        terms = set(self.expand(query)) if query else set()
        if not terms:
            return doc.plain[:length] + ("…" if len(doc.plain) > length else "")
        best, best_score = "", -1
        for sentence in _SENTENCE_SPLIT.split(doc.plain):
            sentence = sentence.strip()
            if not sentence:
                continue
            score = sum(1 for t in tokenize(sentence) if t in terms)
            if score > best_score:
                best, best_score = sentence, score
        text = best if best_score > 0 else doc.plain
        if len(text) > length:
            text = text[:length].rsplit(" ", 1)[0] + "…"
        return text


# ---------------------------------------------------------------------- cache
_cache_lock = threading.Lock()
_cache: tuple[tuple, SearchIndex] | None = None


def corpus_signature(db: Session) -> tuple:
    count, latest, max_id = db.execute(
        select(func.count(Article.id), func.max(Article.updated_at), func.max(Article.id)).where(
            Article.is_deleted.is_(False)
        )
    ).one()
    categories = db.execute(select(func.count(Category.id), func.max(Category.updated_at))).one()
    return (count, str(latest), max_id, tuple(categories))


def get_index(db: Session) -> SearchIndex:
    """The cached index for the current corpus, rebuilt when articles or categories change."""
    global _cache
    signature = corpus_signature(db)
    with _cache_lock:
        if _cache is not None and _cache[0] == signature:
            return _cache[1]
    articles = db.scalars(select(Article).where(Article.is_deleted.is_(False))).unique().all()
    index = SearchIndex([SearchIndex.build_doc(a) for a in articles])
    with _cache_lock:
        _cache = (signature, index)
    return index


def clear_index_cache() -> None:
    global _cache
    with _cache_lock:
        _cache = None
