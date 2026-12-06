# KitchenForge container image (SPEC.md section 3).
# Multi-stage: build the SvelteKit frontend, then let the backend serve the
# static bundle from the same origin.
#
# TODO(ANNahme): SPEC.md section 2 requires Python 3.11+ and section 12 puts the
# app on a Raspberry Pi 4 (ARM64). Assumed python:3.12-slim as the runtime base
# because it has the broadest wheel coverage for SQLModel/SQLAlchemy/Pillow,
# and assumed node:22-slim because SvelteKit requires Node >= 18.13.

# ---------- Stage 1: frontend build ----------
# The bundle is plain HTML/JS/CSS, so build it on the builder's own platform:
# a cross-build for the Pi (buildx --platform linux/arm64) then runs Node
# natively instead of under QEMU. Building on the 2 GB Pi itself ran it out of
# memory during `vite build`.
FROM --platform=$BUILDPLATFORM node:22-slim AS frontend-build

WORKDIR /build

# Install dependencies first so the layer is cached across source changes.
COPY frontend/package.json frontend/package-lock.json* ./
RUN npm ci

COPY frontend/ ./
RUN npm run build

# ---------- Stage 2: runtime ----------
FROM python:3.12-slim AS runtime

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    KITCHENFORGE_DB_PATH=/app/data/kitchenforge.db \
    KITCHENFORGE_STATIC_DIR=/app/static

WORKDIR /app

# SPEC.md section 2/6.8 (phase 8): ffmpeg + ffprobe for the video import.
RUN apt-get update \
    && apt-get install -y --no-install-recommends ffmpeg \
    && rm -rf /var/lib/apt/lists/*

COPY backend/requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt

COPY backend/app ./app

# The built SPA is served by FastAPI as static files (SPEC.md section 3).
COPY --from=frontend-build /build/build /app/static

# SPEC.md section 2: the SQLite database lives on the /app/data volume.
RUN mkdir -p /app/data

# Run unprivileged; /app/data must stay writable by this user.
RUN useradd --create-home --uid 10001 kitchenforge \
    && chown -R kitchenforge:kitchenforge /app
USER kitchenforge

EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
    CMD python -c "import urllib.request,sys; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:8000/api/health', timeout=3).status == 200 else 1)"

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
