"""Data access for password reset tokens."""

import secrets

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.models.auth_tokens import PasswordResetToken
from app.repositories.refresh_token_repository import hash_token
from app.utils.time import utcnow


class PasswordResetRepository:
    def __init__(self, db: Session) -> None:
        self.db = db

    def issue(self, user_id: int) -> str:
        raw_token = secrets.token_urlsafe(32)
        self.db.add(
            PasswordResetToken(
                user_id=user_id,
                token_hash=hash_token(raw_token),
                expires_at=utcnow() + settings.password_reset_token_lifetime,
            )
        )
        self.db.flush()
        return raw_token

    def get_valid(self, raw_token: str) -> PasswordResetToken | None:
        token = self.db.scalar(select(PasswordResetToken).where(PasswordResetToken.token_hash == hash_token(raw_token)))
        if token is None or token.used or token.expires_at < utcnow():
            return None
        return token

    def mark_used(self, token: PasswordResetToken) -> None:
        token.used = True
        self.db.flush()
