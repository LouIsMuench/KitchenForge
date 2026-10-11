"""Open Food Facts lookup (SPEC.md section 6.7).

Barcode scanning is the one place where KitchenForge talks to a third party, and
the spec is strict about how: the v2 product endpoint, two fields, an honest
User-Agent, a five second timeout, at most one request per second, and the
SQLite cache (`BarcodeCache`) in front of it with a 90 day TTL.

The lookup has three possible outcomes, and they are deliberately distinct types
rather than one "maybe":

- a product (`OffProduct`) — from the cache or freshly fetched
- `ProductNotFound` — the API answered, but it does not know this barcode
- `OffUnavailable` — the API could not be reached at all

Section 6.7 folds the last two together into one "Produkt nicht gefunden /
offline" answer for the UI; section 8 additionally asks for the cache to be used
when the API is down, which `lookup` does before giving up.
"""

from __future__ import annotations

import json
import time
import urllib.error
import urllib.request
from dataclasses import dataclass
from datetime import timedelta

from sqlmodel import Session

from app.models import BarcodeCache, utcnow

# SPEC.md section 6.7: the v2 endpoint, its two fields and the required header.
OFF_PRODUCT_URL = "https://world.openfoodfacts.org/api/v2/product/{barcode}.json"
OFF_FIELDS = "product_name,nutriments"
OFF_USER_AGENT = "KitchenForge/1.0 (self-hosted, private use)"

# SPEC.md section 6.7: five second timeout, 90 day cache TTL, one request per
# second.
TIMEOUT_SECONDS = 5.0
CACHE_TTL_DAYS = 90
MIN_REQUEST_INTERVAL_SECONDS = 1.0

SOURCE_CACHE = "cache"
SOURCE_OFF = "off"

# SPEC.md section 6.7: the four nutriment keys read out of the product document.
NUTRIMENT_KEYS = {
    "kcal_per_100g": "energy-kcal_100g",
    "protein_per_100g": "proteins_100g",
    "carbs_per_100g": "carbohydrates_100g",
    "fat_per_100g": "fat_100g",
}


class ProductNotFound(Exception):
    """The API was reachable but does not know this barcode."""


class OffUnavailable(Exception):
    """The API timed out, refused the request or could not be reached."""


@dataclass(frozen=True)
class OffProduct:
    """The nutrition-relevant part of an Open Food Facts product."""

    barcode: str
    product_name: str
    kcal_per_100g: float | None
    protein_per_100g: float | None
    carbs_per_100g: float | None
    fat_per_100g: float | None
    source: str = SOURCE_OFF

    def as_cache_row(self, raw_json: str) -> BarcodeCache:
        """Build a cache row for this product (SPEC.md section 5)."""
        return BarcodeCache(
            barcode=self.barcode,
            product_name=self.product_name,
            kcal_per_100g=self.kcal_per_100g,
            protein_per_100g=self.protein_per_100g,
            carbs_per_100g=self.carbs_per_100g,
            fat_per_100g=self.fat_per_100g,
            raw_json=raw_json,
            fetched_at=utcnow(),
        )


# The throttle is module state on purpose: section 6.7 only asks for a simple
# server-side limiter, and one process serves the whole single household.
_last_request_at = 0.0


def _throttle() -> None:
    """Enforce "max. 1 Request/Sekunde" between outgoing OFF calls (SPEC 6.7)."""
    global _last_request_at
    elapsed = time.monotonic() - _last_request_at
    if elapsed < MIN_REQUEST_INTERVAL_SECONDS:
        time.sleep(MIN_REQUEST_INTERVAL_SECONDS - elapsed)
    _last_request_at = time.monotonic()


def reset_throttle() -> None:
    """Forget the last request time (used by the tests)."""
    global _last_request_at
    _last_request_at = 0.0


def _number(value: object) -> float | None:
    """Read a nutriment as a float, tolerating the strings OFF sometimes sends."""
    if value is None or isinstance(value, bool):
        return None
    try:
        parsed = float(value)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return None
    return parsed if parsed >= 0 else None


def parse_product(barcode: str, payload: dict) -> OffProduct:
    """Turn an OFF v2 product document into its nutrition values (SPEC 6.7)."""
    product = payload.get("product") or {}
    nutriments = product.get("nutriments") or {}
    name = (product.get("product_name") or "").strip()
    if not name:
        # A barcode without a name is useless for the ingredient it creates
        # (section 9.8 pre-fills the fields), so it counts as "not found".
        raise ProductNotFound(f"Für {barcode} liegt kein Produktname vor.")
    return OffProduct(
        barcode=barcode,
        product_name=name,
        **{
            field: _number(nutriments.get(key))
            for field, key in NUTRIMENT_KEYS.items()
        },
    )


def fetch_product(barcode: str) -> tuple[OffProduct, str]:
    """Fetch one product from Open Food Facts (SPEC.md section 6.7).

    Returns the parsed product and the raw JSON body so the caller can cache it
    verbatim. Raises `ProductNotFound` or `OffUnavailable`.
    """
    url = OFF_PRODUCT_URL.format(barcode=barcode) + f"?fields={OFF_FIELDS}"
    request = urllib.request.Request(url, headers={"User-Agent": OFF_USER_AGENT})
    _throttle()
    try:
        with urllib.request.urlopen(request, timeout=TIMEOUT_SECONDS) as response:
            body = response.read()
    except urllib.error.HTTPError as exc:
        if exc.code == 404:
            # v2 answers 404 for an unknown barcode.
            raise ProductNotFound(f"Produkt {barcode} nicht gefunden.") from exc
        raise OffUnavailable(f"Open Food Facts antwortete mit {exc.code}.") from exc
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        raise OffUnavailable("Open Food Facts ist gerade nicht erreichbar.") from exc

    try:
        payload = json.loads(body.decode("utf-8", errors="replace"))
    except json.JSONDecodeError as exc:
        raise OffUnavailable("Open Food Facts lieferte keine gültige Antwort.") from exc
    return parse_product(barcode, payload), body.decode("utf-8", errors="replace")


def _from_cache_row(row: BarcodeCache, source: str) -> OffProduct:
    return OffProduct(
        barcode=row.barcode,
        product_name=row.product_name,
        kcal_per_100g=row.kcal_per_100g,
        protein_per_100g=row.protein_per_100g,
        carbs_per_100g=row.carbs_per_100g,
        fat_per_100g=row.fat_per_100g,
        source=source,
    )


def is_fresh(row: BarcodeCache) -> bool:
    """True while a cache row is inside its 90 day TTL (SPEC.md section 6.7)."""
    return utcnow() - row.fetched_at <= timedelta(days=CACHE_TTL_DAYS)


def lookup(
    session: Session,
    barcode: str,
    *,
    fetch=None,
) -> OffProduct:
    """Resolve a barcode: cache first, then the API (SPEC.md sections 6.7, 8).

    Section 8 requires the cache to be used when the API is unreachable; section
    6.7 uses it only within its TTL. Both are honoured: a fresh row is returned
    directly, an expired one is re-fetched, and if that fetch fails the stale row
    still beats an error message.

    `fetch` is injectable purely for the tests, which must never hit the network.
    """
    fetcher = fetch or fetch_product
    cached = session.get(BarcodeCache, barcode)
    if cached is not None and is_fresh(cached):
        return _from_cache_row(cached, SOURCE_CACHE)

    try:
        product, raw_json = fetcher(barcode)
    except ProductNotFound:
        raise
    except OffUnavailable:
        if cached is not None:
            # SPEC.md section 8: "OFF-API nicht erreichbar → Cache nutzen".
            return _from_cache_row(cached, SOURCE_CACHE)
        raise

    row = product.as_cache_row(raw_json)
    if cached is not None:
        # The barcode is the primary key, so a refresh updates in place.
        cached.product_name = row.product_name
        cached.kcal_per_100g = row.kcal_per_100g
        cached.protein_per_100g = row.protein_per_100g
        cached.carbs_per_100g = row.carbs_per_100g
        cached.fat_per_100g = row.fat_per_100g
        cached.raw_json = row.raw_json
        cached.fetched_at = row.fetched_at
        session.add(cached)
    else:
        session.add(row)
    session.commit()
    return product
