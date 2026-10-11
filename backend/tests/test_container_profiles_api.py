"""Tare-profile CRUD tests (SPEC.md sections 5, 7 and 9.9).

Phase 3 used the seeded profiles read-only; phase 4 adds the list/create/edit/
delete cycle the settings screen drives.
"""

from __future__ import annotations

from fastapi.testclient import TestClient


def _ids(client: TestClient) -> dict[str, int]:
    return {item["name"]: item["id"] for item in client.get("/api/ingredients").json()}


def test_creating_a_storage_profile(client: TestClient) -> None:
    response = client.post(
        "/api/container-profiles",
        json={"name": "Glasbox 750ml", "tare_weight_g": 380, "kind": "storage"},
    )

    assert response.status_code == 201, response.text
    body = response.json()
    assert body["name"] == "Glasbox 750ml"
    assert body["tare_weight_g"] == 380
    assert body["kind"] == "storage"
    assert body["id"] > 0

    listing = client.get("/api/container-profiles?kind=storage").json()
    assert "Glasbox 750ml" in {profile["name"] for profile in listing}


def test_updating_and_reading_a_profile(client: TestClient) -> None:
    created = client.post(
        "/api/container-profiles",
        json={"name": "Große Schüssel", "tare_weight_g": 600, "kind": "cookware"},
    ).json()

    patched = client.patch(
        f"/api/container-profiles/{created['id']}", json={"tare_weight_g": 640}
    )

    assert patched.status_code == 200, patched.text
    assert patched.json()["tare_weight_g"] == 640
    assert patched.json()["name"] == "Große Schüssel"
    assert client.get(f"/api/container-profiles/{created['id']}").json() == patched.json()


def test_a_duplicate_name_is_rejected_case_insensitively(client: TestClient) -> None:
    """SPEC.md section 8: names are trimmed and compared case-insensitively."""
    client.post(
        "/api/container-profiles",
        json={"name": "Suppentopf", "tare_weight_g": 800, "kind": "cookware"},
    )

    duplicate = client.post(
        "/api/container-profiles",
        json={"name": "  suppentopf ", "tare_weight_g": 900, "kind": "cookware"},
    )

    assert duplicate.status_code == 409
    assert "existiert bereits" in duplicate.json()["detail"]


def test_an_invalid_kind_is_rejected(client: TestClient) -> None:
    response = client.post(
        "/api/container-profiles",
        json={"name": "Kiste", "tare_weight_g": 100, "kind": "box"},
    )

    assert response.status_code == 422


def test_a_negative_tare_is_rejected(client: TestClient) -> None:
    response = client.post(
        "/api/container-profiles",
        json={"name": "Antimaterie", "tare_weight_g": -50, "kind": "cookware"},
    )

    assert response.status_code == 422


def test_deleting_an_unused_profile_works(client: TestClient) -> None:
    created = client.post(
        "/api/container-profiles",
        json={"name": "Einwegbecher", "tare_weight_g": 20, "kind": "storage"},
    ).json()

    assert client.delete(f"/api/container-profiles/{created['id']}").status_code == 204
    assert client.get(f"/api/container-profiles/{created['id']}").status_code == 404


def test_deleting_a_profile_in_use_is_blocked(client: TestClient) -> None:
    """A profile that holds a batch must not be deleted (referential integrity)."""
    ids = _ids(client)
    recipe = client.post(
        "/api/recipes",
        json={
            "title": "Eintopf",
            "description": None,
            "servings": 2,
            "tags": [],
            "ingredients": [{"ingredient_id": ids["Hackfleisch gemischt"], "amount_g": 500}],
            "steps": [],
        },
    ).json()
    box = client.post(
        "/api/container-profiles",
        json={"name": "Testbox", "tare_weight_g": 400, "kind": "storage"},
    ).json()
    pot = next(p for p in client.get("/api/container-profiles?kind=cookware").json())
    session = client.post(f"/api/recipes/{recipe['id']}/cook-sessions").json()
    client.patch(
        f"/api/cook-sessions/{session['id']}",
        json={
            "cookware_profile_id": pot["id"],
            "gross_weight_g": pot["tare_weight_g"] + 400,
            "status": "completed",
        },
    )
    client.post(
        f"/api/cook-sessions/{session['id']}/batches",
        json={
            "batches": [
                {"container_profile_id": box["id"], "fill_weight_g": 400, "storage": "fridge"}
            ]
        },
    )

    blocked = client.delete(f"/api/container-profiles/{box['id']}")

    assert blocked.status_code == 409
    assert "wird noch verwendet" in blocked.json()["detail"]

    # The cookware profile of the session is protected too.
    assert client.delete(f"/api/container-profiles/{pot['id']}").status_code == 409

    # Once the container is gone the profile can be deleted.
    batch = client.get("/api/batches").json()[0]
    client.delete(f"/api/batches/{batch['id']}")
    assert client.delete(f"/api/container-profiles/{box['id']}").status_code == 204


def test_unknown_profile_is_404(client: TestClient) -> None:
    assert client.get("/api/container-profiles/9999").status_code == 404
    assert client.delete("/api/container-profiles/9999").status_code == 404
