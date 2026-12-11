"""Bookmark / recent view schemas."""

from pydantic import BaseModel, Field, field_validator

from app.schemas.article import ArticleListItem
from app.schemas.collection import CollectionOut
from app.schemas.common import UTCDateTime


class SavedArticle(BaseModel):
    article: ArticleListItem
    saved_at: UTCDateTime


class RecentView(BaseModel):
    article: ArticleListItem
    viewed_at: UTCDateTime


class BookmarksOut(BaseModel):
    articles: list[SavedArticle]
    collections: list[CollectionOut]
    recent: list[RecentView]


class BookmarkIdsOut(BaseModel):
    article_ids: list[int]
    collection_ids: list[int]


class OutdatedReport(BaseModel):
    reason: str = Field(min_length=3, max_length=1000)

    @field_validator("reason")
    @classmethod
    def _reason(cls, value: str) -> str:
        value = value.strip()
        if len(value) < 3:
            raise ValueError("Tell the author what is outdated")
        return value
