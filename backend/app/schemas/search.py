"""Advanced search schemas."""

from typing import Literal

from pydantic import BaseModel

from app.schemas.article import ArticleListItem

SearchMode = Literal["fulltext", "semantic", "hybrid"]
SearchSort = Literal["relevance", "updated_at", "created_at", "title"]


class SearchHit(BaseModel):
    article: ArticleListItem
    score: float
    snippet: str
    matched_terms: list[str]


class FacetCount(BaseModel):
    value: str
    label: str
    count: int


class SearchFacets(BaseModel):
    tags: list[FacetCount]
    categories: list[FacetCount]
    statuses: list[FacetCount]
    authors: list[FacetCount]


class SearchResultsOut(BaseModel):
    items: list[SearchHit]
    total: int
    page: int
    size: int
    pages: int
    query: str
    mode: SearchMode
    # What actually ran: "semantic" needs Ollama embeddings, otherwise "lexical-similarity" is used.
    mode_used: str
    note: str | None = None
    facets: SearchFacets
    took_ms: int


class RelatedArticle(BaseModel):
    article: ArticleListItem
    score: float
    reason: str


class SearchSuggestion(BaseModel):
    query: str
    count: int
