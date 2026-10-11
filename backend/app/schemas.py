"""Pydantic request/response models (SPEC.md section 3).

Plain Pydantic v2 models rather than SQLModel table classes, so the transport
shape stays decoupled from the database shape.
"""

from __future__ import annotations

from datetime import date, datetime

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.models import KINDS, STORAGES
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


class ContainerProfileWrite(BaseModel):
    """POST/PATCH body for a tare profile (SPEC.md sections 7 and 9.9)."""

    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=1, max_length=100)
    tare_weight_g: float = Field(ge=0)
    kind: str

    @field_validator("name")
    @classmethod
    def _strip_name(cls, value: str) -> str:
        stripped = value.strip()
        if not stripped:
            raise ValueError("Der Name darf nicht leer sein.")
        return stripped

    @field_validator("kind")
    @classmethod
    def _check_kind(cls, value: str) -> str:
        # SPEC.md section 5: "cookware" | "storage".
        if value not in KINDS:
            raise ValueError("kind muss cookware oder storage sein.")
        return value


class ContainerProfileUpdate(BaseModel):
    """PATCH body for a tare profile: every field optional."""

    model_config = ConfigDict(extra="forbid")

    name: str | None = Field(default=None, min_length=1, max_length=100)
    tare_weight_g: float | None = Field(default=None, ge=0)
    kind: str | None = None

    @field_validator("name")
    @classmethod
    def _strip_name(cls, value: str | None) -> str | None:
        if value is None:
            return None
        stripped = value.strip()
        if not stripped:
            raise ValueError("Der Name darf nicht leer sein.")
        return stripped

    @field_validator("kind")
    @classmethod
    def _check_kind(cls, value: str | None) -> str | None:
        if value is None:
            return None
        if value not in KINDS:
            raise ValueError("kind muss cookware oder storage sein.")
        return value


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


# --------------------------------------------------------------------------- #
# Mealprep (SPEC.md sections 6.5, 7 and 9.6)
# --------------------------------------------------------------------------- #


class BatchLineWrite(BaseModel):
    """One container line of a mealprep split (SPEC.md section 9.6).

    Section 6.5 stores the *net* content: the UI draws the gross weight minus
    the storage profile's tare and sends the result as `fill_weight_g`.
    """

    model_config = ConfigDict(extra="forbid")

    container_profile_id: int
    fill_weight_g: float = Field(gt=0, le=100_000)
    storage: str

    @field_validator("storage")
    @classmethod
    def _check_storage(cls, value: str) -> str:
        # SPEC.md section 5: "fridge" | "freezer".
        if value not in STORAGES:
            raise ValueError("storage muss fridge oder freezer sein.")
        return value


class BatchWrite(BaseModel):
    """Body of POST /api/cook-sessions/{id}/batches (SPEC.md section 7).

    The whole split is sent at once: the request replaces the session's previous
    containers, which is what "Dosen-Aufteilung speichern" means — a partially
    saved split would invent a state the spec never describes.

    Two arrangements exist (SPEC.md section 9.6): from a cook session
    (`cook_session_id` in the path) or manually by recipe plus weight, in which
    case `recipe_id` and `cooked_weight_g` carry the source.
    """

    model_config = ConfigDict(extra="forbid")

    batches: list[BatchLineWrite] = Field(min_length=1)
    # Only used for the manual arrangement (no session).
    recipe_id: int | None = None
    cooked_weight_g: float | None = Field(default=None, gt=0)
    # SPEC.md section 6.5: freezing a "red" ingredient needs an explicit
    # confirmation, which the UI sends once the user accepted the warning.
    confirmed_freezer_warnings: bool = False


class BatchRead(BaseModel):
    """One stored container as returned by the API (SPEC.md section 9.6)."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    cook_session_id: int | None
    container_profile_id: int
    container_name: str
    fill_weight_g: float
    storage: str
    produced_at: datetime
    expires_at: date | None
    consumed: bool
    # Context, so the inventory list needs no second request per row.
    recipe_id: int
    recipe_title: str


class BatchOverview(BaseModel):
    """The MHD preview of a dish before the split is saved (SPEC.md section 9.6).

    Carries both storages at once, because the UI shows the fridge and freezer
    date side by side while the user toggles between them.
    """

    recipe_id: int
    recipe_title: str
    recipe_servings: int
    cook_session_id: int | None = None
    cooked_weight_g: float | None
    fridge_expires_at: date | None
    freezer_expires_at: date | None
    fridge_limiting_ingredient: str | None
    freezer_limiting_ingredient: str | None
    # Ingredients the dish must not be frozen with (SPEC.md section 6.5, "🔴").
    freezer_blockers: list[str] = Field(default_factory=list)
    # The dish's ingredients with their 🟢🟡🔴 freezer scores, so section 9.6's
    # "Zutatenliste mit 🟢🟡🔴-Icons" needs no second request.
    ingredients: list[IngredientRead] = Field(default_factory=list)
    # The session's existing split, if any, so the Arrange tab can be revisited.
    batches: list[BatchRead] = Field(default_factory=list)


class BatchPatch(BaseModel):
    """Body of PATCH /api/batches/{id} (SPEC.md section 9.6).

    Only the two fields the inventory acts on: "Verbraucht" and the storage
    toggle. The weight is deliberately not editable — a container's content is
    what was weighed in, and changing it would silently break the split sum of
    section 6.5.
    """

    model_config = ConfigDict(extra="forbid")

    consumed: bool | None = None
    storage: str | None = None

    @field_validator("storage")
    @classmethod
    def _check_storage(cls, value: str | None) -> str | None:
        if value is None:
            return None
        if value not in STORAGES:
            raise ValueError("storage muss fridge oder freezer sein.")
        return value
