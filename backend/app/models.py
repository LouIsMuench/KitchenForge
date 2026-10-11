"""SQLModel entities (SPEC.md section 5).

Phase 1 builds the recipe core only: `Ingredient`, `Tag`, `RecipeTag`,
`Recipe`, `RecipeIngredient`, `RecipeStep` and `ContainerProfile` (the last one
is required by the section 11 seed data). `CookSession`,
`CookSessionIngredient`, `BatchContainer`, `PantryItem` and `BarcodeCache`
arrive in phases 3-5 (SPEC.md section 12).
"""

from __future__ import annotations

from datetime import UTC, datetime

from sqlmodel import Field, SQLModel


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

    Phase 1 only seeds these (SPEC.md section 11); the CRUD endpoints and the
    settings UI follow in phase 4.
    """

    id: int | None = Field(default=None, primary_key=True)
    name: str  # z.B. "Glasbox 1L", "Topf groß"
    tare_weight_g: float
    kind: str  # "cookware" | "storage"
