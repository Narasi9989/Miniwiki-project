"""Seed the database with demo users, categories, articles, tags and versions.

Usage (from the backend/ folder):
    python -m app.utils.seed          # seed only if database is empty
    python -m app.utils.seed --reset  # drop everything and reseed
"""

import argparse
import sys
from datetime import timedelta

from sqlalchemy import func, select

from app.auth.password import hash_password
from app.core.logging_config import get_logger, setup_logging
from app.database.session import SessionLocal
from app.models.article import Article
from app.models.category import Category
from app.models.enums import ArticleStatus, UserRole
from app.models.user import User
from app.schemas.article import ArticleCreate, ArticleUpdate
from app.services.article_service import ArticleService
from app.utils.time import utcnow

logger = get_logger(__name__)

USERS: list[dict[str, str | UserRole]] = [
    {"name": "Narasimha Choppa", "email": "narasimha.admin@miniwiki.com", "password": "Admin@123", "role": UserRole.ADMIN},
    {"name": "Sonal Pandey", "email": "sonal.editor@miniwiki.com", "password": "Editor@123", "role": UserRole.EDITOR},
    {"name": "Hariskumar Panakkal", "email": "harish.editor@miniwiki.com", "password": "Editor@123", "role": UserRole.EDITOR},
    {"name": "Tharunteja Nakkala", "email": "tharun.viewer@miniwiki.com", "password": "Viewer@123", "role": UserRole.VIEWER},
]

CATEGORIES: list[tuple[str, str]] = [
    ("Engineering", "Architecture decisions, coding standards and engineering practices."),
    ("DevOps", "Deployment pipelines, infrastructure and incident response runbooks."),
    ("Security", "Security policies, access management and compliance guidelines."),
    ("Onboarding", "Everything a new team member needs in their first weeks."),
    ("Product", "Product principles, release notes and roadmap processes."),
    ("HR & People", "Benefits, leave policies and people operations."),
]

ARTICLES: list[dict] = [
    {
        "title": "Engineering Onboarding Checklist",
        "category": "Onboarding",
        "author": "sonal.editor@miniwiki.com",
        "status": ArticleStatus.PUBLISHED,
        "tags": ["onboarding", "checklist", "engineering"],
        "content": """## Welcome aboard!

This checklist walks you through your **first two weeks** as an engineer.

### Week 1
- Collect your laptop and badge from IT
- Request access to GitHub, Jira and the VPN
- Set up your local development environment (see *Local Dev Setup*)
- Meet your onboarding buddy

### Week 2
- Ship your first small pull request
- Attend the architecture overview session
- Shadow an on-call engineer for one day

> Tip: Ask questions early and often. Nobody expects you to know everything.
""",
    },
    {
        "title": "Local Development Environment Setup",
        "category": "Engineering",
        "author": "sonal.editor@miniwiki.com",
        "status": ArticleStatus.PUBLISHED,
        "tags": ["setup", "python", "react", "tooling"],
        "content": """## Prerequisites
- Python 3.12+
- Node.js 20+
- Docker Desktop

## Steps
1. Clone the monorepo: `git clone git@github.com:company/platform.git`
2. Copy `.env.example` to `.env`
3. Run `make bootstrap` to install dependencies
4. Start services with `docker compose up -d`

## Troubleshooting
If ports are already in use, run `docker ps` and stop conflicting containers.
""",
    },
    {
        "title": "Code Review Guidelines",
        "category": "Engineering",
        "author": "harish.editor@miniwiki.com",
        "status": ArticleStatus.PUBLISHED,
        "tags": ["code review", "best practices", "git"],
        "content": """## Purpose
Code reviews keep our codebase healthy and spread knowledge across the team.

## For authors
- Keep pull requests **under 400 lines** where possible
- Write a clear description explaining *why*, not only *what*
- Add tests for new behaviour

## For reviewers
- Respond within one business day
- Distinguish between blocking issues and suggestions (prefix with `nit:`)
- Approve when it is good enough, not perfect
""",
    },
    {
        "title": "Production Deployment Runbook",
        "category": "DevOps",
        "author": "harish.editor@miniwiki.com",
        "status": ArticleStatus.PUBLISHED,
        "tags": ["deployment", "runbook", "ci-cd", "kubernetes"],
        "content": """## Overview
All production deployments go through the CI/CD pipeline. Manual deployments are not permitted.

## Procedure
1. Merge the release PR into `main`
2. Wait for the pipeline to build and push the container image
3. Approve the **production** stage in the pipeline UI
4. Monitor the rollout dashboard for 15 minutes

## Rollback
Run `kubectl rollout undo deployment/<service> -n production` and notify #incidents.
""",
    },
    {
        "title": "Incident Response Process",
        "category": "DevOps",
        "author": "narasimha.admin@miniwiki.com",
        "status": ArticleStatus.PUBLISHED,
        "tags": ["incident", "on-call", "runbook"],
        "content": """## Severity levels
- **SEV1** - Complete outage, customer impact. Page immediately.
- **SEV2** - Major degradation. Respond within 15 minutes.
- **SEV3** - Minor issue. Handle during business hours.

## Roles
- Incident Commander
- Communications Lead
- Subject Matter Experts

## After the incident
Write a blameless post-mortem within 3 business days.
""",
    },
    {
        "title": "Password & Access Management Policy",
        "category": "Security",
        "author": "narasimha.admin@miniwiki.com",
        "status": ArticleStatus.PUBLISHED,
        "tags": ["security", "policy", "passwords", "mfa"],
        "content": """## Requirements
- Minimum 12 characters for all corporate accounts
- Multi-factor authentication is **mandatory** for email, VPN and cloud consoles
- Use the company password manager; never share credentials over chat

## Access reviews
Managers review team access every quarter. Unused accounts are disabled after 60 days.
""",
    },
    {
        "title": "Requesting VPN Access",
        "category": "Security",
        "author": "sonal.editor@miniwiki.com",
        "status": ArticleStatus.PUBLISHED,
        "tags": ["vpn", "it", "access"],
        "content": """## How to request
1. Open the IT service portal
2. Choose **Access Request → VPN**
3. Add your manager as approver

Access is usually granted within one business day. Install the VPN client from the self-service app.
""",
    },
    {
        "title": "Product Release Process",
        "category": "Product",
        "author": "harish.editor@miniwiki.com",
        "status": ArticleStatus.DRAFT,
        "tags": ["release", "product", "process"],
        "content": """## Draft - under review

### Release train
We release every two weeks on Wednesday.

### Checklist
- Feature flags configured
- Release notes drafted
- Support team briefed
""",
    },
    {
        "title": "Remote Work Policy",
        "category": "HR & People",
        "author": "narasimha.admin@miniwiki.com",
        "status": ArticleStatus.PUBLISHED,
        "tags": ["remote", "policy", "hr"],
        "content": """## Eligibility
All full-time employees may work remotely up to **three days per week**.

## Expectations
- Be reachable during core hours (10:00 - 16:00 local time)
- Keep your calendar up to date
- Use video for team meetings when possible

## Equipment
A one-time home office stipend is available. Submit receipts via the expense tool.
""",
    },
    {
        "title": "Annual Leave & Holidays",
        "category": "HR & People",
        "author": "sonal.editor@miniwiki.com",
        "status": ArticleStatus.DRAFT,
        "tags": ["leave", "hr", "holidays"],
        "content": """## Entitlement
Employees receive 25 days of paid annual leave plus public holidays.

## Booking leave
Submit requests in the HR portal at least two weeks in advance for absences longer than three days.
""",
    },
    {
        "title": "Legacy Monolith Deployment (Deprecated)",
        "category": "DevOps",
        "author": "harish.editor@miniwiki.com",
        "status": ArticleStatus.ARCHIVED,
        "tags": ["deployment", "legacy"],
        "content": """## Deprecated
This process applied to the legacy monolith which was retired in 2024.
Refer to the *Production Deployment Runbook* instead.
""",
    },
    {
        "title": "API Design Standards",
        "category": "Engineering",
        "author": "narasimha.admin@miniwiki.com",
        "status": ArticleStatus.PUBLISHED,
        "tags": ["api", "rest", "best practices"],
        "content": """## Principles
- Use nouns for resources: `/articles`, `/categories`
- Use HTTP verbs semantically
- Return consistent error envelopes: `{ "error": "...", "detail": "..." }`

## Pagination
Use `page` and `size` query parameters and return `total` and `pages`.

## Versioning
Breaking changes require a new major version prefix.
""",
    },
]

UPDATES: list[tuple[str, str, dict]] = [
    (
        "Engineering Onboarding Checklist",
        "narasimha.admin@miniwiki.com",
        {
            "append": "\n### Week 3\n- Present a short demo of what you built\n- Give feedback on this checklist\n",
            "summary": "Added week 3 milestones",
        },
    ),
    (
        "Engineering Onboarding Checklist",
        "sonal.editor@miniwiki.com",
        {
            "replace": ("Request access to GitHub, Jira and the VPN", "Request access to GitHub, Jira, Slack and the VPN"),
            "summary": "Added Slack to access requests",
        },
    ),
    (
        "Code Review Guidelines",
        "sonal.editor@miniwiki.com",
        {
            "append": "\n## Automation\nLinters and formatters run in CI. Do not comment on formatting manually.\n",
            "summary": "Documented automated checks",
        },
    ),
    (
        "Production Deployment Runbook",
        "narasimha.admin@miniwiki.com",
        {
            "replace": ("Monitor the rollout dashboard for 15 minutes", "Monitor the rollout dashboard and error rates for 30 minutes"),
            "summary": "Extended monitoring window after Q3 incident",
        },
    ),
]


def _seed_users(db) -> dict[str, User]:
    users: dict[str, User] = {}
    for spec in USERS:
        user = User(
            name=str(spec["name"]),
            email=str(spec["email"]),
            password_hash=hash_password(str(spec["password"])),
            role=spec["role"],
        )
        db.add(user)
        users[user.email] = user
    db.commit()
    return users


def _seed_categories(db) -> dict[str, Category]:
    categories: dict[str, Category] = {}
    for name, description in CATEGORIES:
        category = Category(name=name, description=description)
        db.add(category)
        categories[name] = category
    db.commit()
    return categories


def seed_database(reset: bool = False) -> None:
    if reset:
        from app.database.init_db import create_tables, drop_tables

        drop_tables()
        create_tables()

    with SessionLocal() as db:
        if (db.scalar(select(func.count(User.id))) or 0) > 0:
            logger.info("Database already contains data - skipping seed (use --reset to reseed)")
            return

        users = _seed_users(db)
        categories = _seed_categories(db)
        service = ArticleService(db)
        titles_to_id: dict[str, int] = {}

        total = len(ARTICLES)
        for index, spec in enumerate(ARTICLES):
            author = users[spec["author"]]
            # Archived articles must be created by an admin; we create as draft and adjust afterwards.
            created = service.create_article(
                ArticleCreate(
                    title=spec["title"],
                    content=spec["content"],
                    category_id=categories[spec["category"]].id,
                    tags=spec["tags"],
                    status=ArticleStatus.DRAFT if spec["status"] == ArticleStatus.ARCHIVED else spec["status"],
                ),
                author,
            )
            article = db.get(Article, created.id)
            assert article is not None
            if spec["status"] == ArticleStatus.ARCHIVED:
                article.status = ArticleStatus.ARCHIVED
            # Spread creation dates over the past weeks for a realistic dashboard
            stamp = utcnow() - timedelta(days=(total - index) * 3, hours=index)
            article.created_at = stamp
            article.updated_at = stamp
            db.commit()
            titles_to_id[spec["title"]] = created.id

        for title, editor_email, change in UPDATES:
            article_id = titles_to_id[title]
            article = db.get(Article, article_id)
            assert article is not None
            content = article.content
            if "append" in change:
                content = content + change["append"]
            if "replace" in change:
                old, new = change["replace"]
                content = content.replace(old, new)
            service.update_article(
                article_id,
                ArticleUpdate(content=content, change_summary=change["summary"]),
                users[editor_email],
            )

    from app.utils.seed_enterprise import seed_demo_collaboration

    seed_demo_collaboration()

    logger.info(
        "Seed complete: %d users, %d categories, %d articles, %d revisions",
        len(USERS),
        len(CATEGORIES),
        len(ARTICLES),
        len(UPDATES),
    )


def main(argv: list[str] | None = None) -> None:
    setup_logging()
    parser = argparse.ArgumentParser(description="Seed the Mini Wiki database with demo data")
    parser.add_argument("--reset", action="store_true", help="Drop all tables and reseed")
    args = parser.parse_args(argv)

    from app.database.init_db import create_tables

    create_tables()
    seed_database(reset=args.reset)


if __name__ == "__main__":
    main(sys.argv[1:])
