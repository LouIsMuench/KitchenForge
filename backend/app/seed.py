"""Seed data (SPEC.md section 11).

Idempotent: existing rows are matched by name (ingredients) or title (recipes)
and left untouched, so running it on every startup never duplicates or
overwrites user edits.
"""

from __future__ import annotations

from typing import Any

from sqlmodel import Session, select

from app.models import (
    ContainerProfile,
    Ingredient,
    Recipe,
    RecipeIngredient,
    RecipeStep,
    Tag,
    utcnow,
)
from app.routers.tags import get_or_create_tag
from app.services import taxonomy

# Nutrition values are BLS/USDA oriented, per 100 g of the edible part.
# Keys: name, kcal, protein, carbs, fat, piece_weight_g, fridge days,
# freezer months, freezer suitability, is_staple, is_carb_base.
INGREDIENTS: list[dict[str, Any]] = [
    # --- Eggs (SPEC.md section 4: three separate ingredients, net without shell)
    {"name": "Ei (S)", "kcal": 143, "p": 12.6, "c": 0.7, "f": 9.5, "piece": 45,
     "fridge": 21, "freezer": None, "freezer_score": "red"},
    {"name": "Ei (M)", "kcal": 143, "p": 12.6, "c": 0.7, "f": 9.5, "piece": 55,
     "fridge": 21, "freezer": None, "freezer_score": "red"},
    {"name": "Ei (L)", "kcal": 143, "p": 12.6, "c": 0.7, "f": 9.5, "piece": 65,
     "fridge": 21, "freezer": None, "freezer_score": "red"},
    # --- Meat, fish, meat alternatives
    {"name": "Hähnchenbrust, roh", "kcal": 106, "p": 23.1, "c": 0.0, "f": 1.3,
     "fridge": 2, "freezer": 9, "freezer_score": "green"},
    {"name": "Putenbrust, roh", "kcal": 105, "p": 24.0, "c": 0.0, "f": 0.7,
     "fridge": 2, "freezer": 9, "freezer_score": "green"},
    {"name": "Rinderhackfleisch", "kcal": 212, "p": 18.6, "c": 0.0, "f": 15.0,
     "fridge": 1, "freezer": 3, "freezer_score": "green"},
    {"name": "Hackfleisch gemischt", "kcal": 260, "p": 18.0, "c": 0.0, "f": 21.0,
     "fridge": 1, "freezer": 3, "freezer_score": "green"},
    {"name": "Schweineschnitzel", "kcal": 118, "p": 21.5, "c": 0.0, "f": 3.2,
     "fridge": 2, "freezer": 9, "freezer_score": "green"},
    {"name": "Lachs, roh", "kcal": 208, "p": 20.0, "c": 0.0, "f": 13.6,
     "fridge": 1, "freezer": 6, "freezer_score": "green"},
    {"name": "Thunfisch im eigenen Saft", "kcal": 111, "p": 25.5, "c": 0.0, "f": 0.8,
     "fridge": 4, "freezer": 6, "freezer_score": "green"},
    {"name": "Tofu, natur", "kcal": 122, "p": 13.0, "c": 2.5, "f": 6.9,
     "fridge": 5, "freezer": 6, "freezer_score": "yellow"},
    # --- Dairy
    {"name": "Magerquark", "kcal": 67, "p": 12.6, "c": 3.8, "f": 0.3,
     "fridge": 14, "freezer": None, "freezer_score": "yellow"},
    {"name": "Speisequark 20 %", "kcal": 129, "p": 12.0, "c": 3.6, "f": 6.4,
     "fridge": 14, "freezer": None, "freezer_score": "yellow"},
    {"name": "Naturjoghurt 3,5 %", "kcal": 66, "p": 3.9, "c": 4.6, "f": 3.5,
     "fridge": 14, "freezer": None, "freezer_score": "yellow"},
    {"name": "Griechischer Joghurt", "kcal": 133, "p": 4.5, "c": 4.2, "f": 10.6,
     "fridge": 14, "freezer": None, "freezer_score": "yellow"},
    {"name": "Milch 3,5 %", "kcal": 64, "p": 3.4, "c": 4.8, "f": 3.6,
     "fridge": 7, "freezer": None, "freezer_score": "yellow"},
    {"name": "Sahne 30 %", "kcal": 292, "p": 2.1, "c": 3.1, "f": 30.6,
     "fridge": 7, "freezer": None, "freezer_score": "red"},
    {"name": "Butter", "kcal": 741, "p": 0.6, "c": 0.6, "f": 82.0,
     "fridge": 30, "freezer": 6, "freezer_score": "green"},
    {"name": "Parmesan", "kcal": 431, "p": 38.5, "c": 0.0, "f": 29.0,
     "fridge": 30, "freezer": 3, "freezer_score": "green"},
    {"name": "Mozzarella", "kcal": 280, "p": 18.1, "c": 3.1, "f": 21.5,
     "fridge": 10, "freezer": 3, "freezer_score": "yellow"},
    {"name": "Feta", "kcal": 264, "p": 14.2, "c": 0.7, "f": 22.5,
     "fridge": 21, "freezer": 3, "freezer_score": "yellow"},
    # --- Oils, fats, staples
    {"name": "Olivenöl", "kcal": 884, "p": 0.0, "c": 0.0, "f": 100.0,
     "fridge": 365, "freezer": None, "freezer_score": "green", "staple": True},
    {"name": "Rapsöl", "kcal": 884, "p": 0.0, "c": 0.0, "f": 100.0,
     "fridge": 365, "freezer": None, "freezer_score": "green"},
    {"name": "Weizenmehl Type 405", "kcal": 348, "p": 10.3, "c": 71.5, "f": 1.0,
     "fridge": 180, "freezer": None, "freezer_score": "green", "staple": True},
    {"name": "Dinkelmehl Type 630", "kcal": 341, "p": 11.5, "c": 67.5, "f": 1.7,
     "fridge": 180, "freezer": None, "freezer_score": "green"},
    {"name": "Salz", "kcal": 0, "p": 0.0, "c": 0.0, "f": 0.0,
     "fridge": None, "freezer": None, "freezer_score": "green", "staple": True},
    {"name": "Pfeffer, schwarz", "kcal": 255, "p": 10.4, "c": 38.6, "f": 3.3,
     "fridge": None, "freezer": None, "freezer_score": "green", "staple": True},
    {"name": "Wasser", "kcal": 0, "p": 0.0, "c": 0.0, "f": 0.0,
     "fridge": None, "freezer": 12, "freezer_score": "green", "staple": True},
    {"name": "Zucker", "kcal": 400, "p": 0.0, "c": 100.0, "f": 0.0,
     "fridge": None, "freezer": None, "freezer_score": "green", "staple": True},
    {"name": "Honig", "kcal": 304, "p": 0.4, "c": 82.4, "f": 0.0,
     "fridge": None, "freezer": None, "freezer_score": "green"},
    {"name": "Backpulver", "kcal": 53, "p": 0.0, "c": 21.0, "f": 0.0,
     "fridge": None, "freezer": None, "freezer_score": "green"},
    # --- Carb bases (SPEC.md section 11)
    {"name": "Reis (roh)", "kcal": 349, "p": 7.5, "c": 76.5, "f": 0.9,
     "fridge": 365, "freezer": None, "freezer_score": "green", "carb": True},
    {"name": "Basmatireis (roh)", "kcal": 352, "p": 8.0, "c": 77.0, "f": 0.8,
     "fridge": 365, "freezer": None, "freezer_score": "green", "carb": True},
    {"name": "Pasta (roh)", "kcal": 359, "p": 12.5, "c": 71.5, "f": 1.5,
     "fridge": 365, "freezer": None, "freezer_score": "green", "carb": True},
    {"name": "Vollkornnudeln (roh)", "kcal": 348, "p": 13.4, "c": 65.0, "f": 2.5,
     "fridge": 365, "freezer": None, "freezer_score": "green", "carb": True},
    {"name": "Kartoffeln", "kcal": 77, "p": 2.0, "c": 15.0, "f": 0.1,
     "fridge": 21, "freezer": None, "freezer_score": "yellow", "carb": True},
    {"name": "Süßkartoffel", "kcal": 86, "p": 1.6, "c": 18.4, "f": 0.1,
     "fridge": 21, "freezer": 6, "freezer_score": "yellow", "carb": True},
    {"name": "Haferflocken", "kcal": 372, "p": 13.5, "c": 58.7, "f": 7.0,
     "fridge": 180, "freezer": None, "freezer_score": "green", "carb": True},
    {"name": "Quinoa (roh)", "kcal": 368, "p": 14.1, "c": 64.2, "f": 6.1,
     "fridge": 365, "freezer": None, "freezer_score": "green", "carb": True},
    {"name": "Couscous (roh)", "kcal": 376, "p": 12.8, "c": 77.4, "f": 0.6,
     "fridge": 365, "freezer": None, "freezer_score": "green", "carb": True},
    {"name": "Vollkornbrot", "kcal": 250, "p": 8.5, "c": 45.0, "f": 3.1,
     "fridge": 7, "freezer": 3, "freezer_score": "green", "carb": True},
    # --- Legumes, pulses
    {"name": "Linsen (trocken)", "kcal": 353, "p": 25.8, "c": 60.0, "f": 1.1,
     "fridge": 365, "freezer": None, "freezer_score": "green"},
    {"name": "Kidneybohnen (Dose)", "kcal": 110, "p": 7.0, "c": 15.0, "f": 0.5,
     "fridge": 3, "freezer": 6, "freezer_score": "green"},
    {"name": "Kichererbsen (Dose)", "kcal": 120, "p": 7.0, "c": 17.0, "f": 2.2,
     "fridge": 3, "freezer": 6, "freezer_score": "green"},
    {"name": "Mais (Dose)", "kcal": 86, "p": 3.3, "c": 16.0, "f": 1.4,
     "fridge": 3, "freezer": 6, "freezer_score": "green"},
    {"name": "Erbsen (TK)", "kcal": 81, "p": 5.4, "c": 14.0, "f": 0.4,
     "fridge": 2, "freezer": 12, "freezer_score": "green"},
    # --- Vegetables
    {"name": "Brokkoli", "kcal": 34, "p": 2.8, "c": 7.0, "f": 0.4,
     "fridge": 4, "freezer": 12, "freezer_score": "green"},
    {"name": "Blumenkohl", "kcal": 25, "p": 1.9, "c": 5.0, "f": 0.3,
     "fridge": 5, "freezer": 12, "freezer_score": "green"},
    {"name": "Karotte", "kcal": 41, "p": 0.9, "c": 9.6, "f": 0.2,
     "fridge": 14, "freezer": 12, "freezer_score": "green"},
    {"name": "Zucchini", "kcal": 17, "p": 1.2, "c": 3.1, "f": 0.2,
     "fridge": 7, "freezer": 6, "freezer_score": "yellow"},
    {"name": "Paprika, rot", "kcal": 31, "p": 1.0, "c": 6.0, "f": 0.3,
     "fridge": 7, "freezer": 8, "freezer_score": "green"},
    {"name": "Tomaten", "kcal": 18, "p": 0.9, "c": 3.9, "f": 0.2,
     "fridge": 7, "freezer": 8, "freezer_score": "yellow"},
    {"name": "Passierte Tomaten", "kcal": 38, "p": 1.6, "c": 7.0, "f": 0.3,
     "fridge": 5, "freezer": 6, "freezer_score": "green"},
    {"name": "Tomatenmark", "kcal": 82, "p": 4.1, "c": 18.9, "f": 0.5,
     "fridge": 14, "freezer": 6, "freezer_score": "green"},
    {"name": "Zwiebel", "kcal": 40, "p": 1.1, "c": 9.3, "f": 0.1,
     "fridge": 30, "freezer": 6, "freezer_score": "green"},
    {"name": "Knoblauch", "kcal": 149, "p": 6.4, "c": 33.0, "f": 0.5,
     "fridge": 60, "freezer": 6, "freezer_score": "green"},
    {"name": "Lauch", "kcal": 61, "p": 1.5, "c": 14.2, "f": 0.3,
     "fridge": 10, "freezer": 8, "freezer_score": "green"},
    {"name": "Spinat (TK)", "kcal": 23, "p": 2.9, "c": 1.4, "f": 0.4,
     "fridge": 2, "freezer": 12, "freezer_score": "green"},
    {"name": "Champignons", "kcal": 22, "p": 3.1, "c": 3.3, "f": 0.3,
     "fridge": 5, "freezer": 6, "freezer_score": "yellow"},
    {"name": "Gurke", "kcal": 12, "p": 0.7, "c": 1.8, "f": 0.2,
     "fridge": 10, "freezer": None, "freezer_score": "red"},
    {"name": "Avocado", "kcal": 160, "p": 2.0, "c": 8.5, "f": 15.0,
     "fridge": 5, "freezer": None, "freezer_score": "red"},
    # --- Fruit
    {"name": "Apfel", "kcal": 52, "p": 0.3, "c": 13.8, "f": 0.2,
     "fridge": 21, "freezer": 8, "freezer_score": "yellow"},
    {"name": "Banane", "kcal": 89, "p": 1.1, "c": 22.8, "f": 0.3,
     "fridge": 5, "freezer": 6, "freezer_score": "green"},
    {"name": "Beeren, gemischt (TK)", "kcal": 50, "p": 0.9, "c": 10.0, "f": 0.4,
     "fridge": 2, "freezer": 12, "freezer_score": "green"},
    {"name": "Zitrone", "kcal": 29, "p": 1.1, "c": 9.3, "f": 0.3,
     "fridge": 21, "freezer": 6, "freezer_score": "green"},
    # --- Nuts, seeds, misc
    {"name": "Mandeln", "kcal": 579, "p": 21.2, "c": 21.6, "f": 49.9,
     "fridge": 180, "freezer": 12, "freezer_score": "green"},
    {"name": "Walnüsse", "kcal": 654, "p": 15.2, "c": 13.7, "f": 65.2,
     "fridge": 120, "freezer": 12, "freezer_score": "green"},
    {"name": "Erdnussbutter", "kcal": 588, "p": 25.1, "c": 20.0, "f": 50.0,
     "fridge": 90, "freezer": None, "freezer_score": "green"},
    {"name": "Kokosmilch", "kcal": 230, "p": 2.3, "c": 5.5, "f": 22.0,
     "fridge": 5, "freezer": 6, "freezer_score": "yellow"},
    {"name": "Sojasauce", "kcal": 53, "p": 8.1, "c": 4.9, "f": 0.1,
     "fridge": 365, "freezer": None, "freezer_score": "green"},
    {"name": "Gemüsebrühe", "kcal": 4, "p": 0.3, "c": 0.5, "f": 0.1,
     "fridge": None, "freezer": None, "freezer_score": "green"},
    {"name": "Currypulver", "kcal": 325, "p": 14.3, "c": 58.2, "f": 14.0,
     "fridge": None, "freezer": None, "freezer_score": "green"},
    {"name": "Chilipulver", "kcal": 282, "p": 13.5, "c": 49.7, "f": 14.3,
     "fridge": None, "freezer": None, "freezer_score": "green"},
    {"name": "Kreuzkümmel", "kcal": 375, "p": 17.8, "c": 44.2, "f": 22.3,
     "fridge": None, "freezer": None, "freezer_score": "green"},
    {"name": "Oregano, getrocknet", "kcal": 265, "p": 9.0, "c": 68.9, "f": 4.3,
     "fridge": None, "freezer": None, "freezer_score": "green"},
    {"name": "Zimt", "kcal": 247, "p": 4.0, "c": 80.6, "f": 1.2,
     "fridge": None, "freezer": None, "freezer_score": "green"},
    {"name": "Vanilleextrakt", "kcal": 288, "p": 0.1, "c": 12.7, "f": 0.1,
     "fridge": None, "freezer": None, "freezer_score": "green"},
]

# SPEC.md section 11: four fixed container profiles.
CONTAINER_PROFILES: list[dict[str, Any]] = [
    {"name": "Topf groß", "tare_weight_g": 1200.0, "kind": "cookware"},
    {"name": "Pfanne", "tare_weight_g": 900.0, "kind": "cookware"},
    {"name": "Glasbox 1L", "tare_weight_g": 450.0, "kind": "storage"},
    {"name": "Glasbox 500ml", "tare_weight_g": 320.0, "kind": "storage"},
]

# SPEC.md section 11: three example recipes, with timer texts in the step text
# so the phase 2 regex has something to recognise.
RECIPES: list[dict[str, Any]] = [
    {
        "title": "Hähnchen-Reis-Bowl",
        "description": "Schnelle Bowl mit Hähnchenbrust, Reis und viel Gemüse.",
        "servings": 2,
        "tags": ["Bowl", "Mealprep", "High Protein"],
        "ingredients": [
            ("Hähnchenbrust, roh", 300.0, False),
            ("Reis (roh)", 150.0, False),
            ("Brokkoli", 250.0, False),
            ("Paprika, rot", 100.0, False),
            ("Olivenöl", 15.0, False),
            ("Sojasauce", 20.0, False),
            ("Salz", 3.0, False),
            ("Pfeffer, schwarz", 1.0, False),
        ],
        "steps": [
            ("Reis mit der doppelten Menge Wasser aufsetzen und 12 Minuten "
             "quellen lassen.", None),
            ("Hähnchenbrust in Streifen schneiden, salzen und pfeffern.", None),
            ("Olivenöl in der Pfanne erhitzen und das Hähnchen 6 Minuten "
             "scharf anbraten.", None),
            ("Brokkoli und Paprika zugeben und 4 Minuten mitbraten.", None),
            ("Mit Sojasauce ablöschen, kurz ziehen lassen und auf Schüsseln "
             "verteilen.", None),
        ],
    },
    {
        "title": "Overnight Oats mit Magerquark",
        "description": "Proteinreiches Frühstück, über Nacht im Kühlschrank "
                       "gequollen.",
        "servings": 1,
        "tags": ["Frühstück", "Mealprep", "Vegetarisch"],
        "ingredients": [
            ("Haferflocken", 60.0, False),
            ("Magerquark", 200.0, False),
            ("Milch 3,5 %", 100.0, False),
            ("Banane", 100.0, False),
            ("Beeren, gemischt (TK)", 80.0, False),
            ("Honig", 15.0, False),
            ("Zimt", 2.0, False),
        ],
        "steps": [
            ("Haferflocken, Magerquark und Milch in einem Glas verrühren.", None),
            ("Zimt und Honig unterrühren, Glas verschließen.", None),
            ("Mindestens 8 Stunden kalt stellen, am besten über Nacht.", None),
            ("Vor dem Servieren mit Banane und Beeren toppen.", None),
        ],
    },
    {
        "title": "Chili con Carne",
        "description": "Kräftiger Eintopf mit Hackfleisch und Kidneybohnen – "
                       "gut zum Einfrieren.",
        "servings": 4,
        "tags": ["Eintopf", "Mealprep", "Tiefkühl geeignet"],
        "ingredients": [
            ("Hackfleisch gemischt", 500.0, False),
            ("Kidneybohnen (Dose)", 400.0, False),
            ("Passierte Tomaten", 500.0, False),
            ("Zwiebel", 150.0, False),
            ("Knoblauch", 15.0, False),
            ("Paprika, rot", 200.0, False),
            ("Tomatenmark", 40.0, False),
            ("Olivenöl", 20.0, False),
            ("Chilipulver", 5.0, False),
            ("Kreuzkümmel", 3.0, False),
            ("Salz", 5.0, False),
            ("Pfeffer, schwarz", 2.0, False),
        ],
        "steps": [
            ("Zwiebel und Knoblauch würfeln, Paprika in Stücke schneiden.", None),
            ("Olivenöl im Topf erhitzen und die Zwiebeln 5 Minuten glasig "
             "andünsten.", None),
            ("Hackfleisch zugeben und 8 Minuten krümelig anbraten.", None),
            ("Tomatenmark, Chilipulver und Kreuzkümmel einrühren und 1 Minute "
             "rösten.", None),
            ("Mit passierten Tomaten ablöschen, Kidneybohnen zugeben und "
             "45 Minuten köcheln lassen.", None),
            ("Mit Salz und Pfeffer abschmecken.", None),
        ],
    },
]


def seed_ingredients(session: Session) -> int:
    """Insert missing ingredients. Returns the number of new rows."""
    existing = {name.casefold() for name in session.exec(select(Ingredient.name)).all()}
    created = 0
    for entry in INGREDIENTS:
        if entry["name"].casefold() in existing:
            continue
        session.add(
            Ingredient(
                name=entry["name"],
                kcal_per_100g=float(entry["kcal"]),
                protein_per_100g=float(entry["p"]),
                carbs_per_100g=float(entry["c"]),
                fat_per_100g=float(entry["f"]),
                piece_weight_g=entry.get("piece"),
                shelf_life_fridge_days=entry.get("fridge"),
                shelf_life_freezer_months=entry.get("freezer"),
                freezer_suitability=entry.get("freezer_score"),
                is_staple=bool(entry.get("staple", False)),
                is_carb_base=bool(entry.get("carb", False)),
                source="seed",
            )
        )
        created += 1
    session.commit()
    return created


def seed_container_profiles(session: Session) -> int:
    """Insert missing container profiles. Returns the number of new rows."""
    existing = {
        name.casefold() for name in session.exec(select(ContainerProfile.name)).all()
    }
    created = 0
    for entry in CONTAINER_PROFILES:
        if entry["name"].casefold() in existing:
            continue
        session.add(ContainerProfile(**entry))
        created += 1
    session.commit()
    return created


def seed_recipes(session: Session) -> int:
    """Insert missing example recipes. Returns the number of new rows."""
    existing = {title.casefold() for title in session.exec(select(Recipe.title)).all()}
    by_name = {
        ingredient.name: ingredient
        for ingredient in session.exec(select(Ingredient)).all()
    }
    created = 0
    for entry in RECIPES:
        if entry["title"].casefold() in existing:
            continue
        now = utcnow()
        recipe = Recipe(
            title=entry["title"],
            description=entry["description"],
            servings=entry["servings"],
            created_at=now,
            updated_at=now,
        )
        session.add(recipe)
        session.commit()
        session.refresh(recipe)

        pairs: list[tuple[float, Ingredient]] = []
        for position, (name, amount_g, is_optional) in enumerate(entry["ingredients"]):
            ingredient = by_name.get(name)
            if ingredient is None:
                # A seed recipe must never reference a missing ingredient; skip
                # defensively rather than failing the whole startup.
                continue
            session.add(
                RecipeIngredient(
                    recipe_id=recipe.id or 0,
                    ingredient_id=ingredient.id or 0,
                    amount_g=amount_g,
                    is_optional=is_optional,
                    position=position,
                )
            )
            pairs.append((amount_g, ingredient))

        for position, (text, duration_seconds) in enumerate(entry["steps"]):
            session.add(
                RecipeStep(
                    recipe_id=recipe.id or 0,
                    position=position,
                    text=text,
                    duration_seconds=duration_seconds,
                )
            )

        # SPEC.md section 6.2: the seeded recipes get their taxonomy too.
        recipe.auto_protein_source = taxonomy.detect_protein_source(pairs)
        recipe.auto_carb_base = taxonomy.detect_carb_base(pairs)
        session.add(recipe)

        from app.models import RecipeTag

        for tag_name in entry["tags"]:
            tag: Tag = get_or_create_tag(session, tag_name)
            session.add(RecipeTag(recipe_id=recipe.id or 0, tag_id=tag.id or 0))

        session.commit()
        created += 1
    return created


def run_seed(session: Session) -> dict[str, int]:
    """Run every seed step. Safe to call on each startup (idempotent)."""
    return {
        "ingredients": seed_ingredients(session),
        "recipes": seed_recipes(session),
        "container_profiles": seed_container_profiles(session),
    }
