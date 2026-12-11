"""Article business logic including automatic versioning and RBAC rules."""

from collections.abc import Callable

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.exceptions import ConflictException, ForbiddenException, NotFoundException
from app.core.logging_config import get_logger
from app.core.permissions import is_admin, is_contributor
from app.models.article import Article, ArticleVersion
from app.models.category import Category
from app.models.enums import ArticleStatus
from app.models.user import User
from app.realtime import publish_article_event
from app.repositories.article_repository import ArticleFilter, ArticleRepository
from app.repositories.category_repository import CategoryRepository
from app.repositories.tag_repository import TagRepository
from app.repositories.version_repository import VersionRepository
from app.schemas.article import ArticleCreate, ArticleListItem, ArticleOut, ArticleUpdate
from app.schemas.common import Page
from app.services.activity_service import ActivityService
from app.services.notification_service import NotificationService
from app.services.workspace_service import WorkspaceService
from app.utils.time import utcnow

logger = get_logger(__name__)

# Called after an update has been committed with the saved version and the new title/content.
VersionSavedCallback = Callable[[ArticleVersion, str, str], None]


class ArticleService:
    def __init__(self, db: Session) -> None:
        self.db = db
        self.articles = ArticleRepository(db)
        self.categories = CategoryRepository(db)
        self.tags = TagRepository(db)
        self.versions = VersionRepository(db)
        self.activity = ActivityService(db)
        self.notifications = NotificationService(db)

    # ------------------------------------------------------------------ helpers
    @staticmethod
    def visible_statuses(user: User) -> list[ArticleStatus] | None:
        """Viewers only ever see published articles."""
        return None if is_contributor(user.role) else [ArticleStatus.PUBLISHED]

    def get_visible_article(self, article_id: int, user: User) -> Article:
        article = self.articles.get_by_id(article_id)
        allowed = self.visible_statuses(user)
        if article is None or (allowed and article.status not in allowed):
            raise NotFoundException(f"Article {article_id} not found")
        return article

    def _ensure_status_allowed(
        self, status: ArticleStatus, user: User, *, current: ArticleStatus | None = None, bypass_review: bool = False
    ) -> None:
        if status == ArticleStatus.ARCHIVED and not is_admin(user.role):
            raise ForbiddenException("Only administrators can archive articles")
        # Approval workflow: with "require review to publish" on, non-admins publish only through an
        # approved review (ReviewService passes bypass_review=True when the approval publishes).
        if (
            status == ArticleStatus.PUBLISHED
            and current != ArticleStatus.PUBLISHED
            and not bypass_review
            and not is_admin(user.role)
            and WorkspaceService(self.db).get().require_review_to_publish
        ):
            raise ForbiddenException(
                "Publishing requires an approved review in this workspace. Request a review instead."
            )

    def _resolve_category(self, category_id: int | None) -> Category | None:
        if category_id is None:
            return None
        category = self.categories.get_by_id(category_id)
        if category is None:
            raise NotFoundException(f"Category {category_id} not found")
        return category

    @staticmethod
    def _to_out(article: Article) -> ArticleOut:
        return ArticleOut.model_validate(article)

    # ------------------------------------------------------------------ queries
    def list_articles(
        self,
        filters: ArticleFilter,
        *,
        page: int,
        size: int,
        sort_by: str,
        sort_order: str,
        user: User,
    ) -> Page[ArticleListItem]:
        filters.allowed_statuses = self.visible_statuses(user)
        items, total = self.articles.find(filters, page=page, size=size, sort_by=sort_by, sort_order=sort_order)
        return Page[ArticleListItem](
            items=[ArticleListItem.model_validate(a) for a in items],
            total=total,
            page=page,
            size=size,
            pages=Page.total_pages(total, size),
        )

    def get_article(self, article_id: int, user: User) -> ArticleOut:
        return self._to_out(self.get_visible_article(article_id, user))

    # ------------------------------------------------------------------ commands
    def create_article(self, data: ArticleCreate, user: User) -> ArticleOut:
        self._ensure_status_allowed(data.status, user)
        category = self._resolve_category(data.category_id)
        article = Article(
            title=data.title,
            content=data.content,
            status=data.status,
            category=category,
            created_by=user.id,
            tags=self.tags.get_or_create_many(data.tags),
        )
        self.articles.add(article)
        self.activity.log(
            user,
            "article.created",
            f"created “{article.title}”",
            entity_type="article",
            entity_id=article.id,
            article_id=article.id,
            details={"status": article.status.value},
        )
        self.db.commit()
        self.db.refresh(article)
        logger.info("Article %s created by user %s", article.id, user.id)
        publish_article_event(
            {"type": "article.created", "article_id": article.id, "by": {"id": user.id, "name": user.name}}, article.status
        )
        return self._to_out(article)

    def update_article(
        self,
        article_id: int,
        data: ArticleUpdate,
        user: User,
        on_version_saved: VersionSavedCallback | None = None,
        *,
        bypass_review: bool = False,
        action: str | None = None,
    ) -> ArticleOut:
        article = self.articles.get_by_id(article_id)
        if article is None:
            raise NotFoundException(f"Article {article_id} not found")
        if article.status == ArticleStatus.ARCHIVED and not is_admin(user.role):
            raise ForbiddenException("Archived articles can only be modified by administrators")
        if data.base_version_count is not None and data.base_version_count != article.version_count:
            editor = article.last_editor
            raise ConflictException(
                f"{editor.name if editor else 'Someone'} saved a newer version of this article while you were "
                "editing. Review their changes before saving, or save again to overwrite them.",
                details={
                    "reason": "edit_conflict",
                    "current_version_count": article.version_count,
                    "your_version_count": data.base_version_count,
                    "updated_at": article.updated_at.isoformat() if article.updated_at else None,
                    "last_editor": {"id": editor.id, "name": editor.name} if editor else None,
                },
            )

        previous_title = article.title
        previous_content = article.content
        changed: list[str] = []

        if data.title is not None and data.title != article.title:
            article.title = data.title
            changed.append("title")
        if data.content is not None and data.content != article.content:
            article.content = data.content
            changed.append("content")
        previous_status = article.status
        if data.status is not None and data.status != article.status:
            self._ensure_status_allowed(data.status, user, current=article.status, bypass_review=bypass_review)
            article.status = data.status
            changed.append(f"status → {data.status.value}")
        if "category_id" in data.model_fields_set and data.category_id != article.category_id:
            article.category = self._resolve_category(data.category_id)
            changed.append("category")
        if data.tags is not None and sorted(data.tags) != sorted(article.tag_names):
            article.tags = self.tags.get_or_create_many(data.tags)
            changed.append("tags")

        if not changed:
            return self._to_out(article)

        version = ArticleVersion(
            article_id=article.id,
            version_no=self.versions.next_version_no(article.id),
            title_snapshot=previous_title,
            content_snapshot=previous_content,
            updated_by=user.id,
            updated_at=utcnow(),
            change_summary=data.change_summary or f"Updated {', '.join(changed)}",
        )
        self.versions.add(version)
        article.updated_at = utcnow()
        article.last_edited_by = user.id

        text_changed = any(field in changed for field in ("title", "content"))
        status_changed = article.status != previous_status
        if action is None:
            action = "article.updated" if text_changed or not status_changed else "article.status_changed"
        self.activity.log(
            user,
            action,
            version.change_summary or "updated the article",
            entity_type="article",
            entity_id=article.id,
            article_id=article.id,
            details={
                "version_no": version.version_no,
                "changed": changed,
                **({"from_status": previous_status.value, "to_status": article.status.value} if status_changed else {}),
            },
        )
        if text_changed:
            self.notifications.notify_article_updated(article, user, version.change_summary or "")
        self.db.commit()
        self.db.refresh(article)
        logger.info("Article %s updated by user %s (version %s saved)", article.id, user.id, version.version_no)
        publish_article_event(
            {
                "type": "article.updated",
                "article_id": article.id,
                "version_count": article.version_count,
                "updated_at": article.updated_at.isoformat() if article.updated_at else None,
                "title": article.title,
                "status": article.status.value,
                "changed": changed,
                "by": {"id": user.id, "name": user.name},
            },
            article.status,
        )
        if on_version_saved is not None:
            on_version_saved(version, article.title, article.content)
        return self._to_out(article)

    def list_trash(self, limit: int = 200) -> list[ArticleListItem]:
        """Deleted articles, most recently deleted first (Admin; the router enforces the role)."""
        stmt = (
            select(Article)
            .where(Article.is_deleted.is_(True))
            .order_by(Article.updated_at.desc(), Article.id.desc())
            .limit(limit)
        )
        return [ArticleListItem.model_validate(a) for a in self.db.scalars(stmt).unique().all()]

    def restore_article(self, article_id: int, user: User) -> ArticleOut:
        article = self.articles.get_by_id(article_id, include_deleted=True)
        if article is None or not article.is_deleted:
            raise NotFoundException(f"Article {article_id} is not in the trash")
        article.is_deleted = False
        article.updated_at = utcnow()
        self.activity.log(
            user, "article.restored", f"restored “{article.title}” from the trash", entity_type="article", entity_id=article.id
        )
        self.db.commit()
        self.db.refresh(article)
        logger.info("Article %s restored by user %s", article_id, user.id)
        publish_article_event(
            {"type": "article.restored", "article_id": article.id, "title": article.title, "by": {"id": user.id, "name": user.name}},
            article.status,
        )
        return self._to_out(article)

    def soft_delete_article(self, article_id: int, user: User) -> None:
        article = self.articles.get_by_id(article_id)
        if article is None:
            raise NotFoundException(f"Article {article_id} not found")
        article.is_deleted = True
        article.updated_at = utcnow()
        self.activity.log(
            user, "article.deleted", f"deleted “{article.title}”", entity_type="article", entity_id=article.id
        )
        self.db.commit()
        logger.info("Article %s soft deleted by user %s", article_id, user.id)
        publish_article_event({"type": "article.deleted", "article_id": article_id, "by": {"id": user.id, "name": user.name}})
