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
