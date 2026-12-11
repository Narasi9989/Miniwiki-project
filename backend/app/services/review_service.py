"""Article approval workflow: request review -> approve / request changes / cancel.

Lifecycle effects:
* Requesting a review moves the article to IN_REVIEW.
* When the last pending review of a round is approved (and none requested changes), the article
  is PUBLISHED - this is the only way editors can publish when ``require_review_to_publish`` is on.
* Requesting changes moves the article back to DRAFT and closes the other pending reviews.
* Cancelling the last pending review returns an IN_REVIEW article to DRAFT.
"""

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.core.exceptions import BadRequestException, ConflictException, ForbiddenException, NotFoundException
from app.core.permissions import is_admin, is_contributor
from app.models.article import Article
from app.models.collaboration import Review
from app.models.enums import ArticleStatus, NotificationType, ReviewStatus, UserRole
from app.models.user import User
from app.repositories.article_repository import ArticleRepository
from app.schemas.article import ArticleUpdate
from app.schemas.collaboration import ReviewDecision, ReviewOut, ReviewQueueOut, ReviewRequestCreate
from app.services.activity_service import ActivityService
from app.services.article_service import ArticleService
from app.services.notification_service import NotificationService
from app.services.workspace_service import WorkspaceService
from app.utils.time import utcnow


class ReviewService:
    def __init__(self, db: Session) -> None:
        self.db = db
        self.articles = ArticleRepository(db)
        self.activity = ActivityService(db)
        self.notifications = NotificationService(db)

    def _article_or_404(self, article_id: int) -> Article:
        article = self.articles.get_by_id(article_id)
        if article is None:
            raise NotFoundException(f"Article {article_id} not found")
        return article

    def _review_or_404(self, review_id: int) -> Review:
        review = self.db.get(Review, review_id)
        if review is None or review.article.is_deleted:
            raise NotFoundException(f"Review {review_id} not found")
        return review

    def _pending_for(self, article_id: int) -> list[Review]:
        return list(
            self.db.scalars(
                select(Review).where(Review.article_id == article_id, Review.status == ReviewStatus.PENDING)
            ).all()
        )

    # ------------------------------------------------------------------ request
    def request_review(self, article_id: int, data: ReviewRequestCreate, user: User) -> list[ReviewOut]:
        article = self._article_or_404(article_id)
        if article.status == ArticleStatus.ARCHIVED:
            raise BadRequestException("Archived articles cannot be sent for review")
        settings = WorkspaceService(self.db).get()

        reviewers: list[User] = []
        for reviewer_id in data.reviewer_ids:
            reviewer = self.db.get(User, reviewer_id)
            if reviewer is None:
                raise NotFoundException(f"User {reviewer_id} not found")
            if not is_contributor(reviewer.role):
                raise BadRequestException(f"{reviewer.name} cannot review articles (viewers have read-only access)")
            if reviewer.role == UserRole.EDITOR and not settings.editors_can_approve:
                raise BadRequestException(f"Only administrators can approve reviews in this workspace ({reviewer.name} is an editor)")
            if reviewer.id == user.id and not settings.allow_self_review:
                raise BadRequestException("You cannot review your own request. Pick another reviewer.")
            reviewers.append(reviewer)

        pending_reviewers = {r.reviewer_id for r in self._pending_for(article_id)}
        duplicates = [r.name for r in reviewers if r.id in pending_reviewers]
        if duplicates:
            raise ConflictException(f"A review is already pending with {', '.join(duplicates)}")

        if article.status != ArticleStatus.IN_REVIEW:
            ArticleService(self.db).update_article(
                article_id,
                ArticleUpdate(status=ArticleStatus.IN_REVIEW, change_summary="Submitted for review"),
                user,
                action="review.submitted",
            )

        created: list[Review] = []
        for reviewer in reviewers:
            review = Review(
                article_id=article_id,
                requested_by=user.id,
                reviewer_id=reviewer.id,
                message=data.message,
                article_version_no=article.version_count or 0,
            )
            self.db.add(review)
            created.append(review)
        self.db.flush()

        names = ", ".join(r.name for r in reviewers)
        self.activity.log(
            user,
            "review.requested",
            f"requested a review of “{article.title}” from {names}",
            entity_type="review",
            entity_id=created[0].id,
            article_id=article_id,
            details={"reviewer_ids": [r.id for r in reviewers]},
        )
        self.notifications.notify(
            [r.id for r in reviewers],
            NotificationType.REVIEW_REQUESTED,
            f"{user.name} requested your review of “{article.title}”",
            message=data.message,
            link=f"/articles/{article_id}?tab=reviews",
            actor=user,
            article_id=article_id,
        )
        self.db.commit()
        return [ReviewOut.model_validate(r) for r in created]

    # ------------------------------------------------------------------ decide
    def _ensure_can_decide(self, review: Review, user: User) -> None:
        if review.status != ReviewStatus.PENDING:
            raise ConflictException(f"This review is already {review.status.value.replace('_', ' ').lower()}")
        if is_admin(user.role):
            return
        if review.reviewer_id != user.id:
            raise ForbiddenException("Only the assigned reviewer or an administrator can decide this review")
        if not WorkspaceService(self.db).get().editors_can_approve:
            raise ForbiddenException("Only administrators can approve reviews in this workspace")

    def approve(self, review_id: int, data: ReviewDecision, user: User) -> ReviewOut:
        review = self._review_or_404(review_id)
        self._ensure_can_decide(review, user)
        review.status = ReviewStatus.APPROVED
        review.decision_note = data.note
        review.decided_at = utcnow()
        if review.reviewer_id != user.id:  # admin approving on someone's behalf
            review.decision_note = f"{data.note or ''} (approved by {user.name})".strip()
        self.db.flush()

        article = review.article
        remaining = [r for r in self._pending_for(article.id) if r.id != review.id]
        self.activity.log(
            user,
            "review.approved",
            f"approved “{article.title}”" + (f": {data.note}" if data.note else ""),
            entity_type="review",
            entity_id=review.id,
            article_id=article.id,
        )
        self.notifications.notify(
            [review.requested_by, article.created_by],
            NotificationType.REVIEW_APPROVED,
            f"{user.name} approved “{article.title}”",
            message=data.note,
            link=f"/articles/{article.id}?tab=reviews",
            actor=user,
            article_id=article.id,
        )
        self.db.commit()

        if not remaining and article.status == ArticleStatus.IN_REVIEW:
            ArticleService(self.db).update_article(
                article.id,
                ArticleUpdate(status=ArticleStatus.PUBLISHED, change_summary="Published after review approval"),
                user,
                bypass_review=True,
                action="article.published",
            )
        self.db.refresh(review)
        return ReviewOut.model_validate(review)

    def request_changes(self, review_id: int, data: ReviewDecision, user: User) -> ReviewOut:
        if not data.note:
            raise BadRequestException("Explain what needs to change so the author can act on it")
        review = self._review_or_404(review_id)
        self._ensure_can_decide(review, user)
        review.status = ReviewStatus.CHANGES_REQUESTED
        review.decision_note = data.note
        review.decided_at = utcnow()
        article = review.article
        # One "changes requested" ends the round: close the other pending reviews.
        for other in self._pending_for(article.id):
            if other.id != review.id:
                other.status = ReviewStatus.CANCELLED
                other.decision_note = f"Closed: {user.name} requested changes"
                other.decided_at = utcnow()
        self.activity.log(
            user,
            "review.changes_requested",
            f"requested changes on “{article.title}”: {data.note}",
            entity_type="review",
            entity_id=review.id,
            article_id=article.id,
        )
        self.notifications.notify(
            [review.requested_by, article.created_by],
            NotificationType.REVIEW_CHANGES_REQUESTED,
            f"{user.name} requested changes on “{article.title}”",
            message=data.note,
            link=f"/articles/{article.id}?tab=reviews",
            actor=user,
            article_id=article.id,
        )
        self.db.commit()
        if article.status == ArticleStatus.IN_REVIEW:
            ArticleService(self.db).update_article(
                article.id,
                ArticleUpdate(status=ArticleStatus.DRAFT, change_summary="Returned to draft: changes requested"),
                user,
                action="review.returned",
            )
        self.db.refresh(review)
        return ReviewOut.model_validate(review)

    def cancel(self, review_id: int, user: User) -> ReviewOut:
        review = self._review_or_404(review_id)
        if review.status != ReviewStatus.PENDING:
            raise ConflictException("Only pending reviews can be cancelled")
        if review.requested_by != user.id and not is_admin(user.role):
            raise ForbiddenException("Only the requester or an administrator can cancel a review")
        review.status = ReviewStatus.CANCELLED
        review.decided_at = utcnow()
        article = review.article
        self.activity.log(
            user,
            "review.cancelled",
            f"cancelled the review request for “{article.title}”",
            entity_type="review",
            entity_id=review.id,
            article_id=article.id,
        )
        self.db.commit()
        if not self._pending_for(article.id) and article.status == ArticleStatus.IN_REVIEW:
            ArticleService(self.db).update_article(
                article.id,
                ArticleUpdate(status=ArticleStatus.DRAFT, change_summary="Review cancelled"),
                user,
                action="review.returned",
            )
        self.db.refresh(review)
        return ReviewOut.model_validate(review)

    # ------------------------------------------------------------------ queries
    def history(self, article_id: int) -> list[ReviewOut]:
        self._article_or_404(article_id)
        rows = self.db.scalars(
            select(Review).where(Review.article_id == article_id).order_by(Review.created_at.desc(), Review.id.desc())
        ).all()
        return [ReviewOut.model_validate(r) for r in rows]

    def queue(self, user: User, scope: str = "assigned", status: ReviewStatus | None = None) -> ReviewQueueOut:
        base = select(Review).join(Article, Article.id == Review.article_id).where(Article.is_deleted.is_(False))
        if scope == "assigned":
            base = base.where(Review.reviewer_id == user.id)
        elif scope == "requested":
            base = base.where(Review.requested_by == user.id)
        elif scope == "all":
            if not is_admin(user.role):
                base = base.where(or_(Review.reviewer_id == user.id, Review.requested_by == user.id))
        # A queue is small (one user's reviews): count by status in Python from the same rows.
        all_rows = self.db.scalars(base.order_by(Review.created_at.desc(), Review.id.desc())).unique().all()
        counts = {s.value: 0 for s in ReviewStatus}
        for r in all_rows:
            counts[r.status.value] += 1
        items = [r for r in all_rows if status is None or r.status == status]
        return ReviewQueueOut(items=[ReviewOut.model_validate(r) for r in items[:200]], counts=counts)

    def pending_count_for(self, user: User) -> int:
        return (
            self.db.scalar(
                select(func.count(Review.id))
                .join(Article, Article.id == Review.article_id)
                .where(
                    Review.reviewer_id == user.id,
                    Review.status == ReviewStatus.PENDING,
                    Article.is_deleted.is_(False),
                )
            )
            or 0
        )
