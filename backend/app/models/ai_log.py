"""Lightweight AI usage tracking for the dashboard's "AI usage" widget and future analytics.

One row per user-initiated AI feature call (ask, write, suggest-metadata, ...). Intentionally
minimal here; richer query/answer history (AIQueries/AISearchHistory) is a later phase.
"""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from app.database.base import Base
from app.utils.time import utcnow


class AIQueryLog(Base):
    __tablename__ = "ai_query_log"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    feature: Mapped[str] = mapped_column(String(50), nullable=False, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, nullable=False, index=True)
