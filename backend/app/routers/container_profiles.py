"""Container (tare) profile endpoints (SPEC.md section 7).

Phase 3 needed the seeded profiles read-only: the cook mode's completion card
selects a `kind="cookware"` profile and shows its tare weight (SPEC.md section
9.4). Phase 4 adds the CRUD listed in section 7, managed from the settings
screen (section 9.9) and used by the mealprep split for `kind="storage"`.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlmodel import Session, select

from app.db import get_session
from app.models import KIND_STORAGE, KINDS, BatchContainer, ContainerProfile, CookSession
from app.schemas import (
    ContainerProfileRead,
    ContainerProfileUpdate,
    ContainerProfileWrite,
)

router = APIRouter(prefix="/api/container-profiles", tags=["container-profiles"])

KIND_COOKWARE = "cookware"
KINDS_ALLOWED = set(KINDS)


def get_profile_or_404(session: Session, profile_id: int) -> ContainerProfile:
    """Load a container profile or raise 404."""
    profile = session.get(ContainerProfile, profile_id)
    if profile is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Container-Profil nicht gefunden.",
        )
    return profile


def _ensure_name_free(
    session: Session, name: str, *, skip_id: int | None = None
) -> None:
    """Reject a duplicate profile name (case-insensitive), like tags (SPEC 8).

    The comparison happens in Python because SQLite's `lower()` does not fold
    the umlauts the German seed uses.
    """
    needle = name.strip().casefold()
    for profile in session.exec(select(ContainerProfile)).all():
        if profile.id == skip_id:
            continue
        if profile.name.strip().casefold() == needle:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"Ein Profil mit dem Namen „{profile.name}“ existiert bereits.",
            )


@router.get("", response_model=list[ContainerProfileRead])
def list_profiles(
    kind: str | None = Query(default=None, description="'cookware' | 'storage'"),
    session: Session = Depends(get_session),
) -> list[ContainerProfile]:
    """List tare profiles, optionally filtered by kind."""
    if kind is not None and kind not in KINDS_ALLOWED:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="kind muss cookware oder storage sein.",
        )
    statement = select(ContainerProfile)
    if kind is not None:
        statement = statement.where(ContainerProfile.kind == kind)
    statement = statement.order_by(ContainerProfile.name)  # type: ignore[arg-type]
    return list(session.exec(statement).all())


@router.post("", response_model=ContainerProfileRead, status_code=status.HTTP_201_CREATED)
def create_profile(
    payload: ContainerProfileWrite, session: Session = Depends(get_session)
) -> ContainerProfile:
    """Create a tare profile (SPEC.md sections 7 and 9.9)."""
    _ensure_name_free(session, payload.name)
    profile = ContainerProfile(**payload.model_dump())
    session.add(profile)
    session.commit()
    session.refresh(profile)
    return profile


@router.get("/{profile_id}", response_model=ContainerProfileRead)
def read_profile(
    profile_id: int, session: Session = Depends(get_session)
) -> ContainerProfile:
    """Return a single tare profile."""
    return get_profile_or_404(session, profile_id)


@router.patch("/{profile_id}", response_model=ContainerProfileRead)
def update_profile(
    profile_id: int,
    payload: ContainerProfileUpdate,
    session: Session = Depends(get_session),
) -> ContainerProfile:
    """Update a tare profile; every field is optional."""
    profile = get_profile_or_404(session, profile_id)
    changes = payload.model_dump(exclude_unset=True, exclude_none=True)
    if "name" in changes:
        _ensure_name_free(session, changes["name"], skip_id=profile_id)
    for field, value in changes.items():
        setattr(profile, field, value)
    session.add(profile)
    session.commit()
    session.refresh(profile)
    return profile


@router.delete("/{profile_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_profile(profile_id: int, session: Session = Depends(get_session)) -> None:
    """Delete a tare profile that no stored batch and no session refers to.

    SPEC.md section 5 declares both foreign keys without a cascade, so deleting a
    profile that is still in use would either fail on the `foreign_keys=ON` pragma
    or silently orphan a stored container. The blocking list is therefore
    explicit and readable, mirroring the ingredient delete protection of section
    5 and the recipe/cook-session rule.
    """
    profile = get_profile_or_404(session, profile_id)
    batches = session.exec(
        select(BatchContainer).where(
            BatchContainer.container_profile_id == profile_id  # type: ignore[arg-type]
        )
    ).all()
    sessions = session.exec(
        select(CookSession).where(
            CookSession.cookware_profile_id == profile_id  # type: ignore[arg-type]
        )
    ).all()
    if batches or sessions:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=(
                f"„{profile.name}“ wird noch verwendet "
                f"({len(batches)} Dose(n), {len(sessions)} Kochsession(s)). "
                "Bitte zuerst auflösen."
            ),
        )
    session.delete(profile)
    session.commit()
