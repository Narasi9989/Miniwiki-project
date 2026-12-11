"""User management business logic."""

from sqlalchemy.orm import Session

from app.auth.password import hash_password
from app.core.exceptions import BadRequestException, ConflictException, ForbiddenException, NotFoundException
from app.core.logging_config import get_logger
from app.core.permissions import is_admin
from app.models.enums import UserRole
from app.models.user import User
from app.repositories.user_repository import UserRepository
from app.schemas.common import Page
from app.schemas.user import ProfileUpdate, UserCreate, UserOut, UserUpdate

logger = get_logger(__name__)


class UserService:
    def __init__(self, db: Session) -> None:
        self.db = db
        self.users = UserRepository(db)

    def _get_or_404(self, user_id: int) -> User:
        user = self.users.get_by_id(user_id)
        if user is None:
            raise NotFoundException(f"User {user_id} not found")
        return user

    def create_user(self, data: UserCreate, actor: User) -> UserOut:
        email = data.email.lower()
        if self.users.get_by_email(email):
            raise ConflictException("An account with this email already exists")
        user = User(name=data.name, email=email, password_hash=hash_password(data.password), role=data.role)
        self.users.add(user)
        self.db.commit()
        self.db.refresh(user)
        logger.info("User %s created by admin %s with role %s", user.id, actor.id, user.role.value)
        return UserOut.model_validate(user)

    def get_user(self, user_id: int, actor: User) -> UserOut:
        if not is_admin(actor.role) and actor.id != user_id:
            raise ForbiddenException("You can only view your own profile")
        return UserOut.model_validate(self._get_or_404(user_id))

    def list_users(self, *, page: int, size: int, search: str | None, role: UserRole | None) -> Page[UserOut]:
        users, total = self.users.find(page=page, size=size, search=search, role=role)
        return Page[UserOut](
            items=[UserOut.model_validate(u) for u in users],
            total=total,
            page=page,
            size=size,
            pages=Page.total_pages(total, size),
        )

    def update_user(self, user_id: int, data: UserUpdate, actor: User) -> UserOut:
        user = self._get_or_404(user_id)
        if data.role is not None and data.role != user.role:
            if user.id == actor.id:
                raise BadRequestException("You cannot change your own role")
            if user.role == UserRole.ADMIN and self.users.count_by_role(UserRole.ADMIN) <= 1:
                raise BadRequestException("At least one administrator is required")
            user.role = data.role
        if data.name is not None:
            user.name = data.name
        if data.password is not None:
            user.password_hash = hash_password(data.password)
        self.db.commit()
        self.db.refresh(user)
        logger.info("User %s updated by admin %s", user.id, actor.id)
        return UserOut.model_validate(user)

    def update_profile(self, user: User, data: ProfileUpdate) -> UserOut:
        """Self-service edit: only name/department. Role changes must go through an admin."""
        if data.name is not None:
            user.name = data.name
        if data.department is not None:
            user.department = data.department
        self.db.commit()
        self.db.refresh(user)
        logger.info("User %s updated their own profile", user.id)
        return UserOut.model_validate(user)

    def delete_user(self, user_id: int, actor: User) -> None:
        user = self._get_or_404(user_id)
        if user.id == actor.id:
            raise BadRequestException("You cannot delete your own account")
        if self.users.has_authored_content(user.id):
            raise ConflictException(
                "This user has authored articles or revisions. Change their role to VIEWER instead of deleting."
            )
        self.users.delete(user)
        self.db.commit()
        logger.info("User %s deleted by admin %s", user_id, actor.id)
