"""Article version schemas."""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.common import UTCDateTime
from app.schemas.user import UserBrief


class VersionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    article_id: int
    version_no: int
    title_snapshot: str
    change_summary: str | None
    updated_by: UserBrief = Field(validation_alias="editor")
    updated_at: UTCDateTime


class VersionDetail(VersionOut):
    content_snapshot: str


class DiffLineOut(BaseModel):
    type: Literal["added", "removed", "unchanged"]
    text: str
    old_line: int | None
    new_line: int | None


class CompareSide(BaseModel):
    label: str
    version_no: int | None
    title: str
    updated_at: UTCDateTime | None
    updated_by: UserBrief | None


class VersionCompareOut(BaseModel):
    article_id: int
    from_version: CompareSide
    to_version: CompareSide
    title_changed: bool
    added: int
    removed: int
    similarity: float
    lines: list[DiffLineOut]
