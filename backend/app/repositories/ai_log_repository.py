"""Data access for AI usage logging (dashboard's "AI usage" widget)."""

from datetime import timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.ai_log import AIQueryLog
from app.utils.time import utcnow


class AIQueryLogRepository:
    def __init__(self, db: Session) -> None:
        self.db = db

    def log(self, user_id: int, feature: str) -> None:
        self.db.add(AIQueryLog(user_id=user_id, feature=feature))
        self.db.flush()

    def count_since(self, days: int = 30) -> int:
        since = utcnow() - timedelta(days=days)
        return self.db.scalar(select(func.count(AIQueryLog.id)).where(AIQueryLog.created_at >= since)) or 0
