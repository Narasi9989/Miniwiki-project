"""Admin panel schemas: workspace settings, permission matrix and system overview."""

from pydantic import BaseModel, Field

from app.models.enums import UserRole
from app.schemas.common import UTCDateTime


class WorkspaceSettingsOut(BaseModel):
    workspace_name: str = "Mini Wiki"
    workspace_tagline: str = "Your team's knowledge, connected."
    require_review_to_publish: bool = False
    editors_can_approve: bool = True
    allow_self_review: bool = False
    stale_after_days: int = 90
    health_alert_threshold: int = 70
    viewers_can_comment: bool = True


class WorkspaceSettingsUpdate(BaseModel):
    workspace_name: str | None = Field(default=None, min_length=2, max_length=80)
    workspace_tagline: str | None = Field(default=None, max_length=160)
    require_review_to_publish: bool | None = None
    editors_can_approve: bool | None = None
    allow_self_review: bool | None = None
    stale_after_days: int | None = Field(default=None, ge=7, le=730)
    health_alert_threshold: int | None = Field(default=None, ge=0, le=100)
    viewers_can_comment: bool | None = None


class PermissionRow(BaseModel):
    key: str
    label: str
    group: str
    roles: list[UserRole]
    configurable: bool = False
    note: str | None = None


class RoleSummary(BaseModel):
    role: UserRole
    label: str
    description: str
    user_count: int


class PermissionMatrixOut(BaseModel):
    roles: list[RoleSummary]
    permissions: list[PermissionRow]


class AdminOverviewOut(BaseModel):
    users_total: int
    users_by_role: dict[str, int]
    articles_total: int
    comments_total: int
    reviews_pending: int
    notifications_unread: int
    activity_last_7_days: int
    ai_enabled: bool
    ai_provider: str
    semantic_search: str
    database: str
    last_health_score: int | None
    last_health_scan_at: UTCDateTime | None
    schema_version: str | None
