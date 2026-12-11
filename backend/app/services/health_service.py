"""Knowledge Health Center: detect stale, broken, duplicate and under-tagged knowledge.

Checks (archived articles are excluded - they are intentionally frozen):
* stale            - not updated for ``stale_after_days`` (workspace setting, default 90)
* needs update     - explicitly flagged NEEDS_UPDATE
* broken links     - Markdown links to ``/articles/<id>`` whose target is missing, deleted or archived
* duplicates       - article pairs with TF-IDF cosine similarity >= 0.8, or identical titles
* missing tags     - no tags (hurts search & discovery); missing category reported separately
* stuck reviews    - IN_REVIEW for more than 7 days

The score starts at 100 and subtracts weighted shares of affected articles, so it is comparable
across workspaces of different sizes. Results are cached per corpus state and day.
"""

import json
import re
import threading
from collections import defaultdict
from datetime import date, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.logging_config import get_logger
from app.models.article import Article
from app.models.enums import ArticleStatus, NotificationType, UserRole
from app.models.system import KnowledgeHealthReport
from app.models.user import User
from app.schemas.health import (
    BrokenLink,
    CategoryHealth,
    DuplicatePair,
    HealthArticle,
    HealthHistoryPoint,
    HealthReportOut,
    HealthTotals,
)
from app.schemas.user import UserBrief
from app.search.engine import corpus_signature, get_index
from app.services.activity_service import ActivityService
from app.services.notification_service import NotificationService
from app.services.workspace_service import WorkspaceService
from app.utils.time import utcnow

logger = get_logger(__name__)

DUPLICATE_THRESHOLD = 0.8
STUCK_REVIEW_DAYS = 7
MAX_LISTED = 100

WEIGHTS = {
    "stale": 30,
    "needs_update": 20,
    "broken": 20,
    "duplicates": 15,
    "missing_tags": 10,
    "missing_category": 5,
}

_MD_LINK = re.compile(r"\[([^\]]*)\]\(([^)\s]+)(?:\s+\"[^\"]*\")?\)")
_ARTICLE_TARGET = re.compile(r"(?:^|/|#/)articles/(\d+)(?:[/?#].*)?$")

_cache_lock = threading.Lock()
_cache: dict[tuple, HealthReportOut] = {}


def grade_for(score: int) -> str:
    if score >= 90:
        return "A"
    if score >= 75:
        return "B"
    if score >= 60:
        return "C"
    if score >= 40:
        return "D"
    return "F"


def extract_article_links(content: str) -> list[tuple[str, str, int]]:
    """(link text, raw target, article id) for every Markdown link pointing at an article."""
    links = []
    for text, target in _MD_LINK.findall(content or ""):
        match = _ARTICLE_TARGET.search(target)
        if match:
            links.append((text, target, int(match.group(1))))
    return links


class HealthService:
    def __init__(self, db: Session) -> None:
        self.db = db

    def _brief(self, article: Article, now: datetime) -> HealthArticle:
        return HealthArticle(
            id=article.id,
            title=article.title,
            status=article.status,
            author_id=article.created_by,
            author_name=article.author.name,
            category_name=article.category.name if article.category else None,
            updated_at=article.updated_at,
            days_since_update=max(0, (now - article.updated_at).days),
        )

    # ------------------------------------------------------------------ compute
    def compute(self) -> HealthReportOut:
        """Current health (cached per corpus state, settings and day). Not persisted."""
        settings = WorkspaceService(self.db).get()
        index = get_index(self.db)  # also validates the corpus signature
        key = (corpus_signature(self.db), settings.stale_after_days, date.today().isoformat())
        with _cache_lock:
            cached = _cache.get(key)
        if cached is not None:
            return cached
        report = self._compute(settings.stale_after_days, index)
        with _cache_lock:
            _cache.clear()
            _cache[key] = report
        return report

    def _compute(self, stale_after_days: int, index) -> HealthReportOut:  # noqa: ANN001, C901
        now = utcnow()
        all_articles = self.db.scalars(select(Article).where(Article.is_deleted.is_(False))).unique().all()
        by_id = {a.id: a for a in all_articles}
        checked = [a for a in all_articles if a.status != ArticleStatus.ARCHIVED]
        deleted_ids = set(
            self.db.scalars(select(Article.id).where(Article.is_deleted.is_(True))).all()
        )
        stale_cutoff = now - timedelta(days=stale_after_days)

        stale = [a for a in checked if a.updated_at < stale_cutoff]
        needs_update = [a for a in checked if a.status == ArticleStatus.NEEDS_UPDATE]
        missing_tags = [a for a in checked if not a.tags]
        missing_category = [a for a in checked if a.category_id is None]
        stuck = [
            a
            for a in checked
            if a.status == ArticleStatus.IN_REVIEW and a.updated_at < now - timedelta(days=STUCK_REVIEW_DAYS)
        ]

        broken: list[BrokenLink] = []
        broken_articles: set[int] = set()
        for article in checked:
            for text, target, target_id in extract_article_links(article.content):
                if target_id == article.id:
                    continue
                reason = None
                if target_id in deleted_ids:
                    reason = "deleted"
                elif target_id not in by_id:
                    reason = "missing"
                elif by_id[target_id].status == ArticleStatus.ARCHIVED:
                    reason = "archived"
                if reason:
                    broken.append(
                        BrokenLink(
                            article_id=article.id,
                            article_title=article.title,
                            link_text=text or target,
                            target=target,
                            reason=reason,
                        )
                    )
                    if reason != "archived":
                        broken_articles.add(article.id)

        checked_ids = {a.id for a in checked}
        pairs: dict[tuple[int, int], tuple[float, bool]] = {}
        for a, b, sim in index.duplicate_pairs(DUPLICATE_THRESHOLD):
            if a in checked_ids and b in checked_ids:
                pairs[(a, b)] = (sim, by_id[a].title.strip().lower() == by_id[b].title.strip().lower())
        titles: dict[str, list[int]] = defaultdict(list)
        for a in checked:
            titles[a.title.strip().lower()].append(a.id)
        for ids in titles.values():
            for i, first in enumerate(ids):
                for second in ids[i + 1 :]:
                    key = (min(first, second), max(first, second))
                    if key not in pairs:
                        pairs[key] = (0.0, True)
        duplicate_articles = {i for pair in pairs for i in pair}

        total = len(checked)
        score = 100
        if total:
            score -= round(WEIGHTS["stale"] * len(stale) / total)
            score -= round(WEIGHTS["needs_update"] * len(needs_update) / total)
            score -= round(WEIGHTS["broken"] * len(broken_articles) / total)
            score -= round(WEIGHTS["duplicates"] * len(duplicate_articles) / total)
            score -= round(WEIGHTS["missing_tags"] * len(missing_tags) / total)
            score -= round(WEIGHTS["missing_category"] * len(missing_category) / total)
        score = max(0, min(100, score))

        # Per-category breakdown
        groups: dict[int | None, list[Article]] = defaultdict(list)
        for a in checked:
            groups[a.category_id].append(a)
        stale_ids = {a.id for a in stale}
        categories = []
        for category_id, items in groups.items():
            n = len(items)
            s = sum(1 for a in items if a.id in stale_ids)
            mt = sum(1 for a in items if not a.tags)
            nu = sum(1 for a in items if a.status == ArticleStatus.NEEDS_UPDATE)
            cat_score = max(0, 100 - round(45 * s / n) - round(35 * nu / n) - round(20 * mt / n))
            categories.append(
                CategoryHealth(
                    category_id=category_id,
                    name=items[0].category.name if items[0].category else "Uncategorized",
                    total=n,
                    stale=s,
                    missing_tags=mt,
                    needs_update=nu,
                    score=cat_score,
                )
            )
        categories.sort(key=lambda c: (c.score, -c.total))

        recommendations = []
        if stale:
            recommendations.append(
                f"Review {len(stale)} stale article(s) not updated in {stale_after_days}+ days - "
                "update them or archive what is obsolete."
            )
        if broken:
            recommendations.append(f"Fix {len(broken)} broken or outdated internal link(s).")
        if pairs:
            recommendations.append(f"Merge or differentiate {len(pairs)} likely duplicate article pair(s).")
        if missing_tags:
            recommendations.append(f"Tag {len(missing_tags)} article(s) so they show up in search and filters.")
        if needs_update:
            recommendations.append(f"{len(needs_update)} article(s) are flagged 'Needs Update'.")
        if stuck:
            recommendations.append(f"{len(stuck)} article(s) have been in review for over {STUCK_REVIEW_DAYS} days.")
        if not recommendations:
            recommendations.append("Your knowledge base is in great shape. Keep it up!")

        def lst(items: list[Article]) -> list[HealthArticle]:
            return [self._brief(a, now) for a in sorted(items, key=lambda a: a.updated_at)[:MAX_LISTED]]

        return HealthReportOut(
            score=score,
            grade=grade_for(score),
            stale_after_days=stale_after_days,
            generated_at=now,
            totals=HealthTotals(
                total_articles=len(all_articles),
                checked_articles=total,
                stale=len(stale),
                needs_update=len(needs_update),
                broken_links=len(broken),
                articles_with_broken_links=len(broken_articles),
                duplicate_pairs=len(pairs),
                missing_tags=len(missing_tags),
                missing_category=len(missing_category),
                stuck_reviews=len(stuck),
            ),
            stale=lst(stale),
            needs_update=lst(needs_update),
            broken_links=broken[:MAX_LISTED],
            duplicates=[
                DuplicatePair(
                    first=self._brief(by_id[a], now),
                    second=self._brief(by_id[b], now),
                    similarity=sim if sim else 1.0,
                    same_title=same,
                )
                for (a, b), (sim, same) in sorted(pairs.items(), key=lambda kv: -kv[1][0])[:MAX_LISTED]
            ],
            missing_tags=lst(missing_tags),
            missing_category=lst(missing_category),
            stuck_reviews=lst(stuck),
            categories=categories,
            recommendations=recommendations,
        )

    # ------------------------------------------------------------------ persisted reports
    def scan(self, user: User | None, *, notify: bool = True) -> HealthReportOut:
        report = self.compute()
        row = KnowledgeHealthReport(
            score=report.score,
            total_articles=report.totals.checked_articles,
            stale_count=report.totals.stale,
            broken_links_count=report.totals.broken_links,
            duplicate_pairs_count=report.totals.duplicate_pairs,
            missing_tags_count=report.totals.missing_tags,
            needs_update_count=report.totals.needs_update,
            report_json=report.model_dump_json(),
            generated_by=user.id if user else None,
        )
        self.db.add(row)
        self.db.flush()
        ActivityService(self.db).log(
            user,
            "health.scan",
            f"ran a knowledge health scan (score {report.score}/100)",
            entity_type="health",
            entity_id=row.id,
            details={"score": report.score},
        )
        if notify:
            self._alert(report, user)
        self.db.commit()
        return self._from_row(row)

    def _alert(self, report: HealthReportOut, actor: User | None) -> None:
        notifications = NotificationService(self.db)
        threshold = WorkspaceService(self.db).get().health_alert_threshold
        if report.score < threshold:
            admins = list(self.db.scalars(select(User.id).where(User.role == UserRole.ADMIN)))
            notifications.notify(
                admins,
                NotificationType.HEALTH_ALERT,
                f"Knowledge health dropped to {report.score}/100",
                message=" ".join(report.recommendations[:3]),
                link="/health",
                actor=actor,
            )
        stale_by_author: dict[int, int] = defaultdict(int)
        for a in report.stale:
            stale_by_author[a.author_id] += 1
        for author_id, count in stale_by_author.items():
            notifications.notify(
                [author_id],
                NotificationType.HEALTH_ALERT,
                f"{count} of your article(s) may be outdated",
                message=f"Not updated in {report.stale_after_days}+ days. Review them in the Knowledge Health Center.",
                link="/health?tab=stale",
                actor=actor,
            )

    def _from_row(self, row: KnowledgeHealthReport) -> HealthReportOut:
        report = HealthReportOut.model_validate(json.loads(row.report_json))
        report.id = row.id
        report.generated_at = row.generated_at
        report.generated_by = UserBrief.model_validate(row.generator) if row.generator else None
        return report

    def latest(self) -> HealthReportOut:
        """Most recent persisted scan; computes and stores the first one when none exists."""
        row = self.db.scalar(select(KnowledgeHealthReport).order_by(KnowledgeHealthReport.generated_at.desc()).limit(1))
        if row is None:
            return self.scan(None, notify=False)
        return self._from_row(row)

    def history(self, limit: int = 30) -> list[HealthHistoryPoint]:
        rows = self.db.scalars(
            select(KnowledgeHealthReport).order_by(KnowledgeHealthReport.generated_at.desc()).limit(limit)
        ).all()
        return [
            HealthHistoryPoint(
                id=r.id,
                score=r.score,
                generated_at=r.generated_at,
                stale_count=r.stale_count,
                broken_links_count=r.broken_links_count,
                duplicate_pairs_count=r.duplicate_pairs_count,
                missing_tags_count=r.missing_tags_count,
            )
            for r in reversed(rows)
        ]
