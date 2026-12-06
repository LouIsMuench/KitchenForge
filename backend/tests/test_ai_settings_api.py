"""Phase 6 DoD (SPEC.md section 12): AI settings, keystore, model search, test.

All HTTP to the provider is mocked through `llm._open`; no key, no network.
"""

from __future__ import annotations

import io
import json
import os
import stat
import urllib.error

import pytest
from fastapi.testclient import TestClient

from app.services import keystore, llm

KEY = "sk-or-v1-secret-abcd1234"

OPENROUTER_MODELS = {
    "data": [
        {"id": "openai/gpt-4o-mini", "name": "OpenAI: GPT-4o-mini",
         "architecture": {"input_modalities": ["text", "image"]}},
        {"id": "meta/llama-3-8b", "name": "Meta: Llama 3 8B",
         "architecture": {"input_modalities": ["text"]}},
        {"id": "google/gemini-flash", "name": "Google: Gemini Flash",
         "architecture": {"input_modalities": ["image", "text"]}},
    ]
}
OPENAI_MODELS = {"object": "list", "data": [{"id": "gpt-4o"}, {"id": "whisper-1"}, {"id": "gpt-4o-mini"}]}


@pytest.fixture(autouse=True)
def _clean_keystore():
    keystore.clear()
    llm.reset_models_cache()
    yield
    keystore.clear()
    llm.reset_models_cache()


TRANSCRIBE_DEFAULTS = {
    "transcribe_base_url": "https://openrouter.ai/api/v1", "transcribe_model": "",
    "transcribe_key_set": False, "transcribe_key_hint": None,
}
T_KEY = "sk-transcribe-key-7777"


def test_transcription_key_is_separate_and_write_only(client: TestClient) -> None:
    _save(client, api_key=KEY, model="m")
    saved = _save(client, transcribe_api_key=T_KEY, transcribe_model="openai/whisper-1")
    assert (saved["key_hint"], saved["transcribe_key_hint"]) == ("1234", "7777")
    assert T_KEY not in client.get("/api/ai-settings").text
    assert T_KEY not in client.get("/api/export").text
    stored = keystore.load()
    assert (stored.api_key, stored.transcribe_api_key) == (KEY, T_KEY)
    # SPEC 6.8 rule applies to the transcription provider too.
    response = client.put("/api/ai-settings", json={"transcribe_base_url": "https://api.openai.com/v1"})
    assert response.status_code == 422 and T_KEY not in response.text


def _http_error(code: int) -> urllib.error.HTTPError:
    return urllib.error.HTTPError("https://x", code, "err", {}, io.BytesIO(b"leak " + KEY.encode()))


def _save(client: TestClient, **body) -> dict:
    response = client.put("/api/ai-settings", json=body)
    assert response.status_code == 200, response.text
    return response.json()


def test_defaults_without_a_file(client: TestClient) -> None:
    assert client.get("/api/ai-settings").json() == {
        "base_url": "https://openrouter.ai/api/v1", "model": "", "key_set": False, "key_hint": None,
        **TRANSCRIBE_DEFAULTS,
    }


def test_key_is_stored_but_never_returned_or_exported(client: TestClient) -> None:
    saved = _save(client, base_url="https://openrouter.ai/api/v1/", api_key=KEY, model="x/y")
    assert saved == {"base_url": "https://openrouter.ai/api/v1", "model": "x/y", "key_set": True, "key_hint": "1234",
                     **TRANSCRIBE_DEFAULTS}
    assert KEY not in client.get("/api/ai-settings").text
    assert KEY not in client.get("/api/export").text
    assert json.loads(keystore.KEYSTORE_FILE.read_text())["api_key"] == KEY


@pytest.mark.skipif(os.name == "nt", reason="POSIX file modes only")
def test_keystore_file_is_0600(client: TestClient) -> None:
    _save(client, api_key=KEY)
    assert stat.S_IMODE(keystore.KEYSTORE_FILE.stat().st_mode) == 0o600


def test_empty_key_keeps_the_stored_one(client: TestClient) -> None:
    _save(client, api_key=KEY, model="a")
    assert _save(client, api_key="", model="b")["key_hint"] == "1234"
    assert keystore.load().api_key == KEY


def test_base_url_change_without_new_key_is_rejected(client: TestClient) -> None:
    _save(client, api_key=KEY)
    response = client.put("/api/ai-settings", json={"base_url": "https://api.openai.com/v1"})
    assert response.status_code == 422
    assert response.json()["detail"] == "Bitte API-Key für den neuen Anbieter neu eingeben."
    assert keystore.load().base_url == "https://openrouter.ai/api/v1"
    # With a new key it goes through.
    _save(client, base_url="https://api.openai.com/v1", api_key="sk-new-key-9999")


@pytest.mark.parametrize("url", [
    "http://api.example.com/v1", "ftp://x", "https://user:pw@host/v1", "not a url",
])
def test_bad_base_urls_are_rejected(client: TestClient, url: str) -> None:
    response = client.put("/api/ai-settings", json={"base_url": url})
    assert response.status_code == 422
    # A plain German sentence for the toast, not a Pydantic list.
    assert isinstance(response.json()["detail"], str)


@pytest.mark.parametrize("url", [
    "http://localhost:11434/v1", "http://192.168.1.20:1234/v1", "http://127.0.0.1/v1",
])
def test_http_allowed_for_local_models(client: TestClient, url: str) -> None:
    assert _save(client, base_url=url)["base_url"] == url


def test_invalid_key_error_does_not_echo_the_key(client: TestClient) -> None:
    response = client.put("/api/ai-settings", json={"api_key": KEY + " x"})
    assert response.status_code == 422
    assert KEY not in response.text


def test_free_typed_model_id_is_saved(client: TestClient) -> None:
    assert _save(client, model="  my-local/model:latest ")["model"] == "my-local/model:latest"


def test_delete_removes_everything(client: TestClient) -> None:
    _save(client, api_key=KEY, model="m")
    assert client.delete("/api/ai-settings").status_code == 204
    assert not keystore.KEYSTORE_FILE.exists()
    assert client.get("/api/ai-settings").json()["key_set"] is False


def test_model_search_openrouter_style(client: TestClient, calls) -> None:
    calls.reply = json.dumps(OPENROUTER_MODELS).encode()
    body = client.get("/api/ai-settings/models").json()
    # Vision first, provider order kept otherwise.
    assert [m["id"] for m in body["models"]] == ["openai/gpt-4o-mini", "google/gemini-flash", "meta/llama-3-8b"]
    assert body["models"][2]["vision"] is False
    # Matches the name too, case-insensitive.
    assert [m["id"] for m in client.get("/api/ai-settings/models?q=GEMINI").json()["models"]] == ["google/gemini-flash"]
    # No key stored → no Authorization header (OpenRouter lists without one).
    assert calls[0].get_header("Authorization") is None
    # Cached: two searches, one request.
    assert len(calls) == 1


def test_model_search_openai_style(client: TestClient, calls) -> None:
    _save(client, base_url="https://api.openai.com/v1", api_key=KEY)
    calls.reply = json.dumps(OPENAI_MODELS).encode()
    models = client.get("/api/ai-settings/models?q=4o").json()["models"]
    assert models == [
        {"id": "gpt-4o", "name": "gpt-4o", "vision": None},
        {"id": "gpt-4o-mini", "name": "gpt-4o-mini", "vision": None},
    ]
    assert calls[0].full_url == "https://api.openai.com/v1/models"
    assert calls[0].get_header("Authorization") == f"Bearer {KEY}"


def test_model_search_unavailable_gives_hint(client: TestClient, calls) -> None:
    calls.reply = _http_error(404)
    body = client.get("/api/ai-settings/models").json()
    assert body["models"] == [] and body["hint"]


def test_connection_test_needs_key_and_model(client: TestClient) -> None:
    assert client.post("/api/ai-settings/test").status_code == 409


def test_connection_test_success(client: TestClient, calls) -> None:
    _save(client, api_key=KEY, model="openai/gpt-4o-mini")
    calls.reply = json.dumps({"choices": [{"message": {"content": ""}}]}).encode()
    response = client.post("/api/ai-settings/test")
    assert response.status_code == 200 and response.json()["ok"] is True
    sent = json.loads(calls[0].data)
    assert calls[0].full_url.endswith("/chat/completions")
    assert sent["model"] == "openai/gpt-4o-mini" and sent["max_tokens"] == 5


@pytest.mark.parametrize("reply,code,text", [
    (_http_error(401), 502, "API-Key ungültig."),
    (_http_error(403), 502, "API-Key ungültig."),
    (_http_error(429), 429, "Limit erreicht, später erneut versuchen."),
    (TimeoutError(), 504, "Anbieter nicht erreichbar."),
    (urllib.error.URLError("dns"), 504, "Anbieter nicht erreichbar."),
    (b"<html>nope", 502, "Antwort des Modells nicht lesbar."),
    (b'{"choices": []}', 502, "Antwort des Modells nicht lesbar."),
])
def test_connection_test_errors(client: TestClient, calls, reply, code, text) -> None:
    _save(client, api_key=KEY, model="m")
    calls.reply = reply
    response = client.post("/api/ai-settings/test")
    assert response.status_code == code
    assert response.json()["detail"] == text
    assert KEY not in response.text


def test_redirects_are_refused() -> None:
    """urllib would forward the Authorization header to the redirect target."""
    handler = llm._NoRedirect()
    assert handler.redirect_request(None, None, 302, "Found", {}, "https://evil.example") is None
