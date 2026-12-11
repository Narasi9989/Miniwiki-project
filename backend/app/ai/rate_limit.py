"""In-memory, per-user sliding-window rate limiter for AI endpoints.

Suitable for a single backend process. Behind several workers or servers, replace it with a
shared store (for example Redis) so every process sees the same counts.
"""

import math
import threading
import time
from collections import defaultdict, deque
from typing import Annotated

from fastapi import Depends

from app.auth.dependencies import get_current_user
from app.core.config import settings
from app.core.exceptions import RateLimitException
from app.models.user import User

WINDOW_SECONDS = 60.0


class SlidingWindowRateLimiter:
    def __init__(self, window_seconds: float = WINDOW_SECONDS) -> None:
        self.window = window_seconds
        self._hits: dict[str, deque[float]] = defaultdict(deque)
        self._lock = threading.Lock()

    def check(self, key: str, limit: int) -> None:
        """Record a hit for ``key`` or raise ``RateLimitException`` when over ``limit``."""
        now = time.monotonic()
        with self._lock:
            hits = self._hits[key]
            while hits and now - hits[0] >= self.window:
                hits.popleft()
            if len(hits) >= limit:
                retry_after = max(1, math.ceil(self.window - (now - hits[0])))
                raise RateLimitException(
                    f"Too many AI requests. Please wait {retry_after} seconds and try again.",
                    headers={"Retry-After": str(retry_after)},
                )
            hits.append(now)

    def try_acquire(self, key: str, limit: int) -> bool:
        """Like ``check`` but returns False instead of raising (for optional background work)."""
        try:
            self.check(key, limit)
        except RateLimitException:
            return False
        return True

    def reset(self) -> None:
        with self._lock:
            self._hits.clear()


ai_rate_limiter = SlidingWindowRateLimiter()


def user_key(user: User) -> str:
    return f"user:{user.id}"


def ai_rate_limit(user: Annotated[User, Depends(get_current_user)]) -> None:
    """Dependency applying the per-user AI request limit (AI_RATE_LIMIT_PER_MINUTE)."""
    ai_rate_limiter.check(user_key(user), settings.AI_RATE_LIMIT_PER_MINUTE)
