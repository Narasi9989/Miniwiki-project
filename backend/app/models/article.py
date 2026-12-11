"""Article, Tag, ArticleTags association and ArticleVersion models."""

from __future__ import annotations

from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import (
    Boolean,
    Column,
    DateTime,
    Enum,
    ForeignKey,
    Integer,
    String,
    Table,
    Text,
    UniqueConstraint,
    func,
    select,
)
from sqlalchemy.orm import Mapped, column_property, mapped_column, relationship

from app.database.base import Base
from app.models.enums import ArticleStatus
from app.utils.text import make_excerpt
from app.utils.time import utcnow

if TYPE_CHECKING:
    from app.models.category import Category
    from app.models.user import User


article_tags = Table(
    "article_tags",
    Base.metadata,
    Column("article_id", Integer, ForeignKey("articles.id", ondelete="CASCADE"), primary_key=True),
    Column("tag_id", Integer, ForeignKey("tags.id", ondelete="CASCADE"), primary_key=True),
)


class Tag(Base):
    __tablename__ = "tags"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    name: Mapped[str] = mapped_column(String(50), unique=True, nullable=False, index=True)

    articles: Mapped[list[Article]] = relationship(secondary=article_tags, back_populates="tags")

    def __repr__(self) -> str:
        return f"<Tag {self.name!r}>"


class ArticleVersion(Base):
    __tablename__ = "article_versions"
    __table_args__ = (UniqueConstraint("article_id", "version_no", name="uq_article_version_no"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    article_id: Mapped[int] = mapped_column(
        ForeignKey("articles.id", ondelete="CASCADE"), nullable=False, index=True
    )
    version_no: Mapped[int] = mapped_column(Integer, nullable=False)
    title_snapshot: Mapped[str] = mapped_column(String(200), nullable=False)
    content_snapshot: Mapped[str] = mapped_column(Text, nullable=False)
    updated_by: Mapped[int] = mapped_column(ForeignKey("users.id"), nullable=False, index=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, nullable=False)
    change_summary: Mapped[str | None] = mapped_column(String(500), nullable=True)

    article: Mapped[Article] = relationship(back_populates="versions")
    editor: Mapped[User] = relationship(lazy="joined")

    def __repr__(self) -> str:
        return f"<ArticleVersion article={self.article_id} v{self.version_no}>"


class Article(Base):
    __tablename__ = "articles"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    title: Mapped[str] = mapped_column(String(200), nullable=False, index=True)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[ArticleStatus] = mapped_column(
        Enum(ArticleStatus, name="article_status", native_enum=False, length=20, validate_strings=True),
        default=ArticleStatus.DRAFT,
        nullable=False,
        index=True,
    )
    category_id: Mapped[int | None] = mapped_column(
        ForeignKey("categories.id", ondelete="SET NULL"), nullable=True, index=True
    )
    created_by: Mapped[int] = mapped_column(ForeignKey("users.id"), nullable=False, index=True)
    # Last modified metadata: who made the most recent edit (None until the first edit).
    last_edited_by: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, onupdate=utcnow, nullable=False)
    is_deleted: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False, index=True)

    category: Mapped[Category | None] = relationship(back_populates="articles", lazy="joined")
    author: Mapped[User] = relationship(back_populates="articles", lazy="joined", foreign_keys=[created_by])
    last_editor: Mapped[User | None] = relationship(lazy="joined", foreign_keys=[last_edited_by])
    tags: Mapped[list[Tag]] = relationship(
        secondary=article_tags,
        back_populates="articles",
        lazy="selectin",
        order_by="Tag.name",
    )
    versions: Mapped[list[ArticleVersion]] = relationship(
        back_populates="article",
        cascade="all, delete-orphan",
        order_by="ArticleVersion.version_no",
    )

    version_count: Mapped[int] = column_property(
        select(func.count(ArticleVersion.id))
        .where(ArticleVersion.article_id == id)
        .correlate_except(ArticleVersion)
        .scalar_subquery(),
        deferred=False,
    )

    @property
    def excerpt(self) -> str:
        return make_excerpt(self.content)

    @property
    def tag_names(self) -> list[str]:
        return [tag.name for tag in self.tags]

    def __repr__(self) -> str:
        return f"<Article id={self.id} title={self.title!r} status={self.status.value}>"
