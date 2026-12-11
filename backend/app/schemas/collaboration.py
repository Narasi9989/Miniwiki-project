"""Schemas for reviews, comments, notifications, activity and the user directory."""

from typing import Any

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.models.enums import ArticleStatus, NotificationType, ReviewStatus, UserRole
from app.schemas.common import UTCDateTime
from app.schemas.user import UserBrief


def _strip(value: str | None) -> str | None:
    if value is None:
        return None
    value = value.strip()
    return value or None


# ------------------------------------------------------------------ directory
class DirectoryUser(BaseModel):
    id: int
    name: str
    role: UserRole
    handle: str
    department: str | None = None


# ------------------------------------------------------------------ reviews
class ReviewRequestCreate(BaseModel):
    reviewer_ids: list[int] = Field(min_length=1, max_length=5)
    message: str | None = Field(default=None, max_length=2000)

    @field_validator("reviewer_ids")
    @classmethod
    def _unique(cls, value: list[int]) -> list[int]:
        return list(dict.fromkeys(value))

    @field_validator("message")
    @classmethod
    def _message(cls, value: str | None) -> str | None:
        return _strip(value)


class ReviewDecision(BaseModel):
    note: str | None = Field(default=None, max_length=2000)

    @field_validator("note")
    @classmethod
    def _note(cls, value: str | None) -> str | None:
        return _strip(value)


class ReviewArticle(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    title: str
    status: ArticleStatus


class ReviewOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    article: ReviewArticle
    requester: UserBrief
    reviewer: UserBrief
    status: ReviewStatus
    message: str | None
    decision_note: str | None
    article_version_no: int
    created_at: UTCDateTime
    decided_at: UTCDateTime | None


class ReviewQueueOut(BaseModel):
    items: list[ReviewOut]
    counts: dict[str, int]


# ------------------------------------------------------------------ comments
class CommentCreate(BaseModel):
    body: str = Field(min_length=1, max_length=5000)
    parent_id: int | None = Field(default=None, gt=0)

    @field_validator("body")
    @classmethod
    def _body(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("Comment cannot be empty")
        return value.strip()


class CommentUpdate(BaseModel):
    body: str | None = Field(default=None, min_length=1, max_length=5000)
    is_resolved: bool | None = None

    @field_validator("body")
    @classmethod
    def _body(cls, value: str | None) -> str | None:
        if value is not None and not value.strip():
            raise ValueError("Comment cannot be empty")
        return value.strip() if value is not None else None


class CommentOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    article_id: int
    parent_id: int | None
    author: UserBrief
    body: str
    is_resolved: bool
    mentions: list[UserBrief]
    created_at: UTCDateTime
    updated_at: UTCDateTime
    replies: list["CommentOut"] = []


# ------------------------------------------------------------------ notifications
class NotificationOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    type: NotificationType
    title: str
    message: str | None
    link: str | None
    actor: UserBrief | None
    article_id: int | None
    is_read: bool
    created_at: UTCDateTime


class NotificationPage(BaseModel):
    items: list[NotificationOut]
    total: int
    unread_count: int
    page: int
    size: int
    pages: int


class UnreadCount(BaseModel):
    unread_count: int


# ------------------------------------------------------------------ activity
class ActivityOut(BaseModel):
    id: int
    actor: UserBrief | None
    action: str
    entity_type: str
    entity_id: int | None
    article_id: int | None
    article_title: str | None = None
    message: str
    details: dict[str, Any] | None = None
    created_at: UTCDateTime
