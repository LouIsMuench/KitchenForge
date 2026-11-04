"""API tests for recipes, tags and the image pipeline (SPEC.md sections 5-7)."""

from __future__ import annotations

import io

from fastapi.testclient import TestClient
from PIL import Image

from app.services import images


def _ingredient_ids(client: TestClient) -> dict[str, int]:
    return {item["name"]: item["id"] for item in client.get("/api/ingredients").json()}


def _make_recipe(client: TestClient, **overrides: object) -> dict:
    ids = _ingredient_ids(client)
    payload = {
        "title": "Testrezept",
        "description": "Nur für Tests",
        "servings": 2,
        "tags": ["Test", "Schnell"],
        "ingredients": [
            {"ingredient_id": ids["Hähnchenbrust, roh"], "amount_g": 200},
            {"ingredient_id": ids["Reis (roh)"], "amount_g": 100},
        ],
        "steps": [{"text": "Alles kochen.", "duration_seconds": 600}],
    }
    payload.update(overrides)
    response = client.post("/api/recipes", json=payload)
    assert response.status_code == 201, response.text
    return response.json()


def test_seed_creates_the_three_example_recipes(client: TestClient) -> None:
    """SPEC.md section 11 names the three example recipes."""
    titles = {item["title"] for item in client.get("/api/recipes").json()}

    assert {"Hähnchen-Reis-Bowl", "Overnight Oats mit Magerquark",
            "Chili con Carne"} <= titles


def test_seeded_recipes_have_taxonomy_and_steps(client: TestClient) -> None:
    """SPEC.md section 6.2 runs on the seed data too; steps carry timer texts."""
    recipes = {item["title"]: item for item in client.get("/api/recipes").json()}
    bowl_id = recipes["Hähnchen-Reis-Bowl"]["id"]

    detail = client.get(f"/api/recipes/{bowl_id}").json()

    assert detail["auto_protein_source"] == "Hähnchenbrust, roh"
    assert detail["auto_carb_base"] == "Reis (roh)"
    assert len(detail["steps"]) == 5
    assert all(step["position"] == index for index, step in enumerate(detail["steps"]))
    # Phase 2's regex needs recognisable time expressions in the text.
    assert any("Minuten" in step["text"] for step in detail["steps"])


def test_macros_are_computed_by_the_backend(client: TestClient) -> None:
    """SPEC.md section 6.1: the backend is the authority on saved values."""
    import pytest

    detail = _make_recipe(client)

    # 200 g Hähnchen (106 kcal, 23.1 P) + 100 g Reis (349 kcal, 7.5 P, 76.5 C).
    assert detail["macros"]["total"]["kcal"] == pytest.approx(200 * 1.06 + 349)
    assert detail["macros"]["total"]["protein"] == pytest.approx(46.2 + 7.5)
    assert detail["macros"]["total"]["carbs"] == pytest.approx(76.5)
    assert detail["macros"]["per_serving"]["kcal"] == round((212 + 349) / 2)
    assert detail["ingredients"][0]["contribution"]["protein"] == pytest.approx(46.2)


def test_taxonomy_is_stored_on_save(client: TestClient) -> None:
    detail = _make_recipe(client)

    assert detail["auto_protein_source"] == "Hähnchenbrust, roh"
    assert detail["auto_carb_base"] == "Reis (roh)"


def test_taxonomy_is_none_below_threshold(client: TestClient) -> None:
    """SPEC.md section 6.2: under 20 g protein and 15 g carbs -> no badge."""
    ids = _ingredient_ids(client)
    response = client.post(
        "/api/recipes",
        json={
            "title": "Kleine Beilage",
            "servings": 1,
            "tags": [],
            "ingredients": [
                {"ingredient_id": ids["Zwiebel"], "amount_g": 50},
            ],
            "steps": [],
        },
    )

    assert response.status_code == 201
    assert response.json()["auto_protein_source"] is None
    assert response.json()["auto_carb_base"] is None


def test_recipe_without_ingredients_is_rejected(client: TestClient) -> None:
    """SPEC.md section 8: saving without a title or without ingredients is blocked."""
    assert client.post(
        "/api/recipes",
        json={"title": "Leer", "servings": 1, "ingredients": [], "steps": []},
    ).status_code == 422

    ids = _ingredient_ids(client)
    assert client.post(
        "/api/recipes",
        json={
            "title": "   ",
            "servings": 1,
            "ingredients": [{"ingredient_id": ids["Zwiebel"], "amount_g": 10}],
            "steps": [],
        },
    ).status_code == 422


def test_servings_must_be_at_least_one(client: TestClient) -> None:
    """SPEC.md section 8: servings = 0 is impossible (no division by zero)."""
    ids = _ingredient_ids(client)
    response = client.post(
        "/api/recipes",
        json={
            "title": "Nullportionen",
            "servings": 0,
            "ingredients": [{"ingredient_id": ids["Zwiebel"], "amount_g": 10}],
            "steps": [],
        },
    )

    assert response.status_code == 422


def test_step_duration_over_24h_is_rejected(client: TestClient) -> None:
    """SPEC.md section 8: timers longer than 24 h are refused."""
    ids = _ingredient_ids(client)
    response = client.post(
        "/api/recipes",
        json={
            "title": "Zu lang",
            "servings": 1,
            "ingredients": [{"ingredient_id": ids["Zwiebel"], "amount_g": 10}],
            "steps": [{"text": "Warten.", "duration_seconds": 25 * 60 * 60}],
        },
    )

    assert response.status_code == 422


def test_unknown_ingredient_id_is_rejected(client: TestClient) -> None:
    response = client.post(
        "/api/recipes",
        json={
            "title": "Geisterzutat",
            "servings": 1,
            "ingredients": [{"ingredient_id": 999_999, "amount_g": 10}],
            "steps": [],
        },
    )

    assert response.status_code == 422


def test_update_replaces_lines_steps_and_tags(client: TestClient) -> None:
    detail = _make_recipe(client)
    ids = _ingredient_ids(client)

    updated = client.put(
        f"/api/recipes/{detail['id']}",
        json={
            "title": "Testrezept neu",
            "description": "geändert",
            "servings": 4,
            "tags": ["Neu"],
            "ingredients": [
                {"ingredient_id": ids["Lachs, roh"], "amount_g": 250},
            ],
            "steps": [{"text": "Neu.", "duration_seconds": None}],
        },
    )

    assert updated.status_code == 200
    body = updated.json()
    assert body["title"] == "Testrezept neu"
    assert body["servings"] == 4
    assert [tag["name"] for tag in body["tags"]] == ["Neu"]
    assert len(body["ingredients"]) == 1
    assert body["ingredients"][0]["ingredient"]["name"] == "Lachs, roh"
    assert len(body["steps"]) == 1
    assert body["auto_protein_source"] == "Lachs, roh"
    # Lachs has no carbs, no carb base in the new line.
    assert body["auto_carb_base"] is None
    # Position is recomputed from the request order.
    assert body["ingredients"][0]["position"] == 0


def test_delete_cascades_to_lines_steps_and_tags(client: TestClient) -> None:
    detail = _make_recipe(client)

    assert client.delete(f"/api/recipes/{detail['id']}").status_code == 204
    assert client.get(f"/api/recipes/{detail['id']}").status_code == 404

    from sqlmodel import Session, select

    from app.db import engine
    from app.models import RecipeIngredient, RecipeStep, RecipeTag

    with Session(engine) as session:
        for model in (RecipeIngredient, RecipeStep, RecipeTag):
            remaining = session.exec(
                select(model).where(model.recipe_id == detail["id"])  # type: ignore[attr-defined]
            ).all()
            assert remaining == []


def test_recipe_list_supports_search_tag_filter_and_sort(client: TestClient) -> None:
    _make_recipe(client, title="Zebra-Auflauf", tags=["Filterbar"])

    assert [r["title"] for r in client.get("/api/recipes", params={"q": "zebra"}).json()] == [
        "Zebra-Auflauf"
    ]
    tagged = client.get("/api/recipes", params={"tag": "Filterbar"}).json()
    assert [r["title"] for r in tagged] == ["Zebra-Auflauf"]

    by_name = client.get("/api/recipes", params={"sort": "name"}).json()
    titles = [r["title"] for r in by_name]
    assert titles == sorted(titles, key=str.casefold)

    by_kcal = client.get("/api/recipes", params={"sort": "kcal"}).json()
    kcal = [r["macros"]["per_serving"]["kcal"] for r in by_kcal]
    assert kcal == sorted(kcal)

    assert client.get("/api/recipes", params={"sort": "quatsch"}).status_code == 422


def test_tag_creation_is_case_insensitive_and_trimmed(client: TestClient) -> None:
    """SPEC.md section 8: tag names are trimmed and compared case-insensitively."""
    first = client.post("/api/tags", json={"name": "Schnell"})
    second = client.post("/api/tags", json={"name": " schnell "})

    assert first.status_code == 201
    assert second.status_code == 201
    assert first.json()["id"] == second.json()["id"]

    names = [tag["name"] for tag in client.get("/api/tags").json()]
    assert names.count("Schnell") == 1


# --------------------------------------------------------------------------- #
# Image pipeline (SPEC.md section 2 + DoD "< 300 KB")
# --------------------------------------------------------------------------- #


def _png_bytes(width: int, height: int) -> bytes:
    buffer = io.BytesIO()
    # A gradient-ish pattern keeps the encoder honest about the size.
    image = Image.new("RGB", (width, height))
    pixels = image.load()
    assert pixels is not None
    for y in range(height):
        for x in range(width):
            pixels[x, y] = ((x * 7) % 256, (y * 5) % 256, ((x + y) * 3) % 256)
    image.save(buffer, format="PNG")
    return buffer.getvalue()


def test_webp_conversion_downsizes_and_compresses() -> None:
    """SPEC.md section 2/DoD: max width 1200 px, quality 80, result < 300 KB."""
    converted = images.to_webp(_png_bytes(2400, 1600))

    assert converted[:4] == b"RIFF" and converted[8:12] == b"WEBP"
    with Image.open(io.BytesIO(converted)) as image:
        assert image.format == "WEBP"
        assert image.width == 1200
        assert image.height == 800
        assert not image.getexif()

    assert len(converted) < 300 * 1024


def test_small_image_is_not_upscaled() -> None:
    converted = images.to_webp(_png_bytes(320, 200))

    with Image.open(io.BytesIO(converted)) as image:
        assert (image.width, image.height) == (320, 200)


def test_non_image_upload_is_rejected() -> None:
    import pytest

    with pytest.raises(images.ImagePipelineError):
        images.to_webp(b"das ist kein bild")


def test_upload_endpoint_stores_webp_and_returns_url(client: TestClient) -> None:
    detail = _make_recipe(client)

    response = client.post(
        f"/api/recipes/{detail['id']}/image",
        files={"file": ("photo.png", _png_bytes(2000, 1500), "image/png")},
    )

    assert response.status_code == 200, response.text
    body = response.json()
    assert body["image_url"].startswith("/images/")
    assert body["image_url"].endswith(".webp")
    assert body["bytes"] < 300 * 1024

    # The stored file really is WebP and the recipe now points at it.
    from pathlib import Path

    stored = Path(body["image_path"])
    assert stored.is_file()
    assert stored.suffix == ".webp"
    assert stored.stat().st_size < 300 * 1024
    assert client.get(f"/api/recipes/{detail['id']}").json()["image_path"] == str(stored)

    # Cleanup so the test data directory does not accumulate images.
    stored.unlink(missing_ok=True)


def test_oversized_upload_is_rejected(client: TestClient) -> None:
    """SPEC.md section 8: max 10 MB."""
    detail = _make_recipe(client)
    too_big = b"\x89PNG\r\n\x1a\n" + b"0" * (images.MAX_UPLOAD_BYTES + 1)

    response = client.post(
        f"/api/recipes/{detail['id']}/image",
        files={"file": ("big.png", too_big, "image/png")},
    )

    assert response.status_code == 422


def test_wrong_file_type_is_rejected_with_422(client: TestClient) -> None:
    """SPEC.md section 8: jpeg/png/webp only."""
    detail = _make_recipe(client)

    response = client.post(
        f"/api/recipes/{detail['id']}/image",
        files={"file": ("notes.txt", b"nur text", "text/plain")},
    )

    assert response.status_code == 422
    assert "Bild" in response.json()["detail"] or "Datei" in response.json()["detail"]


def test_image_can_be_removed(client: TestClient) -> None:
    detail = _make_recipe(client)
    uploaded = client.post(
        f"/api/recipes/{detail['id']}/image",
        files={"file": ("photo.png", _png_bytes(400, 300), "image/png")},
    ).json()

    from pathlib import Path

    removed = client.delete(f"/api/recipes/{detail['id']}/image")

    assert removed.status_code == 200
    assert removed.json()["image_path"] is None
    assert removed.json()["image_url"] is None
    assert not Path(uploaded["image_path"]).exists()


def test_image_endpoints_404_for_unknown_recipe(client: TestClient) -> None:
    assert client.post(
        "/api/recipes/424242/image",
        files={"file": ("photo.png", _png_bytes(10, 10), "image/png")},
    ).status_code == 404


def test_recipes_are_listed_newest_first_by_default(client: TestClient) -> None:
    _make_recipe(client, title="Aaa zuerst angelegt")
    _make_recipe(client, title="Zzz danach angelegt")

    titles = [r["title"] for r in client.get("/api/recipes").json()]

    assert titles.index("Zzz danach angelegt") < titles.index("Aaa zuerst angelegt")


def test_image_paths_resolve_only_inside_the_images_dir() -> None:
    name = "0123456789abcdef0123456789abcdef.webp"

    assert images.resolve(f"/app/data/images/{name}") == images.IMAGES_DIR / name
    assert images.resolve(f"C:\old\images\{name}") == images.IMAGES_DIR / name
    assert images.resolve("/app/data/kitchenforge.db") is None
    assert images.resolve("../../etc/passwd") is None
    assert images.resolve(f"/app/data/images/{name}/..") is None
    assert images.public_url("/app/data/kitchenforge.db") is None
