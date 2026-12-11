"""Team collaboration controllers: reviews (approval workflow), comments, notifications, activity."""

from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Path, Query, Response, status
from sqlalchemy.orm import Session

from app.auth.dependencies import ContributorUser, CurrentUser
from app.core.config import settings
from app.database.session import get_db
from app.models.enums import ReviewStatus
from app.schemas.collaboration import (
    ActivityOut,
    CommentCreate,
    CommentOut,
    CommentUpdate,
    DirectoryUser,
    NotificationOut,
    NotificationPage,
    ReviewDecision,
    ReviewOut,
    ReviewQueueOut,
    ReviewRequestCreate,
    UnreadCount,
)
from app.schemas.common import MessageResponse, Page
from app.services.activity_service import ActivityService
from app.services.article_service import ArticleService
from app.services.comment_service import CommentService, directory
from app.services.notification_service import NotificationService
from app.services.review_service import ReviewService

DB = Annotated[Session, Depends(get_db)]
ArticleId = Annotated[int, Path(ge=1, description="Article id")]
EntityId = Annotated[int, Path(ge=1)]
PageQuery = Annotated[int, Query(ge=1)]
SizeQuery = Annotated[int, Query(ge=1, le=settings.MAX_PAGE_SIZE)]

# ---------------------------------------------------------------------- reviews
reviews = APIRouter(tags=["Reviews"])


@reviews.post(
    "/articles/{article_id}/reviews",
    response_model=list[ReviewOut],
    status_code=status.HTTP_201_CREATED,
    summary="Request a review (moves the article to In Review and notifies reviewers)",
)
def request_review(article_id: ArticleId, payload: ReviewRequestCreate, user: ContributorUser, db: DB) -> list[ReviewOut]:
    return ReviewService(db).request_review(article_id, payload, user)


@reviews.get("/articles/{article_id}/reviews", response_model=list[ReviewOut], summary="Approval history of an article")
def review_history(article_id: ArticleId, _user: ContributorUser, db: DB) -> list[ReviewOut]:
    return ReviewService(db).history(article_id)


@reviews.get("/reviews", response_model=ReviewQueueOut, summary="Review queue")
def review_queue(
    user: ContributorUser,
    db: DB,
    scope: Literal["assigned", "requested", "all"] = "assigned",
    status_filter: Annotated[ReviewStatus | None, Query(alias="status")] = None,
) -> ReviewQueueOut:
    return ReviewService(db).queue(user, scope=scope, status=status_filter)


@reviews.post("/reviews/{review_id}/approve", response_model=ReviewOut, summary="Approve (publishes when last approval)")
def approve_review(review_id: EntityId, payload: ReviewDecision, user: ContributorUser, db: DB) -> ReviewOut:
    return ReviewService(db).approve(review_id, payload, user)


@reviews.post("/reviews/{review_id}/request-changes", response_model=ReviewOut, summary="Request changes (back to draft)")
def request_changes(review_id: EntityId, payload: ReviewDecision, user: ContributorUser, db: DB) -> ReviewOut:
    return ReviewService(db).request_changes(review_id, payload, user)


@reviews.post("/reviews/{review_id}/cancel", response_model=ReviewOut, summary="Cancel a pending review request")
def cancel_review(review_id: EntityId, user: ContributorUser, db: DB) -> ReviewOut:
    return ReviewService(db).cancel(review_id, user)


# ---------------------------------------------------------------------- comments
comments = APIRouter(tags=["Comments"])


@comments.get("/articles/{article_id}/comments", response_model=list[CommentOut], summary="Comments (threaded)")
def list_comments(article_id: ArticleId, user: CurrentUser, db: DB) -> list[CommentOut]:
    return CommentService(db).list_for_article(article_id, user)


@comments.post(
    "/articles/{article_id}/comments",
    response_model=CommentOut,
    status_code=status.HTTP_201_CREATED,
    summary="Add a comment; @handle mentions notify users",
)
def add_comment(article_id: ArticleId, payload: CommentCreate, user: CurrentUser, db: DB) -> CommentOut:
    return CommentService(db).create(article_id, payload, user)


@comments.patch("/comments/{comment_id}", response_model=CommentOut, summary="Edit or resolve a comment")
def update_comment(comment_id: EntityId, payload: CommentUpdate, user: CurrentUser, db: DB) -> CommentOut:
    return CommentService(db).update(comment_id, payload, user)


@comments.delete("/comments/{comment_id}", status_code=status.HTTP_204_NO_CONTENT, summary="Delete a comment")
def delete_comment(comment_id: EntityId, user: CurrentUser, db: DB) -> Response:
    CommentService(db).delete(comment_id, user)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@comments.get("/directory/users", response_model=list[DirectoryUser], summary="People directory (for @mentions)")
def user_directory(_user: CurrentUser, db: DB) -> list[DirectoryUser]:
    return directory(db)


# ---------------------------------------------------------------------- notifications
notifications = APIRouter(prefix="/notifications", tags=["Notifications"])


@notifications.get("", response_model=NotificationPage, summary="My notifications")
def list_notifications(
    user: CurrentUser, db: DB, page: PageQuery = 1, size: SizeQuery = 20, unread_only: bool = False
) -> NotificationPage:
    return NotificationService(db).list(user, page=page, size=size, unread_only=unread_only)


@notifications.get("/unread-count", response_model=UnreadCount, summary="Unread notification count")
def unread_count(user: CurrentUser, db: DB) -> UnreadCount:
    return UnreadCount(unread_count=NotificationService(db).unread_count(user))


@notifications.post("/read-all", response_model=MessageResponse, summary="Mark all as read")
def read_all(user: CurrentUser, db: DB) -> MessageResponse:
    count = NotificationService(db).mark_all_read(user)
    return MessageResponse(message=f"{count} notification(s) marked as read")


@notifications.post("/{notification_id}/read", response_model=NotificationOut, summary="Mark as read")
def mark_read(notification_id: EntityId, user: CurrentUser, db: DB) -> NotificationOut:
    return NotificationService(db).mark_read(notification_id, user, True)


@notifications.post("/{notification_id}/unread", response_model=NotificationOut, summary="Mark as unread")
def mark_unread(notification_id: EntityId, user: CurrentUser, db: DB) -> NotificationOut:
    return NotificationService(db).mark_read(notification_id, user, False)


@notifications.delete("/{notification_id}", status_code=status.HTTP_204_NO_CONTENT, summary="Dismiss")
def dismiss(notification_id: EntityId, user: CurrentUser, db: DB) -> Response:
    NotificationService(db).delete(notification_id, user)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


# ---------------------------------------------------------------------- activity
activity = APIRouter(tags=["Activity"])


@activity.get("/activity", response_model=Page[ActivityOut], summary="Activity timeline (filtered by your access)")
def activity_feed(
    user: CurrentUser,
    db: DB,
    page: PageQuery = 1,
    size: SizeQuery = 20,
    actor_id: Annotated[int | None, Query(ge=1)] = None,
    entity_type: Annotated[str | None, Query(max_length=40)] = None,
    action: Annotated[str | None, Query(max_length=60, description="Action prefix, e.g. 'review.'")] = None,
    days: Annotated[int | None, Query(ge=1, le=365)] = None,
) -> Page[ActivityOut]:
    return ActivityService(db).list(
        user, page=page, size=size, actor_id=actor_id, entity_type=entity_type, action=action, days=days
    )


@activity.get("/articles/{article_id}/activity", response_model=Page[ActivityOut], summary="Article timeline")
def article_activity(
    article_id: ArticleId, user: CurrentUser, db: DB, page: PageQuery = 1, size: SizeQuery = 30
) -> Page[ActivityOut]:
    ArticleService(db).get_visible_article(article_id, user)
    return ActivityService(db).list(user, page=page, size=size, article_id=article_id)
