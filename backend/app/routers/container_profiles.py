"""Container (tare) profile endpoints (SPEC.md section 7).

Phase 3 needs the seeded profiles read-only: the cook mode's completion card
selects a `kind="cookware"` profile and shows its tare weight (SPEC.md section
9.4). Creating and editing profiles is the mealprep UI's job in phase 4; the
write endpoints listed in section 7 arrive with it.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlmodel import Session, select

from app.db import get_session
from app.models import ContainerProfile
from app.schemas import ContainerProfileRead

router = APIRouter(prefix="/api/container-profiles", tags=["container-profiles"])

KIND_COOKWARE = "cookware"
KIND_STORAGE = "storage"
KINDS = {KIND_COOKWARE, KIND_STORAGE}


def get_profile_or_404(session: Session, profile_id: int) -> ContainerProfile:
    """Load a container profile or raise 404."""
    profile = session.get(ContainerProfile, profile_id)
    if profile is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Container-Profil nicht gefunden.",
        )
    return profile


@router.get("", response_model=list[ContainerProfileRead])
def list_profiles(
    kind: str | None = Query(default=None, description="'cookware' | 'storage'"),
    session: Session = Depends(get_session),
) -> list[ContainerProfile]:
    """List tare profiles, optionally filtered by kind."""
    if kind is not None and kind not in KINDS:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="kind muss cookware oder storage sein.",
        )
    statement = select(ContainerProfile)
    if kind is not None:
        statement = statement.where(ContainerProfile.kind == kind)
    statement = statement.order_by(ContainerProfile.name)  # type: ignore[arg-type]
    return list(session.exec(statement).all())


@router.get("/{profile_id}", response_model=ContainerProfileRead)
def read_profile(
    profile_id: int, session: Session = Depends(get_session)
) -> ContainerProfile:
    """Return a single tare profile."""
    return get_profile_or_404(session, profile_id)
