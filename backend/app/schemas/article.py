"""Article schemas."""

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.models.enums import ArticleStatus
from app.schemas.category import CategoryBrief
from app.schemas.common import UTCDateTime
from app.schemas.user import UserBrief
from app.utils.text import is_valid_tag, normalize_tag

ArticleSortField = Literal["title", "created_at", "updated_at", "status"]

MAX_TAGS = 15


def _clean_tags(values: list[str] | None) -> list[str] | None:
    if values is None:
        return None
    cleaned: list[str] = []
    for raw in values:
        name = normalize_tag(raw)
        if not name:
            continue
        if not is_valid_tag(name):
            raise ValueError(
                f"Invalid tag '{raw}'. Tags must be 1-40 characters using letters, numbers, spaces, . + # _ -"
            )
        if name not in cleaned:
            cleaned.append(name)
    if len(cleaned) > MAX_TAGS:
        raise ValueError(f"An article can have at most {MAX_TAGS} tags")
    return cleaned


def _clean_title(value: str) -> str:
    value = " ".join(value.split())
    if len(value) < 3:
        raise ValueError("Title must have at least 3 characters")
    return value


class ArticleCreate(BaseModel):
    title: str = Field(min_length=3, max_length=200, examples=["How to request VPN access"])
    content: str = Field(min_length=1, max_length=200_000, examples=["## Steps\n1. Open the IT portal..."])
    category_id: int | None = Field(default=None, gt=0)
    tags: list[str] = Field(default_factory=list, examples=[["vpn", "it", "onboarding"]])
    status: ArticleStatus = ArticleStatus.DRAFT

    @field_validator("title")
    @classmethod
    def _title(cls, value: str) -> str:
        return _clean_title(value)

    @field_validator("content")
    @classmethod
    def _content(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("Content cannot be empty")
        return value

    @field_validator("tags")
    @classmethod
    def _tags(cls, value: list[str]) -> list[str]:
        return _clean_tags(value) or []


class ArticleUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=3, max_length=200)
    content: str | None = Field(default=None, min_length=1, max_length=200_000)
    category_id: int | None = Field(default=None, gt=0)
    tags: list[str] | None = None
    status: ArticleStatus | None = None
    change_summary: str | None = Field(default=None, max_length=500, examples=["Clarified approval steps"])
    # Optimistic locking: the article's version_count when the editor opened it. When someone else
    # saved in between, the update is refused with 409 CONFLICT instead of silently overwriting.
    # Omit it (or resend with the latest version_count) to save anyway.
    base_version_count: int | None = Field(default=None, ge=0)

    @field_validator("title")
    @classmethod
    def _title(cls, value: str | None) -> str | None:
        return _clean_title(value) if value is not None else None

    @field_validator("content")
    @classmethod
    def _content(cls, value: str | None) -> str | None:
        if value is not None and not value.strip():
            raise ValueError("Content cannot be empty")
        return value

    @field_validator("tags")
    @classmethod
    def _tags(cls, value: list[str] | None) -> list[str] | None:
        return _clean_tags(value)

    @field_validator("change_summary")
    @classmethod
    def _summary(cls, value: str | None) -> str | None:
        return value.strip() or None if value is not None else None


class ArticleListItem(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    title: str
    excerpt: str
    status: ArticleStatus
    category: CategoryBrief | None
    author: UserBrief
    tags: list[str]
    created_at: UTCDateTime
    updated_at: UTCDateTime

    @field_validator("tags", mode="before")
    @classmethod
    def _tag_names(cls, value: Any) -> list[str]:
        return [getattr(item, "name", item) for item in value or []]


class ArticleOut(ArticleListItem):
    content: str
    version_count: int = 0
    view_count: int = 0
    comment_count: int = 0
    last_editor: UserBrief | None = None
