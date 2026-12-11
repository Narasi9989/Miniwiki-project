"""Data access for articles: filtering, searching, sorting and pagination."""

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.models.article import Article, Tag
from app.models.category import Category
from app.models.enums import ArticleStatus


@dataclass(slots=True)
class ArticleFilter:
    keyword: str | None = None
    title: str | None = None
    category_id: int | None = None
    category: str | None = None
    tag: str | None = None
    status: ArticleStatus | None = None
    author_id: int | None = None
    allowed_statuses: Sequence[ArticleStatus] | None = None


SORTABLE_COLUMNS: dict[str, Any] = {
    "title": func.lower(Article.title),
    "created_at": Article.created_at,
    "updated_at": Article.updated_at,
    "status": Article.status,
}


class ArticleRepository:
    def __init__(self, db: Session) -> None:
        self.db = db

    def get_by_id(self, article_id: int, include_deleted: bool = False) -> Article | None:
        stmt = select(Article).where(Article.id == article_id)
        if not include_deleted:
            stmt = stmt.where(Article.is_deleted.is_(False))
        return self.db.scalars(stmt).unique().first()

    @staticmethod
    def _conditions(filters: ArticleFilter) -> list[Any]:
        conditions: list[Any] = [Article.is_deleted.is_(False)]

        if filters.allowed_statuses:
            conditions.append(Article.status.in_(list(filters.allowed_statuses)))
        if filters.status:
            conditions.append(Article.status == filters.status)
        if filters.category_id:
            conditions.append(Article.category_id == filters.category_id)
        if filters.category:
            term = filters.category.strip()
            if term.isdigit():
                conditions.append(Article.category_id == int(term))
            else:
                conditions.append(Article.category.has(Category.name.icontains(term, autoescape=True)))
        if filters.tag:
            conditions.append(Article.tags.any(Tag.name.icontains(filters.tag.strip().lower(), autoescape=True)))
        if filters.title:
            conditions.append(Article.title.icontains(filters.title.strip(), autoescape=True))
        if filters.author_id:
            conditions.append(Article.created_by == filters.author_id)
        if filters.keyword:
            term = filters.keyword.strip()
            conditions.append(
                or_(
                    Article.title.icontains(term, autoescape=True),
                    Article.content.icontains(term, autoescape=True),
                    Article.tags.any(Tag.name.icontains(term.lower(), autoescape=True)),
                    Article.category.has(Category.name.icontains(term, autoescape=True)),
                )
            )
        return conditions

    def find(
        self,
        filters: ArticleFilter,
        *,
        page: int,
        size: int,
        sort_by: str = "updated_at",
        sort_order: str = "desc",
    ) -> tuple[list[Article], int]:
        conditions = self._conditions(filters)
        total = self.db.scalar(select(func.count(Article.id)).where(*conditions)) or 0

        column = SORTABLE_COLUMNS.get(sort_by, Article.updated_at)
        ordering = column.asc() if sort_order == "asc" else column.desc()
        stmt = (
            select(Article)
            .where(*conditions)
            .order_by(ordering, Article.id.desc())
            .offset((page - 1) * size)
            .limit(size)
        )
        return list(self.db.scalars(stmt).unique().all()), total

    def count_active(self) -> int:
        return self.db.scalar(select(func.count(Article.id)).where(Article.is_deleted.is_(False))) or 0

    def count_matching(self, filters: ArticleFilter) -> int:
        """Exact count for a filter, used by deterministic (non-LLM) answers such as 'how many ... articles'."""
        conditions = self._conditions(filters)
        return self.db.scalar(select(func.count(Article.id)).where(*conditions)) or 0

    def find_matching(self, filters: ArticleFilter, *, limit: int = 20) -> list[Article]:
        """All articles for a filter (no pagination metadata), for deterministic 'list ... articles' answers."""
        conditions = self._conditions(filters)
        stmt = select(Article).where(*conditions).order_by(Article.updated_at.desc()).limit(limit)
        return list(self.db.scalars(stmt).unique().all())

    def count_by_status(self) -> dict[ArticleStatus, int]:
        rows = self.db.execute(
            select(Article.status, func.count(Article.id))
            .where(Article.is_deleted.is_(False))
            .group_by(Article.status)
        ).all()
        counts = {status: 0 for status in ArticleStatus}
        for status, count in rows:
            counts[ArticleStatus(status)] = count
        return counts

    def recent(self, limit: int = 6, allowed_statuses: Sequence[ArticleStatus] | None = None) -> list[Article]:
        stmt = select(Article).where(Article.is_deleted.is_(False))
        if allowed_statuses:
            stmt = stmt.where(Article.status.in_(list(allowed_statuses)))
        stmt = stmt.order_by(Article.updated_at.desc(), Article.id.desc()).limit(limit)
        return list(self.db.scalars(stmt).unique().all())

    def count_contributors(self) -> int:
        """Distinct authors of currently active (non-deleted) articles."""
        return (
            self.db.scalar(
                select(func.count(func.distinct(Article.created_by))).where(Article.is_deleted.is_(False))
            )
            or 0
        )

    def count_stale(self, since: Any) -> int:
        """Active, non-archived articles whose content has not been touched since ``since``."""
        return (
            self.db.scalar(
                select(func.count(Article.id)).where(
                    Article.is_deleted.is_(False),
                    Article.status != ArticleStatus.ARCHIVED,
                    Article.updated_at < since,
                )
            )
            or 0
        )

    def add(self, article: Article) -> Article:
        self.db.add(article)
        self.db.flush()
        return article
