"""Pantry endpoints (SPEC.md sections 6.6, 7 and 9.7).

The pantry is the set of ingredients the household currently has. Two jobs:

- manage that set (`GET/POST/DELETE /api/pantry`, section 9.7's "Vorrat" tab)
- translate it into "what can I cook?" (`GET /api/pantry/match`, section 6.6)

The coverage maths itself lives in `services/coverage.py` — here the recipes are
loaded, the recipe lines are split into relevant/optional and the pantry's expiry
dates are looked up, because only the database knows those.
"""

from __future__ import annotations

from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlmodel import Session, select

from app.db import get_session
from app.models import (
    Ingredient,
    PantryItem,
    Recipe,
    RecipeIngredient,
    utcnow,
)
from app.routers.ingredients import get_ingredient_or_404
from app.schemas import (
    MissingIngredient,
    PantryItemRead,
    PantryItemWrite,
    RecipeCoverage,
)
from app.services import coverage as coverage_service
from app.services import images

router = APIRouter(prefix="/api/pantry", tags=["pantry"])


def get_pantry_item_or_404(session: Session, item_id: int) -> PantryItem:
    """Load a pantry entry or raise 404."""
    item = session.get(PantryItem, item_id)
    if item is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Vorratseintrag nicht gefunden."
        )
    return item


def build_read(session: Session, item: PantryItem) -> PantryItemRead:
    """Turn a pantry row into its API representation (with the ingredient)."""
    ingredient = session.get(Ingredient, item.ingredient_id)
    if ingredient is None:  # pragma: no cover - ingredients cannot be deleted in use
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Zutat nicht gefunden."
        )
    return PantryItemRead(
        id=item.id or 0,
        ingredient_id=item.ingredient_id,
        quantity_g=item.quantity_g,
        expires_at=item.expires_at,
        updated_at=item.updated_at,
        ingredient=ingredient,
    )


def stocked_ids(session: Session) -> set[int]:
    """The ingredient ids currently in the pantry (section 6.6 `Z_Pantry`)."""
    return {
        item.ingredient_id for item in session.exec(select(PantryItem)).all()
    }


def pantry_expiries(session: Session) -> dict[int, date | None]:
    """Map ingredient id -> the pantry entry's `expires_at` (section 6.6)."""
    return {
        item.ingredient_id: item.expires_at
        for item in session.exec(select(PantryItem)).all()
    }


def recipe_lines(
    session: Session, recipe_id: int
) -> list[tuple[RecipeIngredient, Ingredient]]:
    """A recipe's lines paired with their ingredient, in position order."""
    statement = (
        select(RecipeIngredient, Ingredient)
        .join(Ingredient, Ingredient.id == RecipeIngredient.ingredient_id)  # type: ignore[arg-type]
        .where(RecipeIngredient.recipe_id == recipe_id)
        .order_by(RecipeIngredient.position)  # type: ignore[arg-type]
    )
    return [(line, ingredient) for line, ingredient in session.exec(statement).all()]


def build_coverage(
    session: Session,
    recipe: Recipe,
    *,
    pantry_ids: set[int],
    expiries: dict[int, date | None],
) -> tuple[RecipeCoverage, date | None]:
    """Compute one recipe's coverage plus its pantry priority date (6.6).

    The date is returned next to the entry because section 6.6 needs it for the
    ordering but does not expose it in the payload.
    """
    lines = recipe_lines(session, recipe.id or 0)
    ingredients = [ingredient for _, ingredient in lines]
    optional_ids = {line.ingredient_id for line, _ in lines if line.is_optional}
    result = coverage_service.coverage_for(
        ingredients, pantry_ids, optional_ids=optional_ids
    )
    entry = RecipeCoverage(
        recipe_id=recipe.id or 0,
        title=recipe.title,
        image_url=images.public_url(recipe.image_path),
        servings=recipe.servings,
        coverage_percent=round(result.percent, 1),
        total_relevant=result.total_relevant,
        matched=result.matched,
        missing=[
            MissingIngredient(id=ingredient.id or 0, name=ingredient.name)
            for ingredient in result.missing
        ],
        level=result.level,
        priority_ingredient=coverage_service.priority_ingredient(
            ingredients, pantry_ids, expiries
        ),
    )
    return entry, coverage_service.priority_date(ingredients, pantry_ids, expiries)


@router.get("", response_model=list[PantryItemRead])
def list_pantry(session: Session = Depends(get_session)) -> list[PantryItemRead]:
    """List the stocked ingredients, soonest expiry first (SPEC.md section 9.7).

    Undated entries sort last: a date is what makes an entry urgent.
    """
    items = list(session.exec(select(PantryItem)).all())
    items.sort(
        key=lambda item: (item.expires_at is None, item.expires_at or date.max, item.id or 0)
    )
    return [build_read(session, item) for item in items]


@router.post("", response_model=PantryItemRead)
def upsert_pantry_item(
    payload: PantryItemWrite,
    response: Response,
    session: Session = Depends(get_session),
) -> PantryItemRead:
    """Put an ingredient in the pantry, or update its amount/date.

    TODO(ANNahme): SPEC.md section 7 lists only GET/POST/DELETE for `/pantry`,
    but section 9.7 asks for an "Edit" action per row. `ingredient_id` is unique
    (section 5), so an ingredient is either stocked or not; assumed: POST is an
    upsert on that key, which serves the edit without inventing a fourth verb.
    """
    ingredient = get_ingredient_or_404(session, payload.ingredient_id)
    statement = select(PantryItem).where(
        PantryItem.ingredient_id == payload.ingredient_id  # type: ignore[arg-type]
    )
    item = session.exec(statement).first()
    created = item is None
    if item is None:
        item = PantryItem(
            ingredient_id=ingredient.id or 0,
            quantity_g=payload.quantity_g,
            expires_at=payload.expires_at,
            updated_at=utcnow(),
        )
    else:
        item.quantity_g = payload.quantity_g
        item.expires_at = payload.expires_at
        item.updated_at = utcnow()
    session.add(item)
    session.commit()
    session.refresh(item)
    # 201 only when a new entry was created; an update is a plain 200.
    response.status_code = (
        status.HTTP_201_CREATED if created else status.HTTP_200_OK
    )
    return build_read(session, item)


@router.delete("/{item_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_pantry_item(item_id: int, session: Session = Depends(get_session)) -> None:
    """Remove an ingredient from the pantry (SPEC.md section 9.7)."""
    item = get_pantry_item_or_404(session, item_id)
    session.delete(item)
    session.commit()


@router.get("/match", response_model=list[RecipeCoverage])
def match_recipes(session: Session = Depends(get_session)) -> list[RecipeCoverage]:
    """Rank all recipes by how much of them the pantry already covers (6.6).

    Every recipe is returned with its `level`; section 9.7 hides the ones below
    60 % in the UI ("< 60 % ausgeblendet") rather than the API dropping data the
    client may want to explain.
    """
    pantry_ids = stocked_ids(session)
    expiries = pantry_expiries(session)
    ranked = [
        build_coverage(session, recipe, pantry_ids=pantry_ids, expiries=expiries)
        for recipe in session.exec(select(Recipe)).all()
    ]
    # SPEC.md section 6.6: coverage descending, then the recipes that use up the
    # pantry item with the earliest `expires_at` first.
    ranked.sort(
        key=lambda pair: coverage_service.sort_key(
            pair[0].coverage_percent, pair[1], pair[0].title
        )
    )
    return [entry for entry, _ in ranked]
