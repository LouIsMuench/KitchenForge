"""Phase 7 DoD (SPEC.md section 12): image/text import into an editor draft.

The provider is mocked through `llm._open` (conftest `calls`); no key, no net.
"""

from __future__ import annotations

import io
import json
import urllib.error

import pytest
from fastapi.testclient import TestClient
from PIL import Image
from sqlmodel import Session, func, select

from app.models import Ingredient, Recipe
from app.services import keystore
from app.services.recipe_import import MATCHED, UNCERTAIN, UNKNOWN, match_ingredient, to_grams

KEY = "sk-or-v1-secret-abcd1234"

MODEL_DRAFT = {
    "title": " Hähnchenpfanne ",
    "description": None,
    "servings": 0,
    "ingredients": [
        {"name": "zwiebel", "amount": 150, "unit": "g", "amount_g_estimate": None, "optional": False},
        {"name": "Hähnchenbrust", "amount": 2, "unit": "Stück", "amount_g_estimate": 300, "optional": False},
        {"name": "Drachenfrucht-Pulver", "amount": 1, "unit": "EL", "amount_g_estimate": 8, "optional": True},
        {"name": "Ei (M)", "amount": 2, "unit": "Stück", "amount_g_estimate": None, "optional": False},
    ],
    "steps": ["Zwiebel 5 Minuten anbraten.", "  "],
    "notes": ["Menge Öl unleserlich"],
}


def _answer(content: object) -> bytes:
    text = content if isinstance(content, str) else json.dumps(content)
    return json.dumps({"choices": [{"message": {"content": text}}]}).encode()


def _png() -> bytes:
    buffer = io.BytesIO()
    Image.new("RGB", (2000, 1000), "orange").save(buffer, format="PNG")
    return buffer.getvalue()


@pytest.fixture(autouse=True)
def configured():
    keystore.save(keystore.AiSettings(model="openai/gpt-4o-mini", api_key=KEY))
    yield
    keystore.clear()


# ------------------------------------------------------------------ pure


def _ing(name: str, piece: float | None = None) -> Ingredient:
    return Ingredient(name=name, kcal_per_100g=0, protein_per_100g=0, carbs_per_100g=0,
                      fat_per_100g=0, piece_weight_g=piece)


def test_match_exact_fuzzy_unknown() -> None:
    catalog = [_ing("Zwiebel"), _ing("Hähnchenbrust, roh")]
    assert match_ingredient("  ZWIEBEL ", catalog) == (MATCHED, catalog[0])
    assert match_ingredient("hähnchenbrust", catalog) == (UNCERTAIN, catalog[1])
    assert match_ingredient("Tofu", catalog) == (UNKNOWN, None)


@pytest.mark.parametrize("args,expected", [
    ((150.4, "g", None, None), (150, False)),
    ((200, "ml", None, None), (200, False)),
    ((2, "Stück", 99, 55), (110, False)),
    ((2, "Stück", 99, None), (99, True)),  # no piece weight → estimate
    ((1, "EL", 8.6, None), (9, True)),
    ((None, "g", None, None), (None, False)),
    ((0, "g", None, None), (None, False)),
    ((0.4, "g", None, None), (1, False)),  # never 0 g
    ((1, "Prise", 0.4, None), (1, True)),
])
def test_to_grams(args, expected) -> None:
    assert to_grams(*args) == expected


# ------------------------------------------------------------------- API


def _counts(session: Session) -> tuple[int, int]:
    return (session.exec(select(func.count()).select_from(Recipe)).one(),
            session.exec(select(func.count()).select_from(Ingredient)).one())


def test_draft_has_all_four_markers_and_writes_nothing(client: TestClient, session: Session, calls) -> None:
    before = _counts(session)
    calls.reply = _answer(MODEL_DRAFT)
    response = client.post("/api/recipe-import", data={"text": "Rezept…"}, files=[("images", ("a.png", _png(), "image/png"))])
    assert response.status_code == 200, response.text
    body = response.json()
    assert (body["title"], body["servings"], body["steps"], body["notes"]) == (
        "Hähnchenpfanne", 1, ["Zwiebel 5 Minuten anbraten."], ["Menge Öl unleserlich"])
    rows = {row["name"]: row for row in body["ingredients"]}
    assert rows["zwiebel"]["status"] == "matched" and rows["zwiebel"]["amount_g"] == 150
    assert rows["Hähnchenbrust"]["status"] == "uncertain"
    assert rows["Hähnchenbrust"]["ingredient"]["name"] == "Hähnchenbrust, roh"
    unknown = rows["Drachenfrucht-Pulver"]
    assert (unknown["status"], unknown["ingredient"], unknown["estimated"], unknown["is_optional"]) == (
        "unknown", None, True, True)
    assert rows["Ei (M)"]["amount_g"] == 110 and rows["Ei (M)"]["estimated"] is False
    assert _counts(session) == before

    sent = json.loads(calls[0].data)
    assert sent["response_format"]["type"] == "json_schema"
    image = sent["messages"][0]["content"][-1]["image_url"]["url"]
    assert image.startswith("data:image/webp;base64,")
    assert calls[0].get_header("Authorization") == f"Bearer {KEY}"


def test_json_schema_rejected_retries_once_without(client: TestClient, calls) -> None:
    rejected = urllib.error.HTTPError("https://x", 400, "bad", {}, io.BytesIO(b""))
    calls.reply = [rejected, _answer("```json\n" + json.dumps(MODEL_DRAFT) + "\n```")]
    response = client.post("/api/recipe-import", data={"text": "x"})
    assert response.status_code == 200, response.text
    assert len(calls) == 2
    assert "response_format" not in json.loads(calls[1].data)


@pytest.mark.parametrize("content", ["kein json", json.dumps({"ingredients": "x"})])
def test_unreadable_answer_is_502(client: TestClient, calls, content) -> None:
    calls.reply = _answer(content)
    response = client.post("/api/recipe-import", data={"text": "x"})
    assert response.status_code == 502
    assert response.json()["detail"] == "Antwort des Modells nicht lesbar."


def test_provider_errors_never_echo_the_key(client: TestClient, calls) -> None:
    calls.reply = urllib.error.HTTPError("https://x", 401, "no", {}, io.BytesIO(KEY.encode()))
    response = client.post("/api/recipe-import", data={"text": "x"})
    assert response.status_code == 502 and KEY not in response.text


def test_empty_draft_is_422(client: TestClient, calls) -> None:
    calls.reply = _answer({"title": "Nichts", "ingredients": [], "steps": []})
    response = client.post("/api/recipe-import", data={"text": "x"})
    assert response.status_code == 422 and response.json()["detail"] == "Kein Rezept erkannt."


def test_not_configured_is_409(client: TestClient, calls) -> None:
    keystore.clear()
    assert client.post("/api/recipe-import", data={"text": "x"}).status_code == 409
    assert calls == []


@pytest.mark.parametrize("kwargs", [
    {"data": {"text": "   "}},
    {"data": {"text": "x" * 20_001}},
    {"files": [("images", (f"{i}.png", b"", "image/png")) for i in range(7)]},
    {"files": [("images", ("a.txt", b"not an image", "image/png"))]},
])
def test_bad_input_is_422(client: TestClient, calls, kwargs) -> None:
    assert client.post("/api/recipe-import", **kwargs).status_code == 422
    assert calls == []
