"""Category business logic."""

from sqlalchemy.orm import Session

from app.core.exceptions import ConflictException, NotFoundException
from app.core.logging_config import get_logger
from app.models.category import Category
from app.repositories.category_repository import CategoryRepository
from app.schemas.category import CategoryCreate, CategoryOut, CategoryUpdate
from app.utils.time import utcnow

logger = get_logger(__name__)


class CategoryService:
    def __init__(self, db: Session) -> None:
        self.db = db
        self.categories = CategoryRepository(db)

    def _get_or_404(self, category_id: int) -> Category:
        category = self.categories.get_by_id(category_id)
        if category is None:
            raise NotFoundException(f"Category {category_id} not found")
        return category

    def _to_out(self, category: Category) -> CategoryOut:
        out = CategoryOut.model_validate(category)
        out.article_count = self.categories.active_article_count(category.id)
        return out

    def list_categories(self, search: str | None = None) -> list[CategoryOut]:
        result: list[CategoryOut] = []
        for category, count in self.categories.list_with_counts(search):
            out = CategoryOut.model_validate(category)
            out.article_count = count
            result.append(out)
        return result

    def get_category(self, category_id: int) -> CategoryOut:
        return self._to_out(self._get_or_404(category_id))

    def create_category(self, data: CategoryCreate) -> CategoryOut:
        if self.categories.get_by_name(data.name):
            raise ConflictException(f"Category '{data.name}' already exists")
        category = Category(name=data.name, description=data.description)
        self.categories.add(category)
        self.db.commit()
        self.db.refresh(category)
        logger.info("Category created: id=%s name=%s", category.id, category.name)
        return self._to_out(category)

    def update_category(self, category_id: int, data: CategoryUpdate) -> CategoryOut:
        category = self._get_or_404(category_id)
        fields = data.model_fields_set
        if data.name is not None and data.name.lower() != category.name.lower():
            if self.categories.get_by_name(data.name):
                raise ConflictException(f"Category '{data.name}' already exists")
        if data.name is not None:
            category.name = data.name
        if "description" in fields:
            category.description = data.description
        category.updated_at = utcnow()
        self.db.commit()
        self.db.refresh(category)
        logger.info("Category updated: id=%s", category.id)
        return self._to_out(category)

    def delete_category(self, category_id: int) -> None:
        category = self._get_or_404(category_id)
        active = self.categories.active_article_count(category.id)
        if active:
            raise ConflictException(
                f"Category '{category.name}' still contains {active} article(s). "
                "Move or delete them before removing the category."
            )
        self.categories.detach_articles(category.id)
        self.categories.delete(category)
        self.db.commit()
        logger.info("Category deleted: id=%s", category_id)
