"""AI import settings (SPEC.md sections 6.8, 7, 9.9 – phase 6).

The API key is write-only: no response, log line or error text carries it.
"""

from __future__ import annotations

from fastapi import APIRouter, HTTPException, Response, status

from app.schemas import AiModel, AiModelList, AiPrompt, AiPrompts, AiSettingsRead, AiSettingsWrite, AiTestResult
from app.services import keystore, label_import, llm, recipe_import

router = APIRouter(prefix="/api/ai-settings", tags=["ai-settings"])

NOT_CONFIGURED = "KI-Import nicht eingerichtet."
# TODO(ANNahme): SPEC names no key format; 500 chars without whitespace.
MAX_KEY_LENGTH = 500


def _hint(key: str) -> str | None:
    # TODO(ANNahme): no hint for keys under 8 chars – 4 of them is half the key.
    return key[-4:] if len(key) >= 8 else None


def _read(settings: keystore.AiSettings) -> AiSettingsRead:
    return AiSettingsRead(
        base_url=settings.base_url,
        model=settings.model,
        key_set=bool(settings.api_key),
        key_hint=_hint(settings.api_key),
        transcribe_base_url=settings.transcribe_base_url,
        transcribe_model=settings.transcribe_model,
        transcribe_key_set=bool(settings.transcribe_api_key),
        transcribe_key_hint=_hint(settings.transcribe_api_key),
    )


def _merge(url_in: str | None, key_in: str | None, url: str, key: str) -> tuple[str, str]:
    """Apply one provider's URL + key change; raises the router's 422s."""
    new_key = (key_in or "").strip()
    # Checked here, not in Pydantic, so the 422 never echoes the key.
    if len(new_key) > MAX_KEY_LENGTH or any(c.isspace() for c in new_key):
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "API-Key ist ungültig formatiert.")
    try:
        new_url = keystore.normalise_base_url(url_in) if url_in is not None else url
    except ValueError as exc:
        # Our own fixed German text, never user input.
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc)) from None
    if new_url != url and key and not new_key:
        # SPEC 6.8: a stored key must never be sent to a new provider.
        # TODO(ANNahme): only enforced when a key is stored – otherwise there is
        # nothing to leak.
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            "Bitte API-Key für den neuen Anbieter neu eingeben.",
        )
    return new_url, new_key or key


@router.get("", response_model=AiSettingsRead)
def get_settings() -> AiSettingsRead:
    return _read(keystore.load())


@router.put("", response_model=AiSettingsRead)
def put_settings(payload: AiSettingsWrite) -> AiSettingsRead:
    current = keystore.load()
    base_url, api_key = _merge(payload.base_url, payload.api_key, current.base_url, current.api_key)
    t_url, t_key = _merge(
        payload.transcribe_base_url,
        payload.transcribe_api_key,
        current.transcribe_base_url,
        current.transcribe_api_key,
    )
    updated = keystore.AiSettings(
        base_url=base_url,
        model=(payload.model.strip() if payload.model is not None else current.model),
        api_key=api_key,
        transcribe_base_url=t_url,
        transcribe_model=(
            payload.transcribe_model.strip()
            if payload.transcribe_model is not None
            else current.transcribe_model
        ),
        transcribe_api_key=t_key,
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


@router.get("/prompts", response_model=AiPrompts)
def prompts() -> AiPrompts:
    """Prompts and schemas for the APK, which calls the model itself; one
    source for both paths."""
    return AiPrompts(
        label=AiPrompt(prompt=label_import.PROMPT, response_format=label_import.RESPONSE_FORMAT,
                       max_tokens=label_import.MAX_TOKENS),
        recipe=AiPrompt(prompt=recipe_import.PROMPT, response_format=recipe_import.RESPONSE_FORMAT,
                        max_tokens=recipe_import.MAX_TOKENS),
    )
