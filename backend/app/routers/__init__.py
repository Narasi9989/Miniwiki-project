from fastapi import APIRouter

from app.routers import (
    admin,
    ai,
    articles,
    auth,
    categories,
    collaboration,
    collections,
    dashboard,
    knowledge,
    live,
    tags,
    users,
)

api_router = APIRouter()
api_router.include_router(auth.router)
api_router.include_router(users.router)
api_router.include_router(categories.router)
api_router.include_router(articles.router)
api_router.include_router(tags.router)
api_router.include_router(collections.router)
api_router.include_router(dashboard.router)
api_router.include_router(ai.router)
api_router.include_router(collaboration.reviews)
api_router.include_router(collaboration.comments)
api_router.include_router(collaboration.notifications)
api_router.include_router(collaboration.activity)
api_router.include_router(knowledge.search)
api_router.include_router(knowledge.health)
api_router.include_router(knowledge.analytics)
api_router.include_router(knowledge.templates)
api_router.include_router(knowledge.bookmarks)
api_router.include_router(admin.router)
api_router.include_router(live.router)

__all__ = ["api_router"]
