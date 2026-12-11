"""Data access for refresh tokens (session renewal)."""

import hashlib
import secrets
from datetime import datetime

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.core.config import settings
from app.models.auth_tokens import RefreshToken
from app.utils.time import utcnow


def hash_token(raw_token: str) -> str:
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()


class RefreshTokenRepository:
    def __init__(self, db: Session) -> None:
        self.db = db

    def issue(self, user_id: int) -> tuple[str, datetime]:
        """Create and persist a new refresh token, returning the raw (unhashed) value and its expiry."""
        raw_token = secrets.token_urlsafe(48)
        expires_at = utcnow() + settings.refresh_token_lifetime
        self.db.add(RefreshToken(user_id=user_id, token_hash=hash_token(raw_token), expires_at=expires_at))
        self.db.flush()
        return raw_token, expires_at

    def get_valid(self, raw_token: str) -> RefreshToken | None:
        token = self.db.scalar(select(RefreshToken).where(RefreshToken.token_hash == hash_token(raw_token)))
        if token is None or token.revoked or token.expires_at < utcnow():
            return None
        return token

    def revoke(self, token: RefreshToken) -> None:
        token.revoked = True
        self.db.flush()

    def revoke_all_for_user(self, user_id: int) -> None:
        self.db.execute(
            update(RefreshToken).where(RefreshToken.user_id == user_id, RefreshToken.revoked.is_(False)).values(revoked=True)
        )
        self.db.flush()
