"""Database engine, SQLite WAL setup and session handling.

SPEC.md section 2 fixes the database: SQLite in WAL mode, file at
/app/data/kitchenforge.db, Docker volume mounted on /app/data.
"""

from __future__ import annotations

import os
from collections.abc import Iterator
from pathlib import Path

from sqlalchemy import event
from sqlalchemy.engine import Engine
from sqlmodel import Session, create_engine

# SPEC.md section 2: the database lives at /app/data/kitchenforge.db. The
# environment override keeps local development and tests off that path.
DEFAULT_DB_PATH = "/app/data/kitchenforge.db"

# TODO(ANNahme): SPEC.md names only the container-absolute path. It does not
# say how the path is configured, nor whether the parent directory is created
# at runtime. Assumed: an env override (KITCHENFORGE_DB_PATH) and that the
# parent directory is created on startup, so a fresh volume works unmodified.

DB_PATH = os.environ.get("KITCHENFORGE_DB_PATH", DEFAULT_DB_PATH)

# SPEC.md section 2: the Docker volume is mounted on /app/data and holds both
# the SQLite database and the uploaded recipe images.
DATA_DIR = Path(DB_PATH).parent

# Columns added after the first release of a table, as
# (table name, column name, guarded ALTER TABLE statement). Add one entry when
# a model gains a column, so an existing volume picks it up without a wipe.
GUARDED_COLUMNS: tuple[tuple[str, str, str], ...] = (
    # CHANGES.md C5: the servings factor a cook session was started with.
    (
        "cooksession",
        "scale_factor",
        "ALTER TABLE cooksession ADD COLUMN scale_factor FLOAT NOT NULL DEFAULT 1.0",
    ),
)


def db_url(db_path: str = DB_PATH) -> str:
    """Return the SQLAlchemy URL for a SQLite database file."""
    return f"sqlite:///{db_path}"


def ensure_db_dir(db_path: str = DB_PATH) -> None:
    """Create the database's parent directory.

    Called from application startup rather than at import time: on a Windows
    dev machine the container path /app/data would otherwise resolve to
    C:\\app\\data and create directories outside the project.
    """
    parent = Path(db_path).parent
    if str(parent):
        parent.mkdir(parents=True, exist_ok=True)


def apply_migrations(engine_: Engine | None = None) -> list[str]:
    """Add columns that were introduced after a database was first created.

    `SQLModel.metadata.create_all` only creates missing *tables*, never missing
    *columns*, so an existing deployment (a mounted Docker volume) would keep a
    `cooksession` table without later additions. CHANGES.md C5 adds
    `cooksession.scale_factor`; the migration therefore runs a guarded
    `ALTER TABLE ... ADD COLUMN` that is a no-op when the column is already
    there. Nothing is dropped or rewritten, so existing rows survive and simply
    fall back to their default.

    Returns the names of the columns it actually added, for logging/tests.
    """
    target = engine_ or engine
    applied: list[str] = []
    with target.begin() as connection:
        for table, column, ddl in GUARDED_COLUMNS:
            existing = {
                row[1]
                for row in connection.exec_driver_sql(
                    f"PRAGMA table_info('{table}')"  # noqa: S608 - fixed table names
                ).fetchall()
            }
            # A database from before the table existed has nothing to migrate:
            # create_all runs first and creates the table with every column.
            if not existing or column in existing:
                continue
            connection.exec_driver_sql(ddl)
            applied.append(f"{table}.{column}")
    return applied


def create_db_engine(db_path: str = DB_PATH) -> Engine:
    """Create an engine with WAL mode enabled."""
    engine = create_engine(
        db_url(db_path),
        # The SQLite driver is used from FastAPI's threadpool, so the
        # connection must be shareable across threads.
        connect_args={"check_same_thread": False},
    )

    @event.listens_for(engine, "connect")
    def _set_sqlite_pragma(dbapi_connection, connection_record) -> None:  # type: ignore[no-untyped-def]
        # SPEC.md section 2: WAL mode is mandatory.
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA journal_mode=WAL;")
        # Enforce declared foreign keys; SQLite has them off by default.
        cursor.execute("PRAGMA foreign_keys=ON;")
        cursor.close()

    return engine


engine = create_db_engine()


def get_session() -> Iterator[Session]:
    """FastAPI dependency yielding a database session."""
    with Session(engine) as session:
        yield session
