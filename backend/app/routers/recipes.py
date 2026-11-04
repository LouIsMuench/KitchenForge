"""Recipe endpoints (SPEC.md section 7).

Reads return nested ingredients, steps and tags; the macros and the automatic
protein source / carb base are recomputed on every write, because the backend
is the authority on saved values (SPEC.md section 6.1).
"""

from __future__ import annotations

from collections.abc import Sequence
from datetime import datetime

from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile, status
from sqlalchemy import delete
from sqlmodel import Session, select

from app.db import get_session
from app.models import (
    SESSION_ACTIVE,
    BatchContainer,
    CookSession,
    Ingredient,
    Recipe,
    RecipeIngredient,
    RecipeStep,
    RecipeTag,
    Tag,
    utcnow,
)
from app.routers import cook_sessions
from app.routers.tags import get_or_create_tag
from app.schemas import (
    CookSessionRead,
    CookSessionStart,
    ImageUploadRead,
    MacroRead,
    MacrosRead,
    RecipeIngredientRead,
    RecipeRead,
    RecipeStepRead,
    RecipeSummary,
    RecipeWrite,
    TagRead,
)
from app.services import images, macros, taxonomy, uploads

router = APIRouter(prefix="/api/recipes", tags=["recipes"])

# SPEC.md section 9.1: Neueste | Name | kcal/Portion.
SORT_NEWEST = "newest"
SORT_NAME = "name"
SORT_KCAL = "kcal"
SORT_OPTIONS = {SORT_NEWEST, SORT_NAME, SORT_KCAL, "kcal_per_serving"}


def get_recipe_or_404(session: Session, recipe_id: int) -> Recipe:
    """Load a recipe or raise 404."""
    recipe = session.get(Recipe, recipe_id)
    if recipe is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Rezept nicht gefunden."
        )
    return recipe


def _lines(session: Session, recipe_id: int) -> list[tuple[RecipeIngredient, Ingredient]]:
    """Return a recipe's lines paired with their ingredient, in position order."""
    statement = (
        select(RecipeIngredient, Ingredient)
        .join(Ingredient, Ingredient.id == RecipeIngredient.ingredient_id)  # type: ignore[arg-type]
        .where(RecipeIngredient.recipe_id == recipe_id)
        .order_by(RecipeIngredient.position)  # type: ignore[arg-type]
    )
    return [(line, ingredient) for line, ingredient in session.exec(statement).all()]


def _steps(session: Session, recipe_id: int) -> list[RecipeStep]:
    statement = (
        select(RecipeStep)
        .where(RecipeStep.recipe_id == recipe_id)
        .order_by(RecipeStep.position)  # type: ignore[arg-type]
    )
    return list(session.exec(statement).all())


def _tags(session: Session, recipe_id: int) -> list[Tag]:
    statement = (
        select(Tag)
        .join(RecipeTag, RecipeTag.tag_id == Tag.id)  # type: ignore[arg-type]
        .where(RecipeTag.recipe_id == recipe_id)
        .order_by(Tag.name)  # type: ignore[arg-type]
    )
    return list(session.exec(statement).all())


def _macros(session: Session, recipe: Recipe) -> macros.MacroTotals:
    return macros.total(
        (line.amount_g, ingredient) for line, ingredient in _lines(session, recipe.id or 0)
    )


def _macros_read(totals: macros.MacroTotals, servings: int) -> MacrosRead:
    return MacrosRead(
        total=MacroRead(**macros.display(totals)),
        per_serving=MacroRead(**macros.display(totals.per_serving(servings))),
    )


def _summary(
    session: Session, recipe: Recipe, totals: macros.MacroTotals | None = None
) -> RecipeSummary:
    """Build the list representation of a recipe."""
    totals = totals if totals is not None else _macros(session, recipe)
    return RecipeSummary(
        id=recipe.id or 0,
        title=recipe.title,
        description=recipe.description,
        servings=recipe.servings,
        image_path=recipe.image_path,
        image_url=images.public_url(recipe.image_path),
        auto_protein_source=recipe.auto_protein_source,
        auto_carb_base=recipe.auto_carb_base,
        created_at=recipe.created_at,
        updated_at=recipe.updated_at,
        tags=[TagRead.model_validate(tag) for tag in _tags(session, recipe.id or 0)],
        macros=_macros_read(totals, recipe.servings),
    )


def _detail(session: Session, recipe: Recipe) -> RecipeRead:
    """Build the full detail representation of a recipe."""
    lines = _lines(session, recipe.id or 0)
    totals = macros.total((line.amount_g, ingredient) for line, ingredient in lines)
    summary = _summary(session, recipe, totals)
    return RecipeRead(
        **summary.model_dump(),
        ingredients=[
            RecipeIngredientRead(
                id=line.id or 0,
                ingredient_id=line.ingredient_id,
                amount_g=line.amount_g,
                is_optional=line.is_optional,
                position=line.position,
                ingredient=ingredient,
                contribution=MacroRead(
                    **macros.display(macros.contribution(line.amount_g, ingredient))
                ),
            )
            for line, ingredient in lines
        ],
        steps=[
            RecipeStepRead.model_validate(step) for step in _steps(session, recipe.id or 0)
        ],
    )


def _validate_ingredients(
    session: Session, payload: RecipeWrite
) -> list[Ingredient]:
    """Resolve and validate the ingredient ids of a write request."""
    seen: set[int] = set()
    resolved: list[Ingredient] = []
    for line in payload.ingredients:
        if line.ingredient_id in seen:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="Eine Zutat darf pro Rezept nur einmal vorkommen.",
            )
        seen.add(line.ingredient_id)
        ingredient = session.get(Ingredient, line.ingredient_id)
        if ingredient is None:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail=f"Zutat mit ID {line.ingredient_id} existiert nicht.",
            )
        resolved.append(ingredient)
    return resolved


def _write_children(
    session: Session,
    recipe: Recipe,
    payload: RecipeWrite,
    ingredients: Sequence[Ingredient],
) -> None:
    """Replace a recipe's lines, steps and tag links with the request payload."""
    recipe_id = recipe.id or 0

    for existing in session.exec(
        select(RecipeIngredient).where(RecipeIngredient.recipe_id == recipe_id)
    ).all():
        session.delete(existing)
    for existing in session.exec(
        select(RecipeStep).where(RecipeStep.recipe_id == recipe_id)
    ).all():
        session.delete(existing)
    for existing in session.exec(
        select(RecipeTag).where(RecipeTag.recipe_id == recipe_id)
    ).all():
        session.delete(existing)
    session.flush()

    for position, (line, ingredient) in enumerate(zip(payload.ingredients, ingredients, strict=True)):
        session.add(
            RecipeIngredient(
                recipe_id=recipe_id,
                ingredient_id=ingredient.id or 0,
                amount_g=line.amount_g,
                is_optional=line.is_optional,
                position=position,
            )
        )
    for position, step in enumerate(payload.steps):
        session.add(
            RecipeStep(
                recipe_id=recipe_id,
                position=position,
                text=step.text,
                duration_seconds=step.duration_seconds,
            )
        )
    linked: set[int] = set()
    for name in payload.tags:
        tag = get_or_create_tag(session, name)
        if tag.id in linked:
            continue
        linked.add(tag.id or 0)
        session.add(RecipeTag(recipe_id=recipe_id, tag_id=tag.id or 0))

    # SPEC.md section 6.2: taxonomy is derived from the saved lines.
    pairs = [
        (line.amount_g, ingredient)
        for line, ingredient in zip(payload.ingredients, ingredients, strict=True)
    ]
    recipe.auto_protein_source = taxonomy.detect_protein_source(pairs)
    recipe.auto_carb_base = taxonomy.detect_carb_base(pairs)
    session.add(recipe)


@router.get("", response_model=list[RecipeSummary])
def list_recipes(
    q: str | None = Query(default=None, description="Suche in Titel, Tags, Beschreibung"),
    tag: list[str] | None = Query(default=None, description="Mehrfachauswahl, UND-verknüpft"),
    sort: str = Query(default=SORT_NEWEST),
    session: Session = Depends(get_session),
) -> list[RecipeSummary]:
    """List recipes, filtered by search text and tags (SPEC.md section 9.1)."""
    if sort not in SORT_OPTIONS:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"sort muss einer von {', '.join(sorted(SORT_OPTIONS))} sein.",
        )

    recipes = list(session.exec(select(Recipe)).all())

    if tag:
        wanted = {name.strip().casefold() for name in tag if name.strip()}
        if wanted:
            matching: list[Recipe] = []
            for recipe in recipes:
                names = {t.name.casefold() for t in _tags(session, recipe.id or 0)}
                if wanted <= names:
                    matching.append(recipe)
            recipes = matching

    if q:
        needle = q.strip().casefold()
        if needle:
            matching = []
            for recipe in recipes:
                haystack = " ".join(
                    [
                        recipe.title,
                        recipe.description or "",
                        *[t.name for t in _tags(session, recipe.id or 0)],
                    ]
                ).casefold()
                if needle in haystack:
                    matching.append(recipe)
            recipes = matching

    summaries = [_summary(session, recipe) for recipe in recipes]

    if sort == SORT_NAME:
        summaries.sort(key=lambda item: item.title.casefold())
    elif sort in {SORT_KCAL, "kcal_per_serving"}:
        summaries.sort(key=lambda item: item.macros.per_serving.kcal)
    else:
        # Newest first; created_at is stored as UTC (see models.utcnow).
        summaries.sort(key=lambda item: item.created_at, reverse=True)
    return summaries


@router.post("", response_model=RecipeRead, status_code=status.HTTP_201_CREATED)
def create_recipe(
    payload: RecipeWrite, session: Session = Depends(get_session)
) -> RecipeRead:
    """Create a recipe including its tags, lines and steps."""
    ingredients = _validate_ingredients(session, payload)
    now: datetime = utcnow()
    recipe = Recipe(
        title=payload.title,
        description=payload.description,
        servings=payload.servings,
        created_at=now,
        updated_at=now,
    )
    session.add(recipe)
    session.commit()
    session.refresh(recipe)
    _write_children(session, recipe, payload, ingredients)
    session.commit()
    session.refresh(recipe)
    return _detail(session, recipe)


@router.get("/{recipe_id}", response_model=RecipeRead)
def read_recipe(recipe_id: int, session: Session = Depends(get_session)) -> RecipeRead:
    """Return one recipe with ingredients, steps and tags."""
    return _detail(session, get_recipe_or_404(session, recipe_id))


@router.put("/{recipe_id}", response_model=RecipeRead)
def update_recipe(
    recipe_id: int, payload: RecipeWrite, session: Session = Depends(get_session)
) -> RecipeRead:
    """Replace a recipe's editable data (SPEC.md section 7)."""
    recipe = get_recipe_or_404(session, recipe_id)
    ingredients = _validate_ingredients(session, payload)
    recipe.title = payload.title
    recipe.description = payload.description
    recipe.servings = payload.servings
    recipe.updated_at = utcnow()
    _write_children(session, recipe, payload, ingredients)
    session.commit()
    session.refresh(recipe)
    return _detail(session, recipe)


@router.delete("/{recipe_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_recipe(recipe_id: int, session: Session = Depends(get_session)) -> None:
    """Delete a recipe and cascade to its lines, steps and tag links.

    SPEC.md section 5: deletion is blocked while *active* cook sessions exist,
    so a running cooking run can never lose its recipe.
    """
    recipe = get_recipe_or_404(session, recipe_id)
    active = cook_sessions.active_sessions_for_recipe(session, recipe_id)
    if active:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=(
                "Das Rezept kann nicht gelöscht werden, solange "
                f"{len(active)} aktive Kochsession(en) existieren. "
                "Brich die Sessions zuerst ab."
            ),
        )
    # Bulk DELETE statements are issued immediately and in order. Relying on
    # the session's unit of work would be unsafe here: without ORM
    # relationships declared on the models it has no dependency information and
    # may emit `DELETE FROM recipe` before the children, which the
    # foreign_keys=ON pragma (SPEC.md section 2) then rejects.
    # Stored mealprep containers come first: they reference the recipe (both
    # the session split and the section 9.6 manual arrangement, where only
    # `recipe_id` is set), so they would otherwise block this delete. A
    # container whose recipe is gone has no ingredient basis for its expiry
    # date (section 6.5) and would be meaningless in the inventory.
    session.exec(delete(BatchContainer).where(BatchContainer.recipe_id == recipe_id))  # type: ignore[call-overload]
    # Finished and cancelled sessions of this recipe go with it — an orphaned
    # session without its recipe could never be finished (SPEC.md section 5).
    session.exec(delete(RecipeTag).where(RecipeTag.recipe_id == recipe_id))  # type: ignore[call-overload]
    session.exec(delete(RecipeStep).where(RecipeStep.recipe_id == recipe_id))  # type: ignore[call-overload]
    session.exec(delete(RecipeIngredient).where(RecipeIngredient.recipe_id == recipe_id))  # type: ignore[call-overload]
    cook_sessions.delete_sessions_for_recipe(session, recipe_id)
    session.flush()
    stored_image = recipe.image_path
    session.delete(recipe)
    session.commit()
    # The image file is removed only after the database commit succeeded.
    images.delete(stored_image)


@router.post(
    "/{recipe_id}/cook-sessions",
    response_model=CookSessionRead,
    status_code=status.HTTP_201_CREATED,
)
def start_cook_session(
    recipe_id: int,
    payload: CookSessionStart | None = None,
    session: Session = Depends(get_session),
) -> CookSessionRead:
    """Start a cook session and snapshot the recipe's ingredients.

    SPEC.md sections 6.4 and 7: the snapshot lives in `CookSessionIngredient`,
    so later overrides never change the base recipe. CHANGES.md C5 makes the
    body optional: without one the snapshot uses the recipe's own amounts, with
    `{"scale_factor": 2.0}` it starts with the scaled ones.
    """
    recipe = get_recipe_or_404(session, recipe_id)
    if not _lines(session, recipe_id):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Dieses Rezept hat keine Zutaten.",
        )
    factor = payload.scale_factor if payload is not None else 1.0
    cook_session = cook_sessions.start_session(
        session, recipe, scale_factor=factor
    )
    return cook_sessions.build_read(session, cook_session, recipe)


@router.post("/{recipe_id}/image", response_model=ImageUploadRead)
async def upload_recipe_image(
    recipe_id: int,
    file: UploadFile = File(...),
    session: Session = Depends(get_session),
) -> ImageUploadRead:
    """Upload a recipe photo and store it as optimised WebP (SPEC.md section 2)."""
    recipe = get_recipe_or_404(session, recipe_id)
    try:
        data = await uploads.read_limited(file, images.MAX_UPLOAD_BYTES)
    except uploads.UploadTooLarge as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Das Bild darf höchstens 10 MB groß sein.",
        ) from exc
    if not data:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Die Datei ist leer.",
        )
    try:
        path, size = images.store(data)
    except images.ImagePipelineError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)
        ) from exc

    previous = recipe.image_path
    recipe.image_path = path
    recipe.updated_at = utcnow()
    session.add(recipe)
    session.commit()
    session.refresh(recipe)
    images.delete(previous)

    return ImageUploadRead(
        image_path=recipe.image_path,
        image_url=images.public_url(recipe.image_path) or "",
        bytes=size,
    )


@router.delete("/{recipe_id}/image", response_model=RecipeRead)
def delete_recipe_image(
    recipe_id: int, session: Session = Depends(get_session)
) -> RecipeRead:
    """Remove a recipe photo ("Entfernen" in the editor, SPEC.md section 9.3)."""
    recipe = get_recipe_or_404(session, recipe_id)
    previous = recipe.image_path
    recipe.image_path = None
    recipe.updated_at = utcnow()
    session.add(recipe)
    session.commit()
    session.refresh(recipe)
    images.delete(previous)
    return _detail(session, recipe)
