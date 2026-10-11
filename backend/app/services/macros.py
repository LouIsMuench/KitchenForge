"""Nutrition maths (SPEC.md section 6.1).

The backend is the authority on macro values whenever a recipe is saved; the
frontend recalculates live for the editor's sticky bar but never invents a
different formula.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass

from app.models import Ingredient

# SPEC.md section 4: kcal rounded to whole numbers, P/C/F to 0.1 g.
KCAL_DECIMALS = 0
MACRO_DECIMALS = 1


@dataclass(frozen=True)
class MacroTotals:
    """Absolute nutrition values of a whole dish."""

    kcal: float
    protein: float
    carbs: float
    fat: float

    def per_serving(self, servings: int) -> MacroTotals:
        """SPEC.md section 4: one portion is the total divided by servings.

        `servings >= 1` is enforced by the request schema, so this cannot
        divide by zero (SPEC.md section 8).
        """
        return MacroTotals(
            kcal=self.kcal / servings,
            protein=self.protein / servings,
            carbs=self.carbs / servings,
            fat=self.fat / servings,
        )

    def scaled(self, factor: float) -> MacroTotals:
        """Return the totals multiplied by a scaling factor."""
        return MacroTotals(
            kcal=self.kcal * factor,
            protein=self.protein * factor,
            carbs=self.carbs * factor,
            fat=self.fat * factor,
        )


ZERO = MacroTotals(kcal=0.0, protein=0.0, carbs=0.0, fat=0.0)


def contribution(amount_g: float, ingredient: Ingredient) -> MacroTotals:
    """SPEC.md section 6.1: amount_g / 100 * macro_per_100g for one line."""
    factor = amount_g / 100.0
    return MacroTotals(
        kcal=ingredient.kcal_per_100g * factor,
        protein=ingredient.protein_per_100g * factor,
        carbs=ingredient.carbs_per_100g * factor,
        fat=ingredient.fat_per_100g * factor,
    )


def total(lines: Iterable[tuple[float, Ingredient]]) -> MacroTotals:
    """Sum the contributions of all recipe lines (SPEC.md section 6.1)."""
    result = ZERO
    for amount_g, ingredient in lines:
        line = contribution(amount_g, ingredient)
        result = MacroTotals(
            kcal=result.kcal + line.kcal,
            protein=result.protein + line.protein,
            carbs=result.carbs + line.carbs,
            fat=result.fat + line.fat,
        )
    return result


def display(totals: MacroTotals) -> dict[str, float | int]:
    """Return totals rounded as specified in SPEC.md section 4."""
    return {
        "kcal": round(totals.kcal, KCAL_DECIMALS),
        "protein": round(totals.protein, MACRO_DECIMALS),
        "carbs": round(totals.carbs, MACRO_DECIMALS),
        "fat": round(totals.fat, MACRO_DECIMALS),
    }
