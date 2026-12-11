"""Analytics: views, searches, contributors, growth, categories and knowledge gaps.

Time bucketing happens in Python on the (small) result sets, which keeps the queries portable
between SQLite and Postgres.
"""

from collections import Counter, defaultdict
from datetime import date, datetime, timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.ai_log import AIQueryLog
from app.models.article import Article, ArticleVersion
from app.models.category import Category
from app.models.collaboration import Comment, Review
from app.models.engagement import ArticleView, SearchLog
from app.models.enums import ArticleStatus, ReviewStatus
from app.models.user import User
from app.schemas.analytics import (
    AnalyticsOut,
    AnalyticsTotals,
    CategoryCount,
    ContributorStat,
    DailyPoint,
    FailedQuery,
    GrowthPoint,
    KnowledgeGapsOut,
    SearchTopic,
    ThinCategory,
    ViewedArticle,
    WeeklyActivityPoint,
)
from app.schemas.user import UserBrief
from app.utils.time import utcnow

GROWTH_WEEKS = 12
TOP_N = 10


def week_start(day: date) -> date:
    return day - timedelta(days=day.weekday())


class AnalyticsService:
    def __init__(self, db: Session) -> None:
        self.db = db

    def _timestamps(self, column, *conditions) -> list[datetime]:  # noqa: ANN001
        return list(self.db.scalars(select(column).where(*conditions)).all())

    # ------------------------------------------------------------------ overview
    def overview(self, days: int = 30) -> AnalyticsOut:
        now = utcnow()
        since = now - timedelta(days=days)
        active = Article.is_deleted.is_(False)

        views = self.db.execute(
            select(ArticleView.article_id, ArticleView.user_id, ArticleView.viewed_at).where(ArticleView.viewed_at >= since)
        ).all()
        searches = self.db.execute(
            select(SearchLog.normalized_query, SearchLog.results_count, SearchLog.created_at).where(
                SearchLog.created_at >= since, SearchLog.source == "search"
            )
        ).all()
        edits = self._timestamps(ArticleVersion.updated_at, ArticleVersion.updated_at >= since)

        totals = AnalyticsTotals(
            views=len(views),
            unique_viewers=len({v.user_id for v in views}),
            searches=len(searches),
            zero_result_searches=sum(1 for s in searches if s.results_count == 0),
            articles_created=self.db.scalar(select(func.count(Article.id)).where(active, Article.created_at >= since)) or 0,
            edits=len(edits),
            comments=self.db.scalar(
                select(func.count(Comment.id)).where(Comment.created_at >= since, Comment.is_deleted.is_(False))
            )
            or 0,
            reviews_completed=self.db.scalar(
                select(func.count(Review.id)).where(
                    Review.decided_at >= since,
                    Review.status.in_([ReviewStatus.APPROVED, ReviewStatus.CHANGES_REQUESTED]),
                )
            )
            or 0,
            ai_requests=self.db.scalar(select(func.count(AIQueryLog.id)).where(AIQueryLog.created_at >= since)) or 0,
        )

        # Most viewed
        view_counts: Counter = Counter(v.article_id for v in views)
        viewers: dict[int, set[int]] = defaultdict(set)
        for v in views:
            viewers[v.article_id].add(v.user_id)
        top_ids = [i for i, _ in view_counts.most_common(TOP_N * 2)]
        articles = {
            a.id: a for a in self.db.scalars(select(Article).where(Article.id.in_(top_ids), active)).unique().all()
        }
        most_viewed = [
            ViewedArticle(
                article_id=i,
                title=articles[i].title,
                status=articles[i].status,
                category=articles[i].category.name if articles[i].category else None,
                views=view_counts[i],
                unique_viewers=len(viewers[i]),
            )
            for i in top_ids
            if i in articles
        ][:TOP_N]

        # Top searches
        by_query: dict[str, list[int]] = defaultdict(list)
        for s in searches:
            by_query[s.normalized_query].append(s.results_count)
        top_searches = sorted(
            (
                SearchTopic(
                    query=q,
                    count=len(results),
                    avg_results=round(sum(results) / len(results), 1),
                    zero_results=sum(1 for r in results if r == 0),
                )
                for q, results in by_query.items()
            ),
            key=lambda t: (-t.count, t.query),
        )[:TOP_N]

        # Daily series
        daily_views: Counter = Counter(v.viewed_at.date() for v in views)
        daily_edits: Counter = Counter(e.date() for e in edits)
        daily_searches: Counter = Counter(s.created_at.date() for s in searches)
        today = now.date()
        daily = [
            DailyPoint(day=d, views=daily_views[d], edits=daily_edits[d], searches=daily_searches[d])
            for d in (today - timedelta(days=offset) for offset in range(days - 1, -1, -1))
        ]

        return AnalyticsOut(
            days=days,
            totals=totals,
            most_viewed=most_viewed,
            top_searches=top_searches,
            top_contributors=self.top_contributors(since),
            growth=self.growth(),
            categories=self.category_counts(),
            daily=daily,
            status_breakdown=self.status_breakdown(),
        )

    def top_contributors(self, since: datetime, limit: int = TOP_N) -> list[ContributorStat]:
        created = dict(
            self.db.execute(
                select(Article.created_by, func.count(Article.id))
                .where(Article.created_at >= since, Article.is_deleted.is_(False))
                .group_by(Article.created_by)
            ).all()
        )
        edits = dict(
            self.db.execute(
                select(ArticleVersion.updated_by, func.count(ArticleVersion.id))
                .where(ArticleVersion.updated_at >= since)
                .group_by(ArticleVersion.updated_by)
            ).all()
        )
        comments = dict(
            self.db.execute(
                select(Comment.author_id, func.count(Comment.id))
                .where(Comment.created_at >= since, Comment.is_deleted.is_(False))
                .group_by(Comment.author_id)
            ).all()
        )
        reviews = dict(
            self.db.execute(
                select(Review.reviewer_id, func.count(Review.id))
                .where(Review.decided_at >= since, Review.status != ReviewStatus.CANCELLED)
                .group_by(Review.reviewer_id)
            ).all()
        )
        user_ids = set(created) | set(edits) | set(comments) | set(reviews)
        if not user_ids:
            return []
        users = {u.id: u for u in self.db.scalars(select(User).where(User.id.in_(user_ids))).all()}
        stats = []
        for uid in user_ids:
            if uid not in users:
                continue
            c, e, m, r = created.get(uid, 0), edits.get(uid, 0), comments.get(uid, 0), reviews.get(uid, 0)
            stats.append(
                ContributorStat(
                    user=UserBrief.model_validate(users[uid]),
                    articles_created=c,
                    edits=e,
                    comments=m,
                    reviews=r,
                    score=c * 5 + e * 2 + m + r * 3,
                )
            )
        stats.sort(key=lambda s: (-s.score, s.user.name))
        return stats[:limit]

    def growth(self, weeks: int = GROWTH_WEEKS) -> list[GrowthPoint]:
        created = self._timestamps(Article.created_at, Article.is_deleted.is_(False))
        current = week_start(utcnow().date())
        starts = [current - timedelta(weeks=i) for i in range(weeks - 1, -1, -1)]
        per_week: Counter = Counter(week_start(c.date()) for c in created)
        running = sum(1 for c in created if c.date() < starts[0])
        points = []
        for start in starts:
            running += per_week[start]
            points.append(GrowthPoint(period_start=start, created=per_week[start], total=running))
        return points

    def category_counts(self) -> list[CategoryCount]:
        rows = self.db.execute(
            select(Article.category_id, Article.status, func.count(Article.id))
            .where(Article.is_deleted.is_(False))
            .group_by(Article.category_id, Article.status)
        ).all()
        names = dict(self.db.execute(select(Category.id, Category.name)).all())
        totals: dict[int | None, list[int]] = defaultdict(lambda: [0, 0])
        for category_id, status, count in rows:
            totals[category_id][0] += count
            if status == ArticleStatus.PUBLISHED:
                totals[category_id][1] += count
        for category_id in names:
            totals.setdefault(category_id, [0, 0])
        result = [
            CategoryCount(
                category_id=cid,
                name=names.get(cid, "Uncategorized") if cid else "Uncategorized",
                total=t,
                published=p,
            )
            for cid, (t, p) in totals.items()
        ]
        result.sort(key=lambda c: (-c.total, c.name))
        return result

    def status_breakdown(self) -> dict[str, int]:
        rows = self.db.execute(
            select(Article.status, func.count(Article.id)).where(Article.is_deleted.is_(False)).group_by(Article.status)
        ).all()
        counts = {s.value: 0 for s in ArticleStatus}
        for status, count in rows:
            counts[ArticleStatus(status).value] = count
        return counts

    def weekly_activity(self, weeks: int = 8) -> list[WeeklyActivityPoint]:
        current = week_start(utcnow().date())
        first = current - timedelta(weeks=weeks - 1)
        since = datetime.combine(first, datetime.min.time())

        def bucket(stamps: list[datetime]) -> Counter:
            return Counter(week_start(s.date()) for s in stamps)

        created = bucket(self._timestamps(Article.created_at, Article.created_at >= since, Article.is_deleted.is_(False)))
        edited = bucket(self._timestamps(ArticleVersion.updated_at, ArticleVersion.updated_at >= since))
        comments = bucket(self._timestamps(Comment.created_at, Comment.created_at >= since, Comment.is_deleted.is_(False)))
        reviews = bucket(self._timestamps(Review.created_at, Review.created_at >= since))
        return [
            WeeklyActivityPoint(
                week_start=w, created=created[w], edited=edited[w], comments=comments[w], reviews=reviews[w]
            )
            for w in (first + timedelta(weeks=i) for i in range(weeks))
        ]

    # ------------------------------------------------------------------ knowledge gaps
    def knowledge_gaps(self, days: int = 90) -> KnowledgeGapsOut:
        since = utcnow() - timedelta(days=days)

        def failed(source: str) -> list[FailedQuery]:
            rows = self.db.execute(
                select(SearchLog.normalized_query, func.count(SearchLog.id), func.max(SearchLog.created_at))
                .where(SearchLog.source == source, SearchLog.results_count == 0, SearchLog.created_at >= since)
                .group_by(SearchLog.normalized_query)
                .order_by(func.count(SearchLog.id).desc(), func.max(SearchLog.created_at).desc())
                .limit(15)
            ).all()
            return [FailedQuery(query=q, count=c, last_seen=last) for q, c, last in rows]

        thin = [
            ThinCategory(category_id=c.category_id, name=c.name, published=c.published, total=c.total)
            for c in self.category_counts()
            if c.category_id is not None and c.published < 2
        ]
        untagged = self.db.scalar(
            select(func.count(Article.id)).where(
                Article.is_deleted.is_(False), Article.status != ArticleStatus.ARCHIVED, ~Article.tags.any()
            )
        ) or 0
        return KnowledgeGapsOut(
            failed_searches=failed("search"),
            unanswered_questions=failed("ask"),
            thin_categories=thin,
            untagged_articles=untagged,
        )
