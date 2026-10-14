"""Backend tests.

Phase 0 (SPEC.md section 12 DoD): /api/health must answer 200 and the SQLite
database must actually run in WAL mode.
"""

from __future__ import annotations

import tempfile
from pathlib import Path

from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlmodel import Session

from app.main import app


def test_health_returns_ok() -> None:
    with TestClient(app) as client:
        response = client.get("/api/health")

    assert response.status_code == 200
    payload = response.json()
    assert payload["status"] == "ok"
    assert "version" in payload


def test_database_runs_in_wal_mode() -> None:
    """SPEC.md section 2 mandates PRAGMA journal_mode=WAL."""
    from app.db import create_db_engine

    with tempfile.TemporaryDirectory() as tmp:
        db_path = str(Path(tmp) / "wal_check.db")
        engine = create_db_engine(db_path)
        try:
            with Session(engine) as session:
                mode = session.execute(text("PRAGMA journal_mode;")).scalar()

            assert str(mode).lower() == "wal"
        finally:
            # Windows keeps the SQLite file locked until the pool is closed,
            # which would make the TemporaryDirectory cleanup fail.
            engine.dispose()


def test_scale_factor_column_is_migrated_without_touching_rows() -> None:
    """CHANGES.md C5: a pre-existing volume gains the column, keeps its rows.

    `create_all` only adds missing tables, so an already deployed database would
    otherwise keep a `cooksession` table without `scale_factor`. The migration
    must be a guarded ALTER TABLE, and running it twice must be harmless.
    """
    from sqlalchemy import inspect, text

    from app.db import create_db_engine, apply_migrations

    with tempfile.TemporaryDirectory() as tmp:
        engine = create_db_engine(str(Path(tmp) / "legacy.db"))
        try:
            # The schema as it looked before C5.
            with engine.begin() as connection:
                connection.execute(
                    text(
                        "CREATE TABLE cooksession ("
                        "id INTEGER PRIMARY KEY, recipe_id INTEGER NOT NULL, "
                        "status VARCHAR NOT NULL, raw_total_weight_g FLOAT NOT NULL, "
                        "started_at DATETIME NOT NULL)"
                    )
                )
                connection.execute(
                    text(
                        "INSERT INTO cooksession "
                        "(id, recipe_id, status, raw_total_weight_g, started_at) "
                        "VALUES (1, 7, 'active', 500.0, '2024-01-01 00:00:00')"
                    )
                )

            assert apply_migrations(engine) == ["cooksession.scale_factor"]
            # Idempotent: a second startup adds nothing.
            assert apply_migrations(engine) == []

            assert "scale_factor" in {
                column["name"] for column in inspect(engine).get_columns("cooksession")
            }
            with Session(engine) as session:
                row = session.execute(
                    text("SELECT raw_total_weight_g, scale_factor FROM cooksession WHERE id = 1")
                ).one()
                assert row[0] == 500.0
                assert float(row[1]) == 1.0
        finally:
            engine.dispose()
