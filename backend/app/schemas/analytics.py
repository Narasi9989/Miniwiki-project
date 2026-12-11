"""Analytics module schemas."""

from datetime import date

from pydantic import BaseModel

from app.models.enums import ArticleStatus
from app.schemas.common import UTCDateTime
from app.schemas.user import UserBrief


class AnalyticsTotals(BaseModel):
    views: int
    unique_viewers: int
    searches: int
    zero_result_searches: int
    articles_created: int
    edits: int
    comments: int
    reviews_completed: int
    ai_requests: int


class ViewedArticle(BaseModel):
    article_id: int
    title: str
    status: ArticleStatus
    category: str | None
    views: int
    unique_viewers: int


class SearchTopic(BaseModel):
    query: str
    count: int
    avg_results: float
    zero_results: int


class ContributorStat(BaseModel):
    user: UserBrief
    articles_created: int
    edits: int
    comments: int
    reviews: int
    score: int


class GrowthPoint(BaseModel):
    period_start: date
    created: int
    total: int


class CategoryCount(BaseModel):
    category_id: int | None
    name: str
    total: int
    published: int


class DailyPoint(BaseModel):
    day: date
    views: int
    edits: int
    searches: int


class WeeklyActivityPoint(BaseModel):
    week_start: date
    created: int
    edited: int
    comments: int
    reviews: int


class AnalyticsOut(BaseModel):
    days: int
    totals: AnalyticsTotals
    most_viewed: list[ViewedArticle]
    top_searches: list[SearchTopic]
    top_contributors: list[ContributorStat]
    growth: list[GrowthPoint]
    categories: list[CategoryCount]
    daily: list[DailyPoint]
    status_breakdown: dict[str, int]


class FailedQuery(BaseModel):
    query: str
    count: int
    last_seen: UTCDateTime


class ThinCategory(BaseModel):
    category_id: int
    name: str
    published: int
    total: int


class KnowledgeGapsOut(BaseModel):
    failed_searches: list[FailedQuery]
    unanswered_questions: list[FailedQuery]
    thin_categories: list[ThinCategory]
    untagged_articles: int
