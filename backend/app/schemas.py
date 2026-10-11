"""Pydantic request/response models (SPEC.md section 3).

Plain Pydantic v2 models rather than SQLModel table classes, so the transport
shape stays decoupled from the database shape.
"""

from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, field_validator

# SPEC.md section 8: timers longer than 24 h are rejected.
MAX_DURATION_SECONDS = 24 * 60 * 60


# --------------------------------------------------------------------------- #
# Ingredients
# --------------------------------------------------------------------------- #


class IngredientBase(BaseModel):
    """Editable ingredient fields (SPEC.md section 5)."""

    name: str = Field(min_length=1, max_length=200)
    kcal_per_100g: float = Field(ge=0)
    protein_per_100g: float = Field(ge=0)
    carbs_per_100g: float = Field(ge=0)
    fat_per_100g: float = Field(ge=0)
    piece_weight_g: float | None = Field(default=None, gt=0)
    shelf_life_fridge_days: int | None = Field(default=None, ge=0)
    shelf_life_freezer_months: int | None = Field(default=None, ge=0)
    freezer_suitability: str | None = None
    is_staple: bool = False
    is_carb_base: bool = False
    barcode: str | None = None

    @field_validator("name")
    @classmethod
    def _strip_name(cls, value: str) -> str:
        stripped = value.strip()
        if not stripped:
            raise ValueError("Der Name darf nicht leer sein.")
        return stripped

    @field_validator("freezer_suitability")
    @classmethod
    def _check_suitability(cls, value: str | None) -> str | None:
        # SPEC.md section 5: the freezer score is one of three traffic lights.
        if value in (None, ""):
            return None
        if value not in {"green", "yellow", "red"}:
            raise ValueError("freezer_suitability muss green, yellow oder red sein.")
        return value


class IngredientCreate(IngredientBase):
    """POST /api/ingredients body."""

    # SPEC.md section 5 defaults the source to "manual"; the barcode flow in
    # phase 5 sets "off".
    source: str = "manual"


class IngredientUpdate(BaseModel):
    """PATCH /api/ingredients/{id} body: every field is optional."""

    model_config = ConfigDict(extra="forbid")

    name: str | None = Field(default=None, min_length=1, max_length=200)
    kcal_per_100g: float | None = Field(default=None, ge=0)
    protein_per_100g: float | None = Field(default=None, ge=0)
    carbs_per_100g: float | None = Field(default=None, ge=0)
    fat_per_100g: float | None = Field(default=None, ge=0)
    piece_weight_g: float | None = Field(default=None, gt=0)
    shelf_life_fridge_days: int | None = Field(default=None, ge=0)
    shelf_life_freezer_months: int | None = Field(default=None, ge=0)
    freezer_suitability: str | None = None
    is_staple: bool | None = None
    is_carb_base: bool | None = None
    barcode: str | None = None

    @field_validator("name")
    @classmethod
    def _strip_name(cls, value: str | None) -> str | None:
        if value is None:
            return None
        stripped = value.strip()
        if not stripped:
            raise ValueError("Der Name darf nicht leer sein.")
        return stripped

    @field_validator("freezer_suitability")
    @classmethod
    def _check_suitability(cls, value: str | None) -> str | None:
        if value in (None, ""):
            return None
        if value not in {"green", "yellow", "red"}:
            raise ValueError("freezer_suitability muss green, yellow oder red sein.")
        return value


class IngredientRead(IngredientBase):
    """Ingredient as returned by the API."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    source: str


# --------------------------------------------------------------------------- #
# Tags
# --------------------------------------------------------------------------- #


class TagCreate(BaseModel):
    """POST /api/tags body."""

    name: str = Field(min_length=1, max_length=60)

    @field_validator("name")
    @classmethod
    def _strip_name(cls, value: str) -> str:
        stripped = value.strip()
        if not stripped:
            raise ValueError("Der Name darf nicht leer sein.")
        return stripped


class TagRead(BaseModel):
    """Tag as returned by the API."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str


# --------------------------------------------------------------------------- #
# Recipes
# --------------------------------------------------------------------------- #


class RecipeIngredientInput(BaseModel):
    """One ingredient line in a recipe write request. Amount is grams."""

    ingredient_id: int
    amount_g: float = Field(gt=0, le=100_000)
    is_optional: bool = False


class RecipeStepInput(BaseModel):
    """One preparation step in a recipe write request."""

    text: str = Field(min_length=1)
    duration_seconds: int | None = Field(
        default=None, gt=0, le=MAX_DURATION_SECONDS
    )

    @field_validator("text")
    @classmethod
    def _strip_text(cls, value: str) -> str:
        stripped = value.strip()
        if not stripped:
            raise ValueError("Der Schritttext darf nicht leer sein.")
        return stripped


class RecipeWrite(BaseModel):
    """POST/PUT body for a recipe (SPEC.md sections 5 and 9.3).

    SPEC.md section 8 forbids saving a recipe without a title or without at
    least one ingredient, so both are enforced here as well as in the UI.
    """

    title: str = Field(min_length=1, max_length=200)
    description: str | None = None
    servings: int = Field(ge=1, le=100)
    tags: list[str] = Field(default_factory=list)
    ingredients: list[RecipeIngredientInput] = Field(min_length=1)
    steps: list[RecipeStepInput] = Field(default_factory=list)

    @field_validator("title")
    @classmethod
    def _strip_title(cls, value: str) -> str:
        stripped = value.strip()
        if not stripped:
            raise ValueError("Der Titel darf nicht leer sein.")
        return stripped


class MacroRead(BaseModel):
    """Rounded macro values. kcal is whole, P/C/F carry one decimal (SPEC 4)."""

    kcal: float
    protein: float
    carbs: float
    fat: float


class MacrosRead(BaseModel):
    """Total and per-portion macros of a recipe (SPEC.md section 6.1)."""

    total: MacroRead
    per_serving: MacroRead


class RecipeIngredientRead(BaseModel):
    """A recipe line including the nested ingredient for live recalculation."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    ingredient_id: int
    amount_g: float
    is_optional: bool
    position: int
    ingredient: IngredientRead
    # Line contribution, so the client can show per-line values without
    # duplicating section 6.1 maths.
    contribution: MacroRead


class RecipeStepRead(BaseModel):
    """A preparation step as returned by the API."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    position: int
    text: str
    duration_seconds: int | None


class RecipeSummary(BaseModel):
    """List item for the overview grid (SPEC.md section 9.1)."""

    id: int
    title: str
    description: str | None
    servings: int
    image_path: str | None
    image_url: str | None
    auto_protein_source: str | None
    auto_carb_base: str | None
    created_at: datetime
    updated_at: datetime
    tags: list[TagRead]
    macros: MacrosRead


class RecipeRead(RecipeSummary):
    """Full recipe detail (SPEC.md section 9.2)."""

    ingredients: list[RecipeIngredientRead]
    steps: list[RecipeStepRead]


class ImageUploadRead(BaseModel):
    """Answer of POST /api/recipes/{id}/image."""

    image_path: str
    image_url: str
    bytes: int


# --------------------------------------------------------------------------- #
# Container profiles (tare)
# --------------------------------------------------------------------------- #


class ContainerProfileRead(BaseModel):
    """A tare profile as returned by the API (SPEC.md section 5)."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    tare_weight_g: float
    kind: str


# --------------------------------------------------------------------------- #
# Cook mode (SPEC.md section 6.4)
# --------------------------------------------------------------------------- #


class CookSessionIngredientRead(BaseModel):
    """One ingredient line of a cook session with its snapshot amount."""

    id: int
    ingredient_id: int
    amount_g: float
    ingredient: IngredientRead
    # The recipe's original amount, so the UI can strike it through when the
    # cook deviated (SPEC.md section 9.4). Never part of the session row.
    original_amount_g: float
    # Only meaningful once the session is completed; rounded like section 6.1.
    contribution_per_100g: MacroRead | None = None


class CookSessionRead(BaseModel):
    """A cook session (SPEC.md sections 7 and 9.4)."""

    id: int
    recipe_id: int
    recipe_title: str
    status: str
    cookware_profile_id: int | None
    raw_total_weight_g: float
    cooked_weight_g: float | None
    started_at: datetime
    finished_at: datetime | None
    ingredients: list[CookSessionIngredientRead]
    macros: MacrosRead
    cooked_macros_per_100g: MacroRead | None = None
    servings: int
    # The recipe's original total raw weight, used by the "raw vs actual" hint.
    recipe_total_weight_g: float
    # The recipe's preparation steps. Not part of the session snapshot (SPEC.md
    # section 6.4 only snapshots quantities) — they are read-only instructions
    # and are carried along so the cook screen needs a single request.
    steps: list[RecipeStepRead] = Field(default_factory=list)


class CookSessionIngredientPatch(BaseModel):
    """One override in PATCH /api/cook-sessions/{id}.

    Amounts are the session's actual grams; the base recipe stays untouched
    (SPEC.md section 6.4).
    """

    model_config = ConfigDict(extra="forbid")

    id: int
    amount_g: float = Field(gt=0, le=100_000)


class CookSessionPatch(BaseModel):
    """Body of PATCH /api/cook-sessions/{id} (SPEC.md sections 6.4 and 9.4).

    Every field is optional: the app autosaves overrides while cooking and
    finishes the session from the completion card.
    """

    model_config = ConfigDict(extra="forbid")

    status: str | None = None
    cookware_profile_id: int | None = None
    ingredients: list[CookSessionIngredientPatch] | None = None
    # Gross weight including the cookware; the net weight is derived from the
    # selected profile's tare (SPEC.md section 6.4).
    gross_weight_g: float | None = Field(default=None, gt=0)

    @field_validator("status")
    @classmethod
    def _check_status(cls, value: str | None) -> str | None:
        if value is None:
            return None
        if value not in {"active", "completed", "cancelled"}:
            raise ValueError("status muss active, completed oder cancelled sein.")
        return value
