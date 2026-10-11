"""Shelf-life maths (SPEC.md section 6.5, "schwächstes Glied").

Pure unit tests over `services/shelf_life.py`: no database, no HTTP, so the
thresholds and the calendar-month arithmetic are pinned down on their own.
"""

from __future__ import annotations

from datetime import date, datetime

from app.models import STORAGE_FREEZER, STORAGE_FRIDGE, Ingredient
from app.services import shelf_life


def _ingredient(
    name: str,
    *,
    fridge: int | None = None,
    freezer: int | None = None,
    suitability: str | None = None,
) -> Ingredient:
    """An ingredient with only the shelf-life fields under test."""
    return Ingredient(
        name=name,
        kcal_per_100g=100.0,
        protein_per_100g=1.0,
        carbs_per_100g=1.0,
        fat_per_100g=1.0,
        shelf_life_fridge_days=fridge,
        shelf_life_freezer_months=freezer,
        freezer_suitability=suitability,
    )


PRODUCED = datetime(2025, 1, 15, 12, 30)


def test_fridge_expiry_uses_the_weakest_ingredient() -> None:
    """SPEC.md section 6.5: expires_at = produced_at + min(shelf_life_fridge_days)."""
    ingredients = [
        _ingredient("Hackfleisch", fridge=1),
        _ingredient("Passierte Tomaten", fridge=5),
        _ingredient("Zwiebel", fridge=30),
    ]

    assert shelf_life.expires_at(PRODUCED, ingredients, STORAGE_FRIDGE) == date(2025, 1, 16)


def test_ingredients_without_a_value_are_ignored() -> None:
    """A missing shelf life must not win the minimum (SPEC.md section 6.5)."""
    ingredients = [
        _ingredient("Salz"),  # no fridge value at all
        _ingredient("Reis", fridge=365),
        _ingredient("Hackfleisch", fridge=1),
    ]

    assert shelf_life.expires_at(PRODUCED, ingredients, STORAGE_FRIDGE) == date(2025, 1, 16)


def test_all_missing_yields_unknown() -> None:
    """SPEC.md section 6.5: with no value anywhere the date stays unknown."""
    ingredients = [_ingredient("Salz"), _ingredient("Wasser")]

    preview = shelf_life.preview(PRODUCED, ingredients, STORAGE_FRIDGE)

    assert preview.expires_at is None
    assert preview.limiting_ingredient is None
    assert preview.limiting_value is None


def test_freezer_expiry_uses_calendar_months() -> None:
    """SPEC.md section 6.5: months via relativedelta, not 30-day steps."""
    ingredients = [_ingredient("Hackfleisch", freezer=3), _ingredient("Butter", freezer=6)]

    assert shelf_life.expires_at(PRODUCED, ingredients, STORAGE_FREEZER) == date(2025, 4, 15)


def test_freezer_expiry_clamps_to_the_shorter_month() -> None:
    """31 January + 1 month is the end of February, not the 3rd of March."""
    ingredients = [_ingredient("Erbsen", freezer=1)]
    produced = datetime(2025, 1, 31, 8, 0)

    assert shelf_life.expires_at(produced, ingredients, STORAGE_FREEZER) == date(2025, 2, 28)


def test_storage_selects_its_own_field() -> None:
    """The fridge never reads the freezer column and vice versa (section 6.5)."""
    ingredients = [_ingredient("Lachs", fridge=1, freezer=6)]

    assert shelf_life.shelf_life_days(ingredients[0], STORAGE_FRIDGE) == 1
    assert shelf_life.shelf_life_days(ingredients[0], STORAGE_FREEZER) == 6
    assert shelf_life.expires_at(PRODUCED, ingredients, STORAGE_FREEZER) == date(2025, 7, 15)


def test_freezer_blockers_list_red_ingredients_with_a_shelf_life() -> None:
    """SPEC.md section 6.5: 🔴 blocks freezing until it is confirmed."""
    ingredients = [
        _ingredient("Gurke", fridge=10, suitability="red"),
        _ingredient("Avocado", fridge=5, suitability="red"),
        _ingredient("Brokkoli", fridge=4, freezer=12, suitability="green"),
        # "red" but with no shelf-life value at all: ignored by the weakest-link
        # rule, so it cannot block a batch either.
        _ingredient("Deko", suitability="red"),
    ]

    assert shelf_life.freezer_blockers(ingredients) == ["Gurke", "Avocado"]


def test_preview_reports_the_limiting_ingredient_per_storage() -> None:
    """The preview explains the date (section 9.6 lists the limiting ingredient)."""
    ingredients = [
        _ingredient("Hähnchen", fridge=2, freezer=9),
        _ingredient("Erbsen", fridge=2, freezer=12),
    ]

    fridge = shelf_life.preview(PRODUCED, ingredients, STORAGE_FRIDGE)
    freezer = shelf_life.preview(PRODUCED, ingredients, STORAGE_FREEZER)

    assert fridge.limiting_ingredient == "Hähnchen"
    assert freezer.limiting_ingredient == "Hähnchen"
    assert freezer.expires_at == date(2025, 10, 15)
    # The preview carries the blockers regardless of the chosen storage, because
    # the UI needs them the moment the user toggles to freezer.
    assert shelf_life.freezer_blockers(ingredients) == []


def test_split_must_fit_the_cooked_weight() -> None:
    """SPEC.md section 6.5: the fill sum may not exceed cooked_weight_g."""
    assert shelf_life.fits_within(1400.0, 1500.0)
    assert shelf_life.fits_within(1500.0, 1500.0)
    assert not shelf_life.fits_within(1500.1, 1500.0)
    # Manual arrangement without a session has no cooked weight to exceed.
    assert shelf_life.fits_within(999.0, None)
