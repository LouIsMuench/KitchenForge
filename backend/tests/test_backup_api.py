"""API tests for export/import (SPEC.md sections 7 and 9.9).

The required round trip of the phase's definition of done: export, mutate,
import, and the database is byte-for-byte what it was.
"""

from __future__ import annotations

import json

from fastapi.testclient import TestClient


def _export(client: TestClient) -> dict:
    response = client.get("/api/export")
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("application/json")
    assert "attachment" in response.headers["content-disposition"]
    return response.json()


def _upload(client: TestClient, dump: dict):
    body = json.dumps(dump).encode("utf-8")
    return client.post(
        "/api/import", files={"file": ("backup.json", body, "application/json")}
    )


def test_export_contains_every_table(client: TestClient) -> None:
    """SPEC.md section 7: a *complete* dump."""
    dump = _export(client)

    assert dump["format"] == "kitchenforge-backup"
    assert dump["version"] == 1
    for table in [
        "ingredients",
        "tags",
        "recipes",
        "recipe_tags",
        "recipe_ingredients",
        "recipe_steps",
        "container_profiles",
        "cook_sessions",
        "cook_session_ingredients",
        "batches",
        "pantry_items",
        "barcode_cache",
    ]:
        assert table in dump["tables"], table
    assert len(dump["tables"]["ingredients"]) >= 50


def test_export_import_round_trip_restores_everything(client: TestClient) -> None:
    """The DoD of SPEC.md section 12: Export -> Import is lossless."""
    # Put something into every mutable table so the restore has work to do.
    ingredient_id = client.get("/api/ingredients").json()[0]["id"]
    client.post(
        "/api/pantry",
        json={"ingredient_id": ingredient_id, "quantity_g": 300, "expires_at": "2026-05-05"},
    )
    recipe_id = client.get("/api/recipes").json()[0]["id"]
    session = client.post(f"/api/recipes/{recipe_id}/cook-sessions", json={}).json()
    client.post(
        "/api/batches",
        json={
            "batches": [
                {"container_profile_id": client.get("/api/container-profiles").json()[0]["id"], "fill_weight_g": 400, "storage": "fridge"}
            ],
            "recipe_id": recipe_id,
            "cooked_weight_g": 1200,
            "confirmed_freezer_warnings": True,
        },
    )

    original = _export(client)

    # Trash the database in a way each table notices.
    client.delete(f"/api/pantry/{client.get('/api/pantry').json()[0]['id']}")
    client.delete(f"/api/recipes/{recipe_id}")

    response = _upload(client, original)
    assert response.status_code == 200
    summary = response.json()["summary"]
    assert summary["ingredients"] == len(original["tables"]["ingredients"])
    assert summary["recipes"] == len(original["tables"]["recipes"])
    assert summary["pantry_items"] == len(original["tables"]["pantry_items"])
    assert summary["batches"] == len(original["tables"]["batches"])

    # And the re-export is structurally identical to what went in.
    restored = _export(client)
    for table in original["tables"]:
        assert restored["tables"][table] == original["tables"][table], table
    assert session["id"] is not None


def test_import_replaces_and_does_not_merge(client: TestClient) -> None:
    """SPEC.md section 9.9: "Ersetzt alle Daten"."""
    dump = _export(client)
    dump["tables"]["recipes"] = []
    dump["tables"]["recipe_ingredients"] = []
    dump["tables"]["recipe_steps"] = []
    dump["tables"]["recipe_tags"] = []

    _upload(client, dump)

    assert client.get("/api/recipes").json() == []


def test_import_rejects_a_foreign_file(client: TestClient) -> None:
    """A restore can destroy a database, so the format is checked first."""
    response = _upload(client, {"hello": "world"})

    assert response.status_code == 422
    assert "Backup" in response.json()["detail"]


def test_import_rejects_invalid_json(client: TestClient) -> None:
    response = client.post(
        "/api/import", files={"file": ("backup.json", b"{not json", "application/json")}
    )

    assert response.status_code == 422
    assert "JSON" in response.json()["detail"]


def test_import_reports_missing_images(client: TestClient) -> None:
    """SPEC.md section 9.9: the user should learn what did not come across."""
    dump = _export(client)
    dump["tables"]["recipes"][0]["image_path"] = "/app/data/images/does-not-exist.webp"

    response = _upload(client, dump)

    assert response.status_code == 200
    assert response.json()["missing_images"] == ["does-not-exist.webp"]


def test_import_rebases_image_paths_onto_this_volume(client: TestClient) -> None:
    """A dump from another machine (here: Windows) points at this volume's images."""
    from app.services import images

    name = "0123456789abcdef0123456789abcdef.webp"
    dump = _export(client)
    dump["tables"]["recipes"][0]["image_path"] = f"C:\kitchenforge\images\{name}"

    assert _upload(client, dump).status_code == 200

    recipe_id = dump["tables"]["recipes"][0]["id"]
    body = client.get(f"/api/recipes/{recipe_id}").json()
    assert body["image_path"] == str(images.IMAGES_DIR / name)
    assert body["image_url"] == f"/images/{name}"


def test_crafted_image_path_cannot_delete_other_files(client: TestClient) -> None:
    """A dump must never steer an image deletion at the database or elsewhere."""
    from app.db import DB_PATH, DATA_DIR

    victim = DATA_DIR / "victim.txt"
    victim.write_text("keep me", encoding="utf-8")
    dump = _export(client)
    recipe_id = dump["tables"]["recipes"][0]["id"]
    dump["tables"]["recipes"][0]["image_path"] = str(victim)

    response = _upload(client, dump)
    assert response.status_code == 200
    assert response.json()["missing_images"] == ["victim.txt"]
    assert client.get(f"/api/recipes/{recipe_id}").json()["image_path"] is None

    # Removing the (now absent) image and the recipe touches neither file.
    client.delete(f"/api/recipes/{recipe_id}/image")
    assert client.delete(f"/api/recipes/{recipe_id}").status_code == 204
    assert victim.read_text(encoding="utf-8") == "keep me"
    from pathlib import Path

    assert Path(DB_PATH).is_file()
    victim.unlink()


def test_oversized_import_is_rejected(client: TestClient, monkeypatch) -> None:
    from app.routers import backup

    monkeypatch.setattr(backup, "MAX_IMPORT_BYTES", 1024)
    dump = _export(client)

    response = _upload(client, dump)

    assert response.status_code == 422
    assert "25 MB" in response.json()["detail"]
