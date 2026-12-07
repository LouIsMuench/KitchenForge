"""Read an ingredient's nutrition from a label photo (SPEC.md sections 6.7, 7).

Writes nothing: the values pre-fill the ingredient form, where the user checks
them against the label before saving.
"""

from __future__ import annotations

from fastapi import APIRouter, File, HTTPException, UploadFile
from starlette.concurrency import run_in_threadpool

from app.routers.recipe_import import _configured, _unprocessable, _webp
from app.schemas import LabelReading, ModelAnswer
from app.services import label_import, llm

router = APIRouter(prefix="/api/label-import", tags=["label-import"])

MAX_IMAGES = 2  # nutrition table + optional front


@router.post("", response_model=LabelReading)
async def read_label(
    images_in: list[UploadFile] = File(default=[], alias="images"),
) -> LabelReading:
    settings = _configured()
    if not images_in or len(images_in) > MAX_IMAGES:
        raise _unprocessable("Bitte ein Foto der Nährwerttabelle (und optional der Vorderseite) wählen.")
    webp = await _webp(images_in)
    try:
        return await run_in_threadpool(label_import.read_label, settings, webp)
    except llm.LlmError as exc:
        raise HTTPException(exc.status_code, exc.message) from None



@router.post("/answer", response_model=LabelReading)
def parse_label_answer(payload: ModelAnswer) -> LabelReading:
    """The APK called the model itself; parse and check its answer here."""
    try:
        return label_import.parse_label(payload.answer)
    except llm.LlmError as exc:
        raise HTTPException(exc.status_code, exc.message) from None
