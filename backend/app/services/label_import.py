"""Nutrition values from a label photo (SPEC.md section 6.7, addition).

Ported from openMacro's label flow (lib/ai/prompts.ts, schemas.ts,
plausibility.ts). TODO(ANNahme): trimmed to the fields an Ingredient stores
(no sugar, saturated fat, fibre, salt or serving size). The model only
reads; `check_label` and `to_reading` are pure and decide what gets flagged.
"""

from __future__ import annotations

import base64
import json
import re

from pydantic import BaseModel, ValidationError, field_validator, model_validator

from app.schemas import LabelReading
from app.services import llm
from app.services.keystore import AiSettings

MAX_TOKENS = 1024
KJ_PER_KCAL = 4.184
NO_TABLE = "Im Foto wurde keine Nährwerttabelle gefunden."
UNREADABLE = "Antwort des Modells nicht lesbar."

PROMPT = """Du liest Nährwerttabellen von Lebensmittelverpackungen.
Lies die Tabelle pro 100 g, oder pro 100 ml, wenn sie nur Werte pro 100 ml
angibt (dann basis = "per100ml").
Rate nicht. Jeder Wert, den du nicht klar lesen kannst, ist null. Berechne
keinen Wert, der nicht aufgedruckt ist, außer Einheiten umzurechnen (mg in g).
Nenne in "uncertain" die JSON-Feldnamen der Werte, die schwer zu lesen waren.
name und brand nur, wenn sie auf einem der Fotos stehen, sonst null.
Antworte ausschließlich mit JSON nach dem Schema."""

_NUM = {"type": ["number", "null"]}
_NUMBER_FIELDS = ("kcal", "kj", "protein", "carbs", "fat")
RESPONSE_FORMAT = {
    "type": "json_schema",
    "json_schema": {
        "name": "nutrition_label",
        "schema": {
            "type": "object",
            "properties": {
                "name": {"type": ["string", "null"]},
                "brand": {"type": ["string", "null"]},
                "basis": {"type": "string", "enum": ["per100g", "per100ml"]},
                **{field: _NUM for field in _NUMBER_FIELDS},
                "uncertain": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["name", "brand", "basis", *_NUMBER_FIELDS, "uncertain"],
            "additionalProperties": False,
        },
    },
}

# Label field -> IngredientWrite field it is checked in.
_FIELD = {
    "name": "name",
    "brand": "name",  # the brand goes into the name in brackets
    "kcal": "kcal_per_100g",
    "kj": "kcal_per_100g",
    "protein": "protein_per_100g",
    "carbs": "carbs_per_100g",
    "fat": "fat_per_100g",
}


class LabelAnswer(BaseModel):
    """The model's answer; lenient, so a sloppy provider still gives values."""

    name: str | None = None
    brand: str | None = None
    basis: str = "per100g"
    kcal: float | None = None
    kj: float | None = None
    protein: float | None = None
    carbs: float | None = None
    fat: float | None = None
    uncertain: list[str] = []

    @field_validator("basis", mode="before")
    @classmethod
    def _basis(cls, value: object) -> str:
        """Missing, null or off-list → per 100 g, the common case."""
        return value if value in ("per100g", "per100ml") else "per100g"

    @field_validator("uncertain", mode="before")
    @classmethod
    def _uncertain(cls, value: object) -> list[str]:
        """null or a non-list → nothing flagged; stray non-strings are dropped."""
        return [v for v in value if isinstance(v, str)] if isinstance(value, list) else []

    @field_validator("name", "brand", mode="before")
    @classmethod
    def _text(cls, value: object) -> str | None:
        return value if isinstance(value, str) else None

    @model_validator(mode="before")
    @classmethod
    def _flag_unreadable(cls, data: object) -> object:
        """A number the model sent but we cannot parse ("11 g") is flagged, so
        its 0 in the form is never taken silently."""
        if not isinstance(data, dict):
            return data
        bad = [f for f in _NUMBER_FIELDS if data.get(f) is not None and _to_float(data[f]) is None]
        if not bad:
            return data
        flagged = data.get("uncertain")
        return {**data, "uncertain": [*(flagged if isinstance(flagged, list) else []), *bad]}

    @field_validator(*_NUMBER_FIELDS, mode="before")
    @classmethod
    def _numbers(cls, value: object) -> float | None:
        return _to_float(value)


def _to_float(value: object) -> float | None:
    """Numbers and numeric strings; anything else is unread (None).
    TODO(ANNahme): a comma is a decimal comma ("4,0" → 4.0), as on German labels."""
    if isinstance(value, bool) or value is None:
        return None
    if isinstance(value, str):
        value = value.strip().replace(",", ".")
    try:
        return float(value)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return None


def _json_object(text: str) -> dict:
    """The answer's JSON object, also when the model wrapped it in prose or a
    code fence. Raises `llm.LlmError(502)` when there is none.
    TODO(ANNahme): prose around the object is cut at the first "{" and last "}"."""
    cleaned = re.sub(r"^\s*```(?:json)?\s*|\s*```\s*$", "", text)
    for candidate in (cleaned, cleaned[cleaned.find("{"):cleaned.rfind("}") + 1]):
        try:
            parsed = json.loads(candidate)
        except json.JSONDecodeError:
            continue
        if isinstance(parsed, dict):
            return parsed
    raise llm.LlmError(502, UNREADABLE)


def check_label(kcal: float | None, protein: float | None, carbs: float | None,
                fat: float | None) -> list[tuple[str, list[str]]]:
    """Plausibility hints (German text, label fields they point at)."""
    hints: list[tuple[str, list[str]]] = []
    values = {"kcal": kcal, "protein": protein, "carbs": carbs, "fat": fat}
    negative = [k for k, v in values.items() if v is not None and v < 0]
    if negative:
        hints.append(("Ein Wert ist kleiner als null.", negative))
    p, c, f = protein or 0, carbs or 0, fat or 0
    if kcal and kcal > 0 and any(v is not None for v in (protein, carbs, fat)):
        macros = round(4 * p + 4 * c + 9 * f)
        if abs(kcal - macros) > 0.15 * kcal:
            hints.append((
                f"Energie passt nicht zu den Makros ({round(kcal)} statt {macros} kcal).",
                ["kcal", "protein", "carbs", "fat"],
            ))
    over = [k for k in ("protein", "carbs", "fat") if (values[k] or 0) > 100]
    if over:
        hints.append(("Ein Wert liegt über 100 g pro 100 g.", over))
    if p + c + f > 100:
        hints.append(("Protein, Kohlenhydrate und Fett ergeben zusammen mehr als 100 g.",
                      ["protein", "carbs", "fat"]))
    if (kcal or 0) > 900:
        hints.append(("Mehr als 900 kcal pro 100 g.", ["kcal"]))
    return hints


def to_reading(answer: LabelAnswer) -> LabelReading:
    """Ingredient-ready values; raises `llm.LlmError(422)` without a table."""
    kcal = answer.kcal
    if kcal is None and answer.kj is not None:
        kcal = answer.kj / KJ_PER_KCAL  # only kJ printed: the one conversion allowed
    if all(v is None for v in (kcal, answer.protein, answer.carbs, answer.fat)):
        raise llm.LlmError(422, NO_TABLE)
    hints = check_label(kcal, answer.protein, answer.carbs, answer.fat)
    texts = [text for text, _ in hints]
    per_100ml = answer.basis == "per100ml"
    if per_100ml:
        # TODO(ANNahme): KitchenForge stores grams only; 1 ml is taken as 1 g.
        texts.append("Werte pro 100 ml – als 100 g übernommen (1 ml ≈ 1 g).")
    flagged = [*answer.uncertain, *(field for _, fields in hints for field in fields)]
    uncertain = list(dict.fromkeys(_FIELD[f] for f in flagged if f in _FIELD))

    def grams(value: float | None) -> float | None:
        return None if value is None else round(value, 1)

    return LabelReading(
        name=(answer.name or "").strip() or None,
        brand=(answer.brand or "").strip() or None,
        kcal_per_100g=None if kcal is None else round(kcal),
        protein_per_100g=grams(answer.protein),
        carbs_per_100g=grams(answer.carbs),
        fat_per_100g=grams(answer.fat),
        per_100ml=per_100ml,
        uncertain=uncertain,
        hints=texts,
    )


def read_label(settings: AiSettings, webp_images: list[bytes]) -> LabelReading:
    """One chat call: the nutrition table first, an optional front second."""
    text = (
        "Foto 1 zeigt die Nährwerttabelle, Foto 2 die Vorderseite. Lies das Etikett."
        if len(webp_images) > 1
        else "Das Foto zeigt die Nährwerttabelle. Lies das Etikett."
    )
    content: list[dict] = [{"type": "text", "text": PROMPT}, {"type": "text", "text": text}]
    for data in webp_images:
        url = "data:image/webp;base64," + base64.b64encode(data).decode("ascii")
        content.append({"type": "image_url", "image_url": {"url": url}})
    answer = llm.chat(settings, [{"role": "user", "content": content}], MAX_TOKENS, RESPONSE_FORMAT)
    return parse_label(answer)


def parse_label(answer: str) -> LabelReading:
    """The model's text → reading; also used when the phone called the model."""
    try:
        parsed = LabelAnswer.model_validate(_json_object(answer))
    except ValidationError:  # pragma: no cover - the validators accept anything
        raise llm.LlmError(502, UNREADABLE) from None
    return to_reading(parsed)
