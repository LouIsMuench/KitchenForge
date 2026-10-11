"""Mealprep shelf life (SPEC.md section 6.5, "schwächstes Glied").

The expiry date of a filled container follows the *weakest* ingredient of the
dish: the whole batch only keeps as long as its most perishable part.

- Fridge: `produced_at + min(shelf_life_fridge_days)`
- Freezer: `produced_at + min(shelf_life_freezer_months)`, months as
  `dateutil.relativedelta` (a calendar month, not 30 days)

Ingredients without the relevant value are ignored; if none of them has one the
date stays unknown (`None`) instead of being guessed.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date, datetime

from dateutil.relativedelta import relativedelta

from app.models import STORAGE_FREEZER, Ingredient

# SPEC.md section 6.5: the freezer score that blocks a freezer batch.
SUITABILITY_RED = "red"


@dataclass(frozen=True)
class ExpiryPreview:
    """The computed expiry of a dish, plus what the UI needs to explain it.

    `expires_at` is None when no ingredient carries a shelf-life value for the
    chosen storage; section 6.5 renders that as "unbekannt".
    """

    storage: str
    expires_at: date | None
    # The ingredient that limits the shelf life ("schwächstes Glied").
    limiting_ingredient: str | None
    # Days/months of that ingredient, verbatim from the source column.
    limiting_value: int | None
    # Ingredients whose freezer score is "red" and that carry at least one
    # shelf-life value — i.e. the ones that actually matter for this dish.
    freezer_blockers: list[str]


def shelf_life_days(
    ingredient: Ingredient, storage: str
) -> int | None:
    """Return the ingredient's shelf life in its native unit, or None.

    The unit is days for the fridge and months for the freezer; the caller knows
    which one it asked for (SPEC.md section 6.5).
    """
    if storage == STORAGE_FREEZER:
        return ingredient.shelf_life_freezer_months
    return ingredient.shelf_life_fridge_days


def limiting_ingredient(
    ingredients: Iterable[Ingredient], storage: str
) -> tuple[Ingredient | None, int | None]:
    """Return the ingredient with the shortest shelf life and its value.

    Ingredients without a value are ignored (SPEC.md section 6.5). Ties keep the
    first one seen, so the result is deterministic for a given input order.
    """
    weakest: Ingredient | None = None
    weakest_value: int | None = None
    for ingredient in ingredients:
        value = shelf_life_days(ingredient, storage)
        if value is None:
            continue
        if weakest_value is None or value < weakest_value:
            weakest = ingredient
            weakest_value = value
    return weakest, weakest_value


def expires_at(produced_at: datetime, ingredients: Iterable[Ingredient], storage: str) -> date | None:
    """Compute the batch's expiry date after the weakest link (SPEC.md 6.5)."""
    _, value = limiting_ingredient(ingredients, storage)
    if value is None:
        return None
    produced_date = produced_at.date()
    if storage == STORAGE_FREEZER:
        # SPEC.md section 6.5: months as dateutil.relativedelta, so 1 month from
        # 31 January is 28/29 February and not "31 February + 1".
        return produced_date + relativedelta(months=value)
    return produced_date + relativedelta(days=value)


def freezer_blockers(ingredients: Iterable[Ingredient]) -> list[str]:
    """Names of ingredients that must not be frozen (SPEC.md section 6.5).

    Only ingredients that carry at least one shelf-life value are considered:
    section 6.5's warning exists to protect a batch that *would* be stored, so an
    ingredient with no shelf-life information at all — ignored by the weakest-link
    calculation — cannot be evaluated either.
    """
    return [
        ingredient.name
        for ingredient in ingredients
        if ingredient.freezer_suitability == SUITABILITY_RED
        and (
            ingredient.shelf_life_fridge_days is not None
            or ingredient.shelf_life_freezer_months is not None
        )
    ]


def preview(
    produced_at: datetime,
    ingredients: Iterable[Ingredient],
    storage: str,
) -> ExpiryPreview:
    """Build the MHD preview of section 9.6 ("MHD-Vorschau", weakest link).

    Both dates of the preview are produced from the same ingredient list; the
    caller passes the list once and gets the chosen storage's result back.
    """
    materialised = list(ingredients)
    weakest, value = limiting_ingredient(materialised, storage)
    return ExpiryPreview(
        storage=storage,
        expires_at=expires_at(produced_at, materialised, storage),
        limiting_ingredient=weakest.name if weakest is not None else None,
        limiting_value=value,
        freezer_blockers=freezer_blockers(materialised),
    )


def fits_within(total_fill_g: float, cooked_weight_g: float | None) -> bool:
    """SPEC.md section 6.5: the split sum must not exceed the cooked weight.

    With no cooked weight (manual arrangement, section 9.6) there is nothing to
    exceed; the UI asks for the weight in that case anyway.
    """
    if cooked_weight_g is None:
        return True
    return total_fill_g <= cooked_weight_g
