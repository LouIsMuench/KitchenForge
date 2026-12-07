"""Open Food Facts search and label photo reading (SPEC.md section 6.7, additions).

No network: OFF is mocked through `off._fetch_json`, the model through the
conftest `calls` fixture.
"""

from __future__ import annotations

import io
import json
import urllib.parse

import pytest
from fastapi.testclient import TestClient
from PIL import Image

from app.services import keystore, off
from app.services.label_import import check_label

KEY = "sk-or-v1-secret-abcd1234"


def _product(code, name, kcal=None, kj=None, p=5, c=10, f=2, de=None, brands=("Marke A", "xx:k-classic")):
    nutriments = {"proteins_100g": p, "carbohydrates_100g": c, "fat_100g": f}
    if kcal is not None:
        nutriments["energy-kcal_100g"] = kcal
    if kj is not None:
        nutriments["energy-kj_100g"] = kj
    return {"code": code, "product_name": name, "product_name_de": de,
            "nutriments": nutriments, "brands": list(brands)}


@pytest.fixture
def off_answer(monkeypatch: pytest.MonkeyPatch):
    urls: list[str] = []

    def fake(url: str, timeout: float) -> dict:
        urls.append(url)
        if isinstance(fake.reply, BaseException):
            raise fake.reply
        return fake.reply

    fake.reply = {}
    fake.urls = urls
    monkeypatch.setattr(off, "_fetch_json", fake)
    return fake


# ------------------------------------------------------------------ search


def test_search_parses_ranks_and_filters(client: TestClient, off_answer) -> None:
    off_answer.reply = {
        "page_count": 2,
        "hits": [
            _product("111", "Plain", kcal=100),
            _product("222", "Joghurt", kcal=60, de="Joghurt natur"),
            _product("222", "Duplicate", kcal=60),
            _product("333", "Kilojoule only", kj=418.4, p=100.5, c=150),  # kJ fallback, 100.5 capped, 150 dropped
            _product("444", "No energy"),
            _product("abc", "Not a barcode", kcal=10),
            _product("555", "kJ typed as kcal", kcal=2000, kj=2000),  # 2000 kcal impossible -> 478 from kJ
        ],
    }
    response = client.get("/api/food-search", params={"q": "  joghurt "})
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["more"] is True  # page 1 of 2
    names = [p["product_name"] for p in body["products"]]
    assert names == ["Joghurt natur", "Plain", "Kilojoule only", "kJ typed as kcal"]
    first, _, kj_only, typed = body["products"]
    assert (first["brand"], first["barcode"], first["source"]) == ("Marke A", "222", "off")
    assert (kj_only["kcal_per_100g"], kj_only["protein_per_100g"], kj_only["carbs_per_100g"]) == (100, 100.0, None)
    assert typed["kcal_per_100g"] == 478

    query = urllib.parse.parse_qs(urllib.parse.urlsplit(off_answer.urls[0]).query)
    assert (query["q"], query["page"], query["langs"]) == (["joghurt"], ["1"], ["de"])
    assert off_answer.urls[0].startswith("https://search.openfoodfacts.org/search?")


def test_query_is_reduced_to_plain_words(client: TestClient, off_answer) -> None:
    # The service parses `q` as Lucene: "Ei (M" or a lone quote would be a 400.
    assert off.search_terms('Ei (M') == "Ei M"
    assert off.search_terms('"quark AND milch/kakao') == "quark and milch kakao"
    assert off.search_terms("Coca-Cola 0,5l") == "Coca-Cola 0,5l"
    off_answer.reply = {"hits": []}
    assert client.get("/api/food-search", params={"q": "!! ??"}).json() == {"products": [], "more": False}
    assert off_answer.urls == []  # nothing left to search for


def test_refused_query_is_no_hits_not_busy(client: TestClient, off_answer) -> None:
    off_answer.reply = off.ProductNotFound("400")
    assert client.get("/api/food-search", params={"q": "skyr"}).json() == {"products": [], "more": False}


def test_brand_tags_read_as_names() -> None:
    assert off._brand(["xx:k-classic", "Other"]) == "K Classic"
    assert off._brand(["Ehrmann"]) == "Ehrmann"
    assert off._brand("Arla, Lidl") == "Arla"
    assert off._brand(None) is None and off._brand([]) is None


def test_search_busy_is_503_and_short_query_422(client: TestClient, off_answer) -> None:
    off_answer.reply = off.OffUnavailable("down")
    response = client.get("/api/food-search", params={"q": "skyr"})
    assert response.status_code == 503
    assert "ausgelastet" in response.json()["detail"]
    assert client.get("/api/food-search", params={"q": " a "}).status_code == 422
    assert client.get("/api/food-search", params={"q": "skyr", "page": 0}).status_code == 422


def test_last_page_has_no_more(client: TestClient, off_answer) -> None:
    off_answer.reply = {"page_count": "2", "hits": []}
    body = client.get("/api/food-search", params={"q": "skyr", "page": 2}).json()
    assert body == {"products": [], "more": False}


# ------------------------------------------------------------------- label


def _answer(content: object) -> bytes:
    return json.dumps({"choices": [{"message": {"content": json.dumps(content)}}]}).encode()


def _png() -> bytes:
    buffer = io.BytesIO()
    Image.new("RGB", (400, 300), "white").save(buffer, format="PNG")
    return buffer.getvalue()


LABEL = {"name": "Skyr Natur", "brand": "Arla", "basis": "per100g", "kcal": 63, "kj": 266,
         "protein": 11, "carbs": 4, "fat": 0.2, "uncertain": ["fat"]}


@pytest.fixture
def configured():
    keystore.save(keystore.AiSettings(model="openai/gpt-4o-mini", api_key=KEY))
    yield
    keystore.clear()


def _post(client: TestClient, count: int = 1):
    files = [("images", (f"{i}.png", _png(), "image/png")) for i in range(count)]
    return client.post("/api/label-import", files=files)


def test_check_label_hints() -> None:
    assert check_label(63, 11, 4, 0.2) == []
    texts = [text for text, _ in check_label(950, 60, 50, -1)]
    assert texts == [
        "Ein Wert ist kleiner als null.",
        "Energie passt nicht zu den Makros (950 statt 431 kcal).",
        "Protein, Kohlenhydrate und Fett ergeben zusammen mehr als 100 g.",
        "Mehr als 900 kcal pro 100 g.",
    ]
    assert check_label(None, 101, None, None)[0][0] == "Ein Wert liegt über 100 g pro 100 g."


def test_label_reads_values_and_flags(client: TestClient, configured, calls) -> None:
    calls.reply = _answer(LABEL)
    response = _post(client, 2)
    assert response.status_code == 200, response.text
    body = response.json()
    assert (body["name"], body["brand"], body["kcal_per_100g"], body["fat_per_100g"]) == ("Skyr Natur", "Arla", 63, 0.2)
    assert body["uncertain"] == ["fat_per_100g"] and body["hints"] == []
    sent = json.loads(calls[0].data)
    content = sent["messages"][0]["content"]
    assert sum(part["type"] == "image_url" for part in content) == 2
    assert sent["response_format"]["json_schema"]["name"] == "nutrition_label"


def test_label_kj_only_per_100ml_and_implausible(client: TestClient, configured, calls) -> None:
    calls.reply = _answer({**LABEL, "basis": "per100ml", "kcal": None, "kj": 1000, "uncertain": []})
    body = _post(client).json()
    assert body["kcal_per_100g"] == 239 and body["per_100ml"] is True
    # 239 kcal vs 4*11 + 4*4 + 9*0.2 = 62 -> energy hint flags all four values
    assert body["uncertain"] == ["kcal_per_100g", "protein_per_100g", "carbs_per_100g", "fat_per_100g"]
    assert body["hints"][-1] == "Werte pro 100 ml – als 100 g übernommen (1 ml ≈ 1 g)."


def test_label_without_table_is_422(client: TestClient, configured, calls) -> None:
    calls.reply = _answer({**LABEL, **{k: None for k in ("kcal", "kj", "protein", "carbs", "fat")}})
    response = _post(client)
    assert response.status_code == 422
    assert response.json()["detail"] == "Im Foto wurde keine Nährwerttabelle gefunden."


def test_label_needs_ai_and_one_or_two_images(client: TestClient, calls) -> None:
    assert _post(client).status_code == 409  # not configured
    keystore.save(keystore.AiSettings(model="m", api_key=KEY))
    try:
        assert _post(client, 0).status_code == 422
        assert _post(client, 3).status_code == 422
    finally:
        keystore.clear()
    assert calls == []


def _raw_answer(text: str) -> bytes:
    return json.dumps({"choices": [{"message": {"content": text}}]}).encode()


def test_label_answer_is_read_leniently(client: TestClient, configured, calls) -> None:
    """Phase 10: a sloppy provider still gives values, not a 502."""
    sloppy = {**LABEL, "uncertain": None, "carbs": "4,0", "fat": "n/a"}
    del sloppy["basis"]
    calls.reply = _raw_answer("Hier die Werte:\n" + json.dumps(sloppy) + "\nViel Erfolg!")
    response = _post(client)
    assert response.status_code == 200, response.text
    body = response.json()
    assert (body["kcal_per_100g"], body["carbs_per_100g"], body["fat_per_100g"]) == (63, 4.0, None)
    # "n/a" is unreadable: null, and flagged so its 0 is not taken silently
    assert body["per_100ml"] is False and body["uncertain"] == ["fat_per_100g"]


def test_label_answer_without_json_object_is_502(client: TestClient, configured, calls) -> None:
    for text in ("Ich kann das Etikett nicht lesen.", "[1, 2, 3]"):
        calls.reply = _raw_answer(text)
        response = _post(client)
        assert response.status_code == 502
        assert response.json()["detail"] == "Antwort des Modells nicht lesbar."


# --------------------------------------------- APK: the phone calls the model


def test_prompts_are_served_for_the_phone(client: TestClient) -> None:
    body = client.get("/api/ai-settings/prompts").json()
    assert body["label"]["response_format"]["json_schema"]["name"] == "nutrition_label"
    assert body["recipe"]["prompt"].startswith("Du extrahierst ein Rezept")
    assert body["recipe"]["max_tokens"] == 4096


def test_phone_label_answer_is_parsed_on_the_pi(client: TestClient, calls) -> None:
    response = client.post("/api/label-import/answer", json={"answer": "```json\n" + json.dumps(LABEL) + "\n```"})
    assert response.status_code == 200, response.text
    assert response.json()["uncertain"] == ["fat_per_100g"]
    assert client.post("/api/label-import/answer", json={"answer": "kein JSON"}).status_code == 502
    assert calls == []  # the Pi never called a model


def test_phone_recipe_answer_is_matched_on_the_pi(client: TestClient, calls) -> None:
    draft = {"title": "Test", "description": None, "servings": 2,
             "ingredients": [{"name": "Zwiebel", "amount": 100, "unit": "g", "optional": False}],
             "steps": ["Schneiden."], "notes": []}
    response = client.post("/api/recipe-import/answer", json={"answer": json.dumps(draft)})
    assert response.status_code == 200, response.text
    assert response.json()["ingredients"][0]["amount_g"] == 100
    empty = {**draft, "ingredients": [], "steps": []}
    assert client.post("/api/recipe-import/answer", json={"answer": json.dumps(empty)}).status_code == 422
    assert calls == []
