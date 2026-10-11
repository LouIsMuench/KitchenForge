"""Pantry coverage maths (SPEC.md section 6.6).

Pure unit tests over `services/coverage.py`: staples and optional lines never
block, the thresholds are exactly the ones section 6.6 names, and a recipe whose
relevant list is empty cannot divide by zero.
"""

from __future__ import annotations

from datetime import date

from app.models import Ingredient
from app.services import coverage


def _ingredient(
    name: str,
    *,
    id: int | None = None,
    staple: bool = False,
    carb: bool = False,
) -> Ingredient:
    return Ingredient(
        id=id,
        name=name,
        kcal_per_100g=100.0,
        protein_per_100g=10.0,
        carbs_per_100g=10.0,
        fat_per_100g=5.0,
        is_staple=staple,
        is_carb_base=carb,
    )


CHICKEN = _ingredient("Hähnchenbrust, roh", id=1)
RICE = _ingredient("Reis (roh)", id=2, carb=True)
BROCCOLI = _ingredient("Brokkoli", id=3)
SALT = _ingredient("Salz", id=4, staple=True)
OIL = _ingredient("Olivenöl", id=5, staple=True)


def test_a_full_pantry_is_green() -> None:
    """SPEC.md section 6.6: 100 % coverage is 🟢 "Sofort kochbar"."""
    result = coverage.coverage_for([CHICKEN, RICE, BROCCOLI], {1, 2, 3})

    assert result.percent == 100.0
    assert result.level == coverage.LEVEL_GREEN
    assert result.matched == 3
    assert result.total_relevant == 3
    assert result.missing == ()


def test_missing_one_or_two_is_yellow() -> None:
    """SPEC.md section 6.6: 🟡 covers 1–2 missing ingredients."""
    one = coverage.coverage_for([CHICKEN, RICE, BROCCOLI], {1, 2})
    two = coverage.coverage_for([CHICKEN, RICE, BROCCOLI], {1})

    assert one.missing_names == ["Brokkoli"]
    assert one.level == coverage.LEVEL_YELLOW
    assert two.level == coverage.LEVEL_YELLOW
    assert round(two.percent, 1) == 33.3


def test_three_missing_falls_back_to_the_percentage_category() -> None:
    """With more than two missing, only the 60 % threshold decides (6.6)."""
    ingredients = [CHICKEN, RICE, BROCCOLI, _ingredient("Zwiebel", id=6)]
    # 3 of 5 relevant ingredients are stocked -> 60 % -> ⚪ "Inspiration".
    five = ingredients + [_ingredient("Paprika, rot", id=7)]
    result = coverage.coverage_for(five, {1, 2, 3})

    assert len(result.missing) == 2
    assert result.level == coverage.LEVEL_YELLOW

    # One more missing pushes it under 60 %: hidden.
    below = coverage.coverage_for(
        five + [_ingredient("Lauch", id=8)], {1, 2, 3}
    )
    assert below.percent < coverage.MIN_COVERAGE_PERCENT
    assert below.level == coverage.LEVEL_HIDDEN


def test_sixty_percent_is_white() -> None:
    """SPEC.md section 6.6: ⚪ starts at exactly 60 %.

    Note the order of section 6.6's categories: 🟡 (1–2 missing) is checked
    before the percentage, so this case needs more than two missing ingredients
    to reach ⚪ at all.
    """
    ingredients = [_ingredient(f"Zutat {index}", id=index) for index in range(1, 11)]
    # 6 of 10 = 60 %, four missing.
    result = coverage.coverage_for(ingredients, {1, 2, 3, 4, 5, 6})

    assert result.percent == 60.0
    assert len(result.missing) == 4
    assert result.level == coverage.LEVEL_WHITE


def test_staples_never_block_and_never_count() -> None:
    """SPEC.md section 6.6: staples are removed from the denominator."""
    result = coverage.coverage_for([CHICKEN, SALT, OIL], {1})

    assert result.total_relevant == 1
    assert result.percent == 100.0
    assert result.level == coverage.LEVEL_GREEN


def test_optional_lines_never_block() -> None:
    """SPEC.md section 6.6: optional ingredients are removed as well."""
    # Broccoli is flagged optional on this recipe line (RecipeIngredient), so
    # the caller passes its id in.
    result = coverage.coverage_for(
        [CHICKEN, RICE, BROCCOLI], {1, 2}, optional_ids={3}
    )

    assert result.total_relevant == 2
    assert result.level == coverage.LEVEL_GREEN


def test_a_recipe_of_staples_only_is_cookable() -> None:
    """0/0 must not divide by zero — such a recipe is trivially cookable."""
    result = coverage.coverage_for([SALT, OIL], set())

    assert result.total_relevant == 0
    assert result.percent == 100.0
    assert result.level == coverage.LEVEL_GREEN


def test_priority_ingredient_is_the_soonest_expiring_one() -> None:
    """SPEC.md section 6.6: the badge names what should be used up."""
    expiry = {1: date(2026, 3, 1), 2: date(2026, 2, 1)}

    name = coverage.priority_ingredient([CHICKEN, RICE], {1, 2}, expiry)

    assert name == "Reis (roh)"


def test_priority_ignores_undated_and_unstocked_ingredients() -> None:
    """Only stock that is actually there and dated can drive the sorting."""
    expiry = {2: date(2026, 2, 1)}

    assert coverage.priority_ingredient([CHICKEN, RICE], {2}, expiry) == "Reis (roh)"
    # Rice is not in the pantry, so nothing is prioritised.
    assert coverage.priority_ingredient([CHICKEN, RICE], {1}, expiry) is None
    # Dated but with an empty date: equally useless.
    assert (
        coverage.priority_ingredient([CHICKEN, RICE], {1, 2}, {1: None, 2: None})
        is None
    )


def test_sort_key_puts_coverage_first_then_the_soonest_expiry() -> None:
    """SPEC.md section 6.6: coverage descending, then the earliest `expires_at`."""
    soon = coverage.sort_key(100.0, date(2026, 1, 2), "Bowl")
    later = coverage.sort_key(100.0, date(2026, 2, 2), "Chili")
    undated = coverage.sort_key(100.0, None, "Oats")
    lower = coverage.sort_key(80.0, date(2026, 1, 1), "Suppe")

    assert soon < later < undated
    # A higher coverage always wins, even with a later date.
    assert soon < lower
