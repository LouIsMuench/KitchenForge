"""Automatic protein source and carb base detection (SPEC.md section 6.2).

Both values are recomputed on every save and stored on the recipe.
"""

from __future__ import annotations

from collections.abc import Iterable

from app.models import Ingredient

# SPEC.md section 6.2: thresholds are inclusive (">= 20 g" / ">= 15 g").
PROTEIN_SOURCE_THRESHOLD_G = 20.0
CARB_BASE_THRESHOLD_G = 15.0


def detect_protein_source(lines: Iterable[tuple[float, Ingredient]]) -> str | None:
    """Return the ingredient with the highest absolute protein contribution.

    SPEC.md section 6.2 step 1: only when that contribution is at least 20 g.
    """
    best_name: str | None = None
    best_value = 0.0
    for amount_g, ingredient in lines:
        value = amount_g * ingredient.protein_per_100g / 100.0
        if value > best_value:
            best_name = ingredient.name
            best_value = value
    if best_value >= PROTEIN_SOURCE_THRESHOLD_G:
        return best_name
    return None


def detect_carb_base(lines: Iterable[tuple[float, Ingredient]]) -> str | None:
    """Return the carb base with the highest carb contribution.

    SPEC.md section 6.2 step 2: only ingredients flagged `is_carb_base` are
    considered, and only when the contribution is at least 15 g.
    """
    best_name: str | None = None
    best_value = 0.0
    for amount_g, ingredient in lines:
        if not ingredient.is_carb_base:
            continue
        value = amount_g * ingredient.carbs_per_100g / 100.0
        if value > best_value:
            best_name = ingredient.name
            best_value = value
    if best_value >= CARB_BASE_THRESHOLD_G:
        return best_name
    return None
