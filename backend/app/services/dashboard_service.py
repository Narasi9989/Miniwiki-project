"""Dashboard aggregation logic."""

from sqlalchemy.orm import Session

from app.models.enums import ArticleStatus
from app.models.user import User
from app.repositories.ai_log_repository import AIQueryLogRepository
from app.repositories.article_repository import ArticleRepository
from app.repositories.category_repository import CategoryRepository
from app.repositories.collection_repository import CollectionRepository
from app.repositories.tag_repository import TagRepository
from app.repositories.user_repository import UserRepository
from app.repositories.version_repository import VersionRepository
from app.schemas.article import ArticleListItem
from app.schemas.dashboard import ActivityItem, CategoryStat, DashboardStats
from app.schemas.user import UserBrief
from app.services.analytics_service import AnalyticsService
from app.services.article_service import ArticleService
from app.services.health_service import HealthService
from app.services.notification_service import NotificationService
from app.services.review_service import ReviewService


class DashboardService:
    def __init__(self, db: Session) -> None:
        self.db = db
        self.articles = ArticleRepository(db)
        self.categories = CategoryRepository(db)
        self.tags = TagRepository(db)
        self.users = UserRepository(db)
        self.versions = VersionRepository(db)
        self.collections = CollectionRepository(db)
        self.ai_logs = AIQueryLogRepository(db)

    def get_stats(self, user: User) -> DashboardStats:
        allowed = ArticleService.visible_statuses(user)
        by_status = self.articles.count_by_status()
        category_counts = self.categories.list_with_counts()
        top_categories = sorted(category_counts, key=lambda row: row[1], reverse=True)[:6]

        total_active = self.articles.count_active()
        needs_update = by_status[ArticleStatus.NEEDS_UPDATE]
        # Same live computation as the Knowledge Health Center (stale content, broken links,
        # duplicates, missing tags, ...), so both pages always show the same score.
        health = HealthService(self.db).compute()
        stale_articles = health.totals.stale
        health_score = health.score

        return DashboardStats(
            total_articles=total_active,
            total_categories=self.categories.count(),
            draft_articles=by_status[ArticleStatus.DRAFT],
            in_review_articles=by_status[ArticleStatus.IN_REVIEW],
            published_articles=by_status[ArticleStatus.PUBLISHED],
            needs_update_articles=needs_update,
            archived_articles=by_status[ArticleStatus.ARCHIVED],
            total_users=self.users.count(),
            total_tags=self.tags.count(),
            total_versions=self.versions.count(),
            contributors=self.articles.count_contributors(),
            collections_count=self.collections.count(),
            ai_usage_count=self.ai_logs.count_since(days=30),
            knowledge_health_score=health_score,
            stale_articles=stale_articles,
            recent_updates=[
                ArticleListItem.model_validate(a) for a in self.articles.recent(limit=6, allowed_statuses=allowed)
            ],
            top_categories=[
                CategoryStat(id=category.id, name=category.name, article_count=count)
                for category, count in top_categories
            ],
            recent_activity=[
                ActivityItem(
                    article_id=v.article_id,
                    article_title=v.article.title,
                    version_no=v.version_no,
                    change_summary=v.change_summary,
                    updated_by=UserBrief.model_validate(v.editor),
                    updated_at=v.updated_at,
                )
                for v in self.versions.recent_activity(limit=8, allowed_statuses=allowed)
            ],
            weekly_activity=AnalyticsService(self.db).weekly_activity(weeks=8),
            my_pending_reviews=ReviewService(self.db).pending_count_for(user),
            unread_notifications=NotificationService(self.db).unread_count(user),
            health_grade=health.grade,
        )

