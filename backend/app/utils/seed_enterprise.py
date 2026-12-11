"""Enterprise demo data and workspace defaults.

* ``ensure_workspace_defaults`` runs on every start (idempotent, once per database): creates the
  default collections - Engineering Playbooks, Onboarding Hub, Policies, Runbooks - and fills them
  with matching existing articles. Works for databases created before the upgrade too.
* ``seed_demo_collaboration`` runs only right after a fresh demo seed: reviews, comments with
  mentions, views, searches, bookmarks and a few deliberately unhealthy articles so the Health
  Center, Analytics and Review Queue have something to show.
"""

import random
from datetime import timedelta

from sqlalchemy import select, update

from app.core.logging_config import get_logger
from app.database.session import SessionLocal
from app.models.article import Article
from app.models.category import Category
from app.models.collaboration import Comment, Review
from app.models.collection import Collection
from app.models.engagement import ArticleView, Bookmark, SearchLog
from app.models.enums import ArticleStatus, CollectionKind, ReviewStatus, UserRole
from app.models.system import ActivityLog
from app.models.user import User
from app.repositories.collection_repository import CollectionRepository
from app.schemas.article import ArticleCreate
from app.schemas.collaboration import CommentCreate
from app.services.activity_service import ActivityService
from app.services.article_service import ArticleService
from app.services.comment_service import CommentService
from app.services.health_service import HealthService
from app.services.workspace_service import WorkspaceService
from app.utils.time import utcnow

logger = get_logger(__name__)

DEFAULT_COLLECTIONS = [
    {
        "name": "Engineering Playbooks",
        "kind": CollectionKind.PLAYBOOK,
        "icon": "code",
        "color": "#6366f1",
        "description": "How we build software: standards, reviews and development workflows.",
        "categories": {"Engineering"},
        "tags": {"best practices", "api", "code review"},
    },
    {
        "name": "Onboarding Hub",
        "kind": CollectionKind.ONBOARDING,
        "icon": "users",
        "color": "#10b981",
        "description": "Everything a new team member needs in their first weeks.",
        "categories": {"Onboarding"},
        "tags": {"onboarding", "setup", "vpn"},
    },
    {
        "name": "Policies",
        "kind": CollectionKind.POLICY,
        "icon": "shield",
        "color": "#f59e0b",
        "description": "Company, security and people policies.",
        "categories": {"HR & People"},
        "tags": {"policy"},
    },
    {
        "name": "Runbooks",
        "kind": CollectionKind.RUNBOOK,
        "icon": "activity",
        "color": "#ef4444",
        "description": "Operational procedures, deployments and incident response.",
        "categories": {"Platform Operations"},
        "tags": {"runbook", "incident", "deployment", "troubleshooting"},
    },
]


def ensure_workspace_defaults() -> None:
    with SessionLocal() as db:
        workspace = WorkspaceService(db)
        if workspace.get_flag("default_collections_seeded"):
            return
        owner = db.scalar(select(User).where(User.role == UserRole.ADMIN).order_by(User.id).limit(1))
        if owner is None:
            return  # no users yet (seeding disabled); try again on the next start
        repo = CollectionRepository(db)
        articles = db.scalars(select(Article).where(Article.is_deleted.is_(False))).unique().all()
        created = 0
        for spec in DEFAULT_COLLECTIONS:
            if repo.get_by_name(spec["name"]):
                continue
            collection = Collection(
                name=spec["name"],
                description=spec["description"],
                kind=spec["kind"],
                icon=spec["icon"],
                color=spec["color"],
                created_by=owner.id,
            )
            repo.add(collection)
            for article in articles:
                if article.status == ArticleStatus.ARCHIVED:
                    continue
                in_category = article.category is not None and article.category.name in spec["categories"]
                if in_category or set(article.tag_names) & spec["tags"]:
                    repo.add_article(collection, article)
            created += 1
        workspace.set_flag("default_collections_seeded")
        db.commit()
        if created:
            logger.info("Created %d default collection(s)", created)


# ---------------------------------------------------------------------- demo data
EXTRA_ARTICLES = [
    {
        "title": "Kubernetes Troubleshooting Guide",
        "category": "Platform Operations",
        "author": "harish.editor@miniwiki.com",
        "tags": ["troubleshooting", "kubernetes", "runbook"],
        "days_ago": 2,
        "content": """## Symptoms
- Pods stuck in `CrashLoopBackOff` or `Pending`
- Services return 503 after a deploy

## Quick check
> Run `kubectl get events --sort-by=.lastTimestamp` first - it explains most failures.

## Causes & fixes
### Image pull errors
**How to confirm:** `kubectl describe pod <name>` shows `ErrImagePull`.

**Fix:** verify the image tag exists in the registry and the pull secret is valid.

### Resource limits
**How to confirm:** events show `OOMKilled` or `Insufficient cpu`.

**Fix:** raise limits in the Helm values and redeploy (see the [Production Deployment Runbook](/articles/{deploy})).

## Still stuck?
Page the on-call engineer following the [Incident Response Process](/articles/{incident}).
""",
    },
    {
        "title": "VPN Access Request Guide",
        "category": "Security",
        "author": "harish.editor@miniwiki.com",
        "tags": ["vpn", "access"],
        "days_ago": 160,
        "copy_of": "Requesting VPN Access",
    },
    {
        "title": "On-call Handbook",
        "category": "Platform Operations",
        "author": "sonal.editor@miniwiki.com",
        "tags": ["on-call"],
        "days_ago": 120,
        "status": ArticleStatus.NEEDS_UPDATE,
        "content": """## Before your shift
- Check the on-call calendar and swap shifts at least 48h ahead
- Make sure pager notifications work on your phone

## During an incident
Follow the [Incident Response Process](/articles/{incident}) and the
[escalation matrix](/articles/99999) for paging other teams.

## After your shift
Write a short handover note in the on-call channel.
""",
    },
    {
        "title": "Meeting Notes Guidelines",
        "category": None,
        "author": "sonal.editor@miniwiki.com",
        "tags": [],
        "days_ago": 20,
        "content": """## Why we take notes
Decisions made in meetings should be discoverable later.

## Format
1. Date, attendees, goal
2. Decisions (bold)
3. Action items with an owner and due date

Publish important decisions to the wiki within a day.
""",
    },
]

SEARCHES = [
    ("vpn", 6, 3), ("deployment", 5, 4), ("kubernetes", 4, 2), ("code review", 3, 1), ("onboarding", 3, 2),
    ("api standards", 2, 1), ("expense report", 4, 0), ("parental leave", 3, 0), ("sso setup", 2, 0),
    ("laptop refresh", 2, 0),
]
UNANSWERED_QUESTIONS = [("how do i submit an expense report", 2), ("who approves parental leave", 1)]


def seed_demo_collaboration() -> None:
    with SessionLocal() as db:
        users = {u.email: u for u in db.scalars(select(User)).all()}
        admin = users.get("narasimha.admin@miniwiki.com")
        sonal = users.get("sonal.editor@miniwiki.com")
        harish = users.get("harish.editor@miniwiki.com")
        viewer = users.get("tharun.viewer@miniwiki.com")
        if not all((admin, sonal, harish, viewer)):
            return
        categories = {c.name: c for c in db.scalars(select(Category)).all()}
        if "Platform Operations" not in categories:
            ops = Category(name="Platform Operations", description="Kubernetes, on-call and platform troubleshooting.")
            db.add(ops)
            db.commit()
            categories[ops.name] = ops
        by_title = {a.title: a for a in db.scalars(select(Article)).unique().all()}
        service = ArticleService(db)
        now = utcnow()
        rng = random.Random(42)

        # --- deliberately imperfect articles for the Health Center
        for spec in EXTRA_ARTICLES:
            if spec["title"] in by_title:
                continue
            if "copy_of" in spec:
                source = by_title.get(spec["copy_of"])
                if source is None:
                    continue
                content = source.content.replace("## ", "### ", 1)
            else:
                content = spec["content"].format(
                    deploy=by_title["Production Deployment Runbook"].id,
                    incident=by_title["Incident Response Process"].id,
                )
            created = service.create_article(
                ArticleCreate(
                    title=spec["title"],
                    content=content,
                    category_id=categories[spec["category"]].id if spec["category"] else None,
                    tags=spec["tags"],
                    status=ArticleStatus.PUBLISHED if spec.get("status") is None else spec["status"],
                ),
                users[spec["author"]],
            )
            article = db.get(Article, created.id)
            stamp = now - timedelta(days=spec["days_ago"], hours=3)
            article.created_at = stamp
            article.updated_at = stamp
            db.execute(
                update(ActivityLog).where(ActivityLog.article_id == article.id).values(created_at=stamp)
            )
            by_title[article.title] = article
        db.commit()

        # Backdate "created" activity of the original seed to the articles' creation dates.
        for article in by_title.values():
            db.execute(
                update(ActivityLog)
                .where(ActivityLog.article_id == article.id, ActivityLog.action == "article.created")
                .values(created_at=article.created_at)
            )
        db.commit()

        activity = ActivityService(db)

        # --- review workflow: one pending (queue), one approved (history)
        k8s = by_title["Kubernetes Troubleshooting Guide"]
        k8s.status = ArticleStatus.IN_REVIEW
        pending = Review(
            article_id=k8s.id,
            requested_by=harish.id,
            reviewer_id=admin.id,
            message="Could you check the resource limits section before we publish?",
            created_at=now - timedelta(days=1, hours=4),
        )
        db.add(pending)
        db.flush()
        activity.log(
            harish,
            "review.requested",
            f"requested a review of “{k8s.title}” from {admin.name}",
            entity_type="review",
            entity_id=pending.id,
            article_id=k8s.id,
        ).created_at = pending.created_at
        from app.models.collaboration import Notification
        from app.models.enums import NotificationType

        db.add(
            Notification(
                user_id=admin.id,
                type=NotificationType.REVIEW_REQUESTED,
                title=f"{harish.name} requested your review of “{k8s.title}”",
                message=pending.message,
                link=f"/articles/{k8s.id}?tab=reviews",
                actor_id=harish.id,
                article_id=k8s.id,
                created_at=pending.created_at,
            )
        )

        api = by_title["API Design Standards"]
        approved = Review(
            article_id=api.id,
            requested_by=sonal.id,
            reviewer_id=admin.id,
            status=ReviewStatus.APPROVED,
            message="Ready for a final look.",
            decision_note="Great structure - approved.",
            created_at=now - timedelta(days=9),
            decided_at=now - timedelta(days=8, hours=20),
        )
        db.add(approved)
        db.flush()
        activity.log(
            admin, "review.approved", f"approved “{api.title}”: Great structure - approved.",
            entity_type="review", entity_id=approved.id, article_id=api.id,
        ).created_at = approved.decided_at

        release = by_title.get("Product Release Process")
        if release is not None:
            changes = Review(
                article_id=release.id,
                requested_by=sonal.id,
                reviewer_id=harish.id,
                status=ReviewStatus.CHANGES_REQUESTED,
                message="First draft of the release process.",
                decision_note="Please add the rollback criteria and who signs off.",
                created_at=now - timedelta(days=5),
                decided_at=now - timedelta(days=4),
            )
            db.add(changes)
            db.flush()
            activity.log(
                harish, "review.changes_requested",
                f"requested changes on “{release.title}”: Please add the rollback criteria and who signs off.",
                entity_type="review", entity_id=changes.id, article_id=release.id,
            ).created_at = changes.decided_at
        db.commit()

        # --- comments with mentions (notifications are created by the service)
        comments = CommentService(db)
        deploy = by_title["Production Deployment Runbook"]
        first = comments.create(
            deploy.id,
            CommentCreate(body="@narasimha.admin should we add the canary analysis step from last quarter's incident review?"),
            sonal,
        )
        comments.create(
            deploy.id,
            CommentCreate(body="Yes - @harish.editor can you add it with the dashboard link?", parent_id=first.id),
            admin,
        )
        vpn = by_title["Requesting VPN Access"]
        comments.create(vpn.id, CommentCreate(body="Does this also apply to contractors?"), viewer)
        for i, row in enumerate(db.scalars(select(Comment).order_by(Comment.id)).all()):
            row.created_at = now - timedelta(days=3 - i, hours=2)
            row.updated_at = row.created_at
        db.commit()

        # --- views over the last 30 days (weighted towards popular articles)
        readers = [viewer, sonal, harish, admin]
        published = [a for a in by_title.values() if a.status == ArticleStatus.PUBLISHED]
        popularity = {a.id: rng.randint(1, 6) for a in published}
        for title, boost in (("Requesting VPN Access", 10), ("Engineering Onboarding Checklist", 8), ("Production Deployment Runbook", 7)):
            if title in by_title:
                popularity[by_title[title].id] = boost
        for article in published:
            for _ in range(popularity[article.id] * 2):
                db.add(
                    ArticleView(
                        user_id=rng.choice(readers).id,
                        article_id=article.id,
                        viewed_at=now - timedelta(days=rng.randint(0, 29), hours=rng.randint(0, 23)),
                    )
                )

        # --- searches & unanswered questions (analytics + knowledge gaps)
        for query, count, results in SEARCHES:
            for _ in range(count):
                db.add(
                    SearchLog(
                        user_id=rng.choice(readers).id,
                        query=query,
                        normalized_query=query,
                        results_count=results,
                        source="search",
                        mode="fulltext",
                        created_at=now - timedelta(days=rng.randint(0, 25), hours=rng.randint(0, 23)),
                    )
                )
        for question, count in UNANSWERED_QUESTIONS:
            for _ in range(count):
                db.add(
                    SearchLog(
                        user_id=viewer.id, query=question, normalized_query=question, results_count=0,
                        source="ask", created_at=now - timedelta(days=rng.randint(0, 20)),
                    )
                )

        # --- bookmarks
        for user, titles in (
            (viewer, ["Requesting VPN Access", "Remote Work Policy"]),
            (sonal, ["Production Deployment Runbook", "API Design Standards"]),
            (admin, ["Incident Response Process"]),
        ):
            for title in titles:
                if title in by_title:
                    db.add(Bookmark(user_id=user.id, article_id=by_title[title].id))
        db.commit()

        # --- first persisted health scan (sends the demo health alerts)
        HealthService(db).scan(None, notify=True)
        logger.info("Enterprise demo data seeded (reviews, comments, views, searches, bookmarks, health scan)")
