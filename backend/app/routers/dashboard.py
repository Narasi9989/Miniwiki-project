"""Dashboard controller."""

from typing import Annotated

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.auth.dependencies import CurrentUser
from app.database.session import get_db
from app.schemas.dashboard import DashboardStats
from app.services.dashboard_service import DashboardService

router = APIRouter(prefix="/dashboard", tags=["Dashboard"])


def get_dashboard_service(db: Annotated[Session, Depends(get_db)]) -> DashboardService:
    return DashboardService(db)


@router.get("/stats", response_model=DashboardStats, summary="Knowledge base statistics")
def dashboard_stats(
    user: CurrentUser, service: Annotated[DashboardService, Depends(get_dashboard_service)]
) -> DashboardStats:
    return service.get_stats(user)
