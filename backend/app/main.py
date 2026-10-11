"""FastAPI application entry point.

Phase 1 scope (SPEC.md section 12): the recipe core. The app creates the SQLite
schema, runs the idempotent seed (SPEC.md section 11) and serves the ingredient,
recipe and tag APIs plus the stored recipe images. Timer, cook mode, mealprep,
pantry and barcode endpoints arrive in phases 2-5.
"""

from __future__ import annotations

import os
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from sqlmodel import Session, SQLModel

from app.db import DB_PATH, engine, ensure_db_dir
from app.routers import ingredients, recipes, tags
from app.seed import run_seed
from app.services import images

# Bumped per release; surfaced in the settings screen (SPEC.md section 9.9).
APP_VERSION = "0.1.0"

# The built SvelteKit bundle. In the container the Dockerfile copies the
# frontend build here; locally it may not exist yet.
STATIC_DIR = Path(os.environ.get("KITCHENFORGE_STATIC_DIR", "/app/static"))


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    """Prepare the data directory, create the schema and seed the database."""
    ensure_db_dir()
    images.ensure_images_dir()
    # SPEC.md section 11: the seed is idempotent, so it runs on every startup.
    SQLModel.metadata.create_all(engine)
    with Session(engine) as session:
        run_seed(session)
    yield


app = FastAPI(
    title="KitchenForge",
    version=APP_VERSION,
    lifespan=lifespan,
    # SPEC.md section 3: the backend serves the frontend from the same origin,
    # so CORS stays off entirely.
)

app.include_router(ingredients.router)
app.include_router(recipes.router)
app.include_router(tags.router)


@app.get("/api/health")
def health() -> JSONResponse:
    """Liveness probe used by docker-compose and the settings screen."""
    return JSONResponse(
        {
            "status": "ok",
            "version": APP_VERSION,
            "database": DB_PATH,
        }
    )


def mount_static() -> None:
    """Serve the frontend bundle and the stored recipe images when present."""
    # Uploaded recipe photos live on the data volume, not in the frontend
    # bundle, so they get their own mount (SPEC.md section 9.0 offline caching).
    if images.IMAGES_DIR.is_dir():
        app.mount(
            "/images", StaticFiles(directory=str(images.IMAGES_DIR)), name="images"
        )
    if not STATIC_DIR.is_dir():
        return
    # html=True makes the directory serve index.html, so the SPA has a root.
    app.mount("/", StaticFiles(directory=str(STATIC_DIR), html=True), name="static")


mount_static()
