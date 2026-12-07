"""AI recipe import from images and text (SPEC.md sections 6.8, 7, 8 – phase 7).

Returns a draft for the editor and writes nothing: saving goes through the
normal recipe endpoints, where the backend stays the authority on macros.
"""

from __future__ import annotations

import shutil
import tempfile
from pathlib import Path

from fastapi import (
    APIRouter,
    BackgroundTasks,
    Depends,
    File,
    Form,
    HTTPException,
    UploadFile,
    status,
)
from sqlmodel import Session, select
from starlette.concurrency import run_in_threadpool

from app.db import get_session
from app.models import JOB_DONE, ImportJob, Ingredient
from app.routers.ai_settings import NOT_CONFIGURED
from app.schemas import ImportDraft, ImportDraftRead, ImportJobCreated, ImportJobRead, ModelAnswer
from app.services import images, keystore, llm, recipe_import, uploads, video

router = APIRouter(prefix="/api/recipe-import", tags=["recipe-import"])

MAX_IMAGES = 6
MAX_TEXT_CHARS = 20_000


def _unprocessable(detail: str) -> HTTPException:
    return HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, detail)


def _configured() -> keystore.AiSettings:
    settings = keystore.load()
    if not settings.api_key or not settings.model:
        raise HTTPException(status.HTTP_409_CONFLICT, NOT_CONFIGURED)
    return settings


def _checked_text(text: str, images_in: list[UploadFile], required: bool) -> str:
    text = text.strip()
    if len(images_in) > MAX_IMAGES:
        raise _unprocessable(f"Höchstens {MAX_IMAGES} Bilder.")
    if len(text) > MAX_TEXT_CHARS:
        raise _unprocessable("Der Text darf höchstens 20 000 Zeichen lang sein.")
    if required and not images_in and not text:
        raise _unprocessable("Bitte mindestens ein Bild oder einen Text angeben.")
    return text


async def _webp(images_in: list[UploadFile]) -> list[bytes]:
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
    return webp


@router.post("", response_model=ImportDraftRead)
async def import_recipe(
    # TODO(ANNahme): SPEC 7 writes `images[]`; the multipart field is `images`
    # (repeated), the FastAPI convention.
    images_in: list[UploadFile] = File(default=[], alias="images"),
    text: str = Form(default=""),
    session: Session = Depends(get_session),
) -> ImportDraftRead:
    settings = _configured()
    text = _checked_text(text, images_in, required=True)
    webp = await _webp(images_in)

    try:
        # The provider may take up to 90 s; keep the event loop free meanwhile.
        draft = await run_in_threadpool(recipe_import.request_draft, settings, webp, text)
    except llm.LlmError as exc:
        raise HTTPException(exc.status_code, exc.message) from None

    return _matched(draft, session)


def _matched(draft: ImportDraft, session: Session) -> ImportDraftRead:
    if not draft.ingredients and not draft.steps:
        raise _unprocessable("Kein Rezept erkannt.")
    catalog = list(session.exec(select(Ingredient)).all())
    return recipe_import.build_draft(draft, catalog)


@router.post("/answer", response_model=ImportDraftRead)
def import_answer(payload: ModelAnswer, session: Session = Depends(get_session)) -> ImportDraftRead:
    """The APK called the model itself; validate and match its answer here."""
    try:
        draft = recipe_import.parse_answer(payload.answer)
    except llm.LlmError as exc:
        raise HTTPException(exc.status_code, exc.message) from None
    return _matched(draft, session)


@router.post("/video", response_model=ImportJobCreated, status_code=status.HTTP_202_ACCEPTED)
async def import_video(
    background: BackgroundTasks,
    video_in: UploadFile = File(alias="video"),
    images_in: list[UploadFile] = File(default=[], alias="images"),
    text: str = Form(default=""),
    session: Session = Depends(get_session),
) -> ImportJobCreated:
    """Phase 8: start an asynchronous video import; poll the job for the draft."""
    _configured()
    text = _checked_text(text, images_in, required=False)
    webp = await _webp(images_in)

    workdir = Path(tempfile.mkdtemp(prefix="kitchenforge-video-"))
    try:
        target = workdir / "input"  # fixed name: the client's filename is never used
        try:
            await uploads.save_limited(video_in, video.MAX_BYTES, target)
        except uploads.UploadTooLarge:
            raise _unprocessable("Das Video darf höchstens 100 MB groß sein.") from None
        with target.open("rb") as handle:
            fmt = video.sniff_format(handle.read(12))
        if fmt is None:
            raise _unprocessable("Bitte ein MP4- oder WebM-Video wählen.")
        try:
            duration, has_audio = await run_in_threadpool(video.probe, target, fmt)
        except video.VideoError as exc:
            raise _unprocessable(exc.message) from None
        if duration > video.MAX_SECONDS:
            raise _unprocessable("Das Video darf höchstens 3 Minuten lang sein.")
        job = video.create_job(session)
    except BaseException:
        # Before the task exists nobody else will delete the upload.
        shutil.rmtree(workdir, ignore_errors=True)
        raise
    background.add_task(video.run_job, job.id, workdir, fmt, has_audio, text, webp)
    return ImportJobCreated(job_id=job.id)


@router.get("/jobs/{job_id}", response_model=ImportJobRead)
def get_job(job_id: int, session: Session = Depends(get_session)) -> ImportJobRead:
    job = session.get(ImportJob, job_id)
    if job is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Import nicht gefunden.")
    draft = None
    if job.status == JOB_DONE and job.result_json:
        # Matched now, not when the job ran: the catalogue may have changed since.
        catalog = list(session.exec(select(Ingredient)).all())
        draft = recipe_import.build_draft(ImportDraft.model_validate_json(job.result_json), catalog)
    return ImportJobRead(id=job.id, status=job.status, error=job.error, draft=draft)
