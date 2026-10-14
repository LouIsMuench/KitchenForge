"""Mealprep API tests (SPEC.md sections 5, 6.5, 7 and 9.6).

The phase 4 definition of done: freeze the chili into four containers, get the
correct expiry dates from the weakest ingredient, and consume one of them.
"""

from __future__ import annotations

from datetime import date, timedelta

from fastapi.testclient import TestClient


def _ids(client: TestClient) -> dict[str, int]:
    return {item["name"]: item["id"] for item in client.get("/api/ingredients").json()}


def _storage(client: TestClient) -> list[dict]:
    return client.get("/api/container-profiles?kind=storage").json()


def _chili(client: TestClient) -> dict:
    """A dish with a known weakest link: 500 g mince (1 day fridge, 3 months TK)."""
    ids = _ids(client)
    payload = {
        "title": "Mealprep-Chili",
        "description": None,
        "servings": 4,
        "tags": [],
        "ingredients": [
            {"ingredient_id": ids["Hackfleisch gemischt"], "amount_g": 500},
            {"ingredient_id": ids["Kidneybohnen (Dose)"], "amount_g": 400},
            {"ingredient_id": ids["Passierte Tomaten"], "amount_g": 500},
        ],
        "steps": [],
    }
    response = client.post("/api/recipes", json=payload)
    assert response.status_code == 201, response.text
    return response.json()


def _finished_session(client: TestClient, recipe: dict, net_weight_g: float) -> dict:
    """Start a session for a recipe and finish it with the given net weight."""
    session = client.post(f"/api/recipes/{recipe['id']}/cook-sessions").json()
    pot = next(p for p in client.get("/api/container-profiles?kind=cookware").json())
    finished = client.patch(
        f"/api/cook-sessions/{session['id']}",
        json={
            "cookware_profile_id": pot["id"],
            "gross_weight_g": pot["tare_weight_g"] + net_weight_g,
            "status": "completed",
        },
    )
    assert finished.status_code == 200, finished.text
    return finished.json()


def test_overview_reports_both_expiry_dates(client: TestClient) -> None:
    """SPEC.md section 6.5 + 9.6: fridge and freezer date, weakest link."""
    recipe = _chili(client)

    overview = client.get(f"/api/batches/overview?recipe_id={recipe['id']}")

    assert overview.status_code == 200, overview.text
    body = overview.json()
    today = date.today()
    # Hackfleisch gemischt: 1 day in the fridge, 3 months in the freezer.
    assert body["fridge_expires_at"] == (today + timedelta(days=1)).isoformat()
    assert body["freezer_expires_at"] > today.isoformat()
    assert body["fridge_limiting_ingredient"] == "Hackfleisch gemischt"
    # The ingredient list carries the freezer scores for the 🔴 check.
    scores = {item["name"]: item["freezer_suitability"] for item in body["ingredients"]}
    assert scores["Kidneybohnen (Dose)"] == "green"
    assert body["freezer_blockers"] == []


def test_overview_prefers_the_session_and_prefills_its_weight(client: TestClient) -> None:
    """SPEC.md section 9.6: a session pre-fills the finished weight."""
    recipe = _chili(client)
    session = _finished_session(client, recipe, 1400)

    body = client.get(f"/api/batches/overview?session_id={session['id']}").json()

    assert body["cook_session_id"] == session["id"]
    assert body["cooked_weight_g"] == 1400
    assert body["recipe_title"] == "Mealprep-Chili"


def test_freezing_the_chili_into_four_containers(client: TestClient) -> None:
    """The phase 4 DoD: four containers, each with the correct MHD."""
    recipe = _chili(client)
    session = _finished_session(client, recipe, 1400)
    box = next(p for p in _storage(client) if p["name"] == "Glasbox 1L")

    response = client.post(
        f"/api/cook-sessions/{session['id']}/batches",
        json={
            "batches": [
                {
                    "container_profile_id": box["id"],
                    "fill_weight_g": 350,
                    "storage": "freezer",
                }
                for _ in range(4)
            ]
        },
    )

    assert response.status_code == 201, response.text
    batches = response.json()
    assert len(batches) == 4
    assert all(batch["fill_weight_g"] == 350 for batch in batches)
    assert all(batch["storage"] == "freezer" for batch in batches)
    assert all(batch["consumed"] is False for batch in batches)
    assert all(batch["recipe_title"] == "Mealprep-Chili" for batch in batches)
    assert all(batch["cook_session_id"] == session["id"] for batch in batches)

    # The freezer date comes from the weakest link (min freezer months).
    ingredients = client.get(f"/api/recipes/{recipe['id']}").json()["ingredients"]
    months = min(
        line["ingredient"]["shelf_life_freezer_months"]
        for line in ingredients
        if line["ingredient"]["shelf_life_freezer_months"] is not None
    )
    expected = date.today() + timedelta(days=months * 30)
    # relativedelta months are calendar months; allow the ±3 day difference a
    # 30-day approximation can produce at a month boundary.
    assert abs((date.fromisoformat(batches[0]["expires_at"]) - expected).days) <= 3


def test_a_fridge_batch_keeps_for_one_day_not_three_months(client: TestClient) -> None:
    """SPEC.md section 6.5: the storage selects the shelf-life field."""
    recipe = _chili(client)
    session = _finished_session(client, recipe, 1400)
    box = next(p for p in _storage(client) if p["name"] == "Glasbox 500ml")

    batches = client.post(
        f"/api/cook-sessions/{session['id']}/batches",
        json={
            "batches": [
                {"container_profile_id": box["id"], "fill_weight_g": 700, "storage": "fridge"},
                {"container_profile_id": box["id"], "fill_weight_g": 700, "storage": "freezer"},
            ]
        },
    ).json()

    fridge, freezer = batches
    assert fridge["expires_at"] == (date.today() + timedelta(days=1)).isoformat()
    assert date.fromisoformat(freezer["expires_at"]) > date.fromisoformat(fridge["expires_at"])


def test_saving_a_corrected_split_replaces_the_old_containers(client: TestClient) -> None:
    """Section 7 "Dosen-Aufteilung speichern" replaces the previous split."""
    recipe = _chili(client)
    session = _finished_session(client, recipe, 1400)
    box = next(p for p in _storage(client) if p["name"] == "Glasbox 1L")

    client.post(
        f"/api/cook-sessions/{session['id']}/batches",
        json={
            "batches": [
                {"container_profile_id": box["id"], "fill_weight_g": 1400, "storage": "fridge"}
            ]
        },
    )
    corrected = client.post(
        f"/api/cook-sessions/{session['id']}/batches",
        json={
            "batches": [
                {"container_profile_id": box["id"], "fill_weight_g": 700, "storage": "fridge"},
                {"container_profile_id": box["id"], "fill_weight_g": 700, "storage": "fridge"},
            ]
        },
    )

    assert corrected.status_code == 201
    assert len(corrected.json()) == 2
    inventory = client.get("/api/batches").json()
    assert len(inventory) == 2


def test_an_oversized_split_is_rejected(client: TestClient) -> None:
    """SPEC.md section 6.5: the fill sum may not exceed the cooked weight."""
    recipe = _chili(client)
    session = _finished_session(client, recipe, 1000)
    box = next(p for p in _storage(client) if p["name"] == "Glasbox 1L")

    response = client.post(
        f"/api/cook-sessions/{session['id']}/batches",
        json={
            "batches": [
                {"container_profile_id": box["id"], "fill_weight_g": 600, "storage": "fridge"},
                {"container_profile_id": box["id"], "fill_weight_g": 600, "storage": "fridge"},
            ]
        },
    )

    assert response.status_code == 422
    assert "übersteigt" in response.json()["detail"]
    # Nothing was stored.
    assert client.get("/api/batches").json() == []


def test_cookware_is_not_a_storage_container(client: TestClient) -> None:
    """SPEC.md section 9.6: a split row picks a kind="storage" profile."""
    recipe = _chili(client)
    session = _finished_session(client, recipe, 1400)
    pot = next(p for p in client.get("/api/container-profiles?kind=cookware").json())

    response = client.post(
        f"/api/cook-sessions/{session['id']}/batches",
        json={
            "batches": [
                {"container_profile_id": pot["id"], "fill_weight_g": 100, "storage": "fridge"}
            ]
        },
    )

    assert response.status_code == 422
    assert "storage" in response.json()["detail"]


def test_freezing_a_red_ingredient_needs_a_confirmation(client: TestClient) -> None:
    """SPEC.md section 6.5: 🔴 blocks the freezer save until it is confirmed."""
    ids = _ids(client)
    recipe = client.post(
        "/api/recipes",
        json={
            "title": "Gurken-Salat",
            "description": None,
            "servings": 1,
            "tags": [],
            "ingredients": [{"ingredient_id": ids["Gurke"], "amount_g": 300}],
            "steps": [],
        },
    ).json()
    session = _finished_session(client, recipe, 300)
    box = next(p for p in _storage(client) if p["name"] in {"Glasbox 1L", "Glasbox 500ml"})

    blocked = client.post(
        f"/api/cook-sessions/{session['id']}/batches",
        json={
            "batches": [
                {"container_profile_id": box["id"], "fill_weight_g": 300, "storage": "freezer"}
            ]
        },
    )

    assert blocked.status_code == 409, blocked.text
    assert "Gurke" in blocked.json()["detail"]
    assert "Nicht zum Einfrieren geeignet" in blocked.json()["detail"]
    assert client.get("/api/batches").json() == []

    # After the explicit confirmation the save goes through.
    confirmed = client.post(
        f"/api/cook-sessions/{session['id']}/batches",
        json={
            "batches": [
                {"container_profile_id": box["id"], "fill_weight_g": 300, "storage": "freezer"}
            ],
            "confirmed_freezer_warnings": True,
        },
    )

    assert confirmed.status_code == 201, confirmed.text
    assert len(confirmed.json()) == 1

    # The fridge never triggers the warning.
    client.delete(f"/api/cook-sessions/{session['id']}/batches/{confirmed.json()[0]['id']}")
    fridge = client.post(
        f"/api/cook-sessions/{session['id']}/batches",
        json={
            "batches": [
                {"container_profile_id": box["id"], "fill_weight_g": 300, "storage": "fridge"}
            ]
        },
    )
    assert fridge.status_code == 201, fridge.text


def test_manual_arrangement_without_a_session(client: TestClient) -> None:
    """SPEC.md section 9.6: "oder manuell: Rezept + Gewicht"."""
    recipe = _chili(client)
    box = next(p for p in _storage(client) if p["name"] == "Glasbox 500ml")

    response = client.post(
        "/api/recipe-batches",
        json={
            "recipe_id": recipe["id"],
            "cooked_weight_g": 1200,
            "batches": [
                {"container_profile_id": box["id"], "fill_weight_g": 600, "storage": "fridge"},
                {"container_profile_id": box["id"], "fill_weight_g": 600, "storage": "freezer"},
            ],
        },
    )

    assert response.status_code == 201, response.text
    batches = response.json()
    assert all(batch["cook_session_id"] is None for batch in batches)
    assert all(batch["recipe_id"] == recipe["id"] for batch in batches)
    assert all(batch["recipe_title"] == "Mealprep-Chili" for batch in batches)

    # Without a weight the manual arrangement cannot validate the split.
    missing = client.post(
        "/api/recipe-batches",
        json={
            "recipe_id": recipe["id"],
            "batches": [
                {"container_profile_id": box["id"], "fill_weight_g": 100, "storage": "fridge"}
            ],
        },
    )
    assert missing.status_code == 422


def test_inventory_is_sorted_by_expiry_and_consumed_is_filtered(
    client: TestClient,
) -> None:
    """SPEC.md sections 7 and 9.6: expires_at ascending, unconsumed only."""
    recipe = _chili(client)
    session = _finished_session(client, recipe, 1400)
    box = next(p for p in _storage(client) if p["name"] == "Glasbox 1L")

    client.post(
        f"/api/cook-sessions/{session['id']}/batches",
        json={
            "batches": [
                {"container_profile_id": box["id"], "fill_weight_g": 700, "storage": "freezer"},
                {"container_profile_id": box["id"], "fill_weight_g": 700, "storage": "fridge"},
            ]
        },
    )

    inventory = client.get("/api/batches").json()
    assert [batch["storage"] for batch in inventory] == ["fridge", "freezer"]

    consumed = client.patch(f"/api/batches/{inventory[0]['id']}", json={"consumed": True})
    assert consumed.status_code == 200, consumed.text
    assert consumed.json()["consumed"] is True

    remaining = client.get("/api/batches").json()
    assert [batch["storage"] for batch in remaining] == ["freezer"]
    with_consumed = client.get("/api/batches?include_consumed=true").json()
    assert len(with_consumed) == 2


def test_deleting_a_container_removes_it_from_the_inventory(client: TestClient) -> None:
    """SPEC.md section 9.6: "Löschen (Confirm)"."""
    recipe = _chili(client)
    session = _finished_session(client, recipe, 1400)
    box = next(p for p in _storage(client) if p["name"] == "Glasbox 1L")
    batches = client.post(
        f"/api/cook-sessions/{session['id']}/batches",
        json={
            "batches": [
                {"container_profile_id": box["id"], "fill_weight_g": 1400, "storage": "fridge"}
            ]
        },
    ).json()

    assert client.delete(f"/api/batches/{batches[0]['id']}").status_code == 204
    assert client.get("/api/batches").json() == []


def test_switching_a_container_to_the_freezer_recomputes_the_date(
    client: TestClient,
) -> None:
    """The stored date never drifts from section 6.5 after an edit."""
    recipe = _chili(client)
    session = _finished_session(client, recipe, 1400)
    box = next(p for p in _storage(client) if p["name"] == "Glasbox 1L")
    batch = client.post(
        f"/api/cook-sessions/{session['id']}/batches",
        json={
            "batches": [
                {"container_profile_id": box["id"], "fill_weight_g": 1400, "storage": "fridge"}
            ]
        },
    ).json()[0]
    assert batch["expires_at"] == (date.today() + timedelta(days=1)).isoformat()

    moved = client.patch(f"/api/batches/{batch['id']}", json={"storage": "freezer"})

    assert moved.status_code == 200, moved.text
    assert moved.json()["storage"] == "freezer"
    assert date.fromisoformat(moved.json()["expires_at"]) > date.fromisoformat(
        batch["expires_at"]
    )


def test_unknown_batch_is_404(client: TestClient) -> None:
    assert client.patch("/api/batches/9999", json={"consumed": True}).status_code == 404
    assert client.delete("/api/batches/9999").status_code == 404


def test_batch_requires_a_container_profile(client: TestClient) -> None:
    recipe = _chili(client)
    session = _finished_session(client, recipe, 1400)

    response = client.post(
        f"/api/cook-sessions/{session['id']}/batches",
        json={
            "batches": [
                {"container_profile_id": 999999, "fill_weight_g": 100, "storage": "fridge"}
            ]
        },
    )

    assert response.status_code == 404


def test_invalid_storage_is_rejected(client: TestClient) -> None:
    recipe = _chili(client)
    session = _finished_session(client, recipe, 1400)
    box = next(p for p in _storage(client) if p["name"] == "Glasbox 1L")

    response = client.post(
        f"/api/cook-sessions/{session['id']}/batches",
        json={
            "batches": [
                {"container_profile_id": box["id"], "fill_weight_g": 100, "storage": "balcony"}
            ]
        },
    )

    assert response.status_code == 422


def test_overview_needs_a_source(client: TestClient) -> None:
    assert client.get("/api/batches/overview").status_code == 422
    assert client.get("/api/batches/overview?session_id=9999").status_code == 404
    assert client.get("/api/batches/overview?recipe_id=9999").status_code == 404


def test_overview_lists_an_existing_split(client: TestClient) -> None:
    """Re-opening the Arrange tab must show the already stored containers."""
    recipe = _chili(client)
    session = _finished_session(client, recipe, 1400)
    box = next(p for p in _storage(client) if p["name"] == "Glasbox 1L")
    client.post(
        f"/api/cook-sessions/{session['id']}/batches",
        json={
            "batches": [
                {"container_profile_id": box["id"], "fill_weight_g": 700, "storage": "fridge"},
                {"container_profile_id": box["id"], "fill_weight_g": 700, "storage": "freezer"},
            ]
        },
    )

    body = client.get(f"/api/batches/overview?session_id={session['id']}").json()

    assert len(body["batches"]) == 2
    assert {batch["storage"] for batch in body["batches"]} == {"fridge", "freezer"}


def test_unknown_expiry_stays_unknown(client: TestClient) -> None:
    """SPEC.md section 6.5: no shelf-life value anywhere → "unbekannt"."""
    ids = _ids(client)
    recipe = client.post(
        "/api/recipes",
        json={
            "title": "Salzwasser-Deko",
            "description": None,
            "servings": 1,
            "tags": [],
            "ingredients": [
                {"ingredient_id": ids["Salz"], "amount_g": 5},
                {"ingredient_id": ids["Zucker"], "amount_g": 10},
            ],
            "steps": [],
        },
    ).json()
    session = _finished_session(client, recipe, 500)
    box = next(p for p in _storage(client) if p["name"] == "Glasbox 500ml")

    body = client.get(f"/api/batches/overview?session_id={session['id']}").json()
    assert body["fridge_expires_at"] is None
    assert body["freezer_expires_at"] is None
    assert body["fridge_limiting_ingredient"] is None

    batches = client.post(
        f"/api/cook-sessions/{session['id']}/batches",
        json={
            "batches": [
                {"container_profile_id": box["id"], "fill_weight_g": 500, "storage": "fridge"}
            ]
        },
    ).json()

    assert batches[0]["expires_at"] is None


def test_deleting_a_session_takes_its_stored_containers_with_it(
    client: TestClient,
) -> None:
    """A session delete must not leave containers behind (foreign_keys=ON).

    Regression: `BatchContainer.cook_session_id` has no ON DELETE clause, so the
    container row has to go first or SQLite rejects the session delete with an
    IntegrityError and the endpoint answers 500.
    """
    recipe = _chili(client)
    session = _finished_session(client, recipe, 1400)
    box = next(p for p in _storage(client) if p["name"] == "Glasbox 1L")
    client.post(
        f"/api/cook-sessions/{session['id']}/batches",
        json={
            "batches": [
                {"container_profile_id": box["id"], "fill_weight_g": 700, "storage": "fridge"},
                {"container_profile_id": box["id"], "fill_weight_g": 700, "storage": "freezer"},
            ]
        },
    )

    assert client.delete(f"/api/cook-sessions/{session['id']}").status_code == 204
    assert client.get("/api/batches").json() == []


def test_deleting_a_recipe_takes_its_stored_containers_with_it(
    client: TestClient,
) -> None:
    """Both split flavours (session and manual) block a recipe delete."""

    def _filled(recipe: dict) -> None:
        session = _finished_session(client, recipe, 1400)
        box = next(p for p in _storage(client) if p["name"] == "Glasbox 1L")
        assert (
            client.post(
                f"/api/cook-sessions/{session['id']}/batches",
                json={
                    "batches": [
                        {
                            "container_profile_id": box["id"],
                            "fill_weight_g": 1400,
                            "storage": "fridge",
                        }
                    ]
                },
            ).status_code
            == 201
        )

    box = next(p for p in _storage(client) if p["name"] == "Glasbox 500ml")

    # 1) Containers from a finished session.
    with_session = _chili(client)
    _filled(with_session)
    assert client.delete(f"/api/recipes/{with_session['id']}").status_code == 204
    assert client.get("/api/batches").json() == []

    # 2) Containers from the section 9.6 manual arrangement (recipe_id only).
    manual = _chili(client)
    assert (
        client.post(
            "/api/recipe-batches",
            json={
                "recipe_id": manual["id"],
                "cooked_weight_g": 1200,
                "batches": [
                    {
                        "container_profile_id": box["id"],
                        "fill_weight_g": 600,
                        "storage": "freezer",
                    }
                ],
            },
        ).status_code
        == 201
    )
    assert client.delete(f"/api/recipes/{manual['id']}").status_code == 204
    assert client.get("/api/batches").json() == []
