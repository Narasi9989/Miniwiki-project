"""Data access for users."""

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.models.article import Article, ArticleVersion
from app.models.enums import UserRole
from app.models.user import User


class UserRepository:
    def __init__(self, db: Session) -> None:
        self.db = db

    def get_by_id(self, user_id: int) -> User | None:
        return self.db.get(User, user_id)

    def get_by_email(self, email: str) -> User | None:
        return self.db.scalar(select(User).where(func.lower(User.email) == email.lower()))

    def find(
        self,
        *,
        page: int,
        size: int,
        search: str | None = None,
        role: UserRole | None = None,
    ) -> tuple[list[User], int]:
        conditions = []
        if search:
            conditions.append(
                or_(User.name.icontains(search, autoescape=True), User.email.icontains(search, autoescape=True))
            )
        if role:
            conditions.append(User.role == role)

        total = self.db.scalar(select(func.count(User.id)).where(*conditions)) or 0
        stmt = (
            select(User)
            .where(*conditions)
            .order_by(User.created_at.desc(), User.id.desc())
            .offset((page - 1) * size)
            .limit(size)
        )
        return list(self.db.scalars(stmt).all()), total

    def count(self) -> int:
        return self.db.scalar(select(func.count(User.id))) or 0

    def count_by_role(self, role: UserRole) -> int:
        return self.db.scalar(select(func.count(User.id)).where(User.role == role)) or 0

    def has_authored_content(self, user_id: int) -> bool:
        articles = self.db.scalar(select(func.count(Article.id)).where(Article.created_by == user_id)) or 0
        versions = self.db.scalar(select(func.count(ArticleVersion.id)).where(ArticleVersion.updated_by == user_id)) or 0
        return (articles + versions) > 0

    def add(self, user: User) -> User:
        self.db.add(user)
        self.db.flush()
        return user

    def delete(self, user: User) -> None:
        self.db.delete(user)
        self.db.flush()
