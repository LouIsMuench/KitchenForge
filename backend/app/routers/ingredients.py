"""Ingredient endpoints (SPEC.md section 7).

`/api/ingredients` supports search, creation, editing and guarded deletion.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import delete
from sqlmodel import Session, func, select

from app.db import get_session
from app.models import (
    CookSessionIngredient,
    Ingredient,
    PantryItem,
    Recipe,
    RecipeIngredient,
)
from app.schemas import IngredientCreate, IngredientRead, IngredientUpdate

router = APIRouter(prefix="/api/ingredients", tags=["ingredients"])


def get_ingredient_or_404(session: Session, ingredient_id: int) -> Ingredient:
    """Load an ingredient or raise 404."""
    ingredient = session.get(Ingredient, ingredient_id)
    if ingredient is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Zutat nicht gefunden."
        )
    return ingredient


def find_name_conflict(
    session: Session, name: str, exclude_id: int | None = None
) -> Ingredient | None:
    """Return an existing ingredient with the same name, ignoring case.

    SPEC.md section 5 declares `name` unique; section 8 requires
    case-insensitive duplicate detection for tags, and the same reasoning is
    applied to ingredients so "Reis (roh)" and "reis (roh)" cannot coexist.
    """
    statement = select(Ingredient).where(
        Ingredient.name.collate("NOCASE") == name  # type: ignore[attr-defined]
    )
    return session.exec(statement).first()


def recipes_using(session: Session, ingredient_id: int) -> list[str]:
    """Return the titles of all recipes that use this ingredient."""
    statement = (
        select(Recipe.title)
        .join(RecipeIngredient, RecipeIngredient.recipe_id == Recipe.id)  # type: ignore[arg-type]
        .where(RecipeIngredient.ingredient_id == ingredient_id)
        .distinct()
    )
    return list(session.exec(statement).all())


def cook_sessions_using(session: Session, ingredient_id: int) -> int:
    """Count the cook sessions whose snapshot contains this ingredient."""
    statement = select(
        func.count(func.distinct(CookSessionIngredient.session_id))
    ).where(CookSessionIngredient.ingredient_id == ingredient_id)
    return session.exec(statement).one()


@router.get("", response_model=list[IngredientRead])
def list_ingredients(
    q: str | None = Query(default=None, description="Freitextsuche im Namen"),
    session: Session = Depends(get_session),
) -> list[Ingredient]:
    """List ingredients, optionally filtered by a case-insensitive name search."""
    statement = select(Ingredient)
    if q:
        pattern = f"%{q.strip()}%"
        statement = statement.where(Ingredient.name.ilike(pattern))  # type: ignore[attr-defined]
    statement = statement.order_by(Ingredient.name)  # type: ignore[arg-type]
    return list(session.exec(statement).all())


@router.post("", response_model=IngredientRead, status_code=status.HTTP_201_CREATED)
def create_ingredient(
    payload: IngredientCreate, session: Session = Depends(get_session)
) -> Ingredient:
    """Create an ingredient. Duplicate names are rejected with 409."""
    if find_name_conflict(session, payload.name) is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Zutat „{payload.name}“ existiert bereits.",
        )
    ingredient = Ingredient.model_validate(payload)
    session.add(ingredient)
    session.commit()
    session.refresh(ingredient)
    return ingredient


@router.get("/{ingredient_id}", response_model=IngredientRead)
def read_ingredient(
    ingredient_id: int, session: Session = Depends(get_session)
) -> Ingredient:
    """Return a single ingredient."""
    return get_ingredient_or_404(session, ingredient_id)


@router.patch("/{ingredient_id}", response_model=IngredientRead)
def update_ingredient(
    ingredient_id: int,
    payload: IngredientUpdate,
    session: Session = Depends(get_session),
) -> Ingredient:
    """Patch an ingredient with the fields present in the body."""
    ingredient = get_ingredient_or_404(session, ingredient_id)
    changes = payload.model_dump(exclude_unset=True)
    new_name = changes.get("name")
    if isinstance(new_name, str):
        conflict = find_name_conflict(session, new_name, exclude_id=ingredient_id)
        if conflict is not None and conflict.id != ingredient_id:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"Zutat „{new_name}“ existiert bereits.",
            )
    for field, value in changes.items():
        setattr(ingredient, field, value)
    session.add(ingredient)
    session.commit()
    session.refresh(ingredient)
    return ingredient


@router.delete("/{ingredient_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_ingredient(
    ingredient_id: int, session: Session = Depends(get_session)
) -> None:
    """Delete an ingredient, unless it is used by a recipe (SPEC.md section 5).

    The error message lists the blocking recipes so the UI can show them.
    """
    # TODO(ANNahme): SPEC.md section 5 only names recipes as blockers. A cook
    # session snapshot (even after the recipe dropped the ingredient) blocks too,
    # because deleting it would rewrite that session's history; a pantry entry
    # does not, since "I have X" means nothing once X is gone, so it is removed
    # along with the ingredient.
    ingredient = get_ingredient_or_404(session, ingredient_id)
    blocking = recipes_using(session, ingredient_id)
    if blocking:
        listed = ", ".join(f"„{title}“" for title in blocking)
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=(
                f"Zutat „{ingredient.name}“ wird in {len(blocking)} Rezept(en) "
                f"verwendet und kann nicht gelöscht werden: {listed}."
            ),
        )
    session_count = cook_sessions_using(session, ingredient_id)
    if session_count:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=(
                f"Zutat „{ingredient.name}“ ist in {session_count} "
                "Kochvorgang/Kochvorgängen erfasst und kann nicht gelöscht werden."
            ),
        )
    session.exec(delete(PantryItem).where(PantryItem.ingredient_id == ingredient_id))  # type: ignore[call-overload]
    session.delete(ingredient)
    session.commit()
