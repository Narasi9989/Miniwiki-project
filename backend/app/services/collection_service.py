"""Collection business logic (named groupings of articles)."""

import json

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.realtime import publish_collection_event
from app.core.exceptions import ConflictException, ForbiddenException, NotFoundException
from app.core.permissions import is_admin
from app.models.collection import Collection
from app.models.system import ActivityLog
from app.models.user import User
from app.repositories.article_repository import ArticleRepository
from app.repositories.collection_repository import CollectionRepository
from app.schemas.collection import (
    CollectionArticleItem,
    CollectionCreate, 
    CollectionDetailOut,
    CollectionOut,
    CollectionUpdate,
)
from app.schemas.user import UserBrief
from app.services.activity_service import ActivityService
from app.services.article_service import ArticleService


class CollectionService:
    def __init__(self, db: Session) -> None:
        self.db = db
        self.collections = CollectionRepository(db)
        self.articles = ArticleRepository(db)

    def _get_or_404(self, collection_id: int) -> Collection:
        collection = self.collections.get_by_id(collection_id)
        if collection is None:
            raise NotFoundException(f"Collection {collection_id} not found")
        return collection

    @staticmethod
    def _to_out(collection: Collection, article_count: int | None = None) -> CollectionOut:
        return CollectionOut(
            id=collection.id,
            name=collection.name,
            description=collection.description,
            kind=collection.kind,
            icon=collection.icon,
            color=collection.color,
            owner=UserBrief.model_validate(collection.owner),
            article_count=article_count if article_count is not None else len(collection.articles),
            created_at=collection.created_at,
            updated_at=collection.updated_at,
        )

    def list_collections(self, user: User | None = None) -> list[CollectionOut]:
        """All collections; ``article_count`` counts only articles ``user`` can read."""
        statuses = ArticleService.visible_statuses(user) if user is not None else None
        return [self._to_out(c, count) for c, count in self.collections.list_with_counts(statuses)]

    def get_collection(self, collection_id: int, user: User | None = None) -> CollectionDetailOut:
        """A collection and the articles in it that ``user`` may read.

        Deleted articles are never listed; viewers only see published ones (same rule as the article list).
        """
        collection = self._get_or_404(collection_id)
        allowed = ArticleService.visible_statuses(user) if user is not None else None
        visible = [
            a for a in collection.articles if not a.is_deleted and (allowed is None or a.status in allowed)
        ]
        base = self._to_out(collection, article_count=len(visible))
        published = self._published_at([a.id for a in visible])
        items = []
        for a in visible:
            item = CollectionArticleItem.model_validate(a)
            item.published_at = published.get(a.id)
            items.append(item)
        return CollectionDetailOut(**base.model_dump(), articles=items)

    def _published_at(self, article_ids: list[int]) -> dict:
        """When each article most recently became PUBLISHED, read from the activity log.

        Created as published (``article.created`` with status PUBLISHED) or moved to published
        later (any article log whose details carry ``to_status: PUBLISHED``, e.g. a review approval).
        """
        if not article_ids:
            return {}
        rows = self.db.execute(
            select(ActivityLog.article_id, ActivityLog.action, ActivityLog.details, ActivityLog.created_at)
            .where(ActivityLog.article_id.in_(article_ids), ActivityLog.details.is_not(None))
            .order_by(ActivityLog.created_at)
        ).all()
        result: dict = {}
        for article_id, action, details, created_at in rows:
            try:
                data = json.loads(details)
            except (TypeError, ValueError):
                continue
            if not isinstance(data, dict):
                continue
            if (action == "article.created" and data.get("status") == "PUBLISHED") or data.get("to_status") == "PUBLISHED":
                result[article_id] = created_at
        return result

    def create_collection(self, data: CollectionCreate, user: User) -> CollectionOut:
        if self.collections.get_by_name(data.name):
            raise ConflictException("A collection with this name already exists")
        collection = Collection(
            name=data.name,
            description=data.description,
            kind=data.kind,
            icon=data.icon,
            color=data.color,
            created_by=user.id,
        )
        self.collections.add(collection)
        ActivityService(self.db).log(
            user,
            "collection.created",
            f"created the collection “{collection.name}”",
            entity_type="collection",
            entity_id=collection.id,
        )
        self.db.commit()
        self.db.refresh(collection)
        publish_collection_event(collection.id, "created", user)
        return self._to_out(collection, article_count=0)

    def update_collection(self, collection_id: int, data: CollectionUpdate, user: User) -> CollectionOut:
        collection = self._get_or_404(collection_id)
        self._ensure_can_manage(collection, user)
        if data.name is not None and data.name != collection.name:
            if self.collections.get_by_name(data.name):
                raise ConflictException("A collection with this name already exists")
            collection.name = data.name
        if data.description is not None:
            collection.description = data.description
        if data.kind is not None:
            collection.kind = data.kind
        if data.icon is not None:
            collection.icon = data.icon or None
        if data.color is not None:
            collection.color = data.color or None
        ActivityService(self.db).log(
            user,
            "collection.updated",
            f"updated the collection “{collection.name}”",
            entity_type="collection",
            entity_id=collection.id,
        )
        self.db.commit()
        self.db.refresh(collection)
        publish_collection_event(collection.id, "updated", user)
        # Same count rule as the list and detail views (no drafts for viewers, never deleted articles).
        detail = self.get_collection(collection.id, user)
        return CollectionOut(**detail.model_dump(exclude={"articles"}))

    def delete_collection(self, collection_id: int, user: User) -> None:
        collection = self._get_or_404(collection_id)
        self._ensure_can_manage(collection, user)
        self.collections.delete(collection)
        self.db.commit()
        publish_collection_event(collection_id, "deleted", user)

    def add_article(self, collection_id: int, article_id: int, user: User) -> CollectionDetailOut:
        collection = self._get_or_404(collection_id)
        self._ensure_can_manage(collection, user)
        article = self.articles.get_by_id(article_id)
        if article is None:
            raise NotFoundException(f"Article {article_id} not found")
        self.collections.add_article(collection, article)
        ActivityService(self.db).log(
            user,
            "collection.article_added",
            f"added “{article.title}” to “{collection.name}”",
            entity_type="collection",
            entity_id=collection.id,
            article_id=article.id,
        )
        self.db.commit()
        publish_collection_event(collection_id, "articles", user)
        return self.get_collection(collection_id, user)

    def remove_article(self, collection_id: int, article_id: int, user: User) -> CollectionDetailOut:
        collection = self._get_or_404(collection_id)
        self._ensure_can_manage(collection, user)
        article = self.articles.get_by_id(article_id)
        if article is None:
            raise NotFoundException(f"Article {article_id} not found")
        self.collections.remove_article(collection, article)
        self.db.commit()
        publish_collection_event(collection_id, "articles", user)
        return self.get_collection(collection_id, user)

    @staticmethod
    def _ensure_can_manage(collection: Collection, user: User) -> None:
        if collection.created_by != user.id and not is_admin(user.role):
            raise ForbiddenException("Only the collection's owner or an administrator can modify it")
