"""Knowledge Health Center schemas."""

from pydantic import BaseModel

from app.models.enums import ArticleStatus
from app.schemas.common import UTCDateTime
from app.schemas.user import UserBrief


class HealthArticle(BaseModel):
    id: int
    title: str
    status: ArticleStatus
    author_id: int
    author_name: str
    category_name: str | None
    updated_at: UTCDateTime
    days_since_update: int


class BrokenLink(BaseModel):
    article_id: int
    article_title: str
    link_text: str
    target: str
    reason: str  # "missing" | "deleted" | "archived"


class DuplicatePair(BaseModel):
    first: HealthArticle
    second: HealthArticle
    similarity: float
    same_title: bool


class CategoryHealth(BaseModel):
    category_id: int | None
    name: str
    total: int
    stale: int
    missing_tags: int
    needs_update: int
    score: int


class HealthTotals(BaseModel):
    total_articles: int
    checked_articles: int
    stale: int
    needs_update: int
    broken_links: int
    articles_with_broken_links: int
    duplicate_pairs: int
    missing_tags: int
    missing_category: int
    stuck_reviews: int


class HealthReportOut(BaseModel):
    id: int | None = None
    score: int
    grade: str
    stale_after_days: int
    generated_at: UTCDateTime
    generated_by: UserBrief | None = None
    totals: HealthTotals
    stale: list[HealthArticle]
    needs_update: list[HealthArticle]
    broken_links: list[BrokenLink]
    duplicates: list[DuplicatePair]
    missing_tags: list[HealthArticle]
    missing_category: list[HealthArticle]
    stuck_reviews: list[HealthArticle]
    categories: list[CategoryHealth]
    recommendations: list[str]


class HealthHistoryPoint(BaseModel):
    id: int
    score: int
    generated_at: UTCDateTime
    stale_count: int
    broken_links_count: int
    duplicate_pairs_count: int
    missing_tags_count: int
