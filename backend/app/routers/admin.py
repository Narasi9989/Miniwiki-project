"""Admin panel controller: workspace settings, role/permission matrix and system overview."""

from datetime import timedelta
from typing import Annotated

from fastapi import APIRouter, Depends
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.auth.dependencies import AdminUser, CurrentUser
from app.core.config import settings
from app.database.session import get_db
from app.models.article import Article
from app.models.collaboration import Comment, Notification, Review
from app.models.enums import ReviewStatus, UserRole
from app.models.system import ActivityLog, KnowledgeHealthReport, SchemaMigration
from app.models.user import User
from app.schemas.admin import (
    AdminOverviewOut,
    PermissionMatrixOut,
    PermissionRow,
    RoleSummary,
    WorkspaceSettingsOut,
    WorkspaceSettingsUpdate,
)
from app.search.embeddings import embeddings_enabled
from app.services.activity_service import ActivityService
from app.services.workspace_service import WorkspaceService
from app.utils.time import utcnow

DB = Annotated[Session, Depends(get_db)]

router = APIRouter(tags=["Admin"])

A, E, V = UserRole.ADMIN, UserRole.EDITOR, UserRole.VIEWER
ROLE_INFO = {
    A: ("Administrator", "Full control: users, roles, settings, archiving and deletion."),
    E: ("Editor", "Creates and edits knowledge, requests and performs reviews, curates collections."),
    V: ("Viewer", "Reads published knowledge, searches, asks the wiki, comments and bookmarks."),
}


@router.get("/workspace", response_model=WorkspaceSettingsOut, summary="Workspace settings (read-only, any user)")
def workspace(_user: CurrentUser, db: DB) -> WorkspaceSettingsOut:
    return WorkspaceService(db).get()


@router.get("/admin/settings", response_model=WorkspaceSettingsOut, summary="Workspace settings (Admin)")
def get_settings(_admin: AdminUser, db: DB) -> WorkspaceSettingsOut:
    return WorkspaceService(db).get()


@router.put("/admin/settings", response_model=WorkspaceSettingsOut, summary="Update workspace settings (Admin)")
def update_settings(payload: WorkspaceSettingsUpdate, admin: AdminUser, db: DB) -> WorkspaceSettingsOut:
    service = WorkspaceService(db)
    changed = {k: v for k, v in payload.model_dump(exclude_unset=True).items() if v is not None}
    result = service.update(payload, admin)
    if changed:
        ActivityService(db).log(
            admin,
            "settings.updated",
            f"updated workspace settings: {', '.join(sorted(changed))}",
            entity_type="settings",
            details=changed,
        )
        db.commit()
    return result


@router.get("/admin/permissions", response_model=PermissionMatrixOut, summary="Role & permission matrix (Admin)")
def permission_matrix(_admin: AdminUser, db: DB) -> PermissionMatrixOut:
    ws = WorkspaceService(db).get()
    counts = dict(db.execute(select(User.role, func.count(User.id)).group_by(User.role)).all())
    publish_roles = [A] if ws.require_review_to_publish else [A, E]
    approve_roles = [A, E] if ws.editors_can_approve else [A]
    comment_roles = [A, E, V] if ws.viewers_can_comment else [A, E]
    rows = [
        PermissionRow(key="read_published", label="Read published articles", group="Knowledge", roles=[A, E, V]),
        PermissionRow(key="read_unpublished", label="See drafts, reviews & archived", group="Knowledge", roles=[A, E]),
        PermissionRow(key="create_article", label="Create & edit articles", group="Knowledge", roles=[A, E]),
        PermissionRow(
            key="publish_direct",
            label="Publish without review",
            group="Workflow",
            roles=publish_roles,
            configurable=True,
            note="Setting: require review to publish",
        ),
        PermissionRow(key="request_review", label="Request reviews", group="Workflow", roles=[A, E]),
        PermissionRow(
            key="approve_review",
            label="Approve / request changes",
            group="Workflow",
            roles=approve_roles,
            configurable=True,
            note="Setting: editors can approve",
        ),
        PermissionRow(key="archive", label="Archive & unarchive", group="Workflow", roles=[A]),
        PermissionRow(key="delete", label="Delete articles", group="Workflow", roles=[A]),
        PermissionRow(key="versions", label="Version history, compare & restore", group="Knowledge", roles=[A, E]),
        PermissionRow(
            key="comment",
            label="Comment & mention",
            group="Collaboration",
            roles=comment_roles,
            configurable=True,
            note="Setting: viewers can comment",
        ),
        PermissionRow(key="bookmark", label="Bookmarks & favourites", group="Collaboration", roles=[A, E, V]),
        PermissionRow(key="collections", label="Create & curate collections", group="Knowledge", roles=[A, E]),
        PermissionRow(key="health", label="Knowledge health center", group="Insights", roles=[A, E]),
        PermissionRow(key="analytics", label="Analytics", group="Insights", roles=[A, E]),
        PermissionRow(key="ai_ask", label="Ask the Wiki (AI)", group="AI", roles=[A, E, V]),
        PermissionRow(key="ai_tools", label="AI drafting & writing tools", group="AI", roles=[A, E]),
        PermissionRow(key="categories", label="Manage categories", group="Administration", roles=[A]),
        PermissionRow(key="users", label="Manage users & roles", group="Administration", roles=[A]),
        PermissionRow(key="settings", label="Workspace settings", group="Administration", roles=[A]),
    ]
    return PermissionMatrixOut(
        roles=[
            RoleSummary(role=r, label=ROLE_INFO[r][0], description=ROLE_INFO[r][1], user_count=counts.get(r, 0))
            for r in (A, E, V)
        ],
        permissions=rows,
    )


@router.get("/admin/overview", response_model=AdminOverviewOut, summary="System overview (Admin)")
def admin_overview(_admin: AdminUser, db: DB) -> AdminOverviewOut:
    counts = dict(db.execute(select(User.role, func.count(User.id)).group_by(User.role)).all())
    last_health = db.scalar(select(KnowledgeHealthReport).order_by(KnowledgeHealthReport.generated_at.desc()).limit(1))
    schema_version = db.scalar(select(func.max(SchemaMigration.version)))
    if settings.embeddings_available:
        semantic = f"Ollama embeddings ({settings.OLLAMA_EMBED_MODEL})" + ("" if embeddings_enabled() else " - unreachable")
    else:
        semantic = "TF-IDF similarity (embeddings off)"
    return AdminOverviewOut(
        users_total=sum(counts.values()),
        users_by_role={r.value: counts.get(r, 0) for r in UserRole},
        articles_total=db.scalar(select(func.count(Article.id)).where(Article.is_deleted.is_(False))) or 0,
        comments_total=db.scalar(select(func.count(Comment.id)).where(Comment.is_deleted.is_(False))) or 0,
        reviews_pending=db.scalar(select(func.count(Review.id)).where(Review.status == ReviewStatus.PENDING)) or 0,
        notifications_unread=db.scalar(select(func.count(Notification.id)).where(Notification.is_read.is_(False))) or 0,
        activity_last_7_days=db.scalar(
            select(func.count(ActivityLog.id)).where(ActivityLog.created_at >= utcnow() - timedelta(days=7))
        )
        or 0,
        ai_enabled=settings.ai_available,
        ai_provider=settings.AI_PROVIDER if settings.ai_available else "disabled",
        semantic_search=semantic,
        database="SQLite" if settings.is_sqlite else settings.database_url.split(":", 1)[0],
        last_health_score=last_health.score if last_health else None,
        last_health_scan_at=last_health.generated_at if last_health else None,
        schema_version=schema_version,
    )
