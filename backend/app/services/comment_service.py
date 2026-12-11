"""Article comments (one level of replies) with @mentions.

A mention is ``@handle`` where the handle is the local part of a user's email address
(``@sonal.editor`` for sonal.editor@miniwiki.com). Mentioned users get a MENTION notification,
the article author gets a COMMENT notification and a reply notifies the parent comment's author.
"""

import re

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.exceptions import BadRequestException, ForbiddenException, NotFoundException
from app.core.permissions import is_admin, is_contributor
from app.models.collaboration import Comment
from app.models.enums import NotificationType
from app.models.user import User
from app.schemas.collaboration import CommentCreate, CommentOut, CommentUpdate, DirectoryUser
from app.services.activity_service import ActivityService
from app.services.article_service import ArticleService
from app.services.notification_service import NotificationService
from app.services.workspace_service import WorkspaceService

_MENTION = re.compile(r"(?<![\w.])@([a-z0-9][a-z0-9._-]*[a-z0-9]|[a-z0-9])", re.IGNORECASE)


def handle_for(user: User) -> str:
    return user.email.split("@", 1)[0].lower()


def directory(db: Session) -> list[DirectoryUser]:
    users = db.scalars(select(User).order_by(User.name.asc())).all()
    return [
        DirectoryUser(id=u.id, name=u.name, role=u.role, handle=handle_for(u), department=u.department) for u in users
    ]


class CommentService:
    def __init__(self, db: Session) -> None:
        self.db = db
        self.activity = ActivityService(db)
        self.notifications = NotificationService(db)

    def _parse_mentions(self, body: str) -> list[User]:
        handles = {m.lower() for m in _MENTION.findall(body)}
        if not handles:
            return []
        users = self.db.scalars(select(User)).all()
        return [u for u in users if handle_for(u) in handles]

    @staticmethod
    def _to_out(comment: Comment, replies: list[Comment] | None = None) -> CommentOut:
        out = CommentOut.model_validate(comment)
        out.replies = [CommentOut.model_validate(r) for r in replies or []]
        return out

    def list_for_article(self, article_id: int, user: User) -> list[CommentOut]:
        ArticleService(self.db).get_visible_article(article_id, user)
        rows = self.db.scalars(
            select(Comment)
            .where(Comment.article_id == article_id, Comment.is_deleted.is_(False))
            .order_by(Comment.created_at.asc(), Comment.id.asc())
        ).all()
        replies: dict[int, list[Comment]] = {}
        roots: list[Comment] = []
        for c in rows:
            if c.parent_id:
                replies.setdefault(c.parent_id, []).append(c)
            else:
                roots.append(c)
        return [self._to_out(c, replies.get(c.id)) for c in roots]

    def create(self, article_id: int, data: CommentCreate, user: User) -> CommentOut:
        article = ArticleService(self.db).get_visible_article(article_id, user)
        if not is_contributor(user.role) and not WorkspaceService(self.db).get().viewers_can_comment:
            raise ForbiddenException("Commenting is limited to editors and administrators in this workspace")
        parent = None
        if data.parent_id:
            parent = self.db.get(Comment, data.parent_id)
            if parent is None or parent.article_id != article_id or parent.is_deleted:
                raise NotFoundException(f"Comment {data.parent_id} not found on this article")
            if parent.parent_id:
                parent = self.db.get(Comment, parent.parent_id)  # keep threads one level deep
        mentioned = self._parse_mentions(data.body)
        comment = Comment(
            article_id=article_id, author_id=user.id, parent_id=parent.id if parent else None, body=data.body
        )
        comment.mentions = mentioned
        self.db.add(comment)
        self.db.flush()

        link = f"/articles/{article_id}?tab=comments#comment-{comment.id}"
        preview = data.body if len(data.body) <= 200 else data.body[:200] + "…"
        mentioned_ids = {u.id for u in mentioned}
        # Mentioned users who cannot read the article (viewer + unpublished) get nothing.
        def can_read(member: User) -> bool:
            allowed = ArticleService.visible_statuses(member)
            return allowed is None or article.status in allowed

        readable = [u for u in mentioned if can_read(u)]
        self.notifications.notify(
            [u.id for u in readable],
            NotificationType.MENTION,
            f"{user.name} mentioned you on “{article.title}”",
            message=preview,
            link=link,
            actor=user,
            article_id=article_id,
        )
        others = [article.created_by]
        if parent is not None:
            others.insert(0, parent.author_id)
        self.notifications.notify(
            [i for i in others if i not in mentioned_ids],
            NotificationType.COMMENT,
            f"{user.name} {'replied' if parent else 'commented'} on “{article.title}”",
            message=preview,
            link=link,
            actor=user,
            article_id=article_id,
        )
        self.activity.log(
            user,
            "comment.created",
            f"commented on “{article.title}”",
            entity_type="comment",
            entity_id=comment.id,
            article_id=article_id,
            details={"mentions": [u.id for u in mentioned], "reply": parent is not None},
        )
        self.db.commit()
        self.db.refresh(comment)
        return self._to_out(comment)

    def _own_or_404(self, comment_id: int) -> Comment:
        comment = self.db.get(Comment, comment_id)
        if comment is None or comment.is_deleted:
            raise NotFoundException(f"Comment {comment_id} not found")
        return comment

    def update(self, comment_id: int, data: CommentUpdate, user: User) -> CommentOut:
        comment = self._own_or_404(comment_id)
        ArticleService(self.db).get_visible_article(comment.article_id, user)
        if data.body is not None:
            if comment.author_id != user.id:
                raise ForbiddenException("You can only edit your own comments")
            comment.body = data.body
            comment.mentions = self._parse_mentions(data.body)
        if data.is_resolved is not None:
            if comment.parent_id:
                raise BadRequestException("Only top-level comments can be resolved")
            if comment.author_id != user.id and not is_contributor(user.role):
                raise ForbiddenException("Only the author, editors or administrators can resolve comments")
            comment.is_resolved = data.is_resolved
        self.db.commit()
        self.db.refresh(comment)
        return self._to_out(comment)

    def delete(self, comment_id: int, user: User) -> None:
        comment = self._own_or_404(comment_id)
        if comment.author_id != user.id and not is_admin(user.role):
            raise ForbiddenException("Only the author or an administrator can delete a comment")
        comment.is_deleted = True
        self.db.commit()
