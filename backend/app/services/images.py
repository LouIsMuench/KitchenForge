"""Recipe image pipeline (SPEC.md section 2).

Uploads are validated (jpeg/png/webp, max 10 MB), rotated according to their
EXIF orientation, downscaled to a maximum width of 1200 px and stored as WebP
with quality 80 and no EXIF metadata.
"""

from __future__ import annotations

import io
import re
from pathlib import Path
from uuid import uuid4

from PIL import Image, ImageOps, UnidentifiedImageError

from app.db import DATA_DIR

MAX_UPLOAD_BYTES = 10 * 1024 * 1024  # SPEC.md section 8: max 10 MB
ALLOWED_FORMATS = {"JPEG", "PNG", "WEBP"}
MAX_WIDTH_PX = 1200  # SPEC.md section 2
WEBP_QUALITY = 80  # SPEC.md section 2

IMAGES_DIR = DATA_DIR / "images"
# `store` only ever writes `{uuid4().hex}.webp`. Anything else in `image_path`
# (a hand-edited or foreign backup) is never resolved to a file.
_IMAGE_NAME = re.compile(r"^[0-9a-f]{32}\.webp$")


class ImagePipelineError(Exception):
    """Raised for uploads that cannot be accepted. Maps to HTTP 422."""


def ensure_images_dir() -> None:
    """Create the image directory on the data volume."""
    IMAGES_DIR.mkdir(parents=True, exist_ok=True)


def to_webp(data: bytes) -> bytes:
    """Convert an uploaded image to an optimised WebP byte string."""
    try:
        with Image.open(io.BytesIO(data)) as image:
            if (image.format or "").upper() not in ALLOWED_FORMATS:
                raise ImagePipelineError(
                    "Nur JPEG, PNG und WebP werden unterstützt."
                )
            image.load()
            # Apply the EXIF orientation before the metadata is dropped, so
            # phone photos are not stored sideways.
            image = ImageOps.exif_transpose(image)
            if image.width > MAX_WIDTH_PX:
                height = max(1, round(image.height * MAX_WIDTH_PX / image.width))
                image = image.resize((MAX_WIDTH_PX, height), Image.Resampling.LANCZOS)
            # Keep transparency when the source has it; WebP supports alpha.
            has_alpha = image.mode in {"RGBA", "LA"} or (
                image.mode == "P" and "transparency" in image.info
            )
            image = image.convert("RGBA" if has_alpha else "RGB")
            buffer = io.BytesIO()
            # No `exif=` argument is passed, so no EXIF block is written.
            image.save(buffer, format="WEBP", quality=WEBP_QUALITY, method=6)
            return buffer.getvalue()
    except ImagePipelineError:
        raise
    except (UnidentifiedImageError, OSError, ValueError) as exc:
        raise ImagePipelineError("Die Datei ist kein lesbares Bild.") from exc


def store(data: bytes) -> tuple[str, int]:
    """Validate, convert and store an upload.

    Returns the stored container path and the size of the written WebP file, so
    the API can report it without re-reading the file.
    """
    ensure_images_dir()
    converted = to_webp(data)
    path = IMAGES_DIR / f"{uuid4().hex}.webp"
    path.write_bytes(converted)
    return str(path), len(converted)


def file_name(image_path: str | None) -> str | None:
    """The stored file name behind an `image_path`, or None if it is not ours.

    Only the last path segment counts (with Windows separators too, since a
    backup may come from a dev machine), and only names `store` can produce are
    accepted. This keeps a crafted path such as `/app/data/kitchenforge.db` from
    ever reaching the filesystem.
    """
    if not image_path:
        return None
    name = image_path.replace("\\", "/").rsplit("/", 1)[-1]
    return name if _IMAGE_NAME.fullmatch(name) else None


def resolve(image_path: str | None) -> Path | None:
    """The file an `image_path` refers to, always inside `IMAGES_DIR`."""
    name = file_name(image_path)
    return IMAGES_DIR / name if name else None


def delete(image_path: str | None) -> None:
    """Remove a stored image, ignoring an already missing file."""
    path = resolve(image_path)
    if path is None:
        return
    try:
        path.unlink(missing_ok=True)
    except OSError:
        # A stale or unreadable file must never block a recipe update.
        pass


def public_url(image_path: str | None) -> str | None:
    """Map the stored path to the URL the frontend loads.

    SPEC.md section 5 stores the absolute container path
    (/app/data/images/{uuid}.webp); the API exposes the file as /images/{uuid}.
    """
    name = file_name(image_path)
    return f"/images/{name}" if name else None
