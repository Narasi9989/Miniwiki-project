"""Dashboard schemas."""

from pydantic import BaseModel

from app.schemas.analytics import WeeklyActivityPoint
from app.schemas.article import ArticleListItem
from app.schemas.common import UTCDateTime
from app.schemas.user import UserBrief


class CategoryStat(BaseModel):
    id: int
    name: str
    article_count: int


class ActivityItem(BaseModel):
    article_id: int
    article_title: str
    version_no: int
    change_summary: str | None
    updated_by: UserBrief
    updated_at: UTCDateTime


class DashboardStats(BaseModel):
    total_articles: int
    total_categories: int
    draft_articles: int
    in_review_articles: int
    published_articles: int
    needs_update_articles: int
    archived_articles: int
    total_users: int
    total_tags: int
    total_versions: int
    contributors: int
    collections_count: int
    ai_usage_count: int
    knowledge_health_score: int
    stale_articles: int
    recent_updates: list[ArticleListItem]
    top_categories: list[CategoryStat]
    recent_activity: list[ActivityItem]
    # Enterprise dashboard additions
    weekly_activity: list[WeeklyActivityPoint] = []
    my_pending_reviews: int = 0
    unread_notifications: int = 0
    health_grade: str | None = None
