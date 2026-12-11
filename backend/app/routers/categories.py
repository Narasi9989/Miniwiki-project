"""Category controller."""

from typing import Annotated

from fastapi import APIRouter, Depends, Path, Query, Response, status
from sqlalchemy.orm import Session

from app.auth.dependencies import AdminUser, CurrentUser
from app.database.session import get_db
from app.schemas.category import CategoryCreate, CategoryOut, CategoryUpdate
from app.services.category_service import CategoryService

router = APIRouter(prefix="/categories", tags=["Categories"])


def get_category_service(db: Annotated[Session, Depends(get_db)]) -> CategoryService:
    return CategoryService(db)


CategoryServiceDep = Annotated[CategoryService, Depends(get_category_service)]


@router.post("", response_model=CategoryOut, status_code=status.HTTP_201_CREATED, summary="Create category (Admin)")
def create_category(payload: CategoryCreate, _admin: AdminUser, service: CategoryServiceDep) -> CategoryOut:
    return service.create_category(payload)


@router.get("", response_model=list[CategoryOut], summary="List categories with article counts")
def list_categories(
    _user: CurrentUser,
    service: CategoryServiceDep,
    search: Annotated[str | None, Query(max_length=100)] = None,
) -> list[CategoryOut]:
    return service.list_categories(search)


@router.get("/{category_id}", response_model=CategoryOut, summary="Get category")
def get_category(
    category_id: Annotated[int, Path(ge=1)], _user: CurrentUser, service: CategoryServiceDep
) -> CategoryOut:
    return service.get_category(category_id)


@router.put("/{category_id}", response_model=CategoryOut, summary="Update category (Admin)")
def update_category(
    category_id: Annotated[int, Path(ge=1)],
    payload: CategoryUpdate,
    _admin: AdminUser,
    service: CategoryServiceDep,
) -> CategoryOut:
    return service.update_category(category_id, payload)


@router.delete("/{category_id}", status_code=status.HTTP_204_NO_CONTENT, summary="Delete category (Admin)")
def delete_category(
    category_id: Annotated[int, Path(ge=1)], _admin: AdminUser, service: CategoryServiceDep
) -> Response:
    service.delete_category(category_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
