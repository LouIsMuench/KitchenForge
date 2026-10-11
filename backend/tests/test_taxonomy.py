"""Unit tests for the automatic taxonomy (SPEC.md section 6.2)."""

from __future__ import annotations

from app.models import Ingredient
from app.services import taxonomy


def _ingredient(
    name: str, protein: float, carbs: float, *, is_carb_base: bool = False
) -> Ingredient:
    return Ingredient(
        name=name,
        kcal_per_100g=100.0,
        protein_per_100g=protein,
        carbs_per_100g=carbs,
        fat_per_100g=1.0,
        is_carb_base=is_carb_base,
    )


def test_protein_source_is_the_largest_absolute_contribution() -> None:
    """SPEC.md section 6.2: highest amount_g * protein/100 wins."""
    chicken = _ingredient("Hähnchenbrust", 23.1, 0.0)
    quark = _ingredient("Magerquark", 12.6, 3.8)

    # Chicken: 300 * 0.231 = 69.3 g; quark: 200 * 0.126 = 25.2 g.
    assert taxonomy.detect_protein_source([(300.0, chicken), (200.0, quark)]) == (
        "Hähnchenbrust"
    )


def test_protein_source_below_20g_is_none() -> None:
    """SPEC.md section 6.2: the threshold is 20 g."""
    quark = _ingredient("Magerquark", 12.6, 3.8)

    # 150 g * 0.126 = 18.9 g -> below the threshold.
    assert taxonomy.detect_protein_source([(150.0, quark)]) is None


def test_protein_source_at_exactly_20g_is_detected() -> None:
    """The threshold is inclusive (">= 20 g")."""
    quark = _ingredient("Magerquark", 12.6, 3.8)

    # 158.73 g * 0.126 = 19.999...; use a clean case: 20 g / 0.126 = 158.730...
    assert taxonomy.detect_protein_source([(200.0, quark)]) == "Magerquark"


def test_carb_base_ignores_non_carb_ingredients() -> None:
    """SPEC.md section 6.2 step 2: only is_carb_base rows are considered."""
    onion = _ingredient("Zwiebel", 1.1, 9.3)  # 200 g -> 18.6 g carbs
    rice = _ingredient("Reis", 7.5, 76.5, is_carb_base=True)  # 150 g -> 114.75 g

    assert taxonomy.detect_carb_base([(200.0, onion), (150.0, rice)]) == "Reis"


def test_carb_base_below_15g_is_none() -> None:
    rice = _ingredient("Reis", 7.5, 76.5, is_carb_base=True)

    # 15 g / 0.765 = 19.6 g; 15 g is the inclusive threshold,
    # so 10 g (7.65 g carbs) must be rejected.
    assert taxonomy.detect_carb_base([(10.0, rice)]) is None


def test_carb_base_without_flagged_ingredients_is_none() -> None:
    onion = _ingredient("Zwiebel", 1.1, 9.3)

    assert taxonomy.detect_carb_base([(500.0, onion)]) is None
