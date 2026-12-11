"""Activity log: record and query who did what (Activity Center, article timelines)."""

import json
from datetime import timedelta
from typing import Any

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.core.permissions import is_admin, is_contributor
from app.models.article import Article
from app.models.enums import ArticleStatus
from app.models.system import ActivityLog
from app.models.user import User
from app.schemas.collaboration import ActivityOut
from app.schemas.common import Page
from app.schemas.user import UserBrief
from app.utils.time import utcnow

# Actions only administrators should see in the activity feed.
ADMIN_ONLY_ENTITY_TYPES = ("settings", "user")


class ActivityService:
    def __init__(self, db: Session) -> None:
        self.db = db

    def log(
        self,
        actor: User | None,
        action: str,
        message: str,
        *,
        entity_type: str,
        entity_id: int | None = None,
        article_id: int | None = None,
        details: dict[str, Any] | None = None,
    ) -> ActivityLog:
        """Stage an activity entry; the caller's commit persists it with the change it describes."""
        entry = ActivityLog(
            actor_id=actor.id if actor else None,
            action=action,
            entity_type=entity_type,
            entity_id=entity_id,
            article_id=article_id,
            message=message[:500],
            details=json.dumps(details) if details else None,
        )
        self.db.add(entry)
        return entry

    def _visibility(self, user: User) -> list[Any]:
        conditions: list[Any] = []
        if not is_admin(user.role):
            conditions.append(ActivityLog.entity_type.not_in(ADMIN_ONLY_ENTITY_TYPES))
        if not is_contributor(user.role):
            # Viewers only see activity about published articles (or non-article activity).
            published = select(Article.id).where(
                Article.status == ArticleStatus.PUBLISHED, Article.is_deleted.is_(False)
            )
            conditions.append(or_(ActivityLog.article_id.is_(None), ActivityLog.article_id.in_(published)))
        return conditions

    def list(
        self,
        user: User,
        *,
        page: int = 1,
        size: int = 20,
        article_id: int | None = None,
        actor_id: int | None = None,
        entity_type: str | None = None,
        action: str | None = None,
        days: int | None = None,
    ) -> Page[ActivityOut]:
        conditions = self._visibility(user)
        if article_id:
            conditions.append(ActivityLog.article_id == article_id)
        if actor_id:
            conditions.append(ActivityLog.actor_id == actor_id)
        if entity_type:
            conditions.append(ActivityLog.entity_type == entity_type)
        if action:
            conditions.append(ActivityLog.action.startswith(action))
        if days:
            conditions.append(ActivityLog.created_at >= utcnow() - timedelta(days=days))

        total = self.db.scalar(select(func.count(ActivityLog.id)).where(*conditions)) or 0
        rows = self.db.scalars(
            select(ActivityLog)
            .where(*conditions)
            .order_by(ActivityLog.created_at.desc(), ActivityLog.id.desc())
            .offset((page - 1) * size)
            .limit(size)
        ).all()
        titles = self._titles({r.article_id for r in rows if r.article_id})
        return Page[ActivityOut](
            items=[self.to_out(r, titles.get(r.article_id or 0)) for r in rows],
            total=total,
            page=page,
            size=size,
            pages=Page.total_pages(total, size),
        )

    def _titles(self, ids: set[int]) -> dict[int, str]:
        if not ids:
            return {}
        return dict(self.db.execute(select(Article.id, Article.title).where(Article.id.in_(ids))).all())

    @staticmethod
    def to_out(entry: ActivityLog, article_title: str | None = None) -> ActivityOut:
        details = None
        if entry.details:
            try:
                details = json.loads(entry.details)
            except ValueError:
                details = None
        return ActivityOut(
            id=entry.id,
            actor=UserBrief.model_validate(entry.actor) if entry.actor else None,
            action=entry.action,
            entity_type=entry.entity_type,
            entity_id=entry.entity_id,
            article_id=entry.article_id,
            article_title=article_title,
            message=entry.message,
            details=details,
            created_at=entry.created_at,
        )
