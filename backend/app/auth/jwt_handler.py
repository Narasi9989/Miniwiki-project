"""JWT creation and validation."""

from datetime import UTC, datetime, timedelta
from typing import Any

import jwt

from app.core.config import settings
from app.core.exceptions import UnauthorizedException


def create_access_token(subject: int | str, role: str, expires_minutes: int | None = None) -> tuple[str, int]:
    """Create a signed access token. Returns (token, expires_in_seconds)."""
    minutes = expires_minutes or settings.ACCESS_TOKEN_EXPIRE_MINUTES
    now = datetime.now(UTC)
    payload: dict[str, Any] = {
        "sub": str(subject),
        "role": role,
        "type": "access",
        "iat": now,
        "exp": now + timedelta(minutes=minutes),
    }
    token = jwt.encode(payload, settings.JWT_SECRET_KEY, algorithm=settings.JWT_ALGORITHM)
    return token, minutes * 60


def decode_access_token(token: str) -> dict[str, Any]:
    try:
        payload: dict[str, Any] = jwt.decode(
            token, settings.JWT_SECRET_KEY, algorithms=[settings.JWT_ALGORITHM]
        )
    except jwt.ExpiredSignatureError as exc:
        raise UnauthorizedException("Your session has expired. Please sign in again.") from exc
    except jwt.InvalidTokenError as exc:
        raise UnauthorizedException("Invalid authentication token") from exc
    if payload.get("type") != "access":
        raise UnauthorizedException("Invalid token type")
    return payload
