"""Tag endpoints (SPEC.md section 7)."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, status
from sqlmodel import Session, select

from app.db import get_session
from app.models import Tag
from app.schemas import TagCreate, TagRead

router = APIRouter(prefix="/api/tags", tags=["tags"])


def find_tag_by_name(session: Session, name: str) -> Tag | None:
    """Look a tag up case-insensitively (SPEC.md section 8)."""
    statement = select(Tag).where(Tag.name.collate("NOCASE") == name)  # type: ignore[attr-defined]
    return session.exec(statement).first()


def get_or_create_tag(session: Session, name: str) -> Tag:
    """Return the tag with this name, creating it if needed.

    Duplicates are merged case-insensitively and surrounding whitespace is
    trimmed, so "Pasta" and " pasta " resolve to the same tag.
    """
    cleaned = name.strip()
    existing = find_tag_by_name(session, cleaned)
    if existing is not None:
        return existing
    tag = Tag(name=cleaned)
    session.add(tag)
    session.commit()
    session.refresh(tag)
    return tag


@router.get("", response_model=list[TagRead])
def list_tags(session: Session = Depends(get_session)) -> list[Tag]:
    """List all tags alphabetically."""
    return list(session.exec(select(Tag).order_by(Tag.name)).all())  # type: ignore[arg-type]


@router.post("", response_model=TagRead, status_code=status.HTTP_201_CREATED)
def create_tag(payload: TagCreate, session: Session = Depends(get_session)) -> Tag:
    """Create a tag, returning the existing one on a case-insensitive match."""
    existing = find_tag_by_name(session, payload.name.strip())
    if existing is not None:
        # Not an error: the editor's chip input treats Enter on an existing
        # tag as "reuse it", so the idempotent answer is the useful one.
        return existing
    tag = Tag(name=payload.name.strip())
    session.add(tag)
    session.commit()
    session.refresh(tag)
    return tag


@router.delete("/{tag_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_tag(tag_id: int, session: Session = Depends(get_session)) -> None:
    """Delete a tag and its recipe links."""
    from app.models import RecipeTag

    tag = session.get(Tag, tag_id)
    if tag is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Tag nicht gefunden."
        )
    links = session.exec(select(RecipeTag).where(RecipeTag.tag_id == tag_id)).all()
    for link in links:
        session.delete(link)
    session.delete(tag)
    session.commit()
