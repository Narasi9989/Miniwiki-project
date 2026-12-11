"""Tag controller."""

from typing import Annotated

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.auth.dependencies import CurrentUser
from app.database.session import get_db
from app.schemas.tag import TagOut
from app.services.tag_service import TagService

router = APIRouter(prefix="/tags", tags=["Tags"])


def get_tag_service(db: Annotated[Session, Depends(get_db)]) -> TagService:
    return TagService(db)


@router.get("", response_model=list[TagOut], summary="List tags ordered by usage")
def list_tags(
    _user: CurrentUser,
    service: Annotated[TagService, Depends(get_tag_service)],
    search: Annotated[str | None, Query(max_length=50)] = None,
    limit: Annotated[int, Query(ge=1, le=500)] = 100,
) -> list[TagOut]:
    return service.list_tags(search, limit)
