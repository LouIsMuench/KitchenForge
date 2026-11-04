"""Backup export/import (SPEC.md sections 7 and 9.9).

Section 9.9 asks the settings screen for "Export (JSON)" as a download and
"Import" as an upload guarded by a dialog that says "Ersetzt alle Daten";
section 7 calls the same two operations a "Vollständiger JSON-Dump".

"Vollständig" is taken literally: the dump carries every table of section 5 in
insertion order, and the import is a replace, not a merge — it empties the
database and re-inserts the dump inside one transaction, so a failed import
cannot leave a half-written database behind. Recipe images are *not* copied:
the dump keeps each `image_path`, and the import reports which of those files
are missing on this volume so the user learns what did not come across.
Imported image paths are rebased onto this volume's image directory; a path that
`images.store` could not have written is dropped, so a crafted dump can never
point a later image deletion at another file.
"""

from __future__ import annotations

import json
from datetime import date, datetime

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile, status
from fastapi.responses import Response
from sqlalchemy import delete
from sqlmodel import Session, select

from app.db import get_session
from app.models import (
    BarcodeCache,
    BatchContainer,
    ContainerProfile,
    CookSession,
    CookSessionIngredient,
    Ingredient,
    PantryItem,
    Recipe,
    RecipeIngredient,
    RecipeStep,
    RecipeTag,
    Tag,
)
from app.schemas import BackupSummary, ImportResult
from app.services import images, uploads

router = APIRouter(prefix="/api", tags=["backup"])

# The dump format version, so a future change stays detectable.
BACKUP_FORMAT_VERSION = 1
# TODO(ANNahme): SPEC.md names no import limit. A single household's dump is a
# few MB at most; 25 MB leaves ample headroom without letting an upload exhaust
# the Pi's RAM.
MAX_IMPORT_BYTES = 25 * 1024 * 1024

# SPEC.md section 5 order matters: parents must be inserted before the children
# that reference them, or SQLite's foreign keys reject the row.
TABLE_ORDER = [
    "ingredients",
    "tags",
    "recipes",
    "recipe_tags",
    "recipe_ingredients",
    "recipe_steps",
    "container_profiles",
    "cook_sessions",
    "cook_session_ingredients",
    "batches",
    "pantry_items",
    "barcode_cache",
]

MODEL_BY_TABLE = {
    "ingredients": Ingredient,
    "tags": Tag,
    "recipes": Recipe,
    "recipe_tags": RecipeTag,
    "recipe_ingredients": RecipeIngredient,
    "recipe_steps": RecipeStep,
    "container_profiles": ContainerProfile,
    "cook_sessions": CookSession,
    "cook_session_ingredients": CookSessionIngredient,
    "batches": BatchContainer,
    "pantry_items": PantryItem,
    "barcode_cache": BarcodeCache,
}

# Columns that SQLModel maps as JSON-serialised types and need converting back.
DATE_FIELDS = {"expires_at"}
DATETIME_FIELDS = {"updated_at", "created_at", "started_at", "finished_at", "produced_at", "fetched_at"}


def _row_to_dict(row) -> dict:
    """Serialise one ORM row to plain JSON types (dates as ISO strings)."""
    data = row.model_dump()
    for key, value in data.items():
        if isinstance(value, (date, datetime)):
            data[key] = value.isoformat()
    return data


def _row_from_dict(table: str, data: dict):
    """Build a model instance from a dump row, parsing the date strings back."""
    model = MODEL_BY_TABLE[table]
    parsed = dict(data)
    for field in DATE_FIELDS:
        if parsed.get(field):
            try:
                parsed[field] = date.fromisoformat(parsed[field])
            except (TypeError, ValueError) as exc:
                raise HTTPException(
                    status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                    detail=f"Ungültiges Datum in {table}.{field}.",
                ) from exc
    for field in DATETIME_FIELDS:
        if parsed.get(field):
            try:
                parsed[field] = datetime.fromisoformat(parsed[field])
            except (TypeError, ValueError) as exc:
                raise HTTPException(
                    status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                    detail=f"Ungültiger Zeitstempel in {table}.{field}.",
                ) from exc
    try:
        return model(**parsed)
    except (TypeError, ValueError) as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=f"Zeile in {table} passt nicht zum Datenmodell.",
        ) from exc


def build_dump(session: Session) -> dict:
    """The complete JSON dump of the database (SPEC.md sections 7, 9.9)."""
    tables = {
        table: [_row_to_dict(row) for row in session.exec(select(MODEL_BY_TABLE[table])).all()]
        for table in TABLE_ORDER
    }
    return {
        "format": "kitchenforge-backup",
        "version": BACKUP_FORMAT_VERSION,
        "exported_at": datetime.now().astimezone().isoformat(),
        "tables": tables,
    }


def summarise(dump: dict) -> BackupSummary:
    """Count the rows of a dump for the import confirmation message."""
    tables = dump.get("tables", {})
    return BackupSummary(
        ingredients=len(tables.get("ingredients", [])),
        recipes=len(tables.get("recipes", [])),
        tags=len(tables.get("tags", [])),
        container_profiles=len(tables.get("container_profiles", [])),
        cook_sessions=len(tables.get("cook_sessions", [])),
        batches=len(tables.get("batches", [])),
        pantry_items=len(tables.get("pantry_items", [])),
        barcode_cache=len(tables.get("barcode_cache", [])),
    )


def _validate_dump(dump: object) -> dict:
    """Reject anything that is not a KitchenForge dump before touching the DB."""
    if not isinstance(dump, dict):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Die Datei ist kein KitchenForge-Backup.",
        )
    if dump.get("format") != "kitchenforge-backup":
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Die Datei ist kein KitchenForge-Backup.",
        )
    if not isinstance(dump.get("tables"), dict):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Dem Backup fehlt der Tabellen-Abschnitt.",
        )
    return dump


def _referenced_images(dump: dict) -> list[str]:
    """The image file names a dump points at (SPEC.md section 5 `image_path`)."""
    names: list[str] = []
    for row in dump.get("tables", {}).get("recipes", []):
        path = row.get("image_path")
        if not path:
            continue
        name = path.replace("\\", "/").rsplit("/", 1)[-1]
        if name:
            names.append(name)
    return names


def _rebase_image_path(row: dict) -> dict:
    """Point a recipe row's `image_path` at this volume, or drop it."""
    if not row.get("image_path"):
        return row
    path = images.resolve(row["image_path"])
    return {**row, "image_path": str(path) if path is not None else None}


def replace_database(session: Session, dump: dict) -> ImportResult:
    """Replace the whole database with a dump (SPEC.md sections 7, 9.9).

    Deletion runs in reverse dependency order, insertion in the order of
    section 5. The caller wraps this in one transaction.
    """
    # Children first, so no foreign key complains.
    for table in reversed(TABLE_ORDER):
        session.exec(delete(MODEL_BY_TABLE[table]))

    tables = dump["tables"]
    for table in TABLE_ORDER:
        rows = tables.get(table, [])
        if not rows:
            continue
        for row in rows:
            if table == "recipes":
                row = _rebase_image_path(row)
            session.add(_row_from_dict(table, row))
        # SQLModel defines foreign keys but no ORM relationships, so the unit of
        # work cannot infer the insertion order on its own. Flushing after every
        # table forces section 5's parent-before-child order instead of letting
        # SQLAlchemy pick one (which fails the FK check on `recipe_tag`).
        session.flush()

    missing = [
        name
        for name in _referenced_images(dump)
        if not (images.IMAGES_DIR / name).is_file()
    ]
    return ImportResult(summary=summarise(dump), missing_images=missing)


@router.get("/export")
def export_backup(session: Session = Depends(get_session)) -> Response:
    """Download the full database as JSON (SPEC.md sections 7, 9.9)."""
    dump = build_dump(session)
    body = json.dumps(dump, ensure_ascii=False, indent=2)
    stamp = datetime.now().strftime("%Y%m%d-%H%M")
    return Response(
        content=body.encode("utf-8"),
        media_type="application/json",
        headers={
            "Content-Disposition": f'attachment; filename="kitchenforge-{stamp}.json"'
        },
    )


@router.post("/import", response_model=ImportResult)
async def import_backup(
    file: UploadFile = File(...),
    session: Session = Depends(get_session),
) -> ImportResult:
    """Replace all data with an uploaded dump (SPEC.md sections 7, 9.9).

    The confirmation dialog ("Ersetzt alle Daten") is the client's job; the
    server re-validates the file anyway, because a backup restore is the one
    operation that can destroy a database.
    """
    try:
        raw = await uploads.read_limited(file, MAX_IMPORT_BYTES)
    except uploads.UploadTooLarge as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Das Backup darf höchstens 25 MB groß sein.",
        ) from exc
    try:
        parsed = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Die Datei ist kein gültiges JSON.",
        ) from exc

    dump = _validate_dump(parsed)
    result = replace_database(session, dump)
    # One commit at the very end: the replace is all-or-nothing.
    session.commit()
    return result
