"""AI recipe import: prompt, ingredient matching and grams (SPEC.md section 6.8).

`match_ingredient` and `to_grams` are pure. `request_draft` is the one place
that talks to the model; the result is only ever a draft, nothing is stored.
"""

from __future__ import annotations

import base64
import difflib
import json
import re

from pydantic import ValidationError

from app.models import Ingredient
from app.schemas import IMPORT_UNITS, ImportDraft, ImportDraftRead, ImportIngredientRead, IngredientRead
from app.services import llm
from app.services.keystore import AiSettings

MATCHED, UNCERTAIN, UNKNOWN = "matched", "uncertain", "unknown"
FUZZY_CUTOFF = 0.75  # SPEC.md section 6.8
# TODO(ANNahme): SPEC names no token budget; a long recipe needs ~2k, and
# truncated JSON would be a 502.
MAX_TOKENS = 4096
UNREADABLE = "Antwort des Modells nicht lesbar."

PROMPT = """Du extrahierst ein Rezept aus den Bildern und/oder dem Text.
Antworte ausschließlich mit einem JSON-Objekt, ohne Markdown und ohne Erklärung:
{"title": str, "description": str|null, "servings": int,
 "ingredients": [{"name": str, "amount": number|null,
   "unit": "g"|"ml"|"Stück"|"EL"|"TL"|"Prise"|null,
   "amount_g_estimate": number|null, "optional": bool}],
 "steps": [str], "notes": [str]}
Regeln: Zutatennamen auf Deutsch, kurz, ohne Mengen. amount_g_estimate ist
deine Schätzung der Menge in Gramm. Schritte in der Reihenfolge des Rezepts,
Zeitangaben im Text belassen. In "notes" alles, was unsicher oder unleserlich
war. Erfinde nichts, was nicht im Material steht."""

# Hand-written rather than Pydantic's schema: strict providers reject `title`
# keys and `anyOf` nulls, and the 400 fallback would hide that.
_NUM = {"type": ["number", "null"]}
RESPONSE_FORMAT = {
    "type": "json_schema",
    "json_schema": {
        "name": "ImportDraft",
        "schema": {
            "type": "object",
            "properties": {
                "title": {"type": "string"},
                "description": {"type": ["string", "null"]},
                "servings": {"type": "integer"},
                "ingredients": {
                    "type": "array",
                    "items": {
                        "type": "object",
                        "properties": {
                            "name": {"type": "string"},
                            "amount": _NUM,
                            "unit": {"type": ["string", "null"], "enum": [*IMPORT_UNITS, None]},
                            "amount_g_estimate": _NUM,
                            "optional": {"type": "boolean"},
                        },
                        "required": ["name", "amount", "unit", "amount_g_estimate", "optional"],
                    },
                },
                "steps": {"type": "array", "items": {"type": "string"}},
                "notes": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["title", "description", "servings", "ingredients", "steps", "notes"],
        },
    },
}


def match_ingredient(name: str, catalog: list[Ingredient]) -> tuple[str, Ingredient | None]:
    """Exact (case-insensitive, trimmed) → matched; difflib ≥ 0.75 → uncertain."""
    by_lower = {ingredient.name.strip().lower(): ingredient for ingredient in catalog}
    needle = name.strip().lower()
    if needle in by_lower:
        return MATCHED, by_lower[needle]
    # get_close_matches is case-sensitive, hence the lowercased keys.
    close = difflib.get_close_matches(needle, list(by_lower), n=1, cutoff=FUZZY_CUTOFF)
    if close:
        return UNCERTAIN, by_lower[close[0]]
    return UNKNOWN, None


def to_grams(
    amount: float | None,
    unit: str | None,
    estimate: float | None,
    piece_weight_g: float | None,
) -> tuple[int | None, bool]:
    """Whole grams plus an `estimated` flag (SPEC.md section 6.8 step 4–5)."""
    if amount is not None and amount > 0:
        if unit == "g":
            return _whole(amount), False
        if unit == "ml":
            # TODO(ANNahme): Dichte 1 (1 ml ≈ 1 g).
            return _whole(amount), False
        if unit == "Stück" and piece_weight_g:
            return _whole(amount * piece_weight_g), False
    if estimate is not None and estimate > 0:
        return _whole(estimate), True
    return None, False


def _whole(grams: float) -> int:
    # TODO(ANNahme): a positive amount never rounds to 0 g (a pinch of salt
    # would vanish from the recipe); minimum 1 g like the editor's input.
    return max(1, round(grams))


def build_draft(draft: ImportDraft, catalog: list[Ingredient]) -> ImportDraftRead:
    lines = []
    for line in draft.ingredients:
        status, ingredient = match_ingredient(line.name, catalog)
        grams, estimated = to_grams(
            line.amount,
            line.unit,
            line.amount_g_estimate,
            ingredient.piece_weight_g if ingredient else None,
        )
        lines.append(
            ImportIngredientRead(
                name=line.name.strip(),
                status=status,
                ingredient=IngredientRead.model_validate(ingredient) if ingredient else None,
                amount_g=grams,
                estimated=estimated,
                is_optional=line.optional,
            )
        )
    return ImportDraftRead(
        title=draft.title.strip(),
        description=(draft.description or "").strip() or None,
        servings=draft.servings or 1,
        ingredients=lines,
        steps=[step.strip() for step in draft.steps if step.strip()],
        notes=[note.strip() for note in draft.notes if note.strip()],
    )


def parse_answer(text: str) -> ImportDraft:
    """Validate the model's text; tolerates a ```json fence (fallback answers)."""
    cleaned = re.sub(r"^\s*```(?:json)?\s*|\s*```\s*$", "", text)
    try:
        return ImportDraft.model_validate(json.loads(cleaned))
    except (json.JSONDecodeError, ValidationError):
        raise llm.LlmError(502, UNREADABLE) from None


def request_draft(
    settings: AiSettings, webp_images: list[bytes], text: str, transcript: str = ""
) -> ImportDraft:
    """One chat call with the prompt, the user's text, a transcript and the images."""
    content: list[dict] = [{"type": "text", "text": PROMPT}]
    if text:
        content.append({"type": "text", "text": f"Rezepttext / Beschreibung:\n{text}"})
    if transcript:
        # SPEC.md section 6.8: on-screen text and the description beat speech.
        content.append({"type": "text", "text": (
            "Transkript der Tonspur des Videos. Bei Widersprüchen gelten der im Bild "
            "eingeblendete Text und die Beschreibung vor dem Gesprochenen; nenne jeden "
            f"Widerspruch in \"notes\".\n{transcript}"
        )})
    for data in webp_images:
        url = "data:image/webp;base64," + base64.b64encode(data).decode("ascii")
        content.append({"type": "image_url", "image_url": {"url": url}})
    answer = llm.chat(
        settings, [{"role": "user", "content": content}], MAX_TOKENS, RESPONSE_FORMAT
    )
    return parse_answer(answer)
