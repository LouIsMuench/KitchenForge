"""AI recipe import from images and text (SPEC.md sections 6.8, 7, 8 – phase 7).

Returns a draft for the editor and writes nothing: saving goes through the
normal recipe endpoints, where the backend stays the authority on macros.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile, status
from sqlmodel import Session, select
from starlette.concurrency import run_in_threadpool

from app.db import get_session
from app.models import Ingredient
from app.routers.ai_settings import NOT_CONFIGURED
from app.schemas import ImportDraftRead
from app.services import images, keystore, llm, recipe_import, uploads

router = APIRouter(prefix="/api/recipe-import", tags=["recipe-import"])

MAX_IMAGES = 6
MAX_TEXT_CHARS = 20_000


def _unprocessable(detail: str) -> HTTPException:
    return HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, detail)


@router.post("", response_model=ImportDraftRead)
async def import_recipe(
    # TODO(ANNahme): SPEC 7 writes `images[]`; the multipart field is `images`
    # (repeated), the FastAPI convention.
    images_in: list[UploadFile] = File(default=[], alias="images"),
    text: str = Form(default=""),
    session: Session = Depends(get_session),
) -> ImportDraftRead:
    settings = keystore.load()
    if not settings.api_key or not settings.model:
        raise HTTPException(status.HTTP_409_CONFLICT, NOT_CONFIGURED)
    text = text.strip()
    if len(images_in) > MAX_IMAGES:
        raise _unprocessable(f"Höchstens {MAX_IMAGES} Bilder.")
    if len(text) > MAX_TEXT_CHARS:
        raise _unprocessable("Der Text darf höchstens 20 000 Zeichen lang sein.")
    if not images_in and not text:
        raise _unprocessable("Bitte mindestens ein Bild oder einen Text angeben.")

    webp: list[bytes] = []
    for upload in images_in:
        try:
            data = await uploads.read_limited(upload, images.MAX_UPLOAD_BYTES)
            # Downscaled and validated like a recipe photo, but never stored.
            webp.append(await run_in_threadpool(images.to_webp, data))
        except uploads.UploadTooLarge:
            raise _unprocessable("Ein Bild darf höchstens 10 MB groß sein.") from None
        except images.ImagePipelineError as exc:
            raise _unprocessable(str(exc)) from None

    try:
        # The provider may take up to 90 s; keep the event loop free meanwhile.
        draft = await run_in_threadpool(recipe_import.request_draft, settings, webp, text)
    except llm.LlmError as exc:
        raise HTTPException(exc.status_code, exc.message) from None

    if not draft.ingredients and not draft.steps:
        raise _unprocessable("Kein Rezept erkannt.")
    catalog = list(session.exec(select(Ingredient)).all())
    return recipe_import.build_draft(draft, catalog)
