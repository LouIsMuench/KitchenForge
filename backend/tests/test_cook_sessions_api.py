"""Cook mode tests (SPEC.md sections 5, 6.4, 7 and 9.4).

The phase 3 definition of done: a full run produces the correct cooked per-100 g
values while the base recipe stays byte-for-byte unchanged.
"""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient


def _ingredient_ids(client: TestClient) -> dict[str, int]:
    return {item["name"]: item["id"] for item in client.get("/api/ingredients").json()}


def _recipe(client: TestClient) -> dict:
    """A small, fully known recipe: 300 g chicken + 200 g rice, 2 servings."""
    ids = _ingredient_ids(client)
    payload = {
        "title": "Kochmodus-Test",
        "description": None,
        "servings": 2,
        "tags": [],
        "ingredients": [
            {"ingredient_id": ids["Hähnchenbrust, roh"], "amount_g": 300},
            {"ingredient_id": ids["Reis (roh)"], "amount_g": 200},
        ],
        "steps": [{"text": "Alles 10 Minuten kochen.", "duration_seconds": None}],
    }
    response = client.post("/api/recipes", json=payload)
    assert response.status_code == 201, response.text
    return response.json()


def _cookware(client: TestClient) -> list[dict]:
    return client.get("/api/container-profiles?kind=cookware").json()


def test_starting_a_session_snapshots_the_recipe(client: TestClient) -> None:
    """SPEC.md section 6.4: session start copies every line, status is active."""
    recipe = _recipe(client)

    response = client.post(f"/api/recipes/{recipe['id']}/cook-sessions")

    assert response.status_code == 201, response.text
    session = response.json()
    assert session["status"] == "active"
    assert session["recipe_id"] == recipe["id"]
    assert session["recipe_title"] == "Kochmodus-Test"
    assert session["raw_total_weight_g"] == 500.0
    assert [line["amount_g"] for line in session["ingredients"]] == [300.0, 200.0]
    assert [line["original_amount_g"] for line in session["ingredients"]] == [300.0, 200.0]
    assert session["cooked_weight_g"] is None
    assert session["cooked_macros_per_100g"] is None
    # Raw totals still follow section 6.1.
    assert session["macros"]["per_serving"]["kcal"] == recipe["macros"]["per_serving"]["kcal"]


def test_overrides_do_not_touch_the_base_recipe(client: TestClient) -> None:
    """SPEC.md section 6.4: the session snapshot is isolated from the recipe."""
    recipe = _recipe(client)
    session = client.post(f"/api/recipes/{recipe['id']}/cook-sessions").json()
    first_line = session["ingredients"][0]

    patched = client.patch(
        f"/api/cook-sessions/{session['id']}",
        json={"ingredients": [{"id": first_line["id"], "amount_g": 400}]},
    )

    assert patched.status_code == 200, patched.text
    body = patched.json()
    assert body["ingredients"][0]["amount_g"] == 400.0
    # The original amount is still reported for the strikethrough display.
    assert body["ingredients"][0]["original_amount_g"] == 300.0
    assert body["raw_total_weight_g"] == 600.0

    # The base recipe is unchanged: still 300 g and the original macros.
    reloaded = client.get(f"/api/recipes/{recipe['id']}").json()
    assert reloaded["ingredients"][0]["amount_g"] == 300.0
    assert reloaded["macros"] == recipe["macros"]


def test_completion_derives_the_net_weight_from_the_tare(client: TestClient) -> None:
    """SPEC.md section 6.4: cooked_weight_g = brutto - tare_weight_g."""
    recipe = _recipe(client)
    session = client.post(f"/api/recipes/{recipe['id']}/cook-sessions").json()
    cookware = _cookware(client)
    pot = next(item for item in cookware if item["name"] == "Topf groß")

    finished = client.patch(
        f"/api/cook-sessions/{session['id']}",
        json={
            "cookware_profile_id": pot["id"],
            "gross_weight_g": 1700,
            "status": "completed",
        },
    )

    assert finished.status_code == 200, finished.text
    body = finished.json()
    assert body["cooked_weight_g"] == pytest.approx(1700 - pot["tare_weight_g"]) == 500.0
    assert body["status"] == "completed"
    assert body["finished_at"] is not None

    # SPEC.md section 6.4: per-100-g values use the raw totals and net weight.
    raw_kcal = body["macros"]["total"]["kcal"]
    assert body["cooked_macros_per_100g"]["kcal"] == pytest.approx(round(raw_kcal / 500 * 100))
    assert body["ingredients"][0]["contribution_per_100g"]["protein"] == pytest.approx(23.1)
    # The per-serving values still come from section 6.1.
    assert body["macros"]["per_serving"]["kcal"] == pytest.approx(raw_kcal / 2)


def test_cooked_per_100g_reflects_water_loss(client: TestClient) -> None:
    """A lighter finished dish concentrates the values: the phase 3 DoD."""
    recipe = _recipe(client)
    session = client.post(f"/api/recipes/{recipe['id']}/cook-sessions").json()
    pot = next(p for p in _cookware(client) if p["name"] == "Topf groß")
    raw_kcal = session["macros"]["total"]["kcal"]
    # The dish weighs 500 g raw; per 100 g of that raw state it carries:
    raw_per_100g = raw_kcal / session["raw_total_weight_g"] * 100

    finished = client.patch(
        f"/api/cook-sessions/{session['id']}",
        json={
            "cookware_profile_id": pot["id"],
            # The pot tares 1200 g, so 1400 g gross leaves 200 g of finished
            # dish — a strong boil-off that must concentrate the values.
            "gross_weight_g": 1400,
        },
    ).json()

    assert finished["cooked_weight_g"] == 200.0
    assert finished["cooked_macros_per_100g"]["kcal"] == pytest.approx(
        round(raw_kcal / 200 * 100)
    )
    # Losing water raises kcal per 100 g above the raw-dish density.
    assert finished["cooked_macros_per_100g"]["kcal"] > raw_per_100g


def test_finishing_requires_a_positive_net_weight(client: TestClient) -> None:
    """SPEC.md section 8: a non-positive result is a message, not a crash."""
    recipe = _recipe(client)
    session = client.post(f"/api/recipes/{recipe['id']}/cook-sessions").json()
    pot = next(p for p in _cookware(client) if p["name"] == "Topf groß")

    # Gross below the 1200 g tare.
    response = client.patch(
        f"/api/cook-sessions/{session['id']}",
        json={"cookware_profile_id": pot["id"], "gross_weight_g": 1000},
    )

    assert response.status_code == 422
    assert "0 g" in response.json()["detail"]

    # Completing without a weight at all is refused too.
    refused = client.patch(
        f"/api/cook-sessions/{session['id']}", json={"status": "completed"}
    )
    assert refused.status_code == 422


def test_finishing_without_cookware_is_refused(client: TestClient) -> None:
    recipe = _recipe(client)
    session = client.post(f"/api/recipes/{recipe['id']}/cook-sessions").json()

    response = client.patch(
        f"/api/cook-sessions/{session['id']}", json={"gross_weight_g": 1700}
    )

    assert response.status_code == 422


def test_storage_profiles_are_not_accepted_as_cookware(client: TestClient) -> None:
    """SPEC.md section 9.4 step 1: the completion card picks kind=cookware."""
    recipe = _recipe(client)
    session = client.post(f"/api/recipes/{recipe['id']}/cook-sessions").json()
    box = next(p for p in client.get("/api/container-profiles").json() if p["kind"] == "storage")

    response = client.patch(
        f"/api/cook-sessions/{session['id']}",
        json={"cookware_profile_id": box["id"], "gross_weight_g": 1700},
    )

    assert response.status_code == 422


def test_cancelling_a_session_sets_the_status(client: TestClient) -> None:
    recipe = _recipe(client)
    session = client.post(f"/api/recipes/{recipe['id']}/cook-sessions").json()

    response = client.patch(
        f"/api/cook-sessions/{session['id']}", json={"status": "cancelled"}
    )

    assert response.status_code == 200
    assert response.json()["status"] == "cancelled"
    assert response.json()["finished_at"] is not None


def test_recipe_deletion_is_blocked_while_a_session_is_active(client: TestClient) -> None:
    """SPEC.md section 5: active sessions protect their recipe."""
    recipe = _recipe(client)
    session = client.post(f"/api/recipes/{recipe['id']}/cook-sessions").json()

    blocked = client.delete(f"/api/recipes/{recipe['id']}")
    assert blocked.status_code == 409
    assert "aktive" in blocked.json()["detail"]

    # After cancelling, deletion cascades to the session too.
    client.patch(f"/api/cook-sessions/{session['id']}", json={"status": "cancelled"})
    assert client.delete(f"/api/recipes/{recipe['id']}").status_code == 204
    assert client.get(f"/api/cook-sessions/{session['id']}").status_code == 404


def test_unknown_session_and_profile_are_404(client: TestClient) -> None:
    assert client.get("/api/cook-sessions/9999").status_code == 404
    assert client.get("/api/container-profiles/9999").status_code == 404


def test_profiles_listing_is_seeded_and_filterable(client: TestClient) -> None:
    """SPEC.md section 11 seeds four profiles; section 9.4 filters by kind."""
    all_profiles = client.get("/api/container-profiles").json()

    assert {p["name"] for p in all_profiles} >= {
        "Topf groß",
        "Pfanne",
        "Glasbox 1L",
        "Glasbox 500ml",
    }
    assert len(_cookware(client)) == 2
    assert client.get("/api/container-profiles?kind=nope").status_code == 422
