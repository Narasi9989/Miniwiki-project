"""Incremental schema migrations.

The project has no Alembic. ``Base.metadata.create_all`` creates any *missing table* (all new
tables - reviews, comments, notifications, bookmarks, activity logs, health reports, ... - are
created that way), but it never alters an existing table. Column additions to tables that already
exist in a deployed SQLite file are therefore applied here.

Each migration is recorded in ``schema_migrations`` and runs once. Every step is also guarded by an
existence check, so a migration is safe on a fresh database (where ``create_all`` already built the
column) and on a database that predates the ``schema_migrations`` table.

To add a migration: append a ``Migration`` to ``MIGRATIONS`` with the next version number.
"""

from collections.abc import Callable
from dataclasses import dataclass

from sqlalchemy import Connection, inspect, text

from app.core.logging_config import get_logger
from app.utils.time import utcnow

logger = get_logger(__name__)


@dataclass(frozen=True, slots=True)
class Migration:
    version: str
    description: str
    apply: Callable[[Connection], None]


def _columns(connection: Connection, table: str) -> set[str]:
    inspector = inspect(connection)
    if table not in inspector.get_table_names():
        return set()
    return {column["name"] for column in inspector.get_columns(table)}


def _add_columns(connection: Connection, table: str, columns: dict[str, str]) -> None:
    existing = _columns(connection, table)
    if not existing:
        return  # table will be created in full by create_all
    for name, ddl in columns.items():
        if name not in existing:
            connection.execute(text(f"ALTER TABLE {table} ADD COLUMN {name} {ddl}"))
            logger.info("Migrated %s: added %s column", table, name)


def _0001_user_profile(connection: Connection) -> None:
    _add_columns(
        connection,
        "users",
        {"last_login_at": "DATETIME", "employee_id": "VARCHAR(50)", "department": "VARCHAR(100)"},
    )


def _0002_article_last_editor(connection: Connection) -> None:
    _add_columns(connection, "articles", {"last_edited_by": "INTEGER REFERENCES users(id) ON DELETE SET NULL"})


def _0003_collection_kind(connection: Connection) -> None:
    _add_columns(
        connection,
        "collections",
        {"kind": "VARCHAR(20) NOT NULL DEFAULT 'CUSTOM'", "icon": "VARCHAR(40)", "color": "VARCHAR(20)"},
    )


MIGRATIONS: list[Migration] = [
    Migration("0001", "users: last_login_at, employee_id, department", _0001_user_profile),
    Migration("0002", "articles: last_edited_by (last modified metadata)", _0002_article_last_editor),
    Migration("0003", "collections: kind, icon, color", _0003_collection_kind),
]


def run_migrations(engine) -> list[str]:  # noqa: ANN001 - SQLAlchemy Engine
    """Apply pending migrations in order; returns the versions applied in this run."""
    applied_now: list[str] = []
    with engine.begin() as connection:
        connection.execute(
            text(
                "CREATE TABLE IF NOT EXISTS schema_migrations ("
                "version VARCHAR(80) PRIMARY KEY, description VARCHAR(300) NOT NULL, applied_at DATETIME NOT NULL)"
            )
        )
        done = {row[0] for row in connection.execute(text("SELECT version FROM schema_migrations"))}
        for migration in MIGRATIONS:
            if migration.version in done:
                continue
            migration.apply(connection)
            connection.execute(
                text("INSERT INTO schema_migrations (version, description, applied_at) VALUES (:v, :d, :t)"),
                {"v": migration.version, "d": migration.description, "t": utcnow()},
            )
            applied_now.append(migration.version)
    if applied_now:
        logger.info("Applied schema migrations: %s", ", ".join(applied_now))
    return applied_now
