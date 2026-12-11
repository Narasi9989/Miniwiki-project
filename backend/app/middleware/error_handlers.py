"""Global exception handlers producing a consistent JSON error envelope."""

from typing import Any

from fastapi import FastAPI, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.core.exceptions import AppException, UnauthorizedException
from app.core.logging_config import get_logger

logger = get_logger(__name__)


def _error(status_code: int, error: str, detail: str, errors: list[dict[str, str]] | None = None,
           headers: dict[str, str] | None = None, details: Any = None) -> JSONResponse:
    body: dict[str, Any] = {"error": error, "detail": detail}
    if errors:
        body["errors"] = errors
    if details is not None:
        body["details"] = details
    return JSONResponse(status_code=status_code, content=body, headers=headers)


def register_exception_handlers(app: FastAPI) -> None:
    @app.exception_handler(AppException)
    async def _app_exception(_request: Request, exc: AppException) -> JSONResponse:
        headers = {"WWW-Authenticate": "Bearer"} if isinstance(exc, UnauthorizedException) else exc.headers
        return _error(exc.status_code, exc.error_code, exc.message, headers=headers, details=exc.details)

    @app.exception_handler(RequestValidationError)
    async def _validation_exception(_request: Request, exc: RequestValidationError) -> JSONResponse:
        errors: list[dict[str, str]] = []
        for err in exc.errors():
            location = [str(part) for part in err.get("loc", []) if part not in ("body", "query", "path")]
            message = str(err.get("msg", "Invalid value")).removeprefix("Value error, ")
            errors.append({"field": ".".join(location) or "request", "message": message})
        first = errors[0] if errors else {"field": "request", "message": "Invalid request"}
        detail = f"{first['field']}: {first['message']}" if first["field"] != "request" else first["message"]
        return _error(422, "VALIDATION_ERROR", detail, errors)

    @app.exception_handler(StarletteHTTPException)
    async def _http_exception(_request: Request, exc: StarletteHTTPException) -> JSONResponse:
        return _error(exc.status_code, "HTTP_ERROR", str(exc.detail), headers=getattr(exc, "headers", None))

    @app.exception_handler(IntegrityError)
    async def _integrity_exception(_request: Request, exc: IntegrityError) -> JSONResponse:
        logger.warning("Integrity error: %s", exc.orig)
        return _error(status.HTTP_409_CONFLICT, "CONFLICT", "The operation conflicts with existing data")

    @app.exception_handler(SQLAlchemyError)
    async def _db_exception(_request: Request, exc: SQLAlchemyError) -> JSONResponse:
        logger.exception("Database error", exc_info=exc)
        return _error(status.HTTP_500_INTERNAL_SERVER_ERROR, "DATABASE_ERROR", "A database error occurred")

    @app.exception_handler(Exception)
    async def _unhandled_exception(_request: Request, exc: Exception) -> JSONResponse:
        logger.exception("Unhandled error", exc_info=exc)
        return _error(status.HTTP_500_INTERNAL_SERVER_ERROR, "INTERNAL_ERROR", "An unexpected error occurred")
