"""Data access for categories."""

from sqlalchemy import and_, func, select, update
from sqlalchemy.orm import Session

from app.models.article import Article
from app.models.category import Category


class CategoryRepository:
    def __init__(self, db: Session) -> None:
        self.db = db

    def get_by_id(self, category_id: int) -> Category | None:
        return self.db.get(Category, category_id)

    def get_by_name(self, name: str) -> Category | None:
        return self.db.scalar(select(Category).where(func.lower(Category.name) == name.lower()))

    def list_with_counts(self, search: str | None = None) -> list[tuple[Category, int]]:
        stmt = (
            select(Category, func.count(Article.id))
            .outerjoin(Article, and_(Article.category_id == Category.id, Article.is_deleted.is_(False)))
            .group_by(Category.id)
            .order_by(Category.name.asc())
        )
        if search:
            stmt = stmt.where(Category.name.icontains(search, autoescape=True))
        return [(row[0], row[1]) for row in self.db.execute(stmt).all()]

    def active_article_count(self, category_id: int) -> int:
        return (
            self.db.scalar(
                select(func.count(Article.id)).where(
                    Article.category_id == category_id, Article.is_deleted.is_(False)
                )
            )
            or 0
        )

    def detach_articles(self, category_id: int) -> None:
        self.db.execute(update(Article).where(Article.category_id == category_id).values(category_id=None))

    def count(self) -> int:
        return self.db.scalar(select(func.count(Category.id))) or 0

    def add(self, category: Category) -> Category:
        self.db.add(category)
        self.db.flush()
        return category

    def delete(self, category: Category) -> None:
        self.db.delete(category)
        self.db.flush()
