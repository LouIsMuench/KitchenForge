"""OpenAI-compatible chat client (SPEC.md section 6.8).

Phase 6 needs the model list and a connection test; phase 7 adds image prompts
and the structured `ImportDraft` answer on top of `chat()`.

The API key must never reach a log line, an error message or a host other than
`base_url`. Therefore every error text below is a fixed string, and redirects
are refused: urllib would otherwise forward the Authorization header to the
redirect target.
"""

from __future__ import annotations

import json
import time
import urllib.error
import urllib.request
import uuid
from dataclasses import dataclass

from app.services.keystore import AiSettings

CHAT_TIMEOUT_SECONDS = 90.0
MODELS_TIMEOUT_SECONDS = 15.0
MODELS_CACHE_SECONDS = 10 * 60
USER_AGENT = "KitchenForge/1.0 (self-hosted, private use)"


class LlmError(Exception):
    """A provider failure, carrying the HTTP status and German text for the UI."""

    def __init__(self, status_code: int, message: str, upstream: int | None = None) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.message = message
        self.upstream = upstream  # the provider's HTTP status, if it sent one


@dataclass(frozen=True)
class ModelInfo:
    id: str
    name: str
    vision: bool | None


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):  # noqa: ANN002, ANN003
        return None  # the 3xx then surfaces as an HTTPError


_opener = urllib.request.build_opener(_NoRedirect)


def _open(request: urllib.request.Request, timeout: float) -> bytes:
    """The single network seam (tests monkeypatch this)."""
    with _opener.open(request, timeout=timeout) as response:
        return response.read()


def _call(
    settings: AiSettings,
    path: str,
    body: dict | None,
    timeout: float,
    raw: tuple[bytes, str] | None = None,
) -> dict:
    """`body` is sent as JSON; `raw` = (bytes, content type) for anything else."""
    headers = {"User-Agent": USER_AGENT, "Accept": "application/json"}
    if settings.api_key:
        headers["Authorization"] = f"Bearer {settings.api_key}"
    data = None
    if body is not None:
        headers["Content-Type"] = "application/json"
        data = json.dumps(body).encode("utf-8")
    if raw is not None:
        data, headers["Content-Type"] = raw
    request = urllib.request.Request(
        settings.base_url + path, data=data, headers=headers
    )
    # TODO(ANNahme): SPEC 8 gives texts, not statuses. Upstream 401/403 become
    # our 502 because our own 401 means "Nicht angemeldet" (passcode).
    try:
        raw = _open(request, timeout)
    except urllib.error.HTTPError as exc:
        if exc.code in (401, 403):
            raise LlmError(502, "API-Key ungültig.") from None
        if exc.code == 429:
            raise LlmError(429, "Limit erreicht, später erneut versuchen.") from None
        raise LlmError(
            502, f"Anbieter antwortete mit Fehler {exc.code}.", upstream=exc.code
        ) from None
    except (urllib.error.URLError, TimeoutError, OSError):
        raise LlmError(504, "Anbieter nicht erreichbar.") from None
    try:
        payload = json.loads(raw.decode("utf-8", errors="replace"))
    except json.JSONDecodeError:
        payload = None
    if not isinstance(payload, dict):
        raise LlmError(502, "Antwort des Modells nicht lesbar.")
    return payload


def chat(
    settings: AiSettings,
    messages: list[dict],
    max_tokens: int,
    response_format: dict | None = None,
) -> str:
    """One chat completion; returns the first choice's text (may be empty).

    With `response_format`, a provider that rejects it (400) gets exactly one
    retry without it (SPEC.md section 6.8); the prompt asks for JSON anyway.
    """
    body = {"model": settings.model, "messages": messages, "max_tokens": max_tokens}
    try:
        payload = _call(
            settings,
            "/chat/completions",
            body | ({"response_format": response_format} if response_format else {}),
            CHAT_TIMEOUT_SECONDS,
        )
    except LlmError as exc:
        if not response_format or exc.upstream != 400:
            raise
        payload = _call(settings, "/chat/completions", body, CHAT_TIMEOUT_SECONDS)
    try:
        content = payload["choices"][0]["message"].get("content")
    except (KeyError, IndexError, TypeError, AttributeError):
        raise LlmError(502, "Antwort des Modells nicht lesbar.") from None
    return content if isinstance(content, str) else ""


def transcribe(settings: AiSettings, wav: bytes) -> str:
    """Speech-to-text via `{transcribe_base_url}/audio/transcriptions` (phase 8).

    Uses only the transcribe_* fields, so the chat key never leaves for this host.
    """
    target = AiSettings(base_url=settings.transcribe_base_url, api_key=settings.transcribe_api_key)
    boundary = "kitchenforge" + uuid.uuid4().hex
    crlf = "\r\n"
    head = crlf.join([
        f"--{boundary}",
        'Content-Disposition: form-data; name="model"',
        "",
        settings.transcribe_model,
        f"--{boundary}",
        'Content-Disposition: form-data; name="file"; filename="audio.wav"',
        "Content-Type: audio/wav",
        "",
        "",
    ])
    parts = [head.encode(), wav, f"{crlf}--{boundary}--{crlf}".encode()]
    payload = _call(
        target,
        "/audio/transcriptions",
        None,
        CHAT_TIMEOUT_SECONDS,
        raw=(b"".join(parts), f"multipart/form-data; boundary={boundary}"),
    )
    text = payload.get("text")
    if not isinstance(text, str):
        raise LlmError(502, "Antwort der Transkription nicht lesbar.")
    return text.strip()


def test_connection(settings: AiSettings) -> None:
    """Mini completion; success = a parseable answer (short replies may be empty)."""
    chat(settings, [{"role": "user", "content": "Antworte nur mit OK"}], max_tokens=5)


test_connection.__test__ = False  # not a pytest test despite its name


# base_url -> (fetched_at, models). Failures are never cached.
_models_cache: dict[str, tuple[float, list[ModelInfo]]] = {}


def reset_models_cache() -> None:
    _models_cache.clear()


def parse_models(payload: dict) -> list[ModelInfo]:
    """Read `/models` tolerantly: only `data[].id` is required."""
    models = []
    for entry in payload.get("data") or []:
        if not isinstance(entry, dict) or not isinstance(entry.get("id"), str):
            continue
        modalities = (entry.get("architecture") or {}).get("input_modalities")
        vision = "image" in modalities if isinstance(modalities, list) else None
        name = entry.get("name")
        models.append(
            ModelInfo(id=entry["id"], name=name if isinstance(name, str) else entry["id"], vision=vision)
        )
    return models


def filter_models(models: list[ModelInfo], q: str) -> list[ModelInfo]:
    """Substring of id or name, case-insensitive; vision models first."""
    needle = q.strip().lower()
    hits = [m for m in models if needle in m.id.lower() or needle in m.name.lower()]
    # Stable sort: true first, then false/null in provider order.
    return sorted(hits, key=lambda m: m.vision is not True)


def list_models(settings: AiSettings) -> list[ModelInfo]:
    cached = _models_cache.get(settings.base_url)
    if cached and time.monotonic() - cached[0] < MODELS_CACHE_SECONDS:
        return cached[1]
    models = parse_models(_call(settings, "/models", None, MODELS_TIMEOUT_SECONDS))
    _models_cache[settings.base_url] = (time.monotonic(), models)
    return models
