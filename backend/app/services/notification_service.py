"""Notifications: review requests/decisions, mentions, comments, article updates, health alerts."""

from collections.abc import Iterable

from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from app.core.exceptions import NotFoundException
from app.core.permissions import is_contributor
from app.models.article import Article
from app.models.collaboration import Notification
from app.models.engagement import Bookmark
from app.models.enums import ArticleStatus, NotificationType
from app.models.user import User
from app.schemas.collaboration import NotificationOut, NotificationPage


class NotificationService:
    def __init__(self, db: Session) -> None:
        self.db = db

    # ------------------------------------------------------------------ create
    def notify(
        self,
        recipients: Iterable[int],
        type_: NotificationType,
        title: str,
        *,
        message: str | None = None,
        link: str | None = None,
        actor: User | None = None,
        article_id: int | None = None,
    ) -> int:
        """Stage one notification per recipient (never the actor). Caller commits. Returns count."""
        count = 0
        for user_id in dict.fromkeys(recipients):
            if actor is not None and user_id == actor.id:
                continue
            self.db.add(
                Notification(
                    user_id=user_id,
                    type=type_,
                    title=title[:200],
                    message=(message or None) and message[:1000],
                    link=link,
                    actor_id=actor.id if actor else None,
                    article_id=article_id,
                )
            )
            count += 1
        return count

    def notify_article_updated(self, article: Article, editor: User, summary: str) -> int:
        """Tell the author and everyone who bookmarked the article (and can still read it)."""
        rows = self.db.execute(
            select(Bookmark.user_id, User.role).join(User, User.id == Bookmark.user_id).where(
                Bookmark.article_id == article.id
            )
        ).all()
        recipients = [
            user_id
            for user_id, role in rows
            if article.status == ArticleStatus.PUBLISHED or is_contributor(role)
        ]
        recipients.insert(0, article.created_by)
        return self.notify(
            recipients,
            NotificationType.ARTICLE_UPDATED,
            f"{editor.name} updated “{article.title}”",
            message=summary,
            link=f"/articles/{article.id}",
            actor=editor,
            article_id=article.id,
        )

    # ------------------------------------------------------------------ read
    def list(self, user: User, *, page: int, size: int, unread_only: bool = False) -> NotificationPage:
        conditions = [Notification.user_id == user.id]
        if unread_only:
            conditions.append(Notification.is_read.is_(False))
        total = self.db.scalar(select(func.count(Notification.id)).where(*conditions)) or 0
        rows = self.db.scalars(
            select(Notification)
            .where(*conditions)
            .order_by(Notification.created_at.desc(), Notification.id.desc())
            .offset((page - 1) * size)
            .limit(size)
        ).all()
        return NotificationPage(
            items=[NotificationOut.model_validate(n) for n in rows],
            total=total,
            unread_count=self.unread_count(user),
            page=page,
            size=size,
            pages=(total + size - 1) // size if size else 0,
        )

    def unread_count(self, user: User) -> int:
        return (
            self.db.scalar(
                select(func.count(Notification.id)).where(
                    Notification.user_id == user.id, Notification.is_read.is_(False)
                )
            )
            or 0
        )

    # ------------------------------------------------------------------ update
    def _own(self, notification_id: int, user: User) -> Notification:
        notification = self.db.get(Notification, notification_id)
        if notification is None or notification.user_id != user.id:
            raise NotFoundException(f"Notification {notification_id} not found")
        return notification

    def mark_read(self, notification_id: int, user: User, read: bool = True) -> NotificationOut:
        notification = self._own(notification_id, user)
        notification.is_read = read
        self.db.commit()
        return NotificationOut.model_validate(notification)

    def mark_all_read(self, user: User) -> int:
        result = self.db.execute(
            update(Notification)
            .where(Notification.user_id == user.id, Notification.is_read.is_(False))
            .values(is_read=True)
        )
        self.db.commit()
        return result.rowcount or 0

    def delete(self, notification_id: int, user: User) -> None:
        self.db.delete(self._own(notification_id, user))
        self.db.commit()
