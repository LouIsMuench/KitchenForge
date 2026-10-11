"""Mealprep batch endpoints (SPEC.md sections 6.5, 7 and 9.6).

A *batch* is one filled storage container: the cook splits the finished dish
across several containers and each of them gets its own expiry date, derived
from the weakest ingredient of the recipe (SPEC.md section 6.5). The routes:

- `POST /api/cook-sessions/{id}/batches` — save a session's split
- `POST /api/recipe-batches`            — the manual arrangement of section 9.6
                                          (recipe + weight, without a session)
- `GET  /api/batches`                   — the inventory, `expires_at` ascending
- `PATCH /api/batches/{id}`             — mark consumed / back in stock
- `DELETE /api/batches/{id}`            — remove a container
- `GET  /api/batches/overview`          — the MHD preview for the Arrange tab

The backend stays the authority on the dates: the client never sends an
`expires_at`, it sends container weights and the server computes the MHD from
the dish's ingredients.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import delete as sql_delete
from sqlmodel import Session, select

from app.db import get_session
from app.models import (
    STORAGE_FREEZER,
    BatchContainer,
    ContainerProfile,
    CookSession,
    Ingredient,
    Recipe,
    RecipeIngredient,
    utcnow,
)
from app.routers.container_profiles import KIND_STORAGE, get_profile_or_404
from app.routers.cook_sessions import get_session_or_404, session_lines
from app.routers.recipes import get_recipe_or_404
from app.schemas import (
    BatchOverview,
    BatchPatch,
    BatchRead,
    BatchWrite,
    IngredientRead,
)
from app.services import shelf_life

router = APIRouter(prefix="/api", tags=["mealprep"])


def recipe_ingredients(session: Session, recipe_id: int) -> list[Ingredient]:
    """The recipe's ingredients, in line order (section 6.5 needs all of them)."""
    statement = (
        select(Ingredient)
        .join(RecipeIngredient, RecipeIngredient.ingredient_id == Ingredient.id)  # type: ignore[arg-type]
        .where(RecipeIngredient.recipe_id == recipe_id)
        .order_by(RecipeIngredient.position)  # type: ignore[arg-type]
    )
    return list(session.exec(statement).all())


def session_ingredients(session: Session, session_id: int) -> list[Ingredient]:
    """The ingredients of a cook session's snapshot (i.e. the actual dish)."""
    return [ingredient for _, ingredient in session_lines(session, session_id)]


def get_batch_or_404(session: Session, batch_id: int) -> BatchContainer:
    """Load a batch or raise 404."""
    batch = session.get(BatchContainer, batch_id)
    if batch is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Dose nicht gefunden."
        )
    return batch


def batches_for_session(session: Session, session_id: int) -> list[BatchContainer]:
    """The containers of one session, in insertion order."""
    statement = (
        select(BatchContainer)
        .where(BatchContainer.cook_session_id == session_id)
        .order_by(BatchContainer.id)  # type: ignore[arg-type]
    )
    return list(session.exec(statement).all())


def build_batch_read(session: Session, batch: BatchContainer) -> BatchRead:
    """Turn a batch row into its API representation, with its context."""
    profile = session.get(ContainerProfile, batch.container_profile_id)
    recipe_id = batch.recipe_id
    if recipe_id is None and batch.cook_session_id is not None:
        cook_session = session.get(CookSession, batch.cook_session_id)
        recipe_id = cook_session.recipe_id if cook_session is not None else None
    recipe = session.get(Recipe, recipe_id) if recipe_id is not None else None
    return BatchRead(
        id=batch.id or 0,
        cook_session_id=batch.cook_session_id,
        container_profile_id=batch.container_profile_id,
        container_name=profile.name if profile is not None else "Unbekanntes Profil",
        fill_weight_g=batch.fill_weight_g,
        storage=batch.storage,
        produced_at=batch.produced_at,
        expires_at=batch.expires_at,
        consumed=batch.consumed,
        recipe_id=recipe.id or 0 if recipe is not None else 0,
        recipe_title=recipe.title if recipe is not None else "Unbekanntes Rezept",
    )


def _limiting_name(ingredients: list[Ingredient], storage: str) -> str | None:
    """The name of the ingredient that limits the shelf life (section 9.6)."""
    weakest, _ = shelf_life.limiting_ingredient(ingredients, storage)
    return weakest.name if weakest is not None else None


def build_overview(
    session: Session,
    recipe: Recipe,
    *,
    cook_session: CookSession | None,
    cooked_weight_g: float | None,
) -> BatchOverview:
    """Build the MHD preview of a dish for the Arrange tab (SPEC.md section 9.6).

    Both storage dates are computed from the *actual* dish: the session's
    snapshot when there is one, otherwise the recipe's saved lines. Section 9.6
    shows the fridge and freezer date next to each other, so both are returned.
    """
    ingredients = (
        session_ingredients(session, cook_session.id or 0)
        if cook_session is not None
        else recipe_ingredients(session, recipe.id or 0)
    )
    now = utcnow()
    return BatchOverview(
        recipe_id=recipe.id or 0,
        recipe_title=recipe.title,
        recipe_servings=recipe.servings,
        cook_session_id=cook_session.id if cook_session is not None else None,
        cooked_weight_g=cooked_weight_g,
        fridge_expires_at=shelf_life.expires_at(now, ingredients, "fridge"),
        freezer_expires_at=shelf_life.expires_at(now, ingredients, STORAGE_FREEZER),
        fridge_limiting_ingredient=_limiting_name(ingredients, "fridge"),
        freezer_limiting_ingredient=_limiting_name(ingredients, STORAGE_FREEZER),
        freezer_blockers=shelf_life.freezer_blockers(ingredients),
        ingredients=[
            IngredientRead.model_validate(ingredient) for ingredient in ingredients
        ],
        batches=(
            [
                build_batch_read(session, batch)
                for batch in batches_for_session(session, cook_session.id or 0)
            ]
            if cook_session is not None
            else []
        ),
    )


def _storage_profiles(
    session: Session, payload: BatchWrite
) -> dict[int, ContainerProfile]:
    """Resolve and validate the storage profiles of a split request."""
    profiles: dict[int, ContainerProfile] = {}
    for line in payload.batches:
        profile = profiles.get(line.container_profile_id) or get_profile_or_404(
            session, line.container_profile_id
        )
        if profile.kind != KIND_STORAGE:
            # SPEC.md section 9.6: the split rows pick a kind="storage" profile.
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail=(
                    f"„{profile.name}“ ist kein Vorratsdosen-Profil "
                    "(kind muss storage sein)."
                ),
            )
        profiles[line.container_profile_id] = profile
    return profiles


def _validate_split(
    payload: BatchWrite,
    *,
    cooked_weight_g: float | None,
    ingredients: list[Ingredient],
) -> None:
    """Apply the section 6.5 rules to a split request.

    The fill sum may not exceed the dish's cooked weight, and freezing a "red"
    ingredient needs an explicit confirmation.
    """
    total = sum(line.fill_weight_g for line in payload.batches)
    if not shelf_life.fits_within(total, cooked_weight_g):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=(
                f"Die Aufteilung ({total:g} g) übersteigt das gekochte Gewicht "
                f"({cooked_weight_g:g} g)."
            ),
        )

    if any(line.storage == STORAGE_FREEZER for line in payload.batches):
        blockers = shelf_life.freezer_blockers(ingredients)
        if blockers and not payload.confirmed_freezer_warnings:
            # SPEC.md section 6.5: block with the warning, save only after the
            # user confirmed it explicitly.
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=(
                    "Nicht zum Einfrieren geeignet: "
                    + ", ".join(blockers)
                    + ". Bitte das Einfrieren bestätigen oder den Kühlschrank wählen."
                ),
            )


def _replace_batches(
    session: Session,
    payload: BatchWrite,
    *,
    cook_session_id: int | None,
    recipe: Recipe,
    ingredients: list[Ingredient],
) -> list[BatchContainer]:
    """Delete the source's previous containers and store the new split.

    Replacement semantics: the request carries the whole split, so saving a
    corrected split never leaves stale containers behind.
    """
    if cook_session_id is not None:
        session.exec(
            sql_delete(BatchContainer).where(  # type: ignore[call-overload]
                BatchContainer.cook_session_id == cook_session_id
            )
        )
        session.flush()

    now = utcnow()
    created: list[BatchContainer] = []
    for line in payload.batches:
        # The expiry is recomputed per container: a fridge and a freezer
        # container of the same dish keep for different lengths of time.
        batch = BatchContainer(
            cook_session_id=cook_session_id,
            recipe_id=recipe.id,
            container_profile_id=line.container_profile_id,
            fill_weight_g=line.fill_weight_g,
            storage=line.storage,
            produced_at=now,
            expires_at=shelf_life.expires_at(now, ingredients, line.storage),
            consumed=False,
        )
        session.add(batch)
        created.append(batch)
    session.commit()
    for batch in created:
        session.refresh(batch)
    return created


@router.get("/batches", response_model=list[BatchRead])
def list_batches(
    include_consumed: bool = Query(default=False),
    session: Session = Depends(get_session),
) -> list[BatchRead]:
    """The inventory, sorted by `expires_at` ascending (SPEC.md section 7).

    SPEC.md section 9.6 lists "alle nicht-verbrauchten Dosen"; consumed ones stay
    reachable with `?include_consumed=true`. Containers whose date is unknown
    sort last, because they are the ones that need a manual look.
    """
    statement = select(BatchContainer)
    if not include_consumed:
        statement = statement.where(BatchContainer.consumed == False)  # noqa: E712
    batches = list(session.exec(statement).all())
    batches.sort(
        key=lambda batch: (
            batch.expires_at is None,
            batch.expires_at or batch.produced_at.date(),
            batch.id or 0,
        )
    )
    return [build_batch_read(session, batch) for batch in batches]


@router.get("/batches/overview", response_model=BatchOverview)
def batch_overview(
    recipe_id: int | None = Query(default=None),
    session_id: int | None = Query(default=None),
    cooked_weight_g: float | None = Query(default=None),
    session: Session = Depends(get_session),
) -> BatchOverview:
    """The MHD preview of a dish before its split is saved (SPEC.md section 9.6).

    Either a cook session (`?session_id=`, preferred — section 9.6 takes the
    session via `?session=`) or a recipe (`?recipe_id=`) identifies the dish.
    """
    if session_id is None and recipe_id is None:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Bitte session_id oder recipe_id angeben.",
        )
    cook_session = get_session_or_404(session, session_id) if session_id else None
    recipe = (
        session.get(Recipe, cook_session.recipe_id)
        if cook_session is not None
        else get_recipe_or_404(session, recipe_id or 0)
    )
    if recipe is None:  # pragma: no cover - deleted recipes cascade
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Rezept nicht gefunden."
        )
    return build_overview(
        session,
        recipe,
        cook_session=cook_session,
        # The session's own end weight pre-fills the field (section 9.6).
        cooked_weight_g=(
            cooked_weight_g
            if cooked_weight_g is not None
            else (cook_session.cooked_weight_g if cook_session is not None else None)
        ),
    )


@router.post(
    "/cook-sessions/{session_id}/batches",
    response_model=list[BatchRead],
    status_code=status.HTTP_201_CREATED,
)
def save_session_batches(
    session_id: int,
    payload: BatchWrite,
    session: Session = Depends(get_session),
) -> list[BatchRead]:
    """Save the container split of a cook session (SPEC.md sections 7 and 9.6)."""
    cook_session = get_session_or_404(session, session_id)
    recipe = session.get(Recipe, cook_session.recipe_id)
    if recipe is None:  # pragma: no cover - recipes cascade with their sessions
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Rezept nicht gefunden."
        )
    ingredients = session_ingredients(session, session_id)
    _storage_profiles(session, payload)
    _validate_split(
        payload,
        cooked_weight_g=cook_session.cooked_weight_g,
        ingredients=ingredients,
    )
    created = _replace_batches(
        session,
        payload,
        cook_session_id=cook_session.id or 0,
        recipe=recipe,
        ingredients=ingredients,
    )
    return [build_batch_read(session, batch) for batch in created]


@router.post(
    "/recipe-batches",
    response_model=list[BatchRead],
    status_code=status.HTTP_201_CREATED,
)
def save_manual_batches(
    payload: BatchWrite,
    session: Session = Depends(get_session),
) -> list[BatchRead]:
    """Arrange mealprep manually: recipe + weight, no session (SPEC.md 9.6).

    The date is computed from the recipe's ingredients and the weight the user
    typed. Repeated calls simply add more containers, since a manual
    arrangement has no session whose split could be replaced.
    """
    if payload.recipe_id is None or payload.cooked_weight_g is None:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Für das manuelle Einräumen werden recipe_id und cooked_weight_g benötigt.",
        )
    recipe = get_recipe_or_404(session, payload.recipe_id)
    ingredients = recipe_ingredients(session, recipe.id or 0)
    _storage_profiles(session, payload)
    _validate_split(
        payload,
        cooked_weight_g=payload.cooked_weight_g,
        ingredients=ingredients,
    )
    created = _replace_batches(
        session,
        payload,
        cook_session_id=None,
        recipe=recipe,
        ingredients=ingredients,
    )
    return [build_batch_read(session, batch) for batch in created]


@router.patch("/batches/{batch_id}", response_model=BatchRead)
def update_batch(
    batch_id: int,
    payload: BatchPatch,
    session: Session = Depends(get_session),
) -> BatchRead:
    """Mark a container as consumed (or put it back) and switch its storage.

    SPEC.md section 9.6 only asks for the "Verbraucht" action; switching the
    storage recomputes the expiry from the same ingredients, so the date never
    drifts from section 6.5 after an edit.
    """
    batch = get_batch_or_404(session, batch_id)
    changes = payload.model_dump(exclude_unset=True, exclude_none=True)
    if "storage" in changes and changes["storage"] != batch.storage:
        batch.storage = changes["storage"]
        ingredients = (
            session_ingredients(session, batch.cook_session_id)
            if batch.cook_session_id is not None
            else recipe_ingredients(session, batch.recipe_id or 0)
        )
        batch.expires_at = shelf_life.expires_at(
            batch.produced_at, ingredients, batch.storage
        )
    if "consumed" in changes:
        batch.consumed = bool(changes["consumed"])
    session.add(batch)
    session.commit()
    session.refresh(batch)
    return build_batch_read(session, batch)


@router.delete("/batches/{batch_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_batch(batch_id: int, session: Session = Depends(get_session)) -> None:
    """Delete a container from the inventory (SPEC.md section 9.6)."""
    batch = get_batch_or_404(session, batch_id)
    session.delete(batch)
    session.commit()
