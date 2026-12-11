"""Authentication controller."""

from typing import Annotated

from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from app.auth.dependencies import CurrentUser
from app.database.session import get_db
from app.schemas.auth import (
    ChangePasswordRequest,
    ForgotPasswordRequest,
    LoginRequest,
    RefreshRequest,
    RegisterRequest,
    ResetPasswordRequest,
    TokenResponse,
)
from app.schemas.common import MessageResponse
from app.schemas.user import ProfileUpdate, UserOut
from app.services.auth_service import AuthService
from app.services.user_service import UserService

router = APIRouter(prefix="/auth", tags=["Authentication"])


def get_auth_service(db: Annotated[Session, Depends(get_db)]) -> AuthService:
    return AuthService(db)


def get_user_service(db: Annotated[Session, Depends(get_db)]) -> UserService:
    return UserService(db)


AuthServiceDep = Annotated[AuthService, Depends(get_auth_service)]
UserServiceDep = Annotated[UserService, Depends(get_user_service)]


@router.post(
    "/register",
    response_model=TokenResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Register a new account (role selectable, defaults to VIEWER)",
)
def register(payload: RegisterRequest, service: AuthServiceDep) -> TokenResponse:
    return service.register(payload)


@router.post("/login", response_model=TokenResponse, summary="Authenticate and obtain a JWT + refresh token")
def login(payload: LoginRequest, service: AuthServiceDep) -> TokenResponse:
    return service.login(payload)


@router.post("/refresh", response_model=TokenResponse, summary="Exchange a refresh token for a new access token")
def refresh(payload: RefreshRequest, service: AuthServiceDep) -> TokenResponse:
    return service.refresh(payload.refresh_token)


@router.post(
    "/logout", response_model=MessageResponse, summary="Revoke a refresh token (sign out of this session)"
)
def logout(payload: RefreshRequest, service: AuthServiceDep) -> MessageResponse:
    service.logout(payload.refresh_token)
    return MessageResponse(message="Signed out")


@router.post(
    "/forgot-password",
    response_model=MessageResponse,
    summary="Request a password reset link (always returns success)",
)
def forgot_password(payload: ForgotPasswordRequest, service: AuthServiceDep) -> MessageResponse:
    service.forgot_password(payload.email)
    return MessageResponse(message="If that email exists, a password reset link has been sent.")


@router.post("/reset-password", response_model=MessageResponse, summary="Reset a password using a reset token")
def reset_password(payload: ResetPasswordRequest, service: AuthServiceDep) -> MessageResponse:
    service.reset_password(payload)
    return MessageResponse(message="Password updated. Please sign in with your new password.")


@router.post(
    "/change-password", response_model=MessageResponse, summary="Change the current user's password"
)
def change_password(payload: ChangePasswordRequest, user: CurrentUser, service: AuthServiceDep) -> MessageResponse:
    service.change_password(user, payload)
    return MessageResponse(message="Password changed")


@router.get("/me", response_model=UserOut, summary="Current authenticated user")
def me(user: CurrentUser) -> UserOut:
    return UserOut.model_validate(user)


@router.patch("/me", response_model=UserOut, summary="Update the current user's own profile (name, department)")
def update_me(payload: ProfileUpdate, user: CurrentUser, service: UserServiceDep) -> UserOut:
    return service.update_profile(user, payload)

