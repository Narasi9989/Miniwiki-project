"""Data access for collections (named groupings of articles)."""

from sqlalchemy import and_, func, select
from sqlalchemy.orm import Session

from app.models.article import Article
from app.models.collection import Collection, collection_articles


class CollectionRepository:
    def __init__(self, db: Session) -> None:
        self.db = db

    def get_by_id(self, collection_id: int) -> Collection | None:
        return self.db.get(Collection, collection_id)

    def get_by_name(self, name: str) -> Collection | None:
        return self.db.scalar(select(Collection).where(func.lower(Collection.name) == name.lower()))

    def list_with_counts(self, statuses: list | None = None) -> list[tuple[Collection, int]]:
        """Collections with the number of non-deleted articles in each (optionally only these statuses)."""
        visible = and_(Article.id == collection_articles.c.article_id, Article.is_deleted.is_(False))
        if statuses:
            visible = and_(visible, Article.status.in_(statuses))
        stmt = (
            select(Collection, func.count(Article.id))
            .outerjoin(collection_articles, collection_articles.c.collection_id == Collection.id)
            .outerjoin(Article, visible)
            .group_by(Collection.id)
            .order_by(Collection.name.asc())
        )
        return [(row[0], row[1]) for row in self.db.execute(stmt).all()]

    def count(self) -> int:
        return self.db.scalar(select(func.count(Collection.id))) or 0

    def add(self, collection: Collection) -> Collection:
        self.db.add(collection)
        self.db.flush()
        return collection

    def delete(self, collection: Collection) -> None:
        self.db.delete(collection)
        self.db.flush()

    def add_article(self, collection: Collection, article: Article) -> None:
        if article not in collection.articles:
            next_position = len(collection.articles)
            self.db.execute(
                collection_articles.insert().values(
                    collection_id=collection.id, article_id=article.id, position=next_position
                )
            )
            self.db.flush()
            self.db.refresh(collection)

    def remove_article(self, collection: Collection, article: Article) -> None:
        self.db.execute(
            collection_articles.delete().where(
                collection_articles.c.collection_id == collection.id,
                collection_articles.c.article_id == article.id,
            )
        )
        self.db.flush()
        self.db.refresh(collection)
