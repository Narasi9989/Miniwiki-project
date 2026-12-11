"""Article, search and version controller."""

from typing import Annotated

from fastapi import APIRouter, BackgroundTasks, Depends, Path, Query, Response, status
from sqlalchemy.orm import Session

from app.ai.provider import AIProvider, get_ai_provider
from app.ai.rate_limit import ai_rate_limiter, user_key
from app.auth.dependencies import AdminUser, ContributorUser, CurrentUser
from app.core.config import settings
from app.database.session import get_db
from app.models.enums import ArticleStatus
from app.repositories.article_repository import ArticleFilter
from app.schemas.article import ArticleCreate, ArticleListItem, ArticleOut, ArticleSortField, ArticleUpdate
from app.schemas.common import Page, SortOrder
from app.schemas.version import VersionCompareOut, VersionDetail, VersionOut
from app.models.article import ArticleVersion
from app.services.ai_service import generate_change_summary
from app.services.article_service import ArticleService
from app.services.engagement_service import EngagementService
from app.services.version_service import VersionService

router = APIRouter(prefix="/articles", tags=["Articles"])


def get_article_service(db: Annotated[Session, Depends(get_db)]) -> ArticleService:
    return ArticleService(db)


def get_version_service(db: Annotated[Session, Depends(get_db)]) -> VersionService:
    return VersionService(db)


ArticleServiceDep = Annotated[ArticleService, Depends(get_article_service)]
VersionServiceDep = Annotated[VersionService, Depends(get_version_service)]
ArticleId = Annotated[int, Path(ge=1, description="Article id")]
PageQuery = Annotated[int, Query(ge=1, description="Page number (1-based)")]
SizeQuery = Annotated[int, Query(ge=1, le=settings.MAX_PAGE_SIZE, description="Items per page")]


@router.post("", response_model=ArticleOut, status_code=status.HTTP_201_CREATED, summary="Create article (Admin/Editor)")
def create_article(payload: ArticleCreate, user: ContributorUser, service: ArticleServiceDep) -> ArticleOut:
    return service.create_article(payload, user)


@router.get("", response_model=Page[ArticleListItem], summary="List articles with filters, sorting & pagination")
def list_articles(
    user: CurrentUser,
    service: ArticleServiceDep,
    page: PageQuery = 1,
    size: SizeQuery = settings.DEFAULT_PAGE_SIZE,
    category_id: Annotated[int | None, Query(ge=1)] = None,
    status_filter: Annotated[ArticleStatus | None, Query(alias="status")] = None,
    tag: Annotated[str | None, Query(max_length=50)] = None,
    q: Annotated[str | None, Query(max_length=200, description="Quick keyword filter")] = None,
    author_id: Annotated[int | None, Query(ge=1)] = None,
    sort_by: ArticleSortField = "updated_at",
    sort_order: SortOrder = "desc",
) -> Page[ArticleListItem]:
    filters = ArticleFilter(
        keyword=q, category_id=category_id, status=status_filter, tag=tag, author_id=author_id
    )
    return service.list_articles(filters, page=page, size=size, sort_by=sort_by, sort_order=sort_order, user=user)


@router.get("/search", response_model=Page[ArticleListItem], summary="Search articles")
def search_articles(
    user: CurrentUser,
    service: ArticleServiceDep,
    keyword: Annotated[str | None, Query(max_length=200, description="Matches title, content, tags, category")] = None,
    title: Annotated[str | None, Query(max_length=200)] = None,
    category: Annotated[str | None, Query(max_length=100, description="Category name or id")] = None,
    tag: Annotated[str | None, Query(max_length=50)] = None,
    status_filter: Annotated[ArticleStatus | None, Query(alias="status")] = None,
    page: PageQuery = 1,
    size: SizeQuery = settings.DEFAULT_PAGE_SIZE,
    sort_by: ArticleSortField = "updated_at",
    sort_order: SortOrder = "desc",
) -> Page[ArticleListItem]:
    filters = ArticleFilter(keyword=keyword, title=title, category=category, tag=tag, status=status_filter)
    return service.list_articles(filters, page=page, size=size, sort_by=sort_by, sort_order=sort_order, user=user)


@router.get("/trash", response_model=list[ArticleListItem], summary="Deleted articles that can be restored (Admin)")
def list_trash(admin: AdminUser, service: ArticleServiceDep) -> list[ArticleListItem]:
    return service.list_trash()


@router.post("/{article_id}/restore", response_model=ArticleOut, summary="Restore a deleted article (Admin)")
def restore_article(article_id: ArticleId, admin: AdminUser, service: ArticleServiceDep) -> ArticleOut:
    return service.restore_article(article_id, admin)


@router.get("/{article_id}", response_model=ArticleOut, summary="Get article")
def get_article(
    article_id: ArticleId,
    user: CurrentUser,
    service: ArticleServiceDep,
    track: Annotated[bool, Query(description="Record a view for analytics and recent views")] = True,
) -> ArticleOut:
    article = service.get_article(article_id, user)
    if track:
        EngagementService(service.db).record_view(user, article_id)
    return article


@router.put("/{article_id}", response_model=ArticleOut, summary="Update article - stores previous version (Admin/Editor)")
def update_article(
    article_id: ArticleId,
    payload: ArticleUpdate,
    user: ContributorUser,
    service: ArticleServiceDep,
    background: BackgroundTasks,
    ai: Annotated[AIProvider | None, Depends(get_ai_provider)],
) -> ArticleOut:
    on_saved = None
    if ai is not None and not payload.change_summary:
        # The save completes as before (with the default summary); the AI summary replaces it
        # in the background. Skipped silently when the user is over the AI rate limit.
        def on_saved(version: ArticleVersion, new_title: str, new_content: str) -> None:
            text_changed = version.title_snapshot != new_title or version.content_snapshot != new_content
            if text_changed and ai_rate_limiter.try_acquire(user_key(user), settings.AI_RATE_LIMIT_PER_MINUTE):
                background.add_task(
                    generate_change_summary,
                    ai,
                    version.id,
                    version.change_summary or "",
                    version.title_snapshot,
                    version.content_snapshot,
                    new_title,
                    new_content,
                )

    return service.update_article(article_id, payload, user, on_version_saved=on_saved)


@router.delete("/{article_id}", status_code=status.HTTP_204_NO_CONTENT, summary="Soft delete article (Admin)")
def delete_article(article_id: ArticleId, admin: AdminUser, service: ArticleServiceDep) -> Response:
    service.soft_delete_article(article_id, admin)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/{article_id}/versions", response_model=list[VersionOut], summary="Version history (Admin/Editor)")
def list_versions(article_id: ArticleId, _user: ContributorUser, service: VersionServiceDep) -> list[VersionOut]:
    return service.list_versions(article_id)


@router.get("/{article_id}/compare", response_model=VersionCompareOut, summary="Compare two versions (Admin/Editor)")
def compare_versions(
    article_id: ArticleId,
    _user: ContributorUser,
    service: VersionServiceDep,
    from_version: Annotated[int, Query(alias="from", ge=1, description="Base version number")],
    to_version: Annotated[
        int | None, Query(alias="to", ge=1, description="Target version number (omit for current content)")
    ] = None,
) -> VersionCompareOut:
    return service.compare(article_id, from_version, to_version)


@router.get(
    "/{article_id}/versions/{version_id}", response_model=VersionDetail, summary="Get a version snapshot (Admin/Editor)"
)
def get_version(
    article_id: ArticleId,
    version_id: Annotated[int, Path(ge=1)],
    _user: ContributorUser,
    service: VersionServiceDep,
) -> VersionDetail:
    return service.get_version(article_id, version_id)


@router.post(
    "/{article_id}/versions/{version_id}/restore",
    response_model=ArticleOut,
    summary="Restore article content from a version (Admin/Editor)",
)
def restore_version(
    article_id: ArticleId,
    version_id: Annotated[int, Path(ge=1)],
    user: ContributorUser,
    service: VersionServiceDep,
) -> ArticleOut:
    return service.restore(article_id, version_id, user)
