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

# SPEC.md section 4: the detail page scales portions between 0.5x and 10x, and
# section 8 requires those limits to be enforced. CHANGES.md C5 hands the same
# factor to the cook session, so the two share one definition.
MIN_SCALE_FACTOR = 0.5
MAX_SCALE_FACTOR = 10.0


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
    # The snapshot's baseline amount, so the UI can strike it through when the
    # cook deviated (SPEC.md section 9.4). It is the recipe amount times
    # `scale_factor` (CHANGES.md C5), never part of the session row.
    original_amount_g: float
    # Only meaningful once the session is completed; rounded like section 6.1.
    contribution_per_100g: MacroRead | None = None


class CookSessionStart(BaseModel):
    """Body of POST /api/recipes/{id}/cook-sessions (CHANGES.md C5).

    The detail screen scales portions between 0.5x and 10x (SPEC.md section 4);
    the factor it was showing travels along so the session snapshots the scaled
    amounts instead of the recipe's own. Default 1.0 keeps the body optional.
    """

    model_config = ConfigDict(extra="forbid")

    scale_factor: float = Field(default=1.0, ge=MIN_SCALE_FACTOR, le=MAX_SCALE_FACTOR)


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
    # CHANGES.md C5: the factor the session was started with; the cook screen
    # shows a "skaliert x{f}" badge whenever it is not 1.0.
    scale_factor: float = 1.0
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


# --------------------------------------------------------------------------- #
# Pantry (SPEC.md sections 6.6, 7 and 9.7)
# --------------------------------------------------------------------------- #


class PantryItemWrite(BaseModel):
    """POST/PATCH body for a pantry entry (SPEC.md sections 7 and 9.7).

    Section 9.7 lists "Menge (optional), MHD (optional)", so both fields may be
    absent; an ingredient in the pantry without either means "is there".
    """

    model_config = ConfigDict(extra="forbid")

    ingredient_id: int
    quantity_g: float | None = Field(default=None, gt=0, le=1_000_000)
    expires_at: date | None = None


class PantryItemUpdate(BaseModel):
    """PATCH body for a pantry entry: every field optional.

    An explicit `null` clears the value, which is why `exclude_unset=True` (and
    not `exclude_none=True`) drives the router's update.
    """

    model_config = ConfigDict(extra="forbid")

    quantity_g: float | None = Field(default=None, gt=0, le=1_000_000)
    expires_at: date | None = None


class PantryItemRead(BaseModel):
    """A pantry entry including its nested ingredient (SPEC.md section 9.7)."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    ingredient_id: int
    quantity_g: float | None
    expires_at: date | None
    updated_at: datetime
    ingredient: IngredientRead


class MissingIngredient(BaseModel):
    """One ingredient a recipe needs but the pantry does not have (section 6.6)."""

    id: int
    name: str


class RecipeCoverage(BaseModel):
    """The pantry coverage of one recipe (SPEC.md section 6.6).

    `level` is the traffic light of section 6.6: "green" (100 %), "yellow" (1–2
    missing), "white" (>= 60 %) or "hidden" (< 60 %, filtered out by the UI).
    `priority_ingredient` carries the pantry item with the earliest `expires_at`
    that this recipe would use, which section 6.6 turns into the badge
    "verbraucht {Zutat}".
    """

    recipe_id: int
    title: str
    image_url: str | None
    servings: int
    coverage_percent: float
    total_relevant: int
    matched: int
    missing: list[MissingIngredient] = Field(default_factory=list)
    level: str
    priority_ingredient: str | None = None


# --------------------------------------------------------------------------- #
# Barcode lookup (SPEC.md sections 6.7 and 9.8)
# --------------------------------------------------------------------------- #


class BarcodeProduct(BaseModel):
    """A found barcode product, from the cache or freshly fetched (SPEC 6.7).

    A *miss* is not modelled here: section 6.7 answers "Produkt nicht gefunden /
    offline" like a 404, so the router raises instead and the UI offers the
    manual entry (section 9.8).
    """

    barcode: str
    product_name: str
    kcal_per_100g: float | None = None
    protein_per_100g: float | None = None
    carbs_per_100g: float | None = None
    fat_per_100g: float | None = None
    # "cache" | "off" — where the answer came from, for the UI hint.
    source: str = "off"
    brand: str | None = None  # search hits only


class FoodSearchResult(BaseModel):
    """One page of Open Food Facts search hits (SPEC.md section 6.7)."""

    products: list[BarcodeProduct]
    more: bool


class LabelReading(BaseModel):
    """Values read from a label photo (SPEC.md section 6.7); nothing is stored.

    `uncertain` names IngredientWrite fields to mark "Bitte prüfen"; `hints`
    are the German plausibility texts.
    """

    name: str | None = None
    brand: str | None = None
    kcal_per_100g: float | None = None
    protein_per_100g: float | None = None
    carbs_per_100g: float | None = None
    fat_per_100g: float | None = None
    per_100ml: bool = False
    uncertain: list[str] = []
    hints: list[str] = []


# --------------------------------------------------------------------------- #
# Backup (SPEC.md sections 7 and 9.9)
# --------------------------------------------------------------------------- #


class BackupSummary(BaseModel):
    """Row counts of an export/import, so the settings screen can report it."""

    ingredients: int = 0
    recipes: int = 0
    tags: int = 0
    container_profiles: int = 0
    cook_sessions: int = 0
    batches: int = 0
    pantry_items: int = 0
    barcode_cache: int = 0


class ImportResult(BaseModel):
    """Answer of POST /api/import (SPEC.md section 7)."""

    summary: BackupSummary
    # Images referenced by the dump that are not on this volume any more.
    missing_images: list[str] = Field(default_factory=list)


# --------------------------------------------------------------------------- #
# Auth (SPEC.md section 10, minimal)
# --------------------------------------------------------------------------- #


class LoginRequest(BaseModel):
    """POST /api/auth/login body: the shared household passcode (SPEC.md 10)."""

    model_config = ConfigDict(extra="forbid")

    passcode: str = Field(min_length=1, max_length=200)


class AuthStatus(BaseModel):
    """Whether a passcode protects this instance and whether we are past it.

    The frontend asks this on load: with no `KITCHENFORGE_PASSCODE` configured
    section 10 wants *no* login at all, so the distinction between "no auth" and
    "not logged in yet" has to be visible to the client.
    """

    required: bool
    authenticated: bool


# --------------------------------------------------------------------------- #
# AI import settings (SPEC.md section 6.8, phase 6)
# --------------------------------------------------------------------------- #


class AiSettingsRead(BaseModel):
    """The stored settings; the key itself is never returned."""

    base_url: str
    model: str
    key_set: bool
    key_hint: str | None
    transcribe_base_url: str
    transcribe_model: str
    transcribe_key_set: bool
    transcribe_key_hint: str | None


class AiSettingsWrite(BaseModel):
    """PUT /api/ai-settings. Omitted or empty fields keep the stored value.

    No validators here: a Pydantic error echoes its `input` (never the key) and
    prefixes "Value error," to the German text. The router validates instead.
    TODO(ANNahme): every field optional, omitted = keep (SPEC 7 says only
    "setzen").
    """

    model_config = ConfigDict(extra="ignore")

    base_url: str | None = None
    model: str | None = Field(default=None, max_length=200)
    api_key: str | None = None
    transcribe_base_url: str | None = None
    transcribe_model: str | None = Field(default=None, max_length=200)
    transcribe_api_key: str | None = None


class AiModel(BaseModel):
    id: str
    name: str
    vision: bool | None


class AiModelList(BaseModel):
    models: list[AiModel]
    hint: str | None = None


class AiTestResult(BaseModel):
    ok: bool
    message: str


# ---------------------------------------------------------------- AI import

IMPORT_UNITS = ("g", "ml", "Stück", "EL", "TL", "Prise")


class ImportDraftIngredient(BaseModel):
    """One ingredient line as the model reports it (SPEC.md section 6.8)."""

    name: str = Field(min_length=1)
    amount: float | None = None
    unit: str | None = None
    amount_g_estimate: float | None = None
    optional: bool = False

    @field_validator("unit", mode="before")
    @classmethod
    def _known_unit(cls, value: object) -> object:
        # TODO(ANNahme): an off-list unit ("Dose", "Tasse") becomes null, so the
        # gram estimate is used instead of rejecting the whole draft with 502.
        if isinstance(value, str):
            for unit in IMPORT_UNITS:
                if value.strip().lower() == unit.lower():
                    return unit
        return None


class ImportDraft(BaseModel):
    """The model's answer, always validated before use (SPEC.md section 6.8)."""

    title: str = ""
    description: str | None = None
    servings: int | None = None
    ingredients: list[ImportDraftIngredient] = []
    steps: list[str] = []
    notes: list[str] = []

    @field_validator("title", mode="before")
    @classmethod
    def _title(cls, value: object) -> object:
        return "" if value is None else value  # the user types one in the editor

    @field_validator("servings", mode="before")
    @classmethod
    def _servings(cls, value: object) -> object:
        # SPEC.md section 6.8: below 1 or missing -> 1.
        if isinstance(value, (int, float)) and not isinstance(value, bool) and value >= 1:
            return int(value)
        return 1


class ImportIngredientRead(BaseModel):
    """A draft line after matching against the catalogue and gram conversion."""

    name: str
    status: str  # "matched" | "uncertain" | "unknown"
    ingredient: IngredientRead | None
    amount_g: int | None
    estimated: bool
    is_optional: bool


class ImportDraftRead(BaseModel):
    """POST /api/recipe-import: a draft for the editor; nothing is stored."""

    title: str
    description: str | None
    servings: int
    ingredients: list[ImportIngredientRead]
    steps: list[str]
    notes: list[str]


class ImportJobCreated(BaseModel):
    """POST /api/recipe-import/video (phase 8)."""

    job_id: int


class ImportJobRead(BaseModel):
    """GET /api/recipe-import/jobs/{id}: `draft` is set once `status == "done"`."""

    id: int
    status: str  # "queued" | "running" | "done" | "failed"
    error: str | None
    draft: ImportDraftRead | None


class ModelAnswer(BaseModel):
    """The text a model returned to the phone (APK: the phone calls the AI
    itself, the Pi only parses and matches). Never carries the key."""

    answer: str = Field(max_length=200_000)


class AiPrompt(BaseModel):
    prompt: str
    response_format: dict
    max_tokens: int


class AiPrompts(BaseModel):
    label: AiPrompt
    recipe: AiPrompt
