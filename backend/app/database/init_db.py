"""SQLite / database initialisation."""

from sqlalchemy import func, select

from app.core.config import settings
from app.core.logging_config import get_logger
from app.database.base import Base
from app.database.migrations import run_migrations
from app.database.session import SessionLocal, engine

# Import models so that they are registered on Base.metadata
from app import models  # noqa: F401
from app.models.user import User

logger = get_logger(__name__)


def create_tables() -> None:
    # Column migrations first: create_all would otherwise leave old tables without new columns,
    # and mapped queries (e.g. Article.last_edited_by) would fail on a pre-existing database.
    run_migrations(engine)
    Base.metadata.create_all(bind=engine)
    logger.info("Database tables verified at %s", settings.database_url)


def drop_tables() -> None:
    Base.metadata.drop_all(bind=engine)
    with engine.begin() as connection:
        from sqlalchemy import text

        connection.execute(text("DROP TABLE IF EXISTS schema_migrations"))
    logger.warning("All database tables dropped")


def init_db() -> None:
    """Create tables, seed demo data when the database is empty, and ensure workspace defaults."""
    create_tables()
    if settings.SEED_ON_STARTUP:
        with SessionLocal() as db:
            user_count = db.scalar(select(func.count(User.id))) or 0
        if user_count == 0:
            from app.utils.seed import seed_database

            logger.info("Empty database detected - seeding demo data")
            seed_database()

    # Idempotent: default collections (Engineering Playbooks, Onboarding Hub, ...) for databases
    # created before the enterprise upgrade. Runs once per database (tracked in workspace settings).
    from app.utils.seed_enterprise import ensure_workspace_defaults

    ensure_workspace_defaults()
