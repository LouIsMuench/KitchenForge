"""API tests for the pantry endpoints (SPEC.md sections 6.6, 7, 9.7)."""

from __future__ import annotations

from fastapi.testclient import TestClient

from app.seed import RECIPES


def _ingredient_id(client: TestClient, name: str) -> int:
    response = client.get("/api/ingredients", params={"q": name})
    assert response.status_code == 200
    matches = [item for item in response.json() if item["name"] == name]
    assert matches, f"Zutat {name!r} nicht im Seed gefunden"
    return matches[0]["id"]


def _recipe_id(client: TestClient, title: str) -> int:
    response = client.get("/api/recipes", params={"q": title})
    assert response.status_code == 200
    matches = [item for item in response.json() if item["title"] == title]
    assert matches, f"Rezept {title!r} nicht im Seed gefunden"
    return matches[0]["id"]


def test_pantry_starts_empty(client: TestClient) -> None:
    """A fresh install has nothing in stock (SPEC.md section 9.7)."""
    response = client.get("/api/pantry")

    assert response.status_code == 200
    assert response.json() == []


def test_posting_the_same_ingredient_twice_updates_it(client: TestClient) -> None:
    """SPEC.md section 5 makes `ingredient_id` unique, so POST is an upsert.

    TODO(ANNahme): section 7 lists only GET/POST/DELETE, section 9.7 asks for an
    edit — POST upserts on the unique key. Re-posting must not create a second
    row.
    """
    chicken = _ingredient_id(client, "Hähnchenbrust, roh")

    created = client.post(
        "/api/pantry", json={"ingredient_id": chicken, "quantity_g": 500}
    )
    assert created.status_code == 201
    entry_id = created.json()["id"]
    assert created.json()["quantity_g"] == 500
    assert created.json()["ingredient"]["name"] == "Hähnchenbrust, roh"

    updated = client.post(
        "/api/pantry",
        json={"ingredient_id": chicken, "quantity_g": 250, "expires_at": "2026-06-01"},
    )
    assert updated.status_code == 200
    assert updated.json()["id"] == entry_id
    assert updated.json()["quantity_g"] == 250
    assert updated.json()["expires_at"] == "2026-06-01"

    # Still exactly one row.
    assert len(client.get("/api/pantry").json()) == 1


def test_quantity_and_expiry_are_optional(client: TestClient) -> None:
    """SPEC.md section 9.7: "Menge (optional), MHD (optional)"."""
    salt = _ingredient_id(client, "Salz")

    response = client.post("/api/pantry", json={"ingredient_id": salt})

    assert response.status_code == 201
    assert response.json()["quantity_g"] is None
    assert response.json()["expires_at"] is None


def test_pantry_lists_soonest_expiry_first(client: TestClient) -> None:
    """SPEC.md section 9.7: the urgent stock is what should be eaten first."""
    late = _ingredient_id(client, "Hähnchenbrust, roh")
    early = _ingredient_id(client, "Brokkoli")

    client.post(
        "/api/pantry",
        json={"ingredient_id": late, "expires_at": "2026-12-01"},
    )
    client.post(
        "/api/pantry", json={"ingredient_id": early, "expires_at": "2026-01-05"}
    )

    names = [item["ingredient"]["name"] for item in client.get("/api/pantry").json()]
    assert names == ["Brokkoli", "Hähnchenbrust, roh"]


def test_unknown_ingredient_is_rejected(client: TestClient) -> None:
    """A pantry entry must point at a real ingredient (SPEC.md section 5)."""
    response = client.post("/api/pantry", json={"ingredient_id": 999999})

    assert response.status_code == 404


def test_negative_quantity_is_rejected(client: TestClient) -> None:
    """A negative amount is nonsense; the schema rejects it."""
    chicken = _ingredient_id(client, "Hähnchenbrust, roh")

    response = client.post(
        "/api/pantry", json={"ingredient_id": chicken, "quantity_g": -1}
    )

    assert response.status_code == 422


def test_delete_removes_the_entry(client: TestClient) -> None:
    """Removing stock is allowed and unconditional (SPEC.md section 9.7)."""
    chicken = _ingredient_id(client, "Hähnchenbrust, roh")
    entry_id = client.post("/api/pantry", json={"ingredient_id": chicken}).json()["id"]

    assert client.delete(f"/api/pantry/{entry_id}").status_code == 204
    assert client.get("/api/pantry").json() == []
    assert client.delete(f"/api/pantry/{entry_id}").status_code == 404


def test_match_returns_every_recipe_with_a_level(client: TestClient) -> None:
    """SPEC.md section 6.6: the coverage list ranks all recipes."""
    response = client.get("/api/pantry/match")

    assert response.status_code == 200
    payload = response.json()
    assert len(payload) == len(RECIPES)
    for entry in payload:
        assert entry["level"] in {"green", "yellow", "white", "hidden"}
        assert 0.0 <= entry["coverage_percent"] <= 100.0


def test_coverage_of_a_seeded_recipe_is_correct(client: TestClient) -> None:
    """SPEC.md section 6.6: 🟢 only when every relevant ingredient is in stock.

    The Hähnchen-Reis-Bowl is picked apart here: its staple lines are excluded
    from the denominator, so stocking all its non-staple ingredients must reach
    100 %.
    """
    recipe_id = _recipe_id(client, "Hähnchen-Reis-Bowl")
    detail = client.get(f"/api/recipes/{recipe_id}").json()

    # Stock every non-staple ingredient of the recipe.
    relevant = []
    for line in detail["ingredients"]:
        ingredient = line["ingredient"]
        if ingredient["is_staple"]:
            continue
        relevant.append(ingredient)
        client.post("/api/pantry", json={"ingredient_id": ingredient["id"]})

    entry = next(
        item
        for item in client.get("/api/pantry/match").json()
        if item["recipe_id"] == recipe_id
    )

    assert relevant, "Das Testrezept braucht mindestens eine Nicht-Staple-Zutat"
    assert entry["matched"] == entry["total_relevant"]
    assert entry["coverage_percent"] == 100.0
    assert entry["level"] == "green"
    assert entry["missing"] == []


def test_staples_are_not_required_for_green(client: TestClient) -> None:
    """SPEC.md section 6.6: staples never block, so they never count either."""
    recipe_id = _recipe_id(client, "Hähnchen-Reis-Bowl")
    detail = client.get(f"/api/recipes/{recipe_id}").json()

    staples = [
        line["ingredient"]["id"]
        for line in detail["ingredients"]
        if line["ingredient"]["is_staple"]
    ]
    # Add only staples: coverage must stay at its original value, i.e. the
    # staples change neither the numerator nor the denominator.
    before = next(
        item
        for item in client.get("/api/pantry/match").json()
        if item["recipe_id"] == recipe_id
    )
    for staple_id in staples:
        client.post("/api/pantry", json={"ingredient_id": staple_id})
    after = next(
        item
        for item in client.get("/api/pantry/match").json()
        if item["recipe_id"] == recipe_id
    )

    assert staples, "Der Seed muss Staple-Zutaten enthalten"
    assert after == before


def test_missing_ingredients_are_listed(client: TestClient) -> None:
    """SPEC.md section 6.6: the UI shows "Es fehlen: …"."""
    recipe_id = _recipe_id(client, "Overnight Oats mit Magerquark")
    entry = next(
        item
        for item in client.get("/api/pantry/match").json()
        if item["recipe_id"] == recipe_id
    )

    assert entry["level"] == "hidden"
    assert entry["missing"]
    assert all({"id", "name"} == set(item) for item in entry["missing"])


def test_priority_ingredient_is_the_soonest_expiring_stock(client: TestClient) -> None:
    """SPEC.md section 6.6: the "verbraucht {Zutat}" badge."""
    recipe_id = _recipe_id(client, "Hähnchen-Reis-Bowl")
    detail = client.get(f"/api/recipes/{recipe_id}").json()
    first = detail["ingredients"][0]["ingredient"]

    client.post(
        "/api/pantry",
        json={"ingredient_id": first["id"], "expires_at": "2026-01-01"},
    )

    entry = next(
        item
        for item in client.get("/api/pantry/match").json()
        if item["recipe_id"] == recipe_id
    )

    assert entry["priority_ingredient"] == first["name"]


def test_match_sorts_by_coverage_descending(client: TestClient) -> None:
    """SPEC.md section 6.6: the highest coverage is listed first."""
    percentages = [
        item["coverage_percent"] for item in client.get("/api/pantry/match").json()
    ]

    assert percentages == sorted(percentages, reverse=True)
