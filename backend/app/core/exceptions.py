"""Domain exceptions translated into HTTP responses by the error handlers."""

from typing import Any


class AppException(Exception):
    """Base class for all application level exceptions."""

    status_code: int = 500
    error_code: str = "INTERNAL_ERROR"

    def __init__(
        self,
        message: str = "An unexpected error occurred",
        *,
        details: Any = None,
        headers: dict[str, str] | None = None,
    ) -> None:
        super().__init__(message)
        self.message = message
        self.details = details
        self.headers = headers


class BadRequestException(AppException):
    status_code = 400
    error_code = "BAD_REQUEST"


class UnauthorizedException(AppException):
    status_code = 401
    error_code = "UNAUTHORIZED"


class ForbiddenException(AppException):
    status_code = 403
    error_code = "FORBIDDEN"


class NotFoundException(AppException):
    status_code = 404
    error_code = "NOT_FOUND"


class ConflictException(AppException):
    status_code = 409
    error_code = "CONFLICT"


class RateLimitException(AppException):
    status_code = 429
    error_code = "RATE_LIMITED"


class AIDisabledException(AppException):
    status_code = 503
    error_code = "AI_DISABLED"


class AIServiceException(AppException):
    """The AI provider failed, timed out or declined the request."""

    status_code = 502
    error_code = "AI_ERROR"
