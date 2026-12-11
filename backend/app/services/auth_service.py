"""Authentication business logic: registration, login, refresh tokens and password management."""

from sqlalchemy.orm import Session

from app.auth.jwt_handler import create_access_token
from app.auth.password import hash_password, verify_password
from app.core.exceptions import BadRequestException, ConflictException, NotFoundException, UnauthorizedException
from app.core.logging_config import get_logger
from app.models.user import User
from app.repositories.password_reset_repository import PasswordResetRepository
from app.repositories.refresh_token_repository import RefreshTokenRepository
from app.repositories.user_repository import UserRepository
from app.schemas.auth import (
    ChangePasswordRequest,
    LoginRequest,
    RegisterRequest,
    ResetPasswordRequest,
    TokenResponse,
)
from app.schemas.user import UserOut
from app.utils.time import utcnow

logger = get_logger(__name__)


class AuthService:
    def __init__(self, db: Session) -> None:
        self.db = db
        self.users = UserRepository(db)
        self.refresh_tokens = RefreshTokenRepository(db)
        self.password_resets = PasswordResetRepository(db)

    def register(self, data: RegisterRequest) -> TokenResponse:
        email = data.email.lower()
        if self.users.get_by_email(email):
            raise ConflictException("An account with this email already exists")

        # Self registration honours the role picked on the form (defaults to VIEWER). Admins can
        # change anyone's role later from the User Management page.
        user = User(
            name=data.name,
            email=email,
            password_hash=hash_password(data.password),
            role=data.role,
            employee_id=data.employee_id,
            department=data.department,
        )
        self.users.add(user)
        self.db.commit()
        self.db.refresh(user)
        logger.info("New user registered: id=%s email=%s role=%s", user.id, user.email, user.role.value)
        return self._token_for(user)

    def login(self, data: LoginRequest) -> TokenResponse:
        user = self.users.get_by_email(data.email.lower())
        if user is None or not verify_password(data.password, user.password_hash):
            logger.warning("Failed login attempt for %s", data.email)
            raise UnauthorizedException("Invalid email or password")
        user.last_login_at = utcnow()
        self.db.commit()
        self.db.refresh(user)
        logger.info("User logged in: id=%s role=%s", user.id, user.role.value)
        return self._token_for(user)

    def refresh(self, raw_refresh_token: str) -> TokenResponse:
        """Rotate a refresh token: the old one is revoked and a new access/refresh pair is issued."""
        token = self.refresh_tokens.get_valid(raw_refresh_token)
        if token is None:
            raise UnauthorizedException("Refresh token is invalid or has expired. Please sign in again.")
        user = self.users.get_by_id(token.user_id)
        if user is None:
            raise UnauthorizedException("User account no longer exists")
        self.refresh_tokens.revoke(token)
        self.db.commit()
        return self._token_for(user)

    def logout(self, raw_refresh_token: str) -> None:
        token = self.refresh_tokens.get_valid(raw_refresh_token)
        if token is not None:
            self.refresh_tokens.revoke(token)
            self.db.commit()

    def forgot_password(self, email: str) -> None:
        """Always succeeds (no response difference) so attackers cannot discover which emails exist."""
        user = self.users.get_by_email(email.lower())
        if user is None:
            logger.info("Password reset requested for unknown email %s", email)
            return
        raw_token = self.password_resets.issue(user.id)
        self.db.commit()
        # No SMTP server is configured in this project; log the reset link so it can be used in
        # development/demo environments. Wire a real mail provider here for production.
        logger.info(
            "Password reset requested for user %s (%s). Reset link: /reset-password?token=%s",
            user.id,
            user.email,
            raw_token,
        )

    def reset_password(self, data: ResetPasswordRequest) -> None:
        token = self.password_resets.get_valid(data.token)
        if token is None:
            raise BadRequestException("This reset link is invalid or has expired. Please request a new one.")
        user = self.users.get_by_id(token.user_id)
        if user is None:
            raise NotFoundException("User account no longer exists")
        user.password_hash = hash_password(data.new_password)
        self.password_resets.mark_used(token)
        self.refresh_tokens.revoke_all_for_user(user.id)  # force re-login everywhere after a reset
        self.db.commit()
        logger.info("Password reset completed for user %s", user.id)

    def change_password(self, user: User, data: ChangePasswordRequest) -> None:
        if not verify_password(data.current_password, user.password_hash):
            raise BadRequestException("Current password is incorrect")
        user.password_hash = hash_password(data.new_password)
        self.db.commit()
        logger.info("Password changed for user %s", user.id)

    def _token_for(self, user: User) -> TokenResponse:
        access_token, expires_in = create_access_token(user.id, user.role.value)
        refresh_token, _expiry = self.refresh_tokens.issue(user.id)
        self.db.commit()
        return TokenResponse(
            access_token=access_token,
            refresh_token=refresh_token,
            expires_in=expires_in,
            user=UserOut.model_validate(user),
        )

