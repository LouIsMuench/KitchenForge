"""Pantry coverage matcher (SPEC.md section 6.6, "Was kann ich kochen?").

Answers "how much of this recipe is already in the house" without pretending
staples matter: salt, oil and flour are assumed to be there, and an optional
ingredient must never block a recipe.

- $Z_{relevant} = Z_{Rezept} \\setminus (Z_{Staples} \\cup Z_{optional})$
- $Coverage = \\frac{|Z_{relevant} \\cap Z_{Pantry}|}{|Z_{relevant}|} \\times 100\\%$
- Categories: 🟢 100 % | 🟡 1–2 missing | ⚪ >= 60 % | below that: hidden
- Sorting: coverage descending; within the same category the recipes that use
  the pantry item with the earliest `expires_at` come first

Everything here is pure: it takes ingredients and the set of stocked ingredient
ids, so the thresholds are testable without a database.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from datetime import date

from app.models import Ingredient

# SPEC.md section 6.6: the four categories of the "Was kann ich kochen?" list.
LEVEL_GREEN = "green"  # 100 %
LEVEL_YELLOW = "yellow"  # 1-2 Zutaten fehlen
LEVEL_WHITE = "white"  # >= 60 %
LEVEL_HIDDEN = "hidden"  # < 60 %: ausgeblendet

# SPEC.md section 6.6: below this the recipe is not shown at all, and "yellow"
# covers one or two missing ingredients.
MIN_COVERAGE_PERCENT = 60.0
YELLOW_MISSING_MAX = 2


@dataclass(frozen=True)
class Coverage:
    """The coverage of one recipe, plus what the badge has to say about it."""

    # Ingredients that actually count (staples and optionals removed).
    total_relevant: int
    matched: int
    # The relevant ingredients the pantry is missing ("Es fehlen: …").
    missing: tuple[Ingredient, ...] = field(default_factory=tuple)
    percent: float = 100.0
    level: str = LEVEL_GREEN

    @property
    def missing_names(self) -> list[str]:
        return [ingredient.name for ingredient in self.missing]


def relevant_ingredients(ingredients: Iterable[Ingredient]) -> list[Ingredient]:
    """SPEC.md section 6.6: drop staples and optional lines.

    These never block, so they must also not be counted in the denominator —
    otherwise a recipe with a long spice list could never reach 🟢.
    """
    return [
        ingredient
        for ingredient in ingredients
        if not ingredient.is_staple
    ]


def level_for(percent: float, missing_count: int) -> str:
    """Map a coverage to the traffic light of SPEC.md section 6.6."""
    if percent >= 100.0 and missing_count == 0:
        return LEVEL_GREEN
    if 1 <= missing_count <= YELLOW_MISSING_MAX:
        return LEVEL_YELLOW
    if percent >= MIN_COVERAGE_PERCENT:
        return LEVEL_WHITE
    return LEVEL_HIDDEN


def coverage_for(
    ingredients: Iterable[Ingredient],
    pantry_ids: Iterable[int],
    *,
    optional_ids: Iterable[int] = (),
) -> Coverage:
    """Compute the coverage of one recipe (SPEC.md section 6.6).

    `optional_ids` carries the recipe lines flagged `is_optional`: the flag
    lives on `RecipeIngredient`, not on the ingredient, so the caller passes it
    in rather than this module reading the join table.
    """
    skip = set(optional_ids)
    relevant = [
        ingredient for ingredient in relevant_ingredients(ingredients)
        if ingredient.id not in skip
    ]
    stocked = set(pantry_ids)
    missing = tuple(
        ingredient for ingredient in relevant if ingredient.id not in stocked
    )
    matched = len(relevant) - len(missing)
    # A recipe whose relevant list is empty (only staples, or only optionals)
    # is cookable by definition — 0/0 must not become a division error.
    percent = 100.0 if not relevant else matched / len(relevant) * 100.0
    return Coverage(
        total_relevant=len(relevant),
        matched=matched,
        missing=missing,
        percent=percent,
        level=level_for(percent, len(missing)),
    )


def priority_ingredient(
    ingredients: Iterable[Ingredient],
    pantry_ids: Iterable[int],
    expiry_by_ingredient: Mapping[int, date | None],
) -> str | None:
    """The stocked ingredient of this recipe that expires first (SPEC.md 6.6).

    Section 6.6 sorts by this and shows the badge "verbraucht {Zutat}". Only
    ingredients that are actually in the pantry and carry a date qualify;
    undated stock tells us nothing about what should be eaten first.
    """
    stocked = set(pantry_ids)
    best_name: str | None = None
    best_date: date | None = None
    for ingredient in ingredients:
        if ingredient.id not in stocked:
            continue
        expiry = expiry_by_ingredient.get(ingredient.id or 0)
        if expiry is None:
            continue
        if best_date is None or expiry < best_date:
            best_date = expiry
            best_name = ingredient.name
    return best_name


def priority_date(
    ingredients: Iterable[Ingredient],
    pantry_ids: Iterable[int],
    expiry_by_ingredient: Mapping[int, date | None],
) -> date | None:
    """The earliest expiry among this recipe's stocked ingredients (section 6.6)."""
    stocked = set(pantry_ids)
    dates = [
        expiry_by_ingredient.get(ingredient.id or 0)
        for ingredient in ingredients
        if ingredient.id in stocked
    ]
    known = [value for value in dates if value is not None]
    return min(known) if known else None


def sort_key(coverage_percent: float, priority: date | None, title: str) -> tuple:
    """SPEC.md section 6.6 ordering: coverage desc, then the soonest expiry.

    Recipes with no dated pantry item sort behind the ones that have one, since
    they offer no reason to be cooked right now.
    """
    return (
        -coverage_percent,
        priority is None,
        priority or date.max,
        title.casefold(),
    )
