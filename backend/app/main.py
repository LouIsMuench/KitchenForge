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
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from sqlmodel import Session, SQLModel
from starlette.exceptions import HTTPException
from starlette.types import Scope
from starlette.responses import Response

from app.db import DB_PATH, apply_migrations, engine, ensure_db_dir
from app.routers import (
    ai_settings,
    auth,
    backup,
    barcode,
    batches,
    container_profiles,
    cook_sessions,
    ingredients,
    label_import,
    pantry,
    recipe_import,
    recipes,
    tags,
)
from app.seed import run_seed
from app.services import images, ops, video

# Bumped per release; surfaced in the settings screen (SPEC.md section 9.9).
APP_VERSION = "0.3.0"

# The built SvelteKit bundle. In the container the Dockerfile copies the
# frontend build here; locally it may not exist yet.
STATIC_DIR = Path(os.environ.get("KITCHENFORGE_STATIC_DIR", "/app/static"))

# Origin of the bundled frontend inside the Android APK (apk/capacitor.config.ts).
APK_ORIGIN = "http://localhost"


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    """Prepare the data directory, create the schema and seed the database."""
    ensure_db_dir()
    images.ensure_images_dir()
    # SPEC.md section 11: the seed is idempotent, so it runs on every startup.
    SQLModel.metadata.create_all(engine)
    # create_all adds tables, never columns: pick up columns a later release
    # introduced (CHANGES.md C5) without touching the existing rows.
    apply_migrations()
    with Session(engine) as session:
        run_seed(session)
        video.fail_unfinished_jobs(session)
        ops.prune(session)
    yield


app = FastAPI(
    title="KitchenForge",
    version=APP_VERSION,
    lifespan=lifespan,
    # SPEC.md section 3: the backend serves the frontend from the same origin;
    # CORS is enabled only for the APK origin below (SPEC.md section 2).
)

app.include_router(ingredients.router)
app.include_router(recipes.router)
app.include_router(tags.router)
# Phase 3 (SPEC.md section 12): cook mode.
app.include_router(cook_sessions.router)
app.include_router(container_profiles.router)
# Phase 4 (SPEC.md section 12): mealprep — the container split and its inventory.
app.include_router(batches.router)
# Phase 5 (SPEC.md section 12): pantry, barcode, backup and the optional passcode.
app.include_router(pantry.router)
app.include_router(barcode.router)
app.include_router(barcode.search_router)
app.include_router(backup.router)
app.include_router(auth.router)
# Phase 6 (SPEC.md section 12): AI import settings.
app.include_router(ai_settings.router)
# Phase 7: AI recipe import (image/text → editor draft).
app.include_router(recipe_import.router)
app.include_router(label_import.router)
# Stage B (SPEC.md section 2): replays a write the APK's outbox retries. Inside
# the passcode check, so a replay needs the same login as the write.
app.add_middleware(ops.OpIdMiddleware)
# SPEC.md section 10: when KITCHENFORGE_PASSCODE is set, this guards every /api
# route; when it is not, the middleware is a pass-through.
app.add_middleware(auth.PasscodeMiddleware)
# The Android APK (SPEC.md section 2) bundles the frontend and runs it at
# http://localhost (Capacitor, androidScheme "http"), calling this server by
# its home-network IP. Only that exact origin is allowed; the browser PWA is
# same-origin and unaffected. Added last so it wraps the passcode middleware
# and answers preflights itself.
app.add_middleware(
    CORSMiddleware,
    allow_origins=[APK_ORIGIN],
    allow_methods=["*"],
    allow_headers=["Content-Type", "X-Op-Id"],
)


@app.get("/api/health")
def health() -> JSONResponse:
    """Liveness probe used by docker-compose and the settings screen."""
    return JSONResponse(
        {
            # Identity marker: the APK probes a home-network IP and must tell
            # the Pi apart from any other device answering there.
            "app": "kitchenforge",
            "status": "ok",
            "version": APP_VERSION,
            "database": DB_PATH,
        }
    )


class SpaStaticFiles(StaticFiles):
    """Static files with an SPA fallback.

    SPEC.md section 3: the frontend is a client-side SPA. A hard reload of a deep
    link such as `/zutaten` or `/rezepte/1` must serve the app shell, not a 404 —
    `StaticFiles(html=True)` alone only maps directories to their `index.html`,
    so without this fallback every non-prerendered route breaks on reload and in
    an installed PWA. Unknown paths under `/api` and `/images` are mounted
    separately and never reach this class.
    """

    async def get_response(self, path: str, scope: Scope) -> Response:
        try:
            return await super().get_response(path, scope)
        except HTTPException as exc:
            if exc.status_code != 404:
                raise
            # Guard on the URL path, not the filesystem `path`: the latter is
            # OS-normalised (backslashes on Windows) and would not match.
            # Never mask API or image 404s with the HTML shell — a mistyped API
            # path must stay a JSON 404, not a 200 carrying index.html.
            url_path = scope.get("path", "/")
            if url_path == "/api" or url_path.startswith(("/api/", "/images/")):
                raise
            # Fall back to the adapter's SPA shell, keeping a 200 so the client
            # router can take over.
            return await super().get_response("index.html", scope)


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
    # html=True serves index.html for directory requests; the SPA fallback above
    # covers deep links that were not prerendered.
    app.mount("/", SpaStaticFiles(directory=str(STATIC_DIR), html=True), name="static")


mount_static()
