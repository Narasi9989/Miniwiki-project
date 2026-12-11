"""Knowledge controllers: advanced search, related articles, health center, analytics, templates, bookmarks."""

from typing import Annotated

from fastapi import APIRouter, Depends, Path, Query, Response, status
from sqlalchemy.orm import Session

from app.auth.dependencies import ContributorUser, CurrentUser
from app.content.templates import BY_KEY, TEMPLATES
from app.core.config import settings
from app.core.exceptions import NotFoundException
from app.database.session import get_db
from app.models.enums import ArticleStatus
from app.schemas.analytics import AnalyticsOut, KnowledgeGapsOut
from app.schemas.common import MessageResponse
from app.schemas.engagement import BookmarkIdsOut, BookmarksOut, OutdatedReport, RecentView
from app.schemas.health import HealthHistoryPoint, HealthReportOut
from app.schemas.search import RelatedArticle, SearchMode, SearchResultsOut, SearchSort, SearchSuggestion
from app.schemas.template import TemplateOut, TemplateSummary
from app.services.analytics_service import AnalyticsService
from app.services.engagement_service import EngagementService
from app.services.health_service import HealthService
from app.services.search_service import SearchParams, SearchService

DB = Annotated[Session, Depends(get_db)]
ArticleId = Annotated[int, Path(ge=1, description="Article id")]

# ---------------------------------------------------------------------- search
search = APIRouter(tags=["Search"])


@search.get("/search", response_model=SearchResultsOut, summary="Advanced search: full-text, semantic or hybrid")
def advanced_search(
    user: CurrentUser,
    db: DB,
    q: Annotated[str, Query(max_length=300, description="Search text (empty = browse with filters)")] = "",
    mode: SearchMode = "fulltext",
    tags: Annotated[list[str] | None, Query(description="Repeat for AND filtering: tags=vpn&tags=it")] = None,
    category_id: Annotated[int | None, Query(ge=1)] = None,
    status_filter: Annotated[ArticleStatus | None, Query(alias="status")] = None,
    author_id: Annotated[int | None, Query(ge=1)] = None,
    collection_id: Annotated[int | None, Query(ge=1)] = None,
    updated_within_days: Annotated[int | None, Query(ge=1, le=3650)] = None,
    sort: SearchSort = "relevance",
    page: Annotated[int, Query(ge=1)] = 1,
    size: Annotated[int, Query(ge=1, le=settings.MAX_PAGE_SIZE)] = 10,
) -> SearchResultsOut:
    params = SearchParams(
        q=q,
        mode=mode,
        tags=tags or [],
        category_id=category_id,
        status=status_filter,
        author_id=author_id,
        collection_id=collection_id,
        updated_within_days=updated_within_days,
        sort=sort,
        page=page,
        size=size,
    )
    return SearchService(db).search(params, user)


@search.get("/search/suggestions", response_model=list[SearchSuggestion], summary="Popular searches (autocomplete)")
def search_suggestions(_user: CurrentUser, db: DB, q: Annotated[str, Query(max_length=100)] = "") -> list[SearchSuggestion]:
    return SearchService(db).suggestions(q)


@search.get("/articles/{article_id}/related", response_model=list[RelatedArticle], summary="Related articles")
def related_articles(
    article_id: ArticleId, user: CurrentUser, db: DB, limit: Annotated[int, Query(ge=1, le=20)] = 5
) -> list[RelatedArticle]:
    return SearchService(db).related(article_id, user, limit=limit)


# ---------------------------------------------------------------------- health
health = APIRouter(prefix="/knowledge-health", tags=["Knowledge Health"])


@health.get("/report", response_model=HealthReportOut, summary="Latest health report (Admin/Editor)")
def health_report(
    _user: ContributorUser,
    db: DB,
    live: Annotated[bool, Query(description="Compute from current data instead of the last saved scan")] = False,
) -> HealthReportOut:
    service = HealthService(db)
    return service.compute() if live else service.latest()


@health.post("/scan", response_model=HealthReportOut, summary="Run and save a health scan; sends health alerts")
def run_health_scan(user: ContributorUser, db: DB) -> HealthReportOut:
    return HealthService(db).scan(user)


@health.get("/history", response_model=list[HealthHistoryPoint], summary="Health score history")
def health_history(_user: ContributorUser, db: DB) -> list[HealthHistoryPoint]:
    return HealthService(db).history()


# ---------------------------------------------------------------------- analytics
analytics = APIRouter(prefix="/analytics", tags=["Analytics"])


@analytics.get("/overview", response_model=AnalyticsOut, summary="Usage & content analytics (Admin/Editor)")
def analytics_overview(
    _user: ContributorUser, db: DB, days: Annotated[int, Query(ge=7, le=365)] = 30
) -> AnalyticsOut:
    return AnalyticsService(db).overview(days)


@analytics.get("/knowledge-gaps", response_model=KnowledgeGapsOut, summary="Missing knowledge signals")
def knowledge_gaps(_user: ContributorUser, db: DB) -> KnowledgeGapsOut:
    return AnalyticsService(db).knowledge_gaps()


# ---------------------------------------------------------------------- templates
templates = APIRouter(prefix="/templates", tags=["Templates"])


@templates.get("", response_model=list[TemplateSummary], summary="Knowledge templates")
def list_templates(_user: CurrentUser) -> list[TemplateSummary]:
    return [TemplateSummary.from_template(t) for t in TEMPLATES]


@templates.get("/{key}", response_model=TemplateOut, summary="Template with Markdown body")
def get_template(key: Annotated[str, Path(max_length=40)], _user: CurrentUser) -> TemplateOut:
    template = BY_KEY.get(key)
    if template is None:
        raise NotFoundException(f"Template '{key}' not found")
    return TemplateOut.from_template(template)


# ---------------------------------------------------------------------- bookmarks
bookmarks = APIRouter(tags=["Bookmarks"])


@bookmarks.get("/bookmarks", response_model=BookmarksOut, summary="Saved articles, favourite collections, recent views")
def my_bookmarks(user: CurrentUser, db: DB) -> BookmarksOut:
    return EngagementService(db).overview(user)


@bookmarks.get("/bookmarks/ids", response_model=BookmarkIdsOut, summary="Ids of my saved articles and collections")
def bookmark_ids(user: CurrentUser, db: DB) -> BookmarkIdsOut:
    return EngagementService(db).ids(user)


@bookmarks.get("/bookmarks/recent", response_model=list[RecentView], summary="Recently viewed articles")
def recent_views(user: CurrentUser, db: DB, limit: Annotated[int, Query(ge=1, le=50)] = 10) -> list[RecentView]:
    return EngagementService(db).recent_views(user, limit)


@bookmarks.put("/bookmarks/articles/{article_id}", status_code=status.HTTP_204_NO_CONTENT, summary="Save an article")
def save_article(article_id: ArticleId, user: CurrentUser, db: DB) -> Response:
    EngagementService(db).bookmark(user, article_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@bookmarks.delete("/bookmarks/articles/{article_id}", status_code=status.HTTP_204_NO_CONTENT, summary="Unsave")
def unsave_article(article_id: ArticleId, user: CurrentUser, db: DB) -> Response:
    EngagementService(db).unbookmark(user, article_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@bookmarks.put(
    "/bookmarks/collections/{collection_id}", status_code=status.HTTP_204_NO_CONTENT, summary="Favourite a collection"
)
def favorite_collection(collection_id: Annotated[int, Path(ge=1)], user: CurrentUser, db: DB) -> Response:
    EngagementService(db).favorite_collection(user, collection_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@bookmarks.delete(
    "/bookmarks/collections/{collection_id}", status_code=status.HTTP_204_NO_CONTENT, summary="Unfavourite"
)
def unfavorite_collection(collection_id: Annotated[int, Path(ge=1)], user: CurrentUser, db: DB) -> Response:
    EngagementService(db).unfavorite_collection(user, collection_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@bookmarks.post(
    "/articles/{article_id}/report-outdated",
    response_model=MessageResponse,
    summary="Report an article as outdated (notifies author and admins)",
)
def report_outdated(article_id: ArticleId, payload: OutdatedReport, user: CurrentUser, db: DB) -> MessageResponse:
    EngagementService(db).report_outdated(user, article_id, payload.reason)
    return MessageResponse(message="Thanks - the author has been notified")
