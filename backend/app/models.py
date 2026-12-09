"""SQLModel entities (SPEC.md section 5).

Phase 1 built the recipe core: `Ingredient`, `Tag`, `RecipeTag`, `Recipe`,
`RecipeIngredient`, `RecipeStep` and `ContainerProfile`. Phase 3 added the cook
mode entities `CookSession` and `CookSessionIngredient`, phase 4 the mealprep
entity `BatchContainer`. Phase 5 completes section 5 with the pantry entities
`PantryItem` and `BarcodeCache`.
"""

from __future__ import annotations

from datetime import UTC, date, datetime

from sqlmodel import Field, SQLModel

# SPEC.md section 5: a cook session walks through these three states.
SESSION_ACTIVE = "active"
SESSION_COMPLETED = "completed"
SESSION_CANCELLED = "cancelled"

# SPEC.md section 5: a batch sits in the fridge or the freezer, which selects
# the shelf-life field section 6.5 reads.
STORAGE_FRIDGE = "fridge"
STORAGE_FREEZER = "freezer"
STORAGES = (STORAGE_FRIDGE, STORAGE_FREEZER)

# SPEC.md section 5: a container profile is either cookware (tare when
# cooking) or a storage container (tare when filling a batch).
KIND_COOKWARE = "cookware"
KIND_STORAGE = "storage"
KINDS = (KIND_COOKWARE, KIND_STORAGE)


def utcnow() -> datetime:
    """Return the current UTC timestamp.

    SQLAlchemy's SQLite DATETIME type rejects naive values when the column is
    timezone-aware (SQLModel's default for `datetime`), so timestamps are
    created aware and stored with their UTC offset. The browser converts to
    local time for display.
    """
    return datetime.now(UTC)


class Ingredient(SQLModel, table=True):
    """A food item with its nutrition values per 100 g."""

    id: int | None = Field(default=None, primary_key=True)
    name: str = Field(index=True, unique=True)  # z.B. "Hähnchenbrust, roh"
    kcal_per_100g: float
    protein_per_100g: float
    carbs_per_100g: float
    fat_per_100g: float
    piece_weight_g: float | None = None  # Stückgewicht (optional)
    shelf_life_fridge_days: int | None = None  # Haltbarkeit Kühlschrank
    shelf_life_freezer_months: int | None = None  # Haltbarkeit TK
    freezer_suitability: str | None = None  # "green" | "yellow" | "red"
    is_staple: bool = False  # Salz, Pfeffer, Öl, Mehl, Wasser
    is_carb_base: bool = False  # Sättigungsbeilage (Pasta, Reis, ...)
    barcode: str | None = None
    source: str = "manual"  # "seed" | "manual" | "off"


class Tag(SQLModel, table=True):
    """A free-form recipe tag. Uniqueness is case-insensitive (SPEC.md 6/8)."""

    id: int | None = Field(default=None, primary_key=True)
    name: str = Field(unique=True)


class RecipeTag(SQLModel, table=True):
    """Join table between recipes and tags."""

    recipe_id: int = Field(foreign_key="recipe.id", primary_key=True)
    tag_id: int = Field(foreign_key="tag.id", primary_key=True)


class Recipe(SQLModel, table=True):
    """A recipe with servings and computed taxonomy metadata."""

    id: int | None = Field(default=None, primary_key=True)
    title: str
    description: str | None = None
    servings: int  # >= 1
    image_path: str | None = None  # /app/data/images/{uuid}.webp
    auto_protein_source: str | None = None  # Zutatenname (Abschnitt 6.2)
    auto_carb_base: str | None = None  # Zutatenname
    created_at: datetime
    updated_at: datetime


class RecipeIngredient(SQLModel, table=True):
    """One ingredient line of a recipe. Amounts are always grams (SPEC.md 4)."""

    id: int | None = Field(default=None, primary_key=True)
    recipe_id: int = Field(foreign_key="recipe.id", index=True)
    ingredient_id: int = Field(foreign_key="ingredient.id")
    amount_g: float
    is_optional: bool = False
    position: int  # Reihenfolge


class RecipeStep(SQLModel, table=True):
    """One numbered preparation step."""

    id: int | None = Field(default=None, primary_key=True)
    recipe_id: int = Field(foreign_key="recipe.id", index=True)
    position: int
    text: str
    duration_seconds: int | None = None  # optional explizit


class ContainerProfile(SQLModel, table=True):
    """A tare profile for cookware and storage containers (SPEC.md section 5).

    Seeded by section 11; phase 4 adds the CRUD endpoints (section 7) and the
    management UI in the settings screen (section 9.9).
    """

    id: int | None = Field(default=None, primary_key=True)
    name: str  # z.B. "Glasbox 1L", "Topf groß"
    tare_weight_g: float
    kind: str  # "cookware" | "storage"


class CookSession(SQLModel, table=True):
    """One live cooking run of a recipe (SPEC.md sections 5 and 6.4).

    The session is isolated from the recipe: the actual amounts live in
    `CookSessionIngredient` and overrides never touch the base recipe.
    """

    id: int | None = Field(default=None, primary_key=True)
    recipe_id: int = Field(foreign_key="recipe.id")
    status: str = SESSION_ACTIVE  # "active" | "completed" | "cancelled"
    cookware_profile_id: int | None = Field(
        default=None, foreign_key="containerprofile.id"
    )
    # CHANGES.md C5: the servings factor the detail page was showing when the
    # cook mode started. The snapshot already carries the scaled amounts; this
    # column keeps the factor itself so the cook screen can label the session
    # ("skaliert ×2") without re-deriving it from rounded amounts.
    scale_factor: float = 1.0
    raw_total_weight_g: float  # Summe der Ist-Mengen
    cooked_weight_g: float | None = None  # Netto-Endgewicht (brutto - Tara)
    started_at: datetime
    finished_at: datetime | None = None


class CookSessionIngredient(SQLModel, table=True):
    """The session's own snapshot of one ingredient amount (SPEC.md section 5).

    Created when the session starts; edits only ever change this row, never the
    base `RecipeIngredient`.
    """

    id: int | None = Field(default=None, primary_key=True)
    session_id: int = Field(foreign_key="cooksession.id", index=True)
    ingredient_id: int = Field(foreign_key="ingredient.id")
    amount_g: float


class BatchContainer(SQLModel, table=True):
    """One filled storage container from the mealprep split (SPEC.md section 5).

    `expires_at` is derived by `services/shelf_life.py` from the weakest link of
    the recipe's ingredients (SPEC.md section 6.5). It is nullable because a
    dish whose ingredients all lack a shelf-life value has an unknown date —
    section 6.5 calls that "unbekannt" rather than inventing a default.
    """

    id: int | None = Field(default=None, primary_key=True)
    # TODO(ANNahme): SPEC.md section 5 declares only `cook_session_id`, but
    # section 9.6 also allows arranging mealprep manually ("oder manuell: Rezept
    # + Gewicht") and the inventory must show the recipe name. Assumed: both
    # foreign keys are nullable, a session batch sets both, a manual batch sets
    # `recipe_id` only, so the recipe name survives a session-less arrangement.
    cook_session_id: int | None = Field(
        default=None, foreign_key="cooksession.id", index=True
    )
    recipe_id: int | None = Field(default=None, foreign_key="recipe.id", index=True)
    container_profile_id: int = Field(foreign_key="containerprofile.id")
    fill_weight_g: float  # Netto-Inhalt
    storage: str  # "fridge" | "freezer"
    produced_at: datetime
    expires_at: date | None  # berechnet (Abschnitt 6.5)
    consumed: bool = False


class PantryItem(SQLModel, table=True):
    """One ingredient the household currently has in stock (SPEC.md section 5).

    The quantity and the date are both optional: "Salz ist da" is a complete
    statement, and section 6.6's coverage matcher only ever asks whether the
    ingredient is present, never how much of it. `ingredient_id` is unique, so
    an ingredient is either stocked or not — the pantry is a set, not a log.
    """

    id: int | None = Field(default=None, primary_key=True)
    ingredient_id: int = Field(foreign_key="ingredient.id", unique=True)
    quantity_g: float | None = None
    expires_at: date | None = None
    updated_at: datetime


class BarcodeCache(SQLModel, table=True):
    """The SQLite cache in front of Open Food Facts (SPEC.md sections 5, 6.7).

    Section 6.7 checks this table first and only then calls the API, with a TTL
    of 90 days. `raw_json` keeps the untrimmed product document so a later
    change in what we read out of it needs no second network call.
    """

    barcode: str = Field(primary_key=True)
    product_name: str
    kcal_per_100g: float | None
    protein_per_100g: float | None
    carbs_per_100g: float | None
    fat_per_100g: float | None
    raw_json: str
    fetched_at: datetime  # TTL: 90 Tage


# SPEC.md section 6.8 (phase 8): states of a video import job.
JOB_QUEUED = "queued"
JOB_RUNNING = "running"
JOB_DONE = "done"
JOB_FAILED = "failed"


class ImportJob(SQLModel, table=True):
    """An asynchronous video import (SPEC.md section 6.8, phase 8).

    Not part of the backup (`routers/backup.py` lists its tables explicitly):
    a job is a short-lived draft, never recipe data.
    """

    id: int | None = Field(default=None, primary_key=True)
    status: str = JOB_QUEUED
    error: str | None = None
    result_json: str | None = None  # the validated ImportDraft, unmatched
    created_at: datetime


class AppliedOp(SQLModel, table=True):
    """A write the APK's offline outbox sent with a client op-ID (stage B).

    Recorded in the same transaction as the write itself (`services/ops.py`),
    so a retried request whose answer got lost is replayed, never applied
    twice. Not part of the backup; rows older than 30 days are pruned on start.
    """

    op_id: str = Field(primary_key=True, max_length=64)
    status_code: int | None = None  # None: applied, answer not stored yet
    body: str | None = None
    created_at: datetime
