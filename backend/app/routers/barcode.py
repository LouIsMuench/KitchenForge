"""Barcode lookup endpoint (SPEC.md sections 6.7, 7 and 9.8).

`GET /api/barcode/{code}` answers with a product the ingredient form can
pre-fill. Section 6.7 wants a single friendly answer when the product is unknown
*or* the API is unreachable — "Produkt nicht gefunden / offline" — which the UI
turns into an offer to create the ingredient manually. That is exactly a 404, so
it is raised as one.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlmodel import Session

from app.db import get_session
from app.schemas import BarcodeProduct, FoodSearchResult
from app.services import off

router = APIRouter(prefix="/api/barcode", tags=["barcode"])
search_router = APIRouter(prefix="/api/food-search", tags=["barcode"])

BUSY_MESSAGE = "Open Food Facts ist gerade ausgelastet oder nicht erreichbar."

# SPEC.md section 6.7: the friendly text the UI shows for both failure modes.
NOT_FOUND_MESSAGE = (
    "Produkt nicht gefunden oder Open Food Facts ist offline. "
    "Bitte die Zutat manuell anlegen."
)

# Barcodes are digits; EAN-8/12/13 and UPC all fall inside this range.
MIN_BARCODE_LENGTH = 6
MAX_BARCODE_LENGTH = 20


def normalise(code: str) -> str:
    """Trim a scanned code and reject anything that is not digits (6.7)."""
    cleaned = code.strip()
    if not cleaned.isdigit() or not (
        MIN_BARCODE_LENGTH <= len(cleaned) <= MAX_BARCODE_LENGTH
    ):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Das ist kein gültiger Barcode.",
        )
    return cleaned


@router.get("/{code}", response_model=BarcodeProduct)
def lookup_barcode(
    code: str, session: Session = Depends(get_session)
) -> BarcodeProduct:
    """Resolve a barcode via the SQLite cache and Open Food Facts (6.7)."""
    barcode = normalise(code)
    try:
        product = off.lookup(session, barcode)
    except off.ProductNotFound as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail=NOT_FOUND_MESSAGE
        ) from exc
    except off.OffUnavailable as exc:
        # Section 8: with no cache row either, the answer is the same friendly
        # message rather than a stack trace about a third party.
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail=NOT_FOUND_MESSAGE
        ) from exc

    return BarcodeProduct(
        barcode=product.barcode,
        product_name=product.product_name,
        kcal_per_100g=product.kcal_per_100g,
        protein_per_100g=product.protein_per_100g,
        carbs_per_100g=product.carbs_per_100g,
        fat_per_100g=product.fat_per_100g,
        source=product.source,
    )


def _product(product: off.OffProduct) -> BarcodeProduct:
    return BarcodeProduct(
        barcode=product.barcode,
        product_name=product.product_name,
        kcal_per_100g=product.kcal_per_100g,
        protein_per_100g=product.protein_per_100g,
        carbs_per_100g=product.carbs_per_100g,
        fat_per_100g=product.fat_per_100g,
        source=product.source,
        brand=product.brand,
    )


@search_router.get("", response_model=FoodSearchResult)
def search_products(
    q: str = Query(min_length=2, max_length=100),
    page: int = Query(default=1, ge=1, le=20),
) -> FoodSearchResult:
    """Open Food Facts full-text search (SPEC.md section 6.7); 503 when busy."""
    query = q.strip()
    if len(query) < 2:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Bitte mindestens 2 Zeichen eingeben.")
    try:
        hits, more = off.search(query, page)
    except off.OffUnavailable:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, BUSY_MESSAGE) from None
    return FoodSearchResult(products=[_product(hit) for hit in hits], more=more)
