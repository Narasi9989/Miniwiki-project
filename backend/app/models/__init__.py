from sqlalchemy import func, select
from sqlalchemy.orm import column_property

from app.models.ai_log import AIQueryLog
from app.models.article import Article, ArticleVersion, Tag, article_tags
from app.models.auth_tokens import PasswordResetToken, RefreshToken
from app.models.category import Category
from app.models.collaboration import Comment, Notification, Review, comment_mentions
from app.models.collection import Collection, collection_articles
from app.models.engagement import ArticleView, Bookmark, CollectionFavorite, SearchLog
from app.models.enums import ArticleStatus, CollectionKind, NotificationType, ReviewStatus, UserRole
from app.models.system import (
    ActivityLog,
    ArticleEmbedding,
    KnowledgeHealthReport,
    SchemaMigration,
    WorkspaceSetting,
)
from app.models.user import User

# Engagement counters on Article. Declared here (after every model is imported) because the
# Article module cannot import Comment/ArticleView without a circular import.
Article.view_count = column_property(
    select(func.count(ArticleView.id)).where(ArticleView.article_id == Article.id).correlate_except(ArticleView).scalar_subquery(),
    deferred=False,
)
Article.comment_count = column_property(
    select(func.count(Comment.id))
    .where(Comment.article_id == Article.id, Comment.is_deleted.is_(False))
    .correlate_except(Comment)
    .scalar_subquery(),
    deferred=False,
)

__all__ = [
    "AIQueryLog",
    "ActivityLog",
    "Article",
    "ArticleEmbedding",
    "ArticleStatus",
    "ArticleVersion",
    "ArticleView",
    "Bookmark",
    "Category",
    "Collection",
    "CollectionFavorite",
    "CollectionKind",
    "Comment",
    "KnowledgeHealthReport",
    "Notification",
    "NotificationType",
    "PasswordResetToken",
    "RefreshToken",
    "Review",
    "ReviewStatus",
    "SchemaMigration",
    "SearchLog",
    "Tag",
    "User",
    "UserRole",
    "WorkspaceSetting",
    "article_tags",
    "collection_articles",
    "comment_mentions",
]
