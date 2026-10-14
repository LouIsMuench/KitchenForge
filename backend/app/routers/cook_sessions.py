"""Cook session endpoints (SPEC.md sections 6.4, 7 and 9.4).

A session is a *snapshot* of the recipe: starting it copies every recipe line
into `CookSessionIngredient`, and later overrides only ever change those rows.
The base recipe is never touched (SPEC.md section 6.4), so cooking a recipe
"with 400 g instead of 300 g" leaves the recipe exactly as it was saved.

The backend stays the authority on the numbers: the raw total is recomputed
from the session's actual amounts, and the cooked per-100 g values come from
the macro service's section 6.4 formulas, never from the client.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, status
from sqlmodel import Session, select

from app.db import get_session
from app.models import (
    SESSION_ACTIVE,
    SESSION_CANCELLED,
    SESSION_COMPLETED,
    BatchContainer,
    CookSession,
    CookSessionIngredient,
    ContainerProfile,
    Ingredient,
    Recipe,
    RecipeIngredient,
    RecipeStep,
    utcnow,
)
from app.routers.container_profiles import KIND_COOKWARE, get_profile_or_404
from app.schemas import (
    CookSessionIngredientRead,
    CookSessionPatch,
    CookSessionRead,
    MacroRead,
    MacrosRead,
    RecipeStepRead,
)
from app.services import macros

router = APIRouter(prefix="/api/cook-sessions", tags=["cook-sessions"])

# SPEC.md section 9.4: a session only leaves "active" through one of these.
CANCELLED_MESSAGE = "Session abgebrochen."


def get_session_or_404(session: Session, session_id: int) -> CookSession:
    """Load a cook session or raise 404."""
    cook_session = session.get(CookSession, session_id)
    if cook_session is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Kochsession nicht gefunden."
        )
    return cook_session


def session_lines(
    session: Session, session_id: int
) -> list[tuple[CookSessionIngredient, Ingredient]]:
    """Return the session's snapshot lines paired with their ingredient."""
    statement = (
        select(CookSessionIngredient, Ingredient)
        .join(
            Ingredient,
            Ingredient.id == CookSessionIngredient.ingredient_id,  # type: ignore[arg-type]
        )
        .where(CookSessionIngredient.session_id == session_id)
        .order_by(CookSessionIngredient.id)  # type: ignore[arg-type]
    )
    return [(line, ingredient) for line, ingredient in session.exec(statement).all()]


def original_amounts(
    session: Session, recipe_id: int, scale_factor: float = 1.0
) -> dict[int, float]:
    """Map ingredient id -> the amount the snapshot was seeded with.

    That is the recipe's saved amount times the session's scale factor
    (CHANGES.md C5), rounded exactly like the snapshot itself so the diff
    display compares like with like and a "reset" lands on the scaled baseline
    rather than on the unscaled recipe amount.
    """
    statement = select(RecipeIngredient).where(RecipeIngredient.recipe_id == recipe_id)
    return {
        line.ingredient_id: scaled_amount(line.amount_g, scale_factor)
        for line in session.exec(statement).all()
    }


def scaled_amount(amount_g: float, scale_factor: float) -> float:
    """Scale a recipe amount for the session snapshot (CHANGES.md C5).

    CHANGES.md C5 asks for one decimal place. The 1 g floor of SPEC.md
    section 4 is applied on top by `snapshot_amount`, so a scaled line never
    collapses to 0 g while the unscaled baseline stays exact.
    """
    return round(amount_g * scale_factor, 1)


def snapshot_amount(amount_g: float, scale_factor: float) -> float:
    """The amount a `CookSessionIngredient` row is seeded with."""
    return max(1.0, scaled_amount(amount_g, scale_factor))


def active_sessions_for_recipe(session: Session, recipe_id: int) -> list[CookSession]:
    """Return every still-running session of a recipe (SPEC.md section 5)."""
    statement = select(CookSession).where(
        CookSession.recipe_id == recipe_id,
        CookSession.status == SESSION_ACTIVE,
    )
    return list(session.exec(statement).all())


def delete_sessions_for_recipe(session: Session, recipe_id: int) -> None:
    """Delete a recipe's finished/cancelled sessions and their snapshot lines.

    Called from the recipe cascade (SPEC.md section 5). Active sessions never
    reach this point — recipe deletion is blocked while they exist — but the
    helper deletes whatever is left so no session is orphaned from its recipe.

    Stored mealprep containers of those sessions go first: they reference both
    the session and the recipe, so leaving them behind would make the parent
    deletes fail against `foreign_keys=ON` (SPEC.md section 2). A container
    without its dish has no expiry basis left either (section 6.5).
    """
    from sqlalchemy import delete as sql_delete

    session_ids = [
        row.id
        for row in session.exec(
            select(CookSession).where(CookSession.recipe_id == recipe_id)
        ).all()
        if row.id is not None
    ]
    if not session_ids:
        return
    session.exec(
        sql_delete(BatchContainer).where(  # type: ignore[call-overload]
            BatchContainer.cook_session_id.in_(session_ids)  # type: ignore[attr-defined]
        )
    )
    session.exec(
        sql_delete(CookSessionIngredient).where(  # type: ignore[call-overload]
            CookSessionIngredient.session_id.in_(session_ids)  # type: ignore[attr-defined]
        )
    )
    session.exec(
        sql_delete(CookSession).where(  # type: ignore[call-overload]
            CookSession.id.in_(session_ids)  # type: ignore[attr-defined]
        )
    )
    session.flush()


def build_read(
    session: Session,
    cook_session: CookSession,
    recipe: Recipe,
) -> CookSessionRead:
    """Turn a session row into its API representation."""
    lines = session_lines(session, cook_session.id or 0)
    totals = macros.total(
        (line.amount_g, ingredient) for line, ingredient in lines
    )
    originals = original_amounts(session, recipe.id or 0, cook_session.scale_factor)
    cooked_100g: macros.MacroTotals | None = None
    if cook_session.cooked_weight_g:
        cooked_100g = macros.cooked_per_100g(totals, cook_session.cooked_weight_g)

    return CookSessionRead(
        id=cook_session.id or 0,
        recipe_id=cook_session.recipe_id,
        recipe_title=recipe.title,
        status=cook_session.status,
        cookware_profile_id=cook_session.cookware_profile_id,
        raw_total_weight_g=cook_session.raw_total_weight_g,
        cooked_weight_g=cook_session.cooked_weight_g,
        started_at=cook_session.started_at,
        finished_at=cook_session.finished_at,
        scale_factor=cook_session.scale_factor,
        ingredients=[
            CookSessionIngredientRead(
                id=line.id or 0,
                ingredient_id=line.ingredient_id,
                amount_g=line.amount_g,
                ingredient=ingredient,
                original_amount_g=originals.get(line.ingredient_id, line.amount_g),
                contribution_per_100g=(
                    MacroRead(**macros.display(macros.contribution(100.0, ingredient)))
                    if cooked_100g is not None
                    else None
                ),
            )
            for line, ingredient in lines
        ],
        macros=MacrosRead(
            total=MacroRead(**macros.display(totals)),
            per_serving=MacroRead(
                **macros.display(totals.per_serving(max(1, recipe.servings)))
            ),
        ),
        cooked_macros_per_100g=(
            MacroRead(**macros.display(cooked_100g)) if cooked_100g is not None else None
        ),
        servings=recipe.servings,
        recipe_total_weight_g=sum(originals.values()),
        steps=[
            RecipeStepRead.model_validate(step)
            for step in session.exec(
                select(RecipeStep)
                .where(RecipeStep.recipe_id == cook_session.recipe_id)
                .order_by(RecipeStep.position)  # type: ignore[arg-type]
            ).all()
        ],
    )


def recalculate_raw_total(session: Session, cook_session: CookSession) -> float:
    """Recompute `raw_total_weight_g` from the session's actual amounts.

    SPEC.md section 6.4: the raw total is the sum of the *actual* amounts,
    including every override.
    """
    total = sum(
        line.amount_g for line, _ in session_lines(session, cook_session.id or 0)
    )
    cook_session.raw_total_weight_g = total
    return total


def start_session(
    session: Session, recipe: Recipe, *, scale_factor: float = 1.0
) -> CookSession:
    """Create a session whose snapshot copies the recipe's current amounts.

    Used by POST /api/recipes/{id}/cook-sessions. CHANGES.md C5: the caller may
    pass the servings factor the detail page was showing, so the snapshot starts
    scaled (0.5x-10x, validated by `CookSessionStart`) while the base recipe
    keeps its own amounts.
    """
    factor = scale_factor if scale_factor and scale_factor > 0 else 1.0
    recipe_lines = session.exec(
        select(RecipeIngredient).where(RecipeIngredient.recipe_id == recipe.id)
    ).all()
    now = utcnow()
    cook_session = CookSession(
        recipe_id=recipe.id or 0,
        status=SESSION_ACTIVE,
        scale_factor=factor,
        raw_total_weight_g=0.0,
        started_at=now,
    )
    session.add(cook_session)
    session.commit()
    session.refresh(cook_session)

    for line in recipe_lines:
        # CHANGES.md C5: one decimal place, with the SPEC.md section 4 floor of
        # 1 g so a scaled line never collapses to nothing.
        session.add(
            CookSessionIngredient(
                session_id=cook_session.id or 0,
                ingredient_id=line.ingredient_id,
                amount_g=snapshot_amount(line.amount_g, factor),
            )
        )
    session.flush()
    recalculate_raw_total(session, cook_session)
    session.add(cook_session)
    session.commit()
    session.refresh(cook_session)
    return cook_session



@router.get("", response_model=list[CookSessionRead])
def list_sessions(
    status_filter: str | None = None,
    session: Session = Depends(get_session),
) -> list[CookSessionRead]:
    """List cook sessions, newest first (used by later phases' session pickers)."""
    statement = select(CookSession).order_by(CookSession.started_at.desc())  # type: ignore[attr-defined]
    rows = list(session.exec(statement).all())
    if status_filter is not None:
        if status_filter not in {SESSION_ACTIVE, SESSION_COMPLETED, SESSION_CANCELLED}:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="status muss active, completed oder cancelled sein.",
            )
        rows = [row for row in rows if row.status == status_filter]

    result: list[CookSessionRead] = []
    for row in rows:
        recipe = session.get(Recipe, row.recipe_id)
        if recipe is None:
            continue
        result.append(build_read(session, row, recipe))
    return result


@router.get("/{session_id}", response_model=CookSessionRead)
def read_session(
    session_id: int, session: Session = Depends(get_session)
) -> CookSessionRead:
    """Return a cook session with its snapshot, macros and cooked values."""
    cook_session = get_session_or_404(session, session_id)
    recipe = session.get(Recipe, cook_session.recipe_id)
    if recipe is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Rezept nicht gefunden."
        )
    return build_read(session, cook_session, recipe)


@router.patch("/{session_id}", response_model=CookSessionRead)
def update_session(
    session_id: int,
    payload: CookSessionPatch,
    session: Session = Depends(get_session),
) -> CookSessionRead:
    """Apply overrides, set the cookware and finish or cancel the session.

    SPEC.md sections 6.4 and 9.4: overrides touch only this session; finishing
    derives the net weight as gross minus the selected profile's tare and
    rejects a non-positive result with a 422 the UI shows verbatim.
    """
    cook_session = get_session_or_404(session, session_id)
    recipe = session.get(Recipe, cook_session.recipe_id)
    if recipe is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Rezept nicht gefunden."
        )
    changes = payload.model_dump(exclude_unset=True)

    if payload.cookware_profile_id is not None:
        profile = get_profile_or_404(session, payload.cookware_profile_id)
        if profile.kind != KIND_COOKWARE:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="Zum Fertigstellen muss ein Kochgeschirr-Profil gewählt werden.",
            )
        cook_session.cookware_profile_id = profile.id

    if payload.ingredients is not None:
        by_id = {
            line.id: line for line, _ in session_lines(session, cook_session.id or 0)
        }
        for patch in payload.ingredients:
            line = by_id.get(patch.id)
            if line is None:
                raise HTTPException(
                    status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                    detail=f"Session-Zutat mit ID {patch.id} existiert nicht.",
                )
            line.amount_g = patch.amount_g
            session.add(line)
        session.flush()
        recalculate_raw_total(session, cook_session)

    if "gross_weight_g" in changes:
        if cook_session.cookware_profile_id is None:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="Bitte zuerst ein Kochgeschirr-Profil wählen.",
            )
        profile = session.get(ContainerProfile, cook_session.cookware_profile_id)
        tare = profile.tare_weight_g if profile is not None else 0.0
        try:
            net = macros.cooked_weight_g(payload.gross_weight_g or 0.0, tare)
        except ValueError as exc:  # pragma: no cover - guarded below
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)
            ) from exc
        if net <= 0:
            # SPEC.md section 8: cooked_weight_g <= 0 is an error message, not a
            # crash — the gross weight must exceed the cookware's tare.
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail=(
                    f"Das Netto-Endgewicht muss größer als 0 g sein "
                    f"(Brutto {payload.gross_weight_g:g} g − Tara {tare:g} g)."
                ),
            )
        cook_session.cooked_weight_g = net

    if payload.status is not None:
        cook_session.status = payload.status
        if payload.status == SESSION_COMPLETED:
            if not cook_session.cooked_weight_g or cook_session.cooked_weight_g <= 0:
                raise HTTPException(
                    status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                    detail="Zum Abschließen wird ein gültiges Netto-Endgewicht benötigt.",
                )
            cook_session.finished_at = utcnow()
        elif payload.status == SESSION_CANCELLED:
            cook_session.finished_at = utcnow()
        else:
            # Reopening clears the previously recorded finish time.
            cook_session.finished_at = None

    session.add(cook_session)
    session.commit()
    session.refresh(cook_session)
    return build_read(session, cook_session, recipe)


@router.delete("/{session_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_session(session_id: int, session: Session = Depends(get_session)) -> None:
    """Delete a session and its snapshot lines (used by the session list)."""
    from sqlalchemy import delete as sql_delete

    cook_session = get_session_or_404(session, session_id)
    # Containers first: they reference the session (SPEC.md section 6.5) and
    # `foreign_keys=ON` would otherwise reject the session delete.
    session.exec(
        sql_delete(BatchContainer).where(  # type: ignore[call-overload]
            BatchContainer.cook_session_id == session_id
        )
    )
    session.exec(
        sql_delete(CookSessionIngredient).where(  # type: ignore[call-overload]
            CookSessionIngredient.session_id == session_id
        )
    )
    session.flush()
    session.delete(cook_session)
    session.commit()
