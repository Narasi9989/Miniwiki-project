"""Tag business logic."""

from sqlalchemy.orm import Session

from app.repositories.tag_repository import TagRepository
from app.schemas.tag import TagOut


class TagService:
    def __init__(self, db: Session) -> None:
        self.tags = TagRepository(db)

    def list_tags(self, search: str | None = None, limit: int = 100) -> list[TagOut]:
        return [
            TagOut(id=tag.id, name=tag.name, article_count=count)
            for tag, count in self.tags.list_with_counts(search, limit)
        ]
