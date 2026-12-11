"""Collections: user-curated groupings of articles (e.g. "Onboarding", "Runbooks").

Minimal for this phase: a named, described, owned collection with an ordered set of articles.
Collection templates and richer workflows build on this same table in a later phase.
"""

from __future__ import annotations

from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import Column, DateTime, Enum, ForeignKey, Integer, String, Table, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base
from app.models.enums import CollectionKind
from app.utils.time import utcnow

if TYPE_CHECKING:
    from app.models.article import Article
    from app.models.user import User

collection_articles = Table(
    "collection_articles",
    Base.metadata,
    Column("collection_id", Integer, ForeignKey("collections.id", ondelete="CASCADE"), primary_key=True),
    Column("article_id", Integer, ForeignKey("articles.id", ondelete="CASCADE"), primary_key=True),
    Column("position", Integer, nullable=False, default=0),
    UniqueConstraint("collection_id", "article_id", name="uq_collection_article"),
)


class Collection(Base):
    __tablename__ = "collections"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    name: Mapped[str] = mapped_column(String(150), unique=True, nullable=False, index=True)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    kind: Mapped[CollectionKind] = mapped_column(
        Enum(CollectionKind, name="collection_kind", native_enum=False, length=20, validate_strings=True),
        default=CollectionKind.CUSTOM,
        nullable=False,
    )
    icon: Mapped[str | None] = mapped_column(String(40), nullable=True)
    color: Mapped[str | None] = mapped_column(String(20), nullable=True)
    created_by: Mapped[int] = mapped_column(ForeignKey("users.id"), nullable=False, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, onupdate=utcnow, nullable=False)

    owner: Mapped[User] = relationship(lazy="joined")
    articles: Mapped[list[Article]] = relationship(
        secondary=collection_articles, order_by=collection_articles.c.position, lazy="selectin"
    )

    def __repr__(self) -> str:
        return f"<Collection id={self.id} name={self.name!r}>"
