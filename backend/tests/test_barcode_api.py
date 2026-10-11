"""API tests for the barcode endpoint (SPEC.md sections 6.7 and 9.8).

The network is never touched: `services.off.lookup` is monkeypatched, because a
test that calls Open Food Facts is a test that fails on the Pi without a link.
"""

from __future__ import annotations

import json
from datetime import timedelta

import pytest
from fastapi.testclient import TestClient
from sqlmodel import Session

from app.models import BarcodeCache, utcnow
from app.routers import barcode
from app.services import off


def _product(barcode: str) -> off.OffProduct:
    return off.OffProduct(
        barcode=barcode,
        product_name="Skyr Natur",
        kcal_per_100g=63.0,
        protein_per_100g=11.5,
        carbs_per_100g=3.6,
        fat_per_100g=0.2,
        source=off.SOURCE_OFF,
    )


def test_a_hit_returns_the_prefill_fields(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    """SPEC.md section 9.8: the scan pre-fills the ingredient form."""
    monkeypatch.setattr(
        barcode.off, "lookup", lambda session, code, **kwargs: _product(code)
    )

    response = client.get("/api/barcode/4012345678901")

    assert response.status_code == 200
    payload = response.json()
    assert payload["product_name"] == "Skyr Natur"
    assert payload["kcal_per_100g"] == 63.0
    assert payload["protein_per_100g"] == 11.5
    assert payload["source"] == "off"


def test_an_unknown_product_is_a_friendly_404(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    """SPEC.md section 6.7: "Produkt nicht gefunden / offline", not a 500."""
    def not_found(session, code, **kwargs):
        raise off.ProductNotFound("nichts")

    monkeypatch.setattr(barcode.off, "lookup", not_found)

    response = client.get("/api/barcode/4000000000000")

    assert response.status_code == 404
    assert "Produkt nicht gefunden" in response.json()["detail"]


def test_an_unreachable_api_is_also_a_friendly_404(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    """SPEC.md sections 6.7 + 8: offline and not-found look the same to the UI."""
    def offline(session, code, **kwargs):
        raise off.OffUnavailable("kein Netz")

    monkeypatch.setattr(barcode.off, "lookup", offline)

    response = client.get("/api/barcode/4000000000000")

    assert response.status_code == 404
    assert "offline" in response.json()["detail"]


def test_a_non_numeric_code_is_rejected(client: TestClient) -> None:
    """A barcode is digits; "abc" is a client bug, not a lookup."""
    response = client.get("/api/barcode/abc")

    assert response.status_code == 422


def test_a_too_short_code_is_rejected(client: TestClient) -> None:
    """Codes shorter than an EAN-8 cannot be real."""
    response = client.get("/api/barcode/12")

    assert response.status_code == 422


def test_the_cache_serves_a_second_lookup_without_the_api(
    client: TestClient, session: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    """SPEC.md section 6.7: the second scan of the same code hits SQLite."""
    calls: list[str] = []

    def fake_fetch(code: str):
        calls.append(code)
        payload = {
            "product": {
                "product_name": "Skyr Natur",
                "nutriments": {"energy-kcal_100g": 63.0, "proteins_100g": 11.5},
            }
        }
        return off.parse_product(code, payload), json.dumps(payload)

    # Real `off.lookup`, fake transport: exercises the cache path end to end.
    monkeypatch.setattr(barcode.off, "fetch_product", fake_fetch)

    first = client.get("/api/barcode/4012345678901")
    second = client.get("/api/barcode/4012345678901")

    assert first.status_code == 200
    assert second.status_code == 200
    assert first.json()["source"] == "off"
    assert second.json()["source"] == "cache"
    assert calls == ["4012345678901"]
    assert session.get(BarcodeCache, "4012345678901") is not None


def test_the_cache_is_used_when_the_api_is_down(
    client: TestClient, session: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    """SPEC.md sections 6.7 + 8: an expired entry beats an error while offline."""
    session.add(
        BarcodeCache(
            barcode="4050000000001",
            product_name="Alte Haferflocken",
            kcal_per_100g=370.0,
            protein_per_100g=13.0,
            carbs_per_100g=60.0,
            fat_per_100g=7.0,
            raw_json="{}",
            fetched_at=utcnow() - timedelta(days=off.CACHE_TTL_DAYS + 5),
        )
    )
    session.commit()

    def offline(code: str):
        raise off.OffUnavailable("kein Netz")

    monkeypatch.setattr(barcode.off, "fetch_product", offline)

    response = client.get("/api/barcode/4050000000001")

    assert response.status_code == 200
    assert response.json()["product_name"] == "Alte Haferflocken"
    assert response.json()["source"] == "cache"
