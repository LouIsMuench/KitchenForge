"""AI import settings (SPEC.md sections 6.8, 7, 9.9 – phase 6).

The API key is write-only: no response, log line or error text carries it.
"""

from __future__ import annotations

from fastapi import APIRouter, HTTPException, Response, status

from app.schemas import AiModel, AiModelList, AiSettingsRead, AiSettingsWrite, AiTestResult
from app.services import keystore, llm

router = APIRouter(prefix="/api/ai-settings", tags=["ai-settings"])

NOT_CONFIGURED = "KI-Import nicht eingerichtet."
# TODO(ANNahme): SPEC names no key format; 500 chars without whitespace.
MAX_KEY_LENGTH = 500


def _read(settings: keystore.AiSettings) -> AiSettingsRead:
    key = settings.api_key
    return AiSettingsRead(
        base_url=settings.base_url,
        model=settings.model,
        key_set=bool(key),
        # TODO(ANNahme): no hint for keys under 8 chars – 4 of them is half the key.
        key_hint=key[-4:] if len(key) >= 8 else None,
    )


@router.get("", response_model=AiSettingsRead)
def get_settings() -> AiSettingsRead:
    return _read(keystore.load())


@router.put("", response_model=AiSettingsRead)
def put_settings(payload: AiSettingsWrite) -> AiSettingsRead:
    current = keystore.load()
    new_key = (payload.api_key or "").strip()
    # Checked here, not in Pydantic, so the 422 never echoes the key.
    if len(new_key) > MAX_KEY_LENGTH or any(c.isspace() for c in new_key):
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "API-Key ist ungültig formatiert.")
    try:
        base_url = (
            keystore.normalise_base_url(payload.base_url)
            if payload.base_url is not None
            else current.base_url
        )
    except ValueError as exc:
        # Our own fixed German text, never user input.
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc)) from None
    if base_url != current.base_url and current.api_key and not new_key:
        # SPEC 6.8: a stored key must never be sent to a new provider.
        # TODO(ANNahme): only enforced when a key is stored – otherwise there is
        # nothing to leak.
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            "Bitte API-Key für den neuen Anbieter neu eingeben.",
        )
    updated = keystore.AiSettings(
        base_url=base_url,
        model=(payload.model.strip() if payload.model is not None else current.model),
        api_key=new_key or current.api_key,
    )
    keystore.save(updated)
    return _read(updated)


@router.delete("", status_code=status.HTTP_204_NO_CONTENT)
def delete_settings() -> Response:
    keystore.clear()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/models", response_model=AiModelList)
def search_models(q: str = "") -> AiModelList:
    # TODO(ANNahme): searches the *stored* base_url (with the stored key), so a
    # new provider must be saved first; every provider error becomes the hint.
    try:
        models = llm.list_models(keystore.load())
    except llm.LlmError:
        # SPEC 6.8: no /models → empty list + hint; a typed ID is always allowed.
        return AiModelList(
            models=[],
            hint="Modellliste nicht verfügbar – Modell-ID bitte selbst eintragen.",
        )
    return AiModelList(
        models=[AiModel(id=m.id, name=m.name, vision=m.vision) for m in llm.filter_models(models, q)]
    )


@router.post("/test", response_model=AiTestResult)
def test_settings() -> AiTestResult:
    settings = keystore.load()
    # TODO(ANNahme): SPEC 8 "ohne Key/Modell → 409"; a keyless local model
    # (Ollama) therefore needs any dummy key.
    if not settings.api_key or not settings.model:
        raise HTTPException(status.HTTP_409_CONFLICT, NOT_CONFIGURED)
    try:
        llm.test_connection(settings)
    except llm.LlmError as exc:
        raise HTTPException(exc.status_code, exc.message) from None
    return AiTestResult(ok=True, message=f"Verbindung zu {settings.model} funktioniert.")
