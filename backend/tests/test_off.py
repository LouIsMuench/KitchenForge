"""Open Food Facts lookup tests (SPEC.md sections 6.7 and 8).

No network: `services.off.lookup` takes an injectable fetcher, so the cache
first/TTL behaviour, the parsing and both failure paths are tested offline.
"""

from __future__ import annotations

import json
import threading
import time
from datetime import timedelta

import pytest
from sqlmodel import Session, select

from app.models import BarcodeCache, utcnow
from app.services import off

# A trimmed but structurally faithful v2 answer.
PRODUCT_PAYLOAD = {
    "status": 1,
    "product": {
        "product_name": "Skyr Natur",
        "nutriments": {
            "energy-kcal_100g": 63.0,
            "proteins_100g": "11.5",
            "carbohydrates_100g": 3.6,
            "fat_100g": 0.2,
        },
    },
}


def _fetch_ok(barcode: str) -> tuple[off.OffProduct, str]:
    raw = json.dumps(PRODUCT_PAYLOAD)
    return off.parse_product(barcode, PRODUCT_PAYLOAD), raw


def test_parse_reads_the_four_nutriments() -> None:
    """SPEC.md section 6.7 names the four nutriment keys explicitly."""
    product = off.parse_product("123", PRODUCT_PAYLOAD)

    assert product.product_name == "Skyr Natur"
    assert product.kcal_per_100g == 63.0
    # OFF sometimes sends numbers as strings; they must still parse.
    assert product.protein_per_100g == 11.5
    assert product.carbs_per_100g == 3.6
    assert product.fat_per_100g == 0.2


def test_parse_tolerates_missing_nutriments() -> None:
    """A product without nutriments is still a name worth pre-filling."""
    product = off.parse_product(
        "123", {"product": {"product_name": "Räuchertofu", "nutriments": {}}}
    )

    assert product.product_name == "Räuchertofu"
    assert product.kcal_per_100g is None
    assert product.protein_per_100g is None


def test_parse_rejects_a_nameless_product() -> None:
    """Without a name the result could not pre-fill the form (section 9.8)."""
    with pytest.raises(off.ProductNotFound):
        off.parse_product("123", {"product": {"nutriments": {"energy-kcal_100g": 1}}})


def test_lookup_fetches_then_caches(client, session: Session) -> None:
    """SPEC.md section 6.7: cache first, then API, then store the answer."""
    calls: list[str] = []

    def fetch(barcode: str):
        calls.append(barcode)
        return _fetch_ok(barcode)

    first = off.lookup(session, "4012345678901", fetch=fetch)
    second = off.lookup(session, "4012345678901", fetch=fetch)

    assert first.source == off.SOURCE_OFF
    # The second answer comes from SQLite: the fetcher ran exactly once.
    assert second.source == off.SOURCE_CACHE
    assert calls == ["4012345678901"]
    assert second.product_name == "Skyr Natur"
    assert second.protein_per_100g == 11.5

    row = session.get(BarcodeCache, "4012345678901")
    assert row is not None
    assert row.raw_json
    assert row.fetched_at is not None


def test_an_expired_cache_row_is_refetched(client, session: Session) -> None:
    """SPEC.md section 6.7: the cache TTL is 90 days."""
    session.add(
        BarcodeCache(
            barcode="999",
            product_name="Alter Eintrag",
            kcal_per_100g=1.0,
            protein_per_100g=None,
            carbs_per_100g=None,
            fat_per_100g=None,
            raw_json="{}",
            fetched_at=utcnow() - timedelta(days=off.CACHE_TTL_DAYS + 1),
        )
    )
    session.commit()

    product = off.lookup(session, "999", fetch=_fetch_ok)

    assert product.source == off.SOURCE_OFF
    assert product.product_name == "Skyr Natur"
    # Refreshed in place — the barcode is the primary key, so no duplicate row.
    assert len(session.exec(__import__("sqlmodel").select(BarcodeCache)).all()) == 1


def test_a_fresh_cache_row_survives_an_unreachable_api(client, session: Session) -> None:
    """SPEC.md sections 6.7 + 8: the cache is used while the API is down."""
    session.add(
        BarcodeCache(
            barcode="555",
            product_name="Aus dem Cache",
            kcal_per_100g=42.0,
            protein_per_100g=1.0,
            carbs_per_100g=2.0,
            fat_per_100g=3.0,
            raw_json="{}",
            fetched_at=utcnow() - timedelta(days=off.CACHE_TTL_DAYS + 1),
        )
    )
    session.commit()

    def offline(barcode: str):
        raise off.OffUnavailable("kein Netz")

    product = off.lookup(session, "555", fetch=offline)

    assert product.source == off.SOURCE_CACHE
    assert product.product_name == "Aus dem Cache"


def test_an_unknown_barcode_propagates_not_found(client, session: Session) -> None:
    """SPEC.md section 6.7: no cache row and no API hit is a friendly 404-ish answer."""

    def not_found(barcode: str):
        raise off.ProductNotFound("nichts")

    with pytest.raises(off.ProductNotFound):
        off.lookup(session, "000", fetch=not_found)


def test_offline_without_cache_stays_unavailable(client, session: Session) -> None:
    """Section 6.7 folds "offline" and "not found" together for the UI."""

    def offline(barcode: str):
        raise off.OffUnavailable("kein Netz")

    with pytest.raises(off.OffUnavailable):
        off.lookup(session, "000", fetch=offline)


def test_request_is_throttled() -> None:
    """SPEC.md section 6.7: max. 1 request per second, server-side.

    `time.sleep` is patched out so the test asserts the *computed* wait instead
    of actually sleeping a second.
    """
    slept: list[float] = []
    original_sleep = off.time.sleep
    off.reset_throttle()
    try:
        off.time.sleep = lambda seconds: slept.append(seconds)  # type: ignore[assignment]
        off._throttle()
        off._throttle()
    finally:
        off.time.sleep = original_sleep  # type: ignore[assignment]
        off.reset_throttle()

    # The first call has nothing to wait for; the second one must wait.
    assert len(slept) == 1
    assert 0 < slept[0] <= off.MIN_REQUEST_INTERVAL_SECONDS


def test_the_url_and_headers_match_the_spec() -> None:
    """SPEC.md section 6.7 pins endpoint, fields and User-Agent."""
    assert off.OFF_PRODUCT_URL.startswith("https://world.openfoodfacts.org/api/v2/product/")
    assert off.OFF_FIELDS == "product_name,nutriments"
    assert off.OFF_USER_AGENT == "KitchenForge/1.0 (self-hosted, private use)"
    assert off.TIMEOUT_SECONDS == 5.0
    assert off.CACHE_TTL_DAYS == 90


def test_concurrent_requests_leave_one_second_apart(monkeypatch) -> None:
    """Phase 10: a search and a barcode lookup arriving together are
    serialised. The fake clock only moves in `sleep`; reading it yields, so
    without the lock both threads see the same "nothing sent yet" moment."""
    clock = [100.0]
    real_sleep = time.sleep

    def monotonic() -> float:
        real_sleep(0.02)
        return clock[0]

    def sleep(seconds: float) -> None:
        clock[0] += seconds

    monkeypatch.setattr(off.time, "monotonic", monotonic)
    monkeypatch.setattr(off.time, "sleep", sleep)
    off.reset_throttle()
    start = threading.Barrier(2)

    def request() -> None:
        start.wait()
        off._throttle()

    threads = [threading.Thread(target=request) for _ in range(2)]
    try:
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()
    finally:
        off.reset_throttle()
    # The first request left at 100, so the clock's end is when the second did.
    assert clock[0] - 100.0 >= off.MIN_REQUEST_INTERVAL_SECONDS
