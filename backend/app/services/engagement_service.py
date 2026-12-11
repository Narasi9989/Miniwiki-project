"""Bookmarks, favourite collections, recent views and "report outdated"."""

from datetime import timedelta

from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from app.core.exceptions import NotFoundException
from app.core.logging_config import get_logger
from app.models.article import Article
from app.models.collection import Collection
from app.models.engagement import ArticleView, Bookmark, CollectionFavorite
from app.models.enums import NotificationType, UserRole
from app.models.user import User
from app.schemas.article import ArticleListItem
from app.schemas.engagement import BookmarkIdsOut, BookmarksOut, RecentView, SavedArticle
from app.services.activity_service import ActivityService
from app.services.article_service import ArticleService
from app.services.collection_service import CollectionService
from app.services.notification_service import NotificationService
from app.utils.time import utcnow

logger = get_logger(__name__)

# Repeated opens of the same article by the same user within this window count as one view.
VIEW_DEDUPE_MINUTES = 30


class EngagementService:
    def __init__(self, db: Session) -> None:
        self.db = db
        self.articles = ArticleService(db)

    # ------------------------------------------------------------------ views
    def record_view(self, user: User, article_id: int) -> None:
        """Best-effort; never fails the request that triggered it."""
        try:
            recent = self.db.scalar(
                select(ArticleView)
                .where(
                    ArticleView.user_id == user.id,
                    ArticleView.article_id == article_id,
                    ArticleView.viewed_at >= utcnow() - timedelta(minutes=VIEW_DEDUPE_MINUTES),
                )
                .limit(1)
            )
            if recent is None:
                self.db.add(ArticleView(user_id=user.id, article_id=article_id))
                self.db.commit()
        except Exception:  # noqa: BLE001
            self.db.rollback()
            logger.warning("Failed to record article view", exc_info=True)

    def recent_views(self, user: User, limit: int = 10) -> list[RecentView]:
        allowed = ArticleService.visible_statuses(user)
        stmt = (
            select(ArticleView.article_id, func.max(ArticleView.viewed_at).label("last"))
            .join(Article, Article.id == ArticleView.article_id)
            .where(ArticleView.user_id == user.id, Article.is_deleted.is_(False))
            .group_by(ArticleView.article_id)
            .order_by(func.max(ArticleView.viewed_at).desc())
            .limit(limit)
        )
        if allowed:
            stmt = stmt.where(Article.status.in_(allowed))
        rows = self.db.execute(stmt).all()
        articles = {a.id: a for a in self.db.scalars(select(Article).where(Article.id.in_([r[0] for r in rows]))).unique()}
        return [
            RecentView(article=ArticleListItem.model_validate(articles[aid]), viewed_at=last)
            for aid, last in rows
            if aid in articles
        ]

    # ------------------------------------------------------------------ bookmarks
    def bookmark(self, user: User, article_id: int) -> None:
        self.articles.get_visible_article(article_id, user)
        exists = self.db.scalar(select(Bookmark).where(Bookmark.user_id == user.id, Bookmark.article_id == article_id))
        if exists is None:
            self.db.add(Bookmark(user_id=user.id, article_id=article_id))
            self.db.commit()

    def unbookmark(self, user: User, article_id: int) -> None:
        self.db.execute(delete(Bookmark).where(Bookmark.user_id == user.id, Bookmark.article_id == article_id))
        self.db.commit()

    def favorite_collection(self, user: User, collection_id: int) -> None:
        if self.db.get(Collection, collection_id) is None:
            raise NotFoundException(f"Collection {collection_id} not found")
        exists = self.db.scalar(
            select(CollectionFavorite).where(
                CollectionFavorite.user_id == user.id, CollectionFavorite.collection_id == collection_id
            )
        )
        if exists is None:
            self.db.add(CollectionFavorite(user_id=user.id, collection_id=collection_id))
            self.db.commit()

    def unfavorite_collection(self, user: User, collection_id: int) -> None:
        self.db.execute(
            delete(CollectionFavorite).where(
                CollectionFavorite.user_id == user.id, CollectionFavorite.collection_id == collection_id
            )
        )
        self.db.commit()

    def ids(self, user: User) -> BookmarkIdsOut:
        return BookmarkIdsOut(
            article_ids=list(self.db.scalars(select(Bookmark.article_id).where(Bookmark.user_id == user.id))),
            collection_ids=list(
                self.db.scalars(select(CollectionFavorite.collection_id).where(CollectionFavorite.user_id == user.id))
            ),
        )

    def overview(self, user: User) -> BookmarksOut:
        allowed = ArticleService.visible_statuses(user)
        bookmarks = self.db.scalars(
            select(Bookmark)
            .join(Article, Article.id == Bookmark.article_id)
            .where(Bookmark.user_id == user.id, Article.is_deleted.is_(False))
            .order_by(Bookmark.created_at.desc())
        ).unique().all()
        saved = [
            SavedArticle(article=ArticleListItem.model_validate(b.article), saved_at=b.created_at)
            for b in bookmarks
            if not allowed or b.article.status in allowed
        ]
        favorites = self.db.scalars(
            select(CollectionFavorite).where(CollectionFavorite.user_id == user.id).order_by(CollectionFavorite.created_at.desc())
        ).unique().all()
        collection_service = CollectionService(self.db)
        return BookmarksOut(
            articles=saved,
            collections=[collection_service._to_out(f.collection) for f in favorites],  # noqa: SLF001
            recent=self.recent_views(user),
        )

    # ------------------------------------------------------------------ outdated reports
    def report_outdated(self, user: User, article_id: int, reason: str) -> None:
        """Any reader can flag an article as outdated: author + admins are notified (status unchanged,
        so viewers keep access until an editor acts)."""
        article = self.articles.get_visible_article(article_id, user)
        admins = list(self.db.scalars(select(User.id).where(User.role == UserRole.ADMIN)))
        NotificationService(self.db).notify(
            [article.created_by, *admins],
            NotificationType.OUTDATED_REPORT,
            f"{user.name} reported “{article.title}” as outdated",
            message=reason,
            link=f"/articles/{article.id}",
            actor=user,
            article_id=article.id,
        )
        ActivityService(self.db).log(
            user,
            "article.reported_outdated",
            f"reported “{article.title}” as outdated: {reason}",
            entity_type="article",
            entity_id=article.id,
            article_id=article.id,
        )
        self.db.commit()
