"""Server-side store for the AI import settings (SPEC.md section 6.8).

One JSON file next to the database, 0600, written atomically. It is kept out of
SQLite on purpose: then `/export` never contains the API key and `/import` can
never overwrite it.

TODO(ANNahme): "Keystore" = serverseitige 0600-Datei, nicht der Android
Keystore – der Pi ruft das LLM auf, nicht das Handy.
"""

from __future__ import annotations

import ipaddress
import json
import os
import tempfile
from dataclasses import asdict, dataclass
from pathlib import Path
from urllib.parse import urlsplit

from app.db import DATA_DIR

KEYSTORE_FILE = DATA_DIR / "keystore.json"

# SPEC.md section 6.8: OpenRouter is the preset provider.
DEFAULT_BASE_URL = "https://openrouter.ai/api/v1"


@dataclass
class AiSettings:
    base_url: str = DEFAULT_BASE_URL
    model: str = ""
    api_key: str = ""
    # Phase 8: speech-to-text for the video import, with its own key so the
    # chat key never reaches the transcription host.
    # TODO(ANNahme): OpenRouter serves /audio/transcriptions (multipart,
    # OpenAI-compatible, e.g. openai/whisper-1), so it is the preset here too.
    transcribe_base_url: str = DEFAULT_BASE_URL
    transcribe_model: str = ""
    transcribe_api_key: str = ""


def normalise_base_url(value: str) -> str:
    """Validate a provider URL; raises ValueError with a German message.

    https anywhere; plain http only to loopback/private addresses (local models
    in the home network).
    """
    url = value.strip().rstrip("/")
    parts = urlsplit(url)
    if parts.scheme not in ("http", "https") or not parts.hostname:
        raise ValueError("Bitte eine Adresse mit https:// angeben.")
    if parts.query or parts.fragment or parts.username or parts.password:
        raise ValueError("Die Adresse darf keine Zugangsdaten, ? oder # enthalten.")
    if parts.scheme == "http" and not _is_local(parts.hostname):
        raise ValueError("http:// ist nur für lokale Adressen erlaubt, sonst https://.")
    return url


def _is_local(host: str) -> bool:
    # TODO(ANNahme): no DNS lookup, so http only to "localhost" or a private/
    # loopback IP literal; names like pi.local need https or their IP.
    if host == "localhost":
        return True
    try:
        address = ipaddress.ip_address(host)
    except ValueError:
        return False
    return address.is_loopback or address.is_private


def load(path: Path | None = None) -> AiSettings:
    """The stored settings, or the defaults when nothing was saved yet."""
    path = path or KEYSTORE_FILE
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (FileNotFoundError, json.JSONDecodeError):
        # A corrupt file is treated like a missing one: the user re-enters it.
        return AiSettings()
    return AiSettings(
        base_url=str(data.get("base_url") or DEFAULT_BASE_URL),
        model=str(data.get("model") or ""),
        api_key=str(data.get("api_key") or ""),
        transcribe_base_url=str(data.get("transcribe_base_url") or DEFAULT_BASE_URL),
        transcribe_model=str(data.get("transcribe_model") or ""),
        transcribe_api_key=str(data.get("transcribe_api_key") or ""),
    )


def save(settings: AiSettings, path: Path | None = None) -> None:
    """Write atomically (temp file + rename) with 0600 permissions."""
    path = path or KEYSTORE_FILE
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=".keystore-")
    try:
        os.chmod(tmp, 0o600)  # mkstemp already uses 0600; this states it.
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            json.dump(asdict(settings), handle)
        os.replace(tmp, path)
    except BaseException:
        Path(tmp).unlink(missing_ok=True)
        raise


def clear(path: Path | None = None) -> None:
    (path or KEYSTORE_FILE).unlink(missing_ok=True)
