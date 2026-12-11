"""User management controller."""

from typing import Annotated

from fastapi import APIRouter, Depends, Path, Query, Response, status
from sqlalchemy.orm import Session

from app.auth.dependencies import AdminUser, CurrentUser
from app.core.config import settings
from app.database.session import get_db
from app.models.enums import UserRole
from app.schemas.common import Page
from app.schemas.user import UserCreate, UserOut, UserUpdate
from app.services.user_service import UserService

router = APIRouter(prefix="/users", tags=["Users"])


def get_user_service(db: Annotated[Session, Depends(get_db)]) -> UserService:
    return UserService(db)


UserServiceDep = Annotated[UserService, Depends(get_user_service)]


@router.post("", response_model=UserOut, status_code=status.HTTP_201_CREATED, summary="Create user (Admin)")
def create_user(payload: UserCreate, admin: AdminUser, service: UserServiceDep) -> UserOut:
    return service.create_user(payload, admin)


@router.get("", response_model=Page[UserOut], summary="List users (Admin)")
def list_users(
    _admin: AdminUser,
    service: UserServiceDep,
    page: Annotated[int, Query(ge=1)] = 1,
    size: Annotated[int, Query(ge=1, le=settings.MAX_PAGE_SIZE)] = 20,
    search: Annotated[str | None, Query(max_length=100)] = None,
    role: UserRole | None = None,
) -> Page[UserOut]:
    return service.list_users(page=page, size=size, search=search, role=role)


@router.get("/{user_id}", response_model=UserOut, summary="Get user (Admin or self)")
def get_user(user_id: Annotated[int, Path(ge=1)], user: CurrentUser, service: UserServiceDep) -> UserOut:
    return service.get_user(user_id, user)


@router.patch("/{user_id}", response_model=UserOut, summary="Update user name, role or password (Admin)")
def update_user(
    user_id: Annotated[int, Path(ge=1)], payload: UserUpdate, admin: AdminUser, service: UserServiceDep
) -> UserOut:
    return service.update_user(user_id, payload, admin)


@router.delete("/{user_id}", status_code=status.HTTP_204_NO_CONTENT, summary="Delete user (Admin)")
def delete_user(user_id: Annotated[int, Path(ge=1)], admin: AdminUser, service: UserServiceDep) -> Response:
    service.delete_user(user_id, admin)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
