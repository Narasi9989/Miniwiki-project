"""FastAPI application entrypoint."""

import asyncio
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.core.config import settings
from app.core.logging_config import get_logger, setup_logging
from app.database.init_db import init_db
from app.middleware import RequestLoggingMiddleware, register_exception_handlers
from app.realtime import hub
from app.routers import api_router

setup_logging()
logger = get_logger(__name__)

DESCRIPTION = """
**Mini Wiki** is an internal knowledge base portal.

* JWT authentication - click **Authorize** and paste the `access_token` from `/api/auth/login`.
* Roles: **ADMIN**, **EDITOR**, **VIEWER** (role based access control).
* Articles support categories, tags, soft delete, automatic version history and version comparison.

Demo accounts: `narasimha.admin@miniwiki.com / Admin@123`, `sonal.editor@miniwiki.com / Editor@123`, `tharun.viewer@miniwiki.com / Viewer@123`
"""

OPENAPI_TAGS = [
    {"name": "Authentication", "description": "Register, login and current user"},
    {"name": "Users", "description": "User management (Admin)"},
    {"name": "Categories", "description": "Knowledge categories"},
    {"name": "Articles", "description": "Articles, search, versions and comparison"},
    {"name": "Tags", "description": "Tag catalogue"},
    {"name": "Collections", "description": "Named groupings of articles"},
    {"name": "Dashboard", "description": "Statistics"},
    {"name": "Reviews", "description": "Approval workflow: review requests, approvals, change requests"},
    {"name": "Comments", "description": "Article comments with @mentions"},
    {"name": "Notifications", "description": "In-app notifications"},
    {"name": "Activity", "description": "Activity timeline / audit log"},
    {"name": "Search", "description": "Advanced full-text, semantic and hybrid search"},
    {"name": "Knowledge Health", "description": "Stale, broken, duplicate and under-tagged knowledge"},
    {"name": "Analytics", "description": "Views, searches, contributors and growth"},
    {"name": "Templates", "description": "Knowledge templates"},
    {"name": "Bookmarks", "description": "Saved articles, favourite collections, recent views"},
    {"name": "Admin", "description": "Workspace settings, roles & permissions"},
    {"name": "AI", "description": "Optional AI features (enabled with AI_ENABLED and ANTHROPIC_API_KEY)"},
    {"name": "Live", "description": "WebSocket at /api/live: page update events and who is viewing or editing"},
    {"name": "Health", "description": "Service health"},
]


@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
    logger.info("Starting %s v%s", settings.APP_NAME, settings.APP_VERSION)
    init_db()
    hub.bind_loop(asyncio.get_running_loop())
    yield
    await hub.close_all()
    hub.bind_loop(None)
    logger.info("Shutting down %s", settings.APP_NAME)


app = FastAPI(
    title=settings.APP_NAME,
    version=settings.APP_VERSION,
    description=DESCRIPTION,
    openapi_tags=OPENAPI_TAGS,
    docs_url="/docs",
    redoc_url="/redoc",
    openapi_url=f"{settings.API_PREFIX}/openapi.json",
    lifespan=lifespan,
    debug=settings.DEBUG,
)

register_exception_handlers(app)
app.add_middleware(RequestLoggingMiddleware)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
    expose_headers=["X-Request-ID", "X-Process-Time"],
)

app.include_router(api_router, prefix=settings.API_PREFIX)


@app.get("/", tags=["Health"], summary="Service information")
def root() -> dict[str, str]:
    return {"name": settings.APP_NAME, "version": settings.APP_VERSION, "docs": "/docs"}


@app.get(f"{settings.API_PREFIX}/health", tags=["Health"], summary="Health check")
def health() -> dict[str, str]:
    return {"status": "ok"}


if __name__ == "__main__":
    import uvicorn

    # Local-only and without reload; see run.py for a launcher that explains port errors.
    uvicorn.run("app.main:app", host="127.0.0.1", port=8000)


