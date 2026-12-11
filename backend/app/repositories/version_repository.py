"""Data access for article versions."""

from collections.abc import Sequence

from sqlalchemy import func, select
from sqlalchemy.orm import Session, joinedload

from app.models.article import Article, ArticleVersion
from app.models.enums import ArticleStatus


class VersionRepository:
    def __init__(self, db: Session) -> None:
        self.db = db

    def list_for_article(self, article_id: int) -> list[ArticleVersion]:
        stmt = (
            select(ArticleVersion)
            .where(ArticleVersion.article_id == article_id)
            .order_by(ArticleVersion.version_no.desc())
        )
        return list(self.db.scalars(stmt).unique().all())

    def get_for_article(self, article_id: int, version_id: int) -> ArticleVersion | None:
        stmt = select(ArticleVersion).where(
            ArticleVersion.article_id == article_id, ArticleVersion.id == version_id
        )
        return self.db.scalars(stmt).unique().first()

    def get_by_number(self, article_id: int, version_no: int) -> ArticleVersion | None:
        stmt = select(ArticleVersion).where(
            ArticleVersion.article_id == article_id, ArticleVersion.version_no == version_no
        )
        return self.db.scalars(stmt).unique().first()

    def next_version_no(self, article_id: int) -> int:
        current = self.db.scalar(
            select(func.max(ArticleVersion.version_no)).where(ArticleVersion.article_id == article_id)
        )
        return (current or 0) + 1

    def count(self) -> int:
        return self.db.scalar(select(func.count(ArticleVersion.id))) or 0

    def recent_activity(
        self, limit: int = 8, allowed_statuses: Sequence[ArticleStatus] | None = None
    ) -> list[ArticleVersion]:
        stmt = (
            select(ArticleVersion)
            .join(Article, Article.id == ArticleVersion.article_id)
            .where(Article.is_deleted.is_(False))
            .options(joinedload(ArticleVersion.article))
            .order_by(ArticleVersion.updated_at.desc(), ArticleVersion.id.desc())
            .limit(limit)
        )
        if allowed_statuses:
            stmt = stmt.where(Article.status.in_(list(allowed_statuses)))
        return list(self.db.scalars(stmt).unique().all())

    def add(self, version: ArticleVersion) -> ArticleVersion:
        self.db.add(version)
        self.db.flush()
        return version
