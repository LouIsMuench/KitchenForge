"""Client op-IDs of the APK's offline outbox (SPEC.md section 2, stage B).

A write retried with the same `X-Op-Id` gets the first answer back and is not
applied twice; the ID is recorded in the write's own transaction.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from fastapi.testclient import TestClient
from sqlmodel import Session, select

from app.db import engine
from app.main import APK_ORIGIN
from app.models import AppliedOp, Ingredient
from app.services import ops

PAYLOAD = {"name": "Offline-Zutat", "kcal_per_100g": 100, "protein_per_100g": 10, "carbs_per_100g": 5, "fat_per_100g": 2}


def _count(name: str) -> int:
    with Session(engine) as session:
        return len(session.exec(select(Ingredient).where(Ingredient.name == name)).all())


def test_retried_create_is_replayed_not_duplicated(client: TestClient) -> None:
    first = client.post("/api/ingredients", json=PAYLOAD, headers={"X-Op-Id": "op-create-0001"})
    again = client.post("/api/ingredients", json=PAYLOAD, headers={"X-Op-Id": "op-create-0001"})
    assert first.status_code == again.status_code == 201
    assert again.json() == first.json()
    assert _count("Offline-Zutat") == 1


def test_without_op_id_a_duplicate_is_still_a_409(client: TestClient) -> None:
    assert client.post("/api/ingredients", json=PAYLOAD).status_code == 201
    assert client.post("/api/ingredients", json=PAYLOAD, headers={"X-Op-Id": "op-other-0002"}).status_code == 409


def test_rejected_write_is_not_recorded(client: TestClient) -> None:
    bad = client.post("/api/ingredients", json={**PAYLOAD, "kcal_per_100g": -1}, headers={"X-Op-Id": "op-bad-00003"})
    assert bad.status_code == 422
    with Session(engine) as session:
        assert session.get(AppliedOp, "op-bad-00003") is None


def test_retried_delete_replays_204(client: TestClient) -> None:
    created = client.post("/api/ingredients", json=PAYLOAD).json()
    headers = {"X-Op-Id": "op-delete-0004"}
    assert client.delete(f"/api/ingredients/{created['id']}", headers=headers).status_code == 204
    assert client.delete(f"/api/ingredients/{created['id']}", headers=headers).status_code == 204


def test_invalid_op_id_is_rejected(client: TestClient) -> None:
    assert client.post("/api/ingredients", json=PAYLOAD, headers={"X-Op-Id": "x"}).status_code == 400
    assert _count("Offline-Zutat") == 0


def test_applied_op_without_stored_answer_is_a_409(client: TestClient) -> None:
    with Session(engine) as session:
        session.add(AppliedOp(op_id="op-lost-00005", created_at=datetime.now(UTC)))
        session.commit()
    response = client.post("/api/ingredients", json=PAYLOAD, headers={"X-Op-Id": "op-lost-00005"})
    assert response.status_code == 409
    assert _count("Offline-Zutat") == 0


def test_prune_drops_old_op_ids(client: TestClient) -> None:
    now = datetime.now(UTC)
    with Session(engine) as session:
        session.add(AppliedOp(op_id="op-old-000006", status_code=204, created_at=now - timedelta(days=31)))
        session.add(AppliedOp(op_id="op-new-000007", status_code=204, created_at=now))
        session.commit()
        ops.prune(session, now)
        assert session.get(AppliedOp, "op-old-000006") is None
        assert session.get(AppliedOp, "op-new-000007") is not None


def test_apk_preflight_allows_the_op_id_header(client: TestClient) -> None:
    response = client.options(
        "/api/pantry",
        headers={
            "Origin": APK_ORIGIN,
            "Access-Control-Request-Method": "POST",
            "Access-Control-Request-Headers": "content-type,x-op-id",
        },
    )
    assert response.status_code == 200
    assert "x-op-id" in response.headers["access-control-allow-headers"].lower()
