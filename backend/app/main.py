"""FastAPI application entry point.

Phase 0 scope (SPEC.md section 12): the app boots, serves /api/health and
serves the built frontend as static files. Business routers and models arrive
in later phases.
"""

from __future__ import annotations

import os
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles

from app.db import DB_PATH, ensure_db_dir

# Bumped per release; surfaced in the settings screen (SPEC.md section 9.9).
APP_VERSION = "0.1.0"

# The built SvelteKit bundle. In the container the Dockerfile copies the
# frontend build here; locally it may not exist yet.
STATIC_DIR = Path(os.environ.get("KITCHENFORGE_STATIC_DIR", "/app/static"))


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    """Prepare the data directory before the app accepts requests."""
    ensure_db_dir()
    yield


app = FastAPI(
    title="KitchenForge",
    version=APP_VERSION,
    lifespan=lifespan,
    # SPEC.md section 3: the backend serves the frontend from the same origin,
    # so CORS stays off entirely.
)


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
    """Serve the frontend bundle when it is present."""
    if not STATIC_DIR.is_dir():
        return
    # html=True makes the directory serve index.html, so the SPA has a root.
    app.mount("/", StaticFiles(directory=str(STATIC_DIR), html=True), name="static")


mount_static()
