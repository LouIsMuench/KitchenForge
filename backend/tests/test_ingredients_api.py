"""API tests for the ingredient endpoints (SPEC.md section 7, section 5 rules)."""

from __future__ import annotations

from fastapi.testclient import TestClient


def test_seed_provides_at_least_50_ingredients(client: TestClient) -> None:
    """SPEC.md section 11: at least 50 German base ingredients."""
    response = client.get("/api/ingredients")

    assert response.status_code == 200
    names = {item["name"] for item in response.json()}
    assert len(names) >= 50
    # The explicitly required seed rows.
    for required in [
        "Ei (S)",
        "Ei (M)",
        "Ei (L)",
        "Hähnchenbrust, roh",
        "Magerquark",
        "Reis (roh)",
        "Pasta (roh)",
        "Kartoffeln",
        "Haferflocken",
        "Quinoa (roh)",
        "Olivenöl",
        "Weizenmehl Type 405",
        "Salz",
        "Pfeffer, schwarz",
        "Wasser",
        "Zucker",
        "Butter",
        "Zwiebel",
        "Knoblauch",
        "Tomaten",
        "Brokkoli",
        "Linsen (trocken)",
        "Kidneybohnen (Dose)",
        "Hackfleisch gemischt",
        "Lachs, roh",
        "Tofu, natur",
    ]:
        assert required in names, f"Seed-Zutat fehlt: {required}"


def test_seed_marks_staples_and_carb_bases(client: TestClient) -> None:
    """SPEC.md section 11 lists exactly which seeds carry these flags."""
    items = {item["name"]: item for item in client.get("/api/ingredients").json()}

    staples = {name for name, item in items.items() if item["is_staple"]}
    assert {"Salz", "Pfeffer, schwarz", "Wasser", "Olivenöl",
            "Weizenmehl Type 405", "Zucker"} <= staples

    carb_bases = {name for name, item in items.items() if item["is_carb_base"]}
    assert {"Pasta (roh)", "Reis (roh)", "Kartoffeln", "Quinoa (roh)",
            "Haferflocken", "Vollkornbrot", "Couscous (roh)"} <= carb_bases


def test_egg_seeds_have_the_specified_piece_weights(client: TestClient) -> None:
    """SPEC.md section 4: Ei (S) 45 g, Ei (M) 55 g, Ei (L) 65 g."""
    items = {item["name"]: item for item in client.get("/api/ingredients").json()}

    assert items["Ei (S)"]["piece_weight_g"] == 45
    assert items["Ei (M)"]["piece_weight_g"] == 55
    assert items["Ei (L)"]["piece_weight_g"] == 65


def test_seed_is_idempotent(client: TestClient) -> None:
    """SPEC.md section 11: running the seed twice creates no duplicates."""
    from sqlmodel import Session, select

    from app.db import engine
    from app.models import ContainerProfile, Ingredient, Recipe
    from app.seed import run_seed

    before = {
        "ingredients": len(client.get("/api/ingredients").json()),
        "recipes": len(client.get("/api/recipes").json()),
    }
    with Session(engine) as session:
        created = run_seed(session)
        recipe_ids = len(session.exec(select(Recipe)).all())
        ingredient_ids = len(session.exec(select(Ingredient)).all())
        profile_ids = len(session.exec(select(ContainerProfile)).all())

    assert created == {"ingredients": 0, "recipes": 0, "container_profiles": 0}
    assert len(client.get("/api/ingredients").json()) == before["ingredients"]
    assert ingredient_ids == before["ingredients"]
    assert recipe_ids == before["recipes"]
    assert profile_ids == 4


def test_seed_container_profiles_match_the_spec(client: TestClient) -> None:
    """SPEC.md section 11: four fixed tare profiles."""
    from sqlmodel import Session, select

    from app.db import engine
    from app.models import ContainerProfile

    with Session(engine) as session:
        profiles = {
            p.name: (p.tare_weight_g, p.kind)
            for p in session.exec(select(ContainerProfile)).all()
        }

    assert profiles == {
        "Topf groß": (1200.0, "cookware"),
        "Pfanne": (900.0, "cookware"),
        "Glasbox 1L": (450.0, "storage"),
        "Glasbox 500ml": (320.0, "storage"),
    }


def test_search_filters_by_name(client: TestClient) -> None:
    response = client.get("/api/ingredients", params={"q": "quark"})

    assert response.status_code == 200
    names = [item["name"] for item in response.json()]
    assert "Magerquark" in names
    assert all("quark" in name.casefold() for name in names)


def test_create_and_update_ingredient(client: TestClient) -> None:
    created = client.post(
        "/api/ingredients",
        json={
            "name": "Testzutat",
            "kcal_per_100g": 100,
            "protein_per_100g": 10,
            "carbs_per_100g": 5,
            "fat_per_100g": 2,
        },
    )
    assert created.status_code == 201
    body = created.json()
    assert body["source"] == "manual"
    ingredient_id = body["id"]

    patched = client.patch(
        f"/api/ingredients/{ingredient_id}",
        json={"kcal_per_100g": 123.5, "is_carb_base": True},
    )
    assert patched.status_code == 200
    assert patched.json()["kcal_per_100g"] == 123.5
    assert patched.json()["is_carb_base"] is True


def test_duplicate_name_is_rejected_case_insensitively(client: TestClient) -> None:
    """SPEC.md section 8: duplicate detection is case-insensitive and trims."""
    payload = {
        "name": "Doppelzutat",
        "kcal_per_100g": 1,
        "protein_per_100g": 1,
        "carbs_per_100g": 1,
        "fat_per_100g": 1,
    }
    assert client.post("/api/ingredients", json=payload).status_code == 201

    again = client.post("/api/ingredients", json={**payload, "name": "  doppelzutat "})
    assert again.status_code == 409


def test_invalid_freezer_suitability_is_rejected(client: TestClient) -> None:
    response = client.post(
        "/api/ingredients",
        json={
            "name": "Kaputt",
            "kcal_per_100g": 1,
            "protein_per_100g": 1,
            "carbs_per_100g": 1,
            "fat_per_100g": 1,
            "freezer_suitability": "blue",
        },
    )

    assert response.status_code == 422


def test_delete_is_blocked_while_a_recipe_uses_the_ingredient(
    client: TestClient,
) -> None:
    """SPEC.md section 5: block the delete and name the blocking recipes."""
    items = {item["name"]: item for item in client.get("/api/ingredients").json()}
    chicken_id = items["Hähnchenbrust, roh"]["id"]

    response = client.delete(f"/api/ingredients/{chicken_id}")

    assert response.status_code == 409
    detail = response.json()["detail"]
    assert "Hähnchen-Reis-Bowl" in detail

    # Still present afterwards.
    assert client.get(f"/api/ingredients/{chicken_id}").status_code == 200


def test_delete_succeeds_for_an_unused_ingredient(client: TestClient) -> None:
    ingredient_id = client.post(
        "/api/ingredients",
        json={
            "name": "Wegwerfzutat",
            "kcal_per_100g": 1,
            "protein_per_100g": 1,
            "carbs_per_100g": 1,
            "fat_per_100g": 1,
        },
    ).json()["id"]

    assert client.delete(f"/api/ingredients/{ingredient_id}").status_code == 204
    assert client.get(f"/api/ingredients/{ingredient_id}").status_code == 404


def _throwaway_ingredient(client: TestClient) -> int:
    return client.post(
        "/api/ingredients",
        json={
            "name": "Kurzlebige Zutat",
            "kcal_per_100g": 1,
            "protein_per_100g": 1,
            "carbs_per_100g": 1,
            "fat_per_100g": 1,
        },
    ).json()["id"]


def test_delete_removes_the_pantry_entry_instead_of_failing(client: TestClient) -> None:
    ingredient_id = _throwaway_ingredient(client)
    client.post("/api/pantry", json={"ingredient_id": ingredient_id})

    assert client.delete(f"/api/ingredients/{ingredient_id}").status_code == 204
    assert client.get("/api/pantry").json() == []


def test_delete_is_blocked_by_a_cook_session_snapshot(client: TestClient, session) -> None:
    """A finished session keeps its snapshot even after the recipe changed."""
    from app.models import CookSessionIngredient

    ingredient_id = _throwaway_ingredient(client)
    recipe_id = client.get("/api/recipes").json()[0]["id"]
    started = client.post(f"/api/recipes/{recipe_id}/cook-sessions")
    assert started.status_code in (200, 201), started.text
    session.add(
        CookSessionIngredient(
            session_id=started.json()["id"], ingredient_id=ingredient_id, amount_g=100
        )
    )
    session.commit()

    response = client.delete(f"/api/ingredients/{ingredient_id}")

    assert response.status_code == 409
    assert "Kochvorg" in response.json()["detail"]
    assert client.get(f"/api/ingredients/{ingredient_id}").status_code == 200
