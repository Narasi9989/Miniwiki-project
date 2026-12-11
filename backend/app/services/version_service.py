"""Article version history, comparison and restore."""

from sqlalchemy.orm import Session

from app.core.exceptions import BadRequestException, NotFoundException
from app.models.article import Article, ArticleVersion
from app.models.user import User
from app.repositories.article_repository import ArticleRepository
from app.repositories.version_repository import VersionRepository
from app.schemas.article import ArticleOut, ArticleUpdate
from app.schemas.user import UserBrief
from app.schemas.version import CompareSide, DiffLineOut, VersionCompareOut, VersionDetail, VersionOut
from app.services.article_service import ArticleService
from app.utils.diff import compute_line_diff


class VersionService:
    def __init__(self, db: Session) -> None:
        self.db = db
        self.articles = ArticleRepository(db)
        self.versions = VersionRepository(db)

    def _article_or_404(self, article_id: int) -> Article:
        article = self.articles.get_by_id(article_id)
        if article is None:
            raise NotFoundException(f"Article {article_id} not found")
        return article

    def _version_by_no_or_404(self, article_id: int, version_no: int) -> ArticleVersion:
        version = self.versions.get_by_number(article_id, version_no)
        if version is None:
            raise NotFoundException(f"Version {version_no} of article {article_id} not found")
        return version

    def list_versions(self, article_id: int) -> list[VersionOut]:
        self._article_or_404(article_id)
        return [VersionOut.model_validate(v) for v in self.versions.list_for_article(article_id)]

    def get_version(self, article_id: int, version_id: int) -> VersionDetail:
        self._article_or_404(article_id)
        version = self.versions.get_for_article(article_id, version_id)
        if version is None:
            raise NotFoundException(f"Version {version_id} not found for article {article_id}")
        return VersionDetail.model_validate(version)

    @staticmethod
    def _side_from_version(version: ArticleVersion) -> CompareSide:
        return CompareSide(
            label=f"Version {version.version_no}",
            version_no=version.version_no,
            title=version.title_snapshot,
            updated_at=version.updated_at,
            updated_by=UserBrief.model_validate(version.editor),
        )

    def compare(self, article_id: int, from_no: int, to_no: int | None) -> VersionCompareOut:
        """Compare two versions. When ``to_no`` is omitted the current content is used."""
        article = self._article_or_404(article_id)
        if to_no is not None and to_no == from_no:
            raise BadRequestException("'from' and 'to' must reference different versions")

        left = self._version_by_no_or_404(article_id, from_no)
        left_side = self._side_from_version(left)

        if to_no is None:
            right_title, right_content = article.title, article.content
            right_side = CompareSide(
                label="Current",
                version_no=None,
                title=article.title,
                updated_at=article.updated_at,
                updated_by=None,
            )
        else:
            right = self._version_by_no_or_404(article_id, to_no)
            right_title, right_content = right.title_snapshot, right.content_snapshot
            right_side = self._side_from_version(right)

        diff = compute_line_diff(left.content_snapshot, right_content)
        return VersionCompareOut(
            article_id=article_id,
            from_version=left_side,
            to_version=right_side,
            title_changed=left.title_snapshot != right_title,
            added=diff.added,
            removed=diff.removed,
            similarity=diff.similarity,
            lines=[
                DiffLineOut(type=line.type, text=line.text, old_line=line.old_line, new_line=line.new_line)
                for line in diff.lines
            ],
        )

    def restore(self, article_id: int, version_id: int, user: User) -> ArticleOut:
        self._article_or_404(article_id)
        version = self.versions.get_for_article(article_id, version_id)
        if version is None:
            raise NotFoundException(f"Version {version_id} not found for article {article_id}")
        update = ArticleUpdate(
            title=version.title_snapshot,
            content=version.content_snapshot,
            change_summary=f"Restored content from version {version.version_no}",
        )
        return ArticleService(self.db).update_article(article_id, update, user)
