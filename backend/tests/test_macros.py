"""Unit tests for the section 6.1 macro maths (SPEC.md section 6.1)."""

from __future__ import annotations

import pytest

from app.models import Ingredient
from app.services import macros


def _ingredient(
    name: str,
    kcal: float,
    protein: float,
    carbs: float,
    fat: float,
    *,
    is_carb_base: bool = False,
) -> Ingredient:
    return Ingredient(
        name=name,
        kcal_per_100g=kcal,
        protein_per_100g=protein,
        carbs_per_100g=carbs,
        fat_per_100g=fat,
        is_carb_base=is_carb_base,
    )


def test_single_line_uses_the_amount_over_100_formula() -> None:
    """SPEC.md section 6.1: amount_g / 100 * value_per_100g."""
    chicken = _ingredient("Hähnchen", 106, 23.1, 0.0, 1.3)
    line = macros.contribution(200.0, chicken)

    assert line.kcal == 212.0
    assert line.protein == 46.2
    assert line.carbs == 0.0
    assert line.fat == 2.6


def test_total_sums_every_line() -> None:
    chicken = _ingredient("Hähnchen", 106, 23.1, 0.0, 1.3)
    rice = _ingredient("Reis", 349, 7.5, 76.5, 0.9, is_carb_base=True)

    totals = macros.total([(300.0, chicken), (150.0, rice)])

    assert totals.kcal == pytest.approx(318 + 523.5)
    assert totals.protein == pytest.approx(69.3 + 11.25)
    assert totals.carbs == pytest.approx(114.75)
    assert totals.fat == pytest.approx(3.9 + 1.35)


def test_per_serving_divides_by_servings() -> None:
    chicken = _ingredient("Hähnchen", 106, 23.1, 0.0, 1.3)
    totals = macros.total([(300.0, chicken)])

    per_serving = totals.per_serving(3)

    assert per_serving.kcal == pytest.approx(106.0)
    assert per_serving.protein == pytest.approx(23.1)


def test_display_rounds_kcal_to_integer_and_macros_to_one_decimal() -> None:
    """SPEC.md section 4: kcal whole numbers, P/C/F 0.1 g."""
    chicken = _ingredient("Hähnchen", 106.4, 23.14, 1.25, 1.34)
    totals = macros.total([(33.0, chicken)])

    shown = macros.display(totals)

    assert shown["kcal"] == round(106.4 * 0.33) == 35
    assert shown["protein"] == 7.6  # 23.14 * 0.33 = 7.6362 -> 7.6
    assert shown["fat"] == 0.4  # 1.34 * 0.33 = 0.4422 -> 0.4


def test_empty_recipe_totals_are_zero() -> None:
    totals = macros.total([])

    assert macros.display(totals) == {"kcal": 0, "protein": 0.0, "carbs": 0.0, "fat": 0.0}


def test_scaling_multiplies_all_values() -> None:
    chicken = _ingredient("Hähnchen", 106, 23.1, 0.0, 1.3)
    totals = macros.total([(100.0, chicken)])

    scaled = totals.scaled(2.5)

    assert scaled.kcal == 265.0
    assert scaled.protein == 57.75
