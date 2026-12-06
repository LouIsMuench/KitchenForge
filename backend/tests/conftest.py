"""Shared pytest fixtures.

The database path is redirected to a temporary directory *before* the app is
imported, so tests never touch /app/data or the developer's local database.
"""

from __future__ import annotations

import os
import tempfile
from collections.abc import Iterator
from pathlib import Path

# Must happen before `app.db` is imported: the engine and DATA_DIR (and with it
# the image directory) are derived from this environment variable at import
# time.
_TEST_DATA_DIR = tempfile.mkdtemp(prefix="kitchenforge-tests-")
os.environ["KITCHENFORGE_DB_PATH"] = str(Path(_TEST_DATA_DIR) / "kitchenforge.db")

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from sqlmodel import Session, SQLModel  # noqa: E402

from app.db import engine  # noqa: E402
from app.main import app  # noqa: E402
from app.seed import run_seed  # noqa: E402


@pytest.fixture(name="client")
def client_fixture() -> Iterator[TestClient]:
    """A TestClient against a freshly created, freshly seeded database."""
    SQLModel.metadata.drop_all(engine)
    SQLModel.metadata.create_all(engine)
    with Session(engine) as session:
        run_seed(session)

    with TestClient(app) as client:
        yield client


@pytest.fixture(name="session")
def session_fixture() -> Iterator[Session]:
    """A session against the same seeded database the client uses."""
    with Session(engine) as session:
        yield session


@pytest.fixture
def calls(monkeypatch: pytest.MonkeyPatch):
    """Mock the LLM provider: record requests and answer with `calls.reply`.

    `reply` is bytes or an exception; a list is consumed one entry per call.
    """
    from app.services import llm

    class Calls(list):
        reply: object = b"{}"

    recorded = Calls()

    def fake_open(request, timeout):
        recorded.append(request)
        reply = recorded.reply.pop(0) if isinstance(recorded.reply, list) else recorded.reply
        if isinstance(reply, BaseException):
            raise reply
        return reply

    monkeypatch.setattr(llm, "_open", fake_open)
    return recorded
