"""Static file serving tests (SPEC.md section 3).

The frontend is a client-side SPA served by the backend from the same origin.
These tests pin the two halves of that contract:

* a deep link that was not prerendered (e.g. /zutaten, /rezepte/1) must serve the
  app shell so a hard reload and an installed PWA work, and
* a mistyped API path must stay a JSON 404 instead of being masked by the shell.
"""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.main import SpaStaticFiles


@pytest.fixture(name="spa_client")
def spa_client_fixture(tmp_path: Path) -> Iterator[TestClient]:
    """A minimal app that mounts a built-shell directory at "/"."""
    (tmp_path / "index.html").write_text("<!doctype html><title>shell</title>", encoding="utf-8")
    (tmp_path / "app.js").write_text("console.log('app')", encoding="utf-8")

    app = FastAPI()

    @app.get("/api/health")
    def health() -> dict[str, str]:
        return {"status": "ok"}

    app.mount("/", SpaStaticFiles(directory=str(tmp_path), html=True), name="static")

    with TestClient(app) as client:
        yield client


def test_deep_link_serves_the_app_shell(spa_client: TestClient) -> None:
    """A non-prerendered route must return the shell, not a 404."""
    response = spa_client.get("/zutaten")

    assert response.status_code == 200
    assert "shell" in response.text


def test_nested_deep_link_serves_the_app_shell(spa_client: TestClient) -> None:
    response = spa_client.get("/rezepte/1/bearbeiten")

    assert response.status_code == 200
    assert "shell" in response.text


def test_existing_asset_is_served_verbatim(spa_client: TestClient) -> None:
    response = spa_client.get("/app.js")

    assert response.status_code == 200
    assert "console.log" in response.text


def test_unknown_api_path_stays_a_404(spa_client: TestClient) -> None:
    """The fallback must not turn a mistyped API path into a 200 with HTML."""
    response = spa_client.get("/api/bogus")

    assert response.status_code == 404
    assert "shell" not in response.text


def test_api_root_stays_a_404(spa_client: TestClient) -> None:
    response = spa_client.get("/api")

    assert response.status_code == 404
    assert "shell" not in response.text


def test_real_api_route_still_wins(spa_client: TestClient) -> None:
    response = spa_client.get("/api/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}
