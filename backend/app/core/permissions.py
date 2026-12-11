"""Role groups used for role based access control."""

from app.models.enums import UserRole

ADMIN_ONLY: tuple[UserRole, ...] = (UserRole.ADMIN,)
CONTRIBUTORS: tuple[UserRole, ...] = (UserRole.ADMIN, UserRole.EDITOR)
ALL_ROLES: tuple[UserRole, ...] = (UserRole.ADMIN, UserRole.EDITOR, UserRole.VIEWER)


def is_contributor(role: UserRole) -> bool:
    return role in CONTRIBUTORS


def is_admin(role: UserRole) -> bool:
    return role == UserRole.ADMIN
