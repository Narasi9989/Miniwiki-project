"""Data access for tags."""

from sqlalchemy import and_, func, select
from sqlalchemy.orm import Session

from app.models.article import Article, Tag, article_tags


class TagRepository:
    def __init__(self, db: Session) -> None:
        self.db = db

    def get_by_names(self, names: list[str]) -> list[Tag]:
        if not names:
            return []
        return list(self.db.scalars(select(Tag).where(Tag.name.in_(names))).all())

    def get_or_create_many(self, names: list[str]) -> list[Tag]:
        existing = {tag.name: tag for tag in self.get_by_names(names)}
        result: list[Tag] = []
        for name in names:
            tag = existing.get(name)
            if tag is None:
                tag = Tag(name=name)
                self.db.add(tag)
                existing[name] = tag
            result.append(tag)
        self.db.flush()
        return result

    def list_with_counts(self, search: str | None = None, limit: int = 100) -> list[tuple[Tag, int]]:
        stmt = (
            select(Tag, func.count(Article.id))
            .outerjoin(article_tags, article_tags.c.tag_id == Tag.id)
            .outerjoin(Article, and_(Article.id == article_tags.c.article_id, Article.is_deleted.is_(False)))
            .group_by(Tag.id)
            .order_by(func.count(Article.id).desc(), Tag.name.asc())
            .limit(limit)
        )
        if search:
            stmt = stmt.where(Tag.name.icontains(search.lower(), autoescape=True))
        return [(row[0], row[1]) for row in self.db.execute(stmt).all()]

    def count(self) -> int:
        return self.db.scalar(select(func.count(Tag.id))) or 0
