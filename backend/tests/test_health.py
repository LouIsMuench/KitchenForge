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
