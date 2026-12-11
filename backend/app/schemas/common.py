"""Shared schema primitives."""

from datetime import UTC, datetime
from math import ceil
from typing import Annotated, Generic, Literal, TypeVar

from pydantic import BaseModel, PlainSerializer


def _serialize_datetime(value: datetime) -> str:
    if value.tzinfo is None:
        value = value.replace(tzinfo=UTC)
    return value.isoformat()


UTCDateTime = Annotated[datetime, PlainSerializer(_serialize_datetime, return_type=str, when_used="json")]

SortOrder = Literal["asc", "desc"]

T = TypeVar("T")


class Page(BaseModel, Generic[T]):
    """Paginated collection response."""

    items: list[T]
    total: int
    page: int
    size: int
    pages: int

    @staticmethod
    def total_pages(total: int, size: int) -> int:
        return ceil(total / size) if size else 0


class MessageResponse(BaseModel):
    message: str


class ErrorResponse(BaseModel):
    error: str
    detail: str
    errors: list[dict[str, str]] | None = None
