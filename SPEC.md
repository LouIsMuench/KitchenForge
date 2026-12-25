# KitchenForge – System Specification (verbindlich)

> Diese Datei ist die einzige Quelle der Wahrheit. Arbeite phasenweise
> (siehe Abschnitt 12). Halte dich strikt an diese Spezifikation. Baue
> nichts, was hier nicht steht. Bei Unklarheit: triff eine Annahme,
> markiere sie als `// TODO(ANNahme): ...` und liste sie im Abschlussbericht.

## 1. Mission & Scope

KitchenForge ist eine mobile-first, selbst-gehostete PWA für präzise
Rezept-Nährwertberechnung, Live-Skalierung, einen aktiven Kochmodus mit
Roh-vs-Gekocht-Kalkulation, Mealprep-/Tiefkühl-Inventar und Pantry-Matching.

- Nutzer: 1–2 Personen, ein Haushalt, Single-Tenant, gemeinsame SQLite-DB.
- Zielhardware: Raspberry Pi 4 (ARM64), Docker Compose, HTTPS via Tailscale Serve.
- Endgeräte: ausschließlich Android-Smartphones (Chrome). Desktop-Ansicht
  funktioniert, ist aber zweitrangig.
- UI-Sprache: Deutsch. Code, Identifier, Kommentare: Englisch.
- KI-Rezeptimport (Ergänzung, vom Nutzer beschlossen, Abschnitt 6.8):
  optional und ausgeschaltet, solange kein API-Key hinterlegt ist. Screenshots, Text und
  (ab Phase 8) Videos werden an den eingestellten LLM-Anbieter geschickt,
  verlassen also das Haus. Das Ergebnis ist immer nur ein Entwurf im
  Rezept-Editor; gespeichert wird erst nach Prüfung durch den Nutzer.

OUT OF SCOPE (nicht bauen):
- Kein Kalorientagebuch / Food Diary, keine Defizit- oder Tageszielberechnung.
- Keine iOS-Unterstützung für den Barcode-Scanner (BarcodeDetector ist
  Chrome/Android-only; auf anderen Browsern den Scanner-Button deaktiviert
  lassen und den Grund als Hinweis anzeigen, CHANGES.md C2).
- Kein Offline-Schreiben im Browser: PWA-Offline = nur lesender Cache. Die
  Android-APK darf offline Vorrat, Mealprep-Inventar, Zutaten und Rezepte
  bearbeiten und gleicht im Heimnetz ab (Abschnitt 2, Ausbaustufe B).
- Keine Mehrbenutzerverwaltung.
- KI-Import: kein automatisches Speichern ohne Prüfung, kein Herunterladen von
  Instagram-/TikTok-Links (Nutzungsbedingungen, Login), keine vom Modell
  geschätzten Makros für neue Zutaten.

## 2. Tech-Stack (fixiert)

- Backend: FastAPI, Python 3.11+, Pydantic v2, SQLModel (SQLAlchemy 2.0), Uvicorn.
- DB: SQLite, WAL-Modus (`PRAGMA journal_mode=WAL;`), Datei unter
  `/app/data/kitchenforge.db`, Docker-Volume auf `/app/data`.
- Frontend: SvelteKit (neueste stabile Version) + Tailwind CSS. Icons: Material
  Symbols Rounded, Schrift: DM Sans (Ziffern, die sich ändern: DM Mono 500),
  beide selbst gehostet unter `frontend/static/fonts/` (Phase 11a; ersetzt
  `lucide-svelte`). Zur Laufzeit wird nichts von Google geladen.
- PWA: `@vite-pwa/sveltekit` (Service Worker, Manifest).
- Bilder: Pillow → WebP, max. Breite 1200 px, Qualität 80, EXIF entfernen.
- Barcode: native `BarcodeDetector` API (kein ZXing).
- Externe API: Open Food Facts v2 (Barcode-Lookup mit SQLite-Cache; dazu die
  Volltextsuche nach Produkten, Abschnitt 6.7). Beides läuft über das Backend.
- Keine weiteren State-Management-Frameworks (Svelte Stores genügen).
- Kein ORM außer SQLModel, kein Redis, kein Celery.
- Android-APK (Ergänzung, vom Nutzer beschlossen): Capacitor-Hülle unter
  `apk/` mit eingebautem Frontend (`npm run build:native`, ohne Service
  Worker), läuft unter `http://localhost`. Den Pi erreicht sie über die
  Heimnetz-IP oder eine zweite Adresse (Tailscale-IP), beide in den
  Einstellungen eingetragen (Standard-Port 8000, Prüfung über `/api/health` →
  `"app": "kitchenforge"`). Gewechselt wird von Hand: in den Einstellungen
  („Verbinden über“) oder direkt im Offline-Banner. Das Backend erlaubt
  per CORS genau den Origin `http://localhost`; Klartext-HTTP ist in der APK
  erlaubt. Alle Geräte teilen weiterhin die eine SQLite-DB auf dem Pi.
  Build per Gradle in Docker, appId `app.kitchenforge` (nie ändern).
  Lesender Offline-Cache (Teil von Ausbaustufe B, gebaut): ohne Service Worker
  speichert die APK jede Daten-Leseanfrage (Rezepte, Zutaten, Tags, Vorrat,
  Mealprep, Tara-Profile, Kochsessions) in localStorage. Gespeicherte Daten
  erscheinen immer sofort, erst dahinter wird der Pi gefragt; hat er Neueres,
  lädt die Seite still nach (nie über Getipptes). Antwortet er nicht, erscheint
  das Banner aus 9.0. Nur nach einem eigenen Schreibvorgang fragt das nächste
  Lesen zuerst den Pi. Beide Adressen teilen sich den Cache; die Übersicht lädt
  jedes Rezept und die Listen der anderen Seiten vor.
  Bilder sind offline nicht verfügbar (Initialen-Kachel).
  Offline-Bearbeiten (Ausbaustufe B, gebaut): in der APK gehen Schreibvorgänge
  für Vorrat (anlegen/ändern/löschen), Mealprep-Inventar (verbraucht/zurück,
  löschen), Zutaten und Rezepte (anlegen/ändern/löschen, ohne Foto) in eine
  geordnete Warteschlange in localStorage, wenn der Pi nicht erreichbar ist
  oder ältere Änderungen noch warten. Jede Änderung trägt eine Op-ID
  (Header `X-Op-Id`); der Pi speichert sie in derselben Transaktion wie die
  Änderung und beantwortet eine Wiederholung mit der gespeicherten Antwort,
  ohne sie erneut auszuführen (Tabelle `appliedop`, nicht im Backup, nach
  30 Tagen gelöscht). Offline angelegte Einträge bekommen negative Temp-IDs,
  die nach dem Abgleich überall durch die echte ID ersetzt werden (auch in
  der URL). Bis dahin zeigen Listen und Details die gecachten Daten mit den
  wartenden Änderungen darüber; Makros und MHD rechnet die App mit
  `macros.ts`/`mhd.ts` vor, „Was kann ich kochen?“ bleibt bis zum Abgleich
  alt. Abgleich beim Start, beim Zurückkehren in die App, sobald eine Anfrage
  wieder durchkommt, alle 30 s solange etwas wartet und per „Jetzt
  abgleichen“ in den Einstellungen. Konfliktregel: die letzte Änderung, die
  den Pi erreicht, gewinnt (keine Versionen). Keine Antwort, Timeout oder 5xx
  → Abgleich stoppt, die Reihenfolge bleibt. 4xx → diese Änderung gilt als
  fehlgeschlagen (Einstellungen: „Erneut versuchen“ / „Verwerfen“), der Rest
  läuft weiter; Änderungen an einem so nie angelegten Eintrag scheitern mit.
  Ein DELETE mit 404 gilt als erledigt. Nur online: Fotos, Kochmodus,
  Einräumen, Tara-Profile, KI, Backup, Barcode-Suche.
- LLM-API (Ergänzung, Abschnitt 6.8): jede OpenAI-kompatible Chat-Completions-API
  (Standard: OpenRouter `https://openrouter.ai/api/v1`; ebenso OpenAI, lokale
  Server wie Ollama/LM Studio). Aufruf mit der Standardbibliothek
  (`urllib.request`, wie `services/off.py`), keine neue Python-Abhängigkeit.
  Ab Phase 8 zusätzlich `ffmpeg` im Runtime-Image.

## 3. Projektstruktur

```
kitchenforge/
├── SPEC.md
├── docker-compose.yml
├── Dockerfile                  # Multi-Stage: Frontend-Build -> Backend serviert Static
├── backend/
│   ├── app/
│   │   ├── main.py             # FastAPI-App, Static Files, CORS nur für die APK (Abschnitt 2)
│   │   ├── db.py               # Engine, WAL, Session
│   │   ├── models.py           # SQLModel-Entities (Abschnitt 5)
│   │   ├── schemas.py          # Pydantic-Request/Response
│   │   ├── routers/            # recipes, ingredients, tags, cook_sessions,
│   │   │                       # batches, pantry, barcode, backup, settings,
│   │   │                       # ai_settings, recipe_import (6.8)
│   │   ├── services/           # macros.py, taxonomy.py, shelf_life.py,
│   │   │                       # coverage.py, images.py, off.py,
│   │   │                       # keystore.py, llm.py, recipe_import.py,
│   │   │                       # video.py (6.8), label_import.py (6.7)
│   │   └── seed.py             # Seed-Daten (Abschnitt 11), idempotent
│   ├── scripts/
│   │   └── generate_pwa_icons.py  # PWA-Icons aus Code (Pillow), C1
│   └── requirements.txt
├── frontend/
│   ├── src/routes/             # siehe Abschnitt 9 (UI)
│   ├── src/lib/components/
│   ├── src/lib/stores/         # timerStore, pantryStore
│   └── ...
└── apk/                        # Capacitor-Hülle (Abschnitt 2): android/, scripts/
```

## 4. Einheiten, Mengen & Portionen

- Interne Wahrheit ist IMMER Gramm (`amount_g: float`).
- Zutaten können ein optionales Stückgewicht haben (`piece_weight_g`). Im UI
  kann dann zwischen Eingabe in `g` und `Stück` umgeschaltet werden;
  gespeichert wird immer Gramm. Anzeige bei Stück: `× 2 (110 g)`.
- Eier: als drei getrennte Zutaten geseedet: `Ei (S)` = 45 g,
  `Ei (M)` = 55 g, `Ei (L)` = 65 g (Netto ohne Schale, editierbar).
- Portionen: Jedes Rezept hat `servings: int >= 1`. Eine Portion ist
  Gesamtergebnis geteilt durch `servings`. Keine weitere Portionseinheit.
- Detailseite hat einen Skalierungs-Stepper (Faktor 0,5×–10× in
  Portions-Schritten), der alle Mengen und Makros live multipliziert.
- Rundung: kcal auf ganze Zahl, P/C/F auf 0,1 g, Mengen-Eingabe in 1-g-Schritten.

## 5. Datenmodell (SQLModel, verbindlich)

```python
class Ingredient(SQLModel, table=True):
    id: int | None = Field(default=None, primary_key=True)
    name: str = Field(index=True, unique=True)      # z.B. "Hähnchenbrust, roh"
    kcal_per_100g: float
    protein_per_100g: float
    carbs_per_100g: float
    fat_per_100g: float
    piece_weight_g: float | None = None             # Stückgewicht (optional)
    shelf_life_fridge_days: int | None = None       # Haltbarkeit Kühlschrank
    shelf_life_freezer_months: int | None = None    # Haltbarkeit TK
    freezer_suitability: str | None = None          # "green" | "yellow" | "red"
    is_staple: bool = False                         # Salz, Pfeffer, Öl, Mehl, Wasser
    is_carb_base: bool = False                      # Sättigungsbeilage (Pasta, Reis, ...)
    barcode: str | None = None
    source: str = "manual"                          # "seed" | "manual" | "off"

class Tag(SQLModel, table=True):
    id: int | None = Field(default=None, primary_key=True)
    name: str = Field(unique=True)                  # case-insensitive eindeutig

class RecipeTag(SQLModel, table=True):
    recipe_id: int = Field(foreign_key="recipe.id", primary_key=True)
    tag_id: int = Field(foreign_key="tag.id", primary_key=True)

class Recipe(SQLModel, table=True):
    id: int | None = Field(default=None, primary_key=True)
    title: str
    description: str | None = None
    servings: int                                   # >= 1
    image_path: str | None = None                   # /app/data/images/{uuid}.webp
    auto_protein_source: str | None = None          # Zutatenname (Abschnitt 6.2)
    auto_carb_base: str | None = None               # Zutatenname
    created_at: datetime
    updated_at: datetime

class RecipeIngredient(SQLModel, table=True):
    id: int | None = Field(default=None, primary_key=True)
    recipe_id: int = Field(foreign_key="recipe.id", index=True)
    ingredient_id: int = Field(foreign_key="ingredient.id")
    amount_g: float
    is_optional: bool = False
    position: int                                   # Reihenfolge

class RecipeStep(SQLModel, table=True):
    id: int | None = Field(default=None, primary_key=True)
    recipe_id: int = Field(foreign_key="recipe.id", index=True)
    position: int
    text: str
    duration_seconds: int | None = None             # optional explizit

class CookSession(SQLModel, table=True):
    id: int | None = Field(default=None, primary_key=True)
    recipe_id: int = Field(foreign_key="recipe.id")
    status: str = "active"                          # "active" | "completed" | "cancelled"
    cookware_profile_id: int | None = Field(default=None, foreign_key="containerprofile.id")
    scale_factor: float = 1.0                        # Portions-Skalierung (Abschnitt 6.4)
    raw_total_weight_g: float                       # Summe der Ist-Mengen
    cooked_weight_g: float | None = None            # Netto-Endgewicht (brutto - Tara)
    started_at: datetime
    finished_at: datetime | None = None

class CookSessionIngredient(SQLModel, table=True):  # Override-Snapshot, nie Basisrezept ändern
    id: int | None = Field(default=None, primary_key=True)
    session_id: int = Field(foreign_key="cooksession.id", index=True)
    ingredient_id: int = Field(foreign_key="ingredient.id")
    amount_g: float

class ContainerProfile(SQLModel, table=True):       # Tara-Profile
    id: int | None = Field(default=None, primary_key=True)
    name: str                                       # z.B. "Glasbox 1L", "Topf groß"
    tare_weight_g: float
    kind: str                                       # "cookware" | "storage"

class BatchContainer(SQLModel, table=True):         # Eingelagerte Vorratsdose
    id: int | None = Field(default=None, primary_key=True)
    cook_session_id: int = Field(foreign_key="cooksession.id", index=True)
    container_profile_id: int = Field(foreign_key="containerprofile.id")
    fill_weight_g: float                            # Netto-Inhalt
    storage: str                                    # "fridge" | "freezer"
    produced_at: datetime
    expires_at: date                                # berechnet (Abschnitt 6.5)
    consumed: bool = False

class PantryItem(SQLModel, table=True):
    id: int | None = Field(default=None, primary_key=True)
    ingredient_id: int = Field(foreign_key="ingredient.id", unique=True)
    quantity_g: float | None = None
    expires_at: date | None = None
    updated_at: datetime

class BarcodeCache(SQLModel, table=True):
    barcode: str = Field(primary_key=True)
    product_name: str
    kcal_per_100g: float | None
    protein_per_100g: float | None
    carbs_per_100g: float | None
    fat_per_100g: float | None
    raw_json: str
    fetched_at: datetime                            # TTL: 90 Tage
```

Regeln:
- Löschen einer Zutat, die in Rezepten verwendet wird: blockieren, Fehlermeldung.
- Löschen eines Rezepts: kaskadiert auf RecipeIngredient, RecipeStep, RecipeTag.
- CookSessions bleiben nach Rezept-Löschung erhalten? Nein: Rezept-Löschung
  wird blockiert, solange aktive CookSessions existieren.

## 6. Fachlogik

### 6.1 Makroberechnung (Frontend live, Backend als Wahrheit beim Speichern)

$$Makro_{gesamt} = \sum_i \left( \frac{amount\_g_i}{100} \times Makro_{100g,i} \right)$$

Pro Portion: $Makro_{Portion} = \frac{Makro_{gesamt}}{servings}$.
Debounce im Editor: 50 ms. Die Sticky Macro-Bar zeigt: kcal gesamt, kcal/Portion,
P/C/F gesamt (farbcodiert).

### 6.2 Auto-Taxonomie beim Speichern (Backend, `services/taxonomy.py`)

1. `auto_protein_source`: Zutat mit dem höchsten absoluten Proteinbeitrag
   $ProteinAnteil_i = amount\_g_i \times \frac{protein_{100g,i}}{100}$,
   nur wenn dieser Beitrag >= 20 g beträgt. Gespeichert wird der Zutatenname.
2. `auto_carb_base`: unter Zutaten mit `is_carb_base = True` diejenige mit dem
   höchsten Carb-Beitrag, nur wenn >= 15 g. Sonst `None`.

### 6.3 Timer

- Zeiten im Schritttext per Regex erkennen:
  `(\d+(?:[.,]\d+)?)\s*(Minuten?|min|Sekunden?|sek|s|Stunden?|h)` → Button `[⏱ 12 Min]`.
- Sleep-Resilience: Timer speichern
  $\text{targetTimestamp} = \text{Date.now}() + dauerSekunden \times 1000$.
  Restanzeige bei `visibilitychange` und `focus` neu berechnen, niemals durch
  Intervall-Zählung akkumulieren.
- Ablauf: Web-Audio-API-Signalton (3× Beep), `navigator.vibrate([200,100,200])`,
  Dock visuell alarmieren (rot/pulsierend) bis manuell quittiert.
- Pause: verbleibende Restms speichern; Fortsetzen: neuer targetTimestamp.

### 6.4 Kochmodus (Session-Isolation & Schwund)

- Session-Start: Snapshot aller RecipeIngredients in CookSessionIngredients.
  Overrides ändern NIEMALS das Basisrezept.
- Der Snapshot übernimmt den Portions-Skalierungsfaktor der Detailseite
  (`scale_factor`, Default 1.0, Grenzen 0,5–10 gemäß Abschnitt 4): gespeichert
  wird $amount\_g \times scale\_factor$ mit einer Nachkommastelle, mindestens
  jedoch 1 g. `CookSession.scale_factor` hält den Faktor selbst,
  `original_amount_g` den skalierten Ausgangswert (Basis für Durchstreichen und
  Reset) und `recipe_total_weight_g` die skalierte Rezeptsumme. Das Basisrezept
  bleibt dabei unverändert.
- `raw_total_weight_g` = Summe der Ist-Mengen (inkl. Overrides).
- Fertigstellung: Nutzer wählt Kochgeschirr-Profil (kind="cookware") und gibt
  Bruttogewicht ein:
  $cooked\_weight\_g = brutto - tare\_weight\_g$.
  Validierung: Ergebnis muss > 0 sein, sonst Fehlermeldung.
- Gekochte Nährwerte:
  $$Naehrwert_{gekocht\_100g} = \frac{Naehrwert_{roh\_gesamt}}{cooked\_weight\_g} \times 100$$
- Teller-Rechner: Eingabe Gramm → kcal/Makros = $gekocht_{100g} \times \frac{g}{100}$.

### 6.5 Mealprep / MHD (schwächstes Glied)

- Kühlschrank: $expires\_at = produced\_at + \min_i(shelf\_life\_fridge\_days_i)$
- TK: $expires\_at = produced\_at + \min_i(shelf\_life\_freezer\_months_i)$
  (Monate als dateutil-relativedelta).
- Zutaten ohne Haltbarkeitswert werden ignoriert; haben alle keinen Wert →
  `expires_at = None`, Anzeige "unbekannt".
- Hat eine Zutat `freezer_suitability = "red"` und der Nutzer wählt TK:
  Blockade-Warnung "⚠️ {Zutat} ist nicht zum Einfrieren geeignet", Speichern
  erst nach explizitem Bestätigen.
- Batch-Aufteilung: Summe der `fill_weight_g` darf `cooked_weight_g` nicht
  überschreiten (UI zeigt Restmenge live; Überschreitung = Speichern blockiert).

### 6.6 Pantry-Matcher

- Staples (`is_staple = True`) und optionale Zutaten blockieren nie.
- $Z_{relevant} = Z_{Rezept} \setminus (Z_{Staples} \cup Z_{optional})$
- $Coverage = \frac{|Z_{relevant} \cap Z_{Pantry}|}{|Z_{relevant}|} \times 100\%$
- Kategorien: 🟢 100 % | 🟡 1–2 Zutaten fehlen | ⚪ ≥ 60 % | (unter 60 %: ausgeblendet)
- Sortierung: Coverage absteigend; innerhalb gleicher Kategorie Rezepte zuerst,
  die Pantry-Items mit dem frühesten `expires_at` verwerten (Badge "verbraucht {Zutat}").

### 6.7 Open Food Facts (Barcode-Lookup)

- Endpoint: `GET https://world.openfoodfacts.org/api/v2/product/{barcode}.json`
  mit `fields=product_name,nutriments` und Header
  `User-Agent: KitchenForge/1.0 (self-hosted, private use)`.
- Zuerst BarcodeCache prüfen (TTL 90 Tage), dann API. API-Fehler/Timeout
  (5 s) → 404-artige Antwort "Produkt nicht gefunden / offline", UI bietet
  manuelles Anlegen an.
- Nutriments: `energy-kcal_100g`, `proteins_100g`, `carbohydrates_100g`, `fat_100g`.
- Max. 1 Request/Sekunde (einfacher Server-seitiger Throttle genügt).
- Produktsuche (Ergänzung, Vorlage openMacro): `GET /food-search?q=&page=` ruft
  `https://search.openfoodfacts.org/search?q=…&langs=de` (24 Treffer je Seite,
  gleicher User-Agent und Throttle, Timeout 8 s, ein Versuch je Aufruf). Nicht
  openMacros `cgi/search.pl`: das antwortete im Dezember 2026 auf etwa jede
  zweite Anfrage mit 503. Nur auf
  ausdrücklichen Tipp ("„…“ online suchen"), weil OFF etwa 10 Suchen/Minute
  erlaubt; Ausnahme sind ungeklärte Zeilen des KI-Imports (Abschnitt 9.3). Treffer ohne plausible Energie werden verworfen (kcal 0–905; fehlt
  kcal oder ist sie unplausibel, gilt kJ/4,184; Gramm-Werte > 101 gelten als
  fehlend, 100–101 werden auf 100 gekappt). Deutscher Name bevorzugt und
  zuerst. Die Suchwörter werden auf Buchstaben, Ziffern und Binnen-`-.,`
  reduziert (der Dienst liest `q` als Lucene; „Ei (M“ wäre sonst ein 400);
  lehnt OFF eine Anfrage mit 4xx ab, gibt es keine Treffer statt 503. Antwort
  503 bei Überlast/Timeout; das Frontend versucht es dann nach 0,8 s und 3,2 s
  erneut ("Open Food Facts ist ausgelastet – neuer Versuch …").
- Etikett per Foto (Ergänzung, Vorlage openMacro): `POST /label-import` mit 1–2
  Bildern (Feld `images`: Nährwerttabelle, optional Vorderseite) liest über das
  KI-Modell aus Abschnitt 6.8 Name, Marke und kcal/kJ/P/K/F pro 100 g bzw.
  100 ml. Speichert nichts. Unsicher gelesene Felder und Plausibilitätshinweise
  (Energie weicht > 15 % von 4·P + 4·K + 9·F ab; Wert > 100 g; P+K+F > 100 g;
  > 900 kcal; negativ) werden im Zutaten-Formular mit "Bitte prüfen" markiert,
  blockieren das Speichern aber nicht. Ohne Tabelle: 422.

### 6.8 KI-Rezeptimport (Phasen 6–8)

**Grundsatz:** Das Modell liefert nur einen Entwurf. Der Import schreibt nichts
in die DB; gespeichert wird ausschließlich über den normalen Editor-Speichern-
Pfad (Abschnitt 6.1, Backend bleibt Autorität für Makros).

**Keystore (`services/keystore.py`)**
- Datei `/app/data/keystore.json`, Rechte `0600`, atomar geschrieben (temp +
  rename), gleiches Muster wie `/app/data/cookie-secret` (Abschnitt 10).
  Inhalt: `{"base_url", "model", "api_key"}` (ab Phase 8 zusätzlich
  `"transcribe_base_url", "transcribe_model", "transcribe_api_key"`).
- Liegt bewusst **nicht** in SQLite: dadurch nie im JSON-Export (Abschnitt 7
  `/export`) und nie durch `/import` überschreibbar.
- Keine Verschlüsselung: Der Schlüssel dafür läge auf demselben Volume und
  brächte nur Scheinsicherheit. `// TODO(ANNahme): "Keystore" = serverseitige
  0600-Datei, nicht der Android Keystore – der Pi ruft das LLM auf, nicht das Handy.`
- Der Key wird nie an einen Client zurückgegeben, nie geloggt und nie in
  Fehlermeldungen übernommen. Lesen liefert nur `key_set: bool` und
  `key_hint` (letzte 4 Zeichen).
- Ändert sich `base_url`, muss im selben Request ein neuer Key mitkommen,
  sonst 422 "Bitte API-Key für den neuen Anbieter neu eingeben" (verhindert,
  dass ein gespeicherter Key an einen fremden Server geht).
- `base_url`: `https://…` oder `http://` nur zu Loopback-/privaten Adressen
  (lokale Modelle im Heimnetz); kein Pfad nach `/v1` nötig, abschließender `/`
  wird entfernt.

**KI vom Handy aus (Android-App, Ergänzung, vom Nutzer beschlossen 07.12.2026)**
- In der Android-App ruft das **Handy** den Anbieter für Etikett-Foto (6.7)
  und Rezept-Import aus Bildern/Text auf, wie in openMacro. Der Key liegt
  verschlüsselt im Android Keystore des Handys (`SecureKeyPlugin`, AES-GCM)
  und geht nie zum Pi; Adresse und Modell liegen im localStorage der App.
- Prompts, Schemas, Auswertung und Zutaten-Abgleich bleiben auf dem Pi:
  `GET /ai-settings/prompts`, `POST /label-import/answer` und
  `POST /recipe-import/answer` (Body `{"answer": "<Modelltext>"}`, gleiche
  Antworten und Fehler wie die bisherigen Endpunkte, ohne Modellaufruf).
- Gleiche Regeln wie auf dem Pi: https bzw. http nur zu privaten Adressen,
  keine Weiterleitungen, neue Adresse nur mit neuem Key, Bilder vorher auf
  ≤ 1568 px verkleinert (JPEG), max. 6 Bilder / 20 000 Zeichen.
- Video-Import (Phase 8) läuft weiter auf dem Pi (`ffmpeg`) und braucht dort
  einen eigenen Key. Im Browser bleibt alles beim Pi-Keystore oben.

**LLM-Client (`services/llm.py`)**
- `POST {base_url}/chat/completions`, Header `Authorization: Bearer {key}`,
  Timeout 90 s. Bilder als `image_url` mit `data:image/webp;base64,…`, vorher
  über die bestehende Pillow-Pipeline (Abschnitt 2: WebP, max. 1200 px)
  verkleinert und nicht gespeichert.
- Strukturierte Antwort: `response_format = {"type": "json_schema", …}` mit dem
  `ImportDraft`-Schema. Lehnt der Anbieter das mit 400 ab, genau ein zweiter
  Versuch ohne `response_format` (das Prompt verlangt trotzdem reines JSON).
  Die Antwort wird **immer** mit Pydantic validiert; nicht parsebar → 502
  "Antwort des Modells nicht lesbar".
- Modellsuche: `GET {base_url}/models`, Ergebnis 10 min im Speicher je
  `base_url` gecacht. Tolerant gelesen: `data[].id` ist Pflicht, `name`,
  `context_length`, `architecture.input_modalities` (OpenRouter) optional.
  Filter `?q=` = Teilstring in `id` oder `name`, case-insensitive. Rückgabe
  `[{id, name, vision: true|false|null}]`, Modelle mit `vision = true` zuerst.
  `/models` nicht verfügbar → leere Liste + Hinweis; eine frei eingetippte
  Modell-ID ist **immer** erlaubt.
- Verbindungstest: eine Mini-Completion ("Antworte nur mit OK", max. 5 Tokens).

**Schema der Modellantwort (`ImportDraft`)**
```json
{ "title": "str", "description": "str|null", "servings": 1,
  "ingredients": [{ "name": "str", "amount": 2.0, "unit": "g|ml|Stück|EL|TL|Prise|null",
                    "amount_g_estimate": 20.0, "optional": false }],
  "steps": ["str"], "notes": ["str"] }
```
`servings` < 1 oder fehlend → 1. `notes` sammelt Unsicherheiten des Modells
(z. B. "Menge Öl unleserlich") und wird im Editor als Hinweisbox gezeigt.

**Zutatenabgleich & Gramm (`services/recipe_import.py`, rein, testbar)**
1. Name exakt (case-insensitive, getrimmt) gegen `Ingredient.name` →
   Status `matched`.
2. Sonst `difflib.get_close_matches` (Standardbibliothek, cutoff 0,75) über alle
   Zutatennamen → bester Treffer, Status `uncertain`.
3. Sonst Status `unknown`, `ingredient_id = null`, Originalname bleibt erhalten.
4. Gramm: `g` → amount; `ml` → amount (1 ml ≈ 1 g,
   `// TODO(ANNahme): Dichte 1`); `Stück` und Zutat mit `piece_weight_g` →
   amount × piece_weight_g; sonst `amount_g_estimate` mit Flag `estimated`;
   ohne jede Angabe → `amount_g = null`.
5. Gerundet auf ganze Gramm (Abschnitt 4).

**Video (nur Phase 8)**
- Upload einer Bildschirmaufnahme (max. 100 MB, max. 3 min) plus optional
  Beschreibungstext und Screenshots.
- `ffmpeg`: Tonspur → mono 16 kHz; Schlüsselbilder per Szenenerkennung, max. 8.
- Transkription: `POST {transcribe_base_url}/audio/transcriptions`
  (OpenAI-kompatibel, eigener Key im Keystore).
  Laut Doku (Stand Dezember 2026) bietet OpenRouter den Endpunkt (auch
  multipart wie OpenAI, z. B. `openai/whisper-1`), ebenso OpenAI selbst;
  Voreinstellung daher OpenRouter. Mit echtem Key noch nicht getestet. Ohne Transkriptions-Einstellung läuft der
  Job nur mit Bildern und Text und vermerkt das in `notes`.
- Ein Chat-Aufruf erhält Transkript + Beschreibung + Schlüsselbilder +
  Screenshots. Vorrang bei Widersprüchen: eingeblendeter Text / Beschreibung
  vor Gesprochenem; Konflikte landen in `notes`.
- Asynchron: Tabelle `ImportJob(id, status "queued|running|done|failed",
  error, result_json, created_at)` und FastAPI-`BackgroundTasks`; höchstens ein
  Job gleichzeitig (Pi). Temporäre Dateien werden nach dem Job gelöscht, auch
  bei Fehlern.

## 7. API-Endpunkte (Prefix `/api`, JSON)

| Methode | Pfad | Zweck |
|---|---|---|
| GET/POST | `/ingredients` | Liste (Suche `?q=`) / anlegen |
| GET/PATCH/DELETE | `/ingredients/{id}` | Detail / editieren / löschen (geschützt) |
| GET/POST | `/recipes` | Liste (`?tag=`, `?q=`, `?sort=`) / anlegen |
| GET/PUT/DELETE | `/recipes/{id}` | Detail (inkl. Zutaten, Schritte, Tags) |
| POST | `/recipes/{id}/image` | Multipart-Upload → WebP-Pipeline |
| GET/POST | `/tags` | Liste / anlegen |
| POST | `/recipes/{id}/cook-sessions` | Session starten (Snapshot, Body `{"scale_factor": float}`, Default 1.0) |
| GET/PATCH | `/cook-sessions/{id}` | Status / Overrides, cooked_weight, finish |
| POST | `/cook-sessions/{id}/batches` | Dosen-Aufteilung speichern |
| GET | `/batches` | Inventar (Sortierung: expires_at asc) |
| PATCH | `/batches/{id}` | consumed=true / löschen |
| GET/POST/DELETE | `/pantry` | Vorrat verwalten |
| GET | `/pantry/match` | Coverage-Liste aller Rezepte |
| GET | `/barcode/{code}` | Cache → OFF-Fallback |
| GET | `/food-search?q=&page=` | OFF-Produktsuche (Abschnitt 6.7) |
| POST | `/label-import` | Nährwerte aus Etikett-Foto lesen (Abschnitt 6.7) |
| GET/POST/PATCH/DELETE | `/container-profiles` | Tara-Profile CRUD |
| GET | `/export` | Vollständiger JSON-Dump (Download) |
| POST | `/import` | JSON-Dump einspielen (ersetzt DB, Confirm) |
| GET/PUT/DELETE | `/ai-settings` | `{base_url, model, key_set, key_hint}` lesen / setzen (Key nur schreibbar) / alles löschen (Phase 6) |
| GET | `/ai-settings/models` | Modellsuche `?q=` über `{base_url}/models` (Phase 6) |
| POST | `/ai-settings/test` | Verbindungstest mit gespeicherten Werten (Phase 6) |
| POST | `/recipe-import` | Multipart: `images[]` (max. 6) + `text` → `ImportDraft` mit Abgleich, schreibt nichts (Phase 7) |
| POST | `/recipe-import/video` | Multipart: `video` + optional `text`, `images[]` → `{job_id}` (Phase 8) |
| GET | `/recipe-import/jobs/{id}` | Job-Status, bei `done` der Entwurf (Phase 8) |

## 8. Edge Cases (alle behandeln)

- `cooked_weight_g <= 0` oder fehlend → Fehlermeldung, kein Crash.
- Rezept ohne Zutaten oder Titel → Speichern blockiert (Button disabled + Hinweis).
- Kein Bild → Placeholder (generierte SVG-Kachel mit Initialen des Rezepts).
- Bild-Upload: max 10 MB, nur jpeg/png/webp; sonst 422 mit Meldung.
- OFF-API nicht erreichbar → Cache nutzen; sonst freundliche Fehlermeldung.
- Tag-Namen: case-insensitive Duplikaterkennung, Trim.
- Timer > 24 h → ablehnen.
- Skalierungs-Faktor-Grenzen 0,5–10 durchsetzen.
- Division durch `servings = 0` unmöglich (Validierung >= 1, Pydantic).
- KI-Import ohne Key/Modell → 409 "KI-Import nicht eingerichtet", UI verweist
  auf die Einstellungen.
- KI-Import: Bilder wie Bild-Upload (max. 10 MB je Bild, jpeg/png/webp, gelesen
  über `services/uploads.read_limited()`), max. 6 Bilder, `text` max.
  20 000 Zeichen, mindestens ein Bild oder Text; sonst 422.
- LLM-Fehler: 401/403 → "API-Key ungültig"; 429 → "Limit erreicht, später
  erneut"; Timeout/Netz → 504 "Anbieter nicht erreichbar"; unlesbare Antwort →
  502. Key nie in der Meldung.
- Leerer Entwurf (keine Zutaten und keine Schritte erkannt) → 422 "Kein Rezept
  erkannt".

## 9. UI-Spezifikation

### 9.0 Design-System & globale Regeln

- Tailwind; Dark Mode per `class`-Strategie, folgt System, Toggle in Einstellungen.
- Farben (Phase 11a): Tokens in `app.css` mit hellen und dunklen Werten nach
  `docs/PHASE_11_UX_UI_REVAMP.md`, Kontrast nach WCAG 2.2 AA (Test
  `tests/tokens.test.ts`). Primary #B45309, dunkel #F59E0B (Aktionen); Hintergrund
  `bg` #F7F5F2/#171412; Makro-Farben: Protein #2563EB, Carbs #0D9488,
  Fett #DB2777 (dunkel #60A5FA, #2DD4BF, #F472B6); Status: `success`,
  `warning`, `danger`, immer als Icon + Text. Die Bildschirme stellen in
  11b–11e von den alten Tailwind-Farben auf die Tokens um.
- Touch-Targets >= 44 px. Content max. `max-w-2xl`, zentriert.
- Icons: Material Symbols Rounded über `Icon.svelte` (Namen typisiert in
  `src/lib/icons.ts`). Keine Emojis in der UI (Entscheidung 6 im Plan, seit
  11e vollständig): Status immer als Icon + Text.
- Navigation (Phase 11b): Bottom-Nav mit 5 Slots
  `Rezepte` | `Vorrat` | `+` (FAB, Neues Rezept, Primärfarbe) | `Mealprep` | `Mehr`.
  „Mehr“ (`more_horiz`) führt zu den Einstellungen; Seitentitel und Sidebar
  heißen weiter „Einstellungen“. Auf dem Handy zeigen nur die Hauptseiten
  (`/`, `/vorrat`, `/mealprep`, `/einstellungen`) die Nav; Detail, Editor,
  Kochmodus und Zutaten haben eine App-Bar mit „Zurück“ (der Editor
  „Schließen“), das über die Historie zurückgeht, wenn man aus der App kam,
  sonst zur Elternseite. Aktiver Eintrag per Präfix: `/rezepte/*` und
  `/kochen/*` → Rezepte, `/zutaten` → Einstellungen. Ab `md`: linke Sidebar
  auf allen Routen, mit „Neues Rezept“.
- Unten fixiert ist nur die `BottomStack`: von oben nach unten Timer-Leiste,
  Aktionsleiste der Seite, Bottom-Nav. Sie misst ihre Höhe
  (`--bottom-stack`), `main` polstert danach; nichts Fixes verdeckt Inhalt.
- Rückmeldungen als Snackbar (eine Warteschlange, eine Meldung zugleich,
  über der `BottomStack`). „Rückgängig“ nur, wo ein vorhandener Endpunkt es
  umkehrt (Dose wieder „nicht verbraucht“, Vorrat-Eintrag neu anlegen);
  Endgültiges (Löschen) mit Bestätigung.
- Overlays: Dialog, Sheet und Menü nur über die Primitives (`<dialog>` mit
  `showModal()` bzw. Popover API): Fokusfalle, Esc, Rückfokus. In der APK
  schließt die Android-Zurück-Taste das oberste Overlay, sonst geht sie eine
  Seite zurück, auf einer Hauptseite verlässt sie die App
  (`BackButtonPlugin`, eigenes Plugin ohne neue Dependency).
- Ungespeicherte Änderungen im Editor: Verlassen (Link, Nav, Zurück, Tab
  schließen) fragt nach, nur wenn sich etwas geändert hat. Ebenso Formulare in
  Sheets (Zutat, Vorrat, Tara-Profil; Phase 11e): Schließen per ✕, Esc,
  Zurück oder „Abbrechen“ fragt „Änderungen verwerfen?“.
- Loading: Skeletons; leere Listen: Empty-State mit CTA.
- Offline: neutrales Banner (`cloud_off`) „Offline – nur Lesen. Speichern geht
  wieder mit Verbindung.“ mit „Erneut prüfen“, wenn die API nicht erreichbar
  ist; Schreib-Buttons sind dann gesperrt und verweisen auf das Banner. In der
  APK lautet es „Offline – Änderungen werden abgeglichen, sobald der Pi
  erreichbar ist. n warten. Anderes geht erst wieder mit Verbindung.“, und nur die Schreib-Buttons
  außerhalb von Abschnitt 2 „Offline-Bearbeiten“ sind gesperrt;
  Service Worker cached App-Shell + GET-API (NetworkFirst) + Bilder (CacheFirst).
  Nur über HTTPS (Tailscale Serve) bzw. localhost: über `http://<IP>:8000` gibt
  es keinen Service Worker und damit offline nichts. Die APK: siehe Abschnitt 2.
- PWA-Installierbarkeit: Manifest mit `name`/`short_name`, `id: "/"`,
  `start_url: "/"`, `scope: "/"`, `display: "standalone"`, `theme_color #d97706`,
  echten PNG-Icons 192×192, 512×512 und einmal 512×512 `maskable` mit
  Safe-Zone-Padding. Der Service Worker wird im Production-Build registriert und
  hat einen Fetch-Handler; `id` ist explizit gesetzt, damit ein späteres
  `start_url`-Update keine zweite installierte App erzeugt.

### 9.1 Rezeptübersicht `/`

- Header: Seitentitel „Rezepte“, Suchfeld (live, filtert Titel, Beschreibung + Tags).
- Darunter eine horizontal scrollbare Chip-Zeile (Phase 11c, U1): „Filter“ mit
  Zähler, die Sortierung (Neueste | Name | kcal/Portion) und die aktiven Filter
  als entfernbare Chips. Beide öffnen ein Filter-Sheet: Sortierung, Tags
  (Mehrfachauswahl, alle müssen passen), Proteinquelle und Kohlenhydrat-Basis
  (aus vorhandenen Werten); jede Änderung wirkt sofort. Der Zustand steht in
  der URL (`?q=&tag=&tag=&protein=&carb=&sort=`, per `replaceState`), so
  bleiben Filter bei „Rezept öffnen, zurück“ und beim Neuladen erhalten.
- Handy: Listenkarten (Bild 72 px links, Titel bis zwei Zeilen, kcal/Portion in
  Textfarbe, Makros als Punkt + Buchstabe + Zahl); ab `sm` Grid mit 2, ab `lg`
  3 Spalten (Bild 16:9, dazu Tags und Portionen). Ohne Bild: neutrale Fläche
  mit Gericht-Icon.
- Tap → Detail. Laden: Skeletons. Empty-State: "Noch keine Rezepte" + Button
  "Erstes Rezept anlegen"; keine Treffer: „Keine Treffer“ + „Filter
  zurücksetzen“; Ladefehler am Ort mit „Erneut versuchen“ (lädt nur die Daten).

### 9.2 Rezept-Detail `/rezepte/[id]`

- Full-bleed Hero-Bild, darauf Zurück-Pfeil, Edit-Stift, Overflow-Menü (Löschen
  mit Confirm-Dialog), als Icon-Buttons auf dunklem Scrim.
- Titel, Beschreibung, Auto-Chips "Protein: {auto_protein_source}" (`egg_alt`)
  und "Basis: {auto_carb_base}" (`grain`), dann die Tags (Phase 11c, D6).
- Portionen-Stepper in einer Zeile `[−] n Portionen [+]`, darunter klein
  „×1,5 · Rezept für 4“ bzw. „wie im Rezept“ (skaliert Faktor 0,5–10×);
  alle Mengen + Makros aktualisieren sofort.
- Makro-Panel: kcal pro Portion groß, P/K/F als Balken (Anteil an der Energie)
  mit Grammzahl; darunter klein "gesamt: ...".
- Zutatenliste als Checkliste: die ganze Zeile hakt ab (nur visuell,
  localStorage), abgehakt = durchgestrichen; Menge „2 Stück · 110 g“ bzw.
  „110 g“, „optional“ in der Unterzeile, kcal rechts.
- Schritte nummeriert; erkannte Zeiten als Timer-Chips (`timer`-Icon, z. B.
  „12 Min“) → startet einen Timer in der Timer-Leiste mit Label "Schritt n".
- Aktionsleiste (BottomStack): „Einräumen“ (tonal, zugänglicher Name
  „Mealprep einräumen“, öffnet `/mealprep?recipe={id}`) | „Kochmodus starten“
  (primär). Reicht die Breite für beide Beschriftungen nicht (360 px bei
  130 % Schrift), zeigt „Einräumen“ nur sein Icon.

### 9.3 Rezept-Editor `/rezepte/neu`, `/rezepte/[id]/bearbeiten`

- Single-Page-Formular (kein Wizard) im Vollbild mit App-Bar („Schließen“),
  vertikal scrollend, Abschnitte als Cards.
- Sticky Macro-Bar direkt unter der App-Bar, einzeilig: kcal/Portion groß und
  P/K/F kompakt; ein Tap wechselt auf die Werte des ganzen Rezepts und zurück.
  Aktualisiert mit 50-ms-Debounce bei jeder Mengen-/Zutatenänderung.
- Abschnitt Foto: Upload-Zone (Tap → Galerie/Kamera), 16:9-Vorschau mit
  "Ersetzen"/"Entfernen", Progress-Bar, Hinweis "Wird als WebP optimiert".
- Abschnitt Basis: Titel (Pflicht), Beschreibung, Portionen (int ≥ 1, Stepper −/+).
- Abschnitt Tags: Chip-Input – Enter legt neuen Tag an, Autocomplete schlägt
  bestehende vor, × entfernt.
- Abschnitt Zutaten (Phase 11c, E2): kompakte Zeilen `Zutat · Menge + Einheit
  · ⋮`. Ein Tap auf die Zutat öffnet die Auswahl im Vollbild (ab `md` als
  Dialog): Suchfeld oben, Treffer aus dem Katalog, „Neue Zutat anlegen“
  (Sheet mit allen Ingredient-Feldern, Name vorbefüllt) und der Open-Food-
  Facts-Block. Das Mengenfeld darf leer sein (nie still 0, Komma erlaubt,
  Gramm mit Zifferntastatur); eine Zutat ohne Menge sperrt das Speichern mit
  „Menge fehlt“. Die Unterzeile zeigt „optional“, bei Stück die Gramm, und
  die kcal. Das Zeilenmenü: „In Stück/Gramm angeben“ (nur mit
  `piece_weight_g`), „Als optional markieren“, „Nach oben/unten“, „Zutat
  entfernen“. Unten "+ Zutat hinzufügen" (öffnet gleich die Auswahl).
- Abschnitt Schritte: nummerierte Karten mit auto-resizender Textarea und
  Menü (Nach oben/unten, Entfernen); optionales Dauerfeld (Minuten, Komma
  erlaubt); erkannte Zeiten als Chips mit `timer`-Icon, ein Tap übernimmt
  sie als Dauer; "+ Schritt hinzufügen".
- Aktionsleiste (BottomStack): "Speichern" (disabled ohne Titel/≥1 Zutat).
  Abbrechen über das ✕ der Top-App-Bar (oder Zurück); mit ungespeicherten
  Änderungen fragt der Guard „Änderungen verwerfen?“ (Phase 11b).
- Nach Speichern: Toast "Gespeichert. Erkannt: Proteinquelle {x}, Basis {y}".
- Teil-Speichern (Phase 11c, E1): Ist das Rezept angelegt, gilt ab sofort
  seine ID (die URL wird zu `/rezepte/{id}/bearbeiten`); jedes weitere
  Speichern aktualisiert es. Scheitert danach das Foto, bleibt der Editor
  offen mit „Rezept gespeichert, Bild nicht hochgeladen.“ und „Erneut
  versuchen“ (nur das Foto); es entsteht nie ein zweites Rezept.
- KI-Import (nur `/rezepte/neu`, Phase 7): oben eine Card "Aus Bild oder Text
  importieren" (deaktiviert mit Hinweis "In den Einstellungen einrichten",
  solange `key_set = false`). Öffnet ein Modal: Bilder wählen (Galerie/Kamera,
  max. 6, Vorschau-Thumbnails), Textfeld "Beschreibung / Rezepttext
  (optional)", Datenschutz-Hinweis "Bilder und Text werden an {Anbieter-Host}
  gesendet", Button "Entwurf erstellen" mit Ladezustand. Request-Timeout im
  Frontend 120 s statt der üblichen 10 s, Pfad wie alle API-Aufrufe über
  `apiUrl()`.
- Ergebnis füllt das Formular vor (Titel, Beschreibung, Portionen, Zutaten,
  Schritte); nichts ist gespeichert. Zeilen-Markierung:
  `uncertain` → Randmarkierung in `warning` + Status „Prüfen“ + "„{Name}“ –
  meintest du {Zutat}?" mit Button „Ja“;
  `estimated` → „Menge geschätzt“ (Info-Icon) in der Unterzeile;
  `unknown` → Randmarkierung in `danger` + Status „Unbekannt“, Originalname,
  Buttons "Zutat suchen" (Auswahl, Originalname vorbefüllt) und "Neue Zutat
  anlegen" (Sheet, Name vorbefüllt, Makros leer). Für die ersten 5
  `unknown`-Zeilen sucht der Editor nach dem Import nacheinander bei Open Food
  Facts; passt ein Treffer mit vollständigen Nährwerten, steht „Vorschlag:
  {Produkt}“ mit "Übernehmen" und "Anderes" (Auswahl) statt der zwei Buttons.
  Übernommen wird nur per Tipp. Die Auswahl sucht nur bei `unknown` und
  `uncertain` von selbst online; ohne Katalogtreffer zeigt sie „Ähnlich im
  Katalog“ vor den Online-Treffern.
  `notes` erscheinen als Hinweisbox „Hinweise zum Import“ über dem Foto. Speichern bleibt
  blockiert, solange eine Zeile `unknown` ist oder `amount_g` fehlt.
- Phase 8: im selben Modal zusätzlich "Video (Bildschirmaufnahme)"; zeigt
  während des Jobs den Status und darf geschlossen werden (Job läuft weiter,
  beim erneuten Öffnen wird der Status abgefragt).

### 9.4 Kochmodus `/kochen/[sessionId]` (Phase 11d)

- App-Bar: Zurück (zum Rezept), Rezepttitel, darunter „Live · 3 Portionen“ mit
  statischem roten Punkt (abgeschlossen: „Abgeschlossen · …“); bei
  `scale_factor != 1.0` zusätzlich „(×{f})“. ⋮-Menü: „Bildschirm anlassen“
  (Schalter), „Gericht ist fertig“ (öffnet das Wiegen, auch wenn Schritte
  offen sind) und „Kochen abbrechen“ (Bestätigung → status=cancelled, zurück
  zum Rezept).
- „Bildschirm anlassen“: während eines laufenden Kochvorgangs bleibt das
  Display an, Standard an, Wahl in localStorage. In der APK über das eigene
  Plugin `KeepAwakePlugin` (`FLAG_KEEP_SCREEN_ON`), im Browser über
  `navigator.wakeLock` (nach `visibilitychange` neu angefordert). Beim
  Verlassen der Seite und nach Abschluss/Abbruch wird es wieder freigegeben.
- Fortschritt „Schritt n von m“ mit Balken und „x erledigt“.
- „Mengen anpassen“ (eingeklappt, über den Schritten): Zeilen mit Ist-Menge
  (Gramm-Feld), Rezeptmenge bei Abweichung durchgestrichen, Zurücksetzen pro
  Zeile. Speichert automatisch (PATCH, entprellt und beim Verlassen des
  Felds), Status „Gespeichert“ bzw. Fehler mit „Erneut speichern“. Hinweis:
  „Änderungen gelten nur für diesen Kochvorgang.“
- Schritte: erledigte kompakt mit Häkchen (Tippen öffnet wieder), der
  aktuelle groß mit Rahmen in Primärfarbe und „Jetzt“, kommende schlicht;
  die ganze Karte (ohne Timer-Chips) hakt ab. Timer-Chips 56 px hoch.
  Abhak-Status in localStorage (Key: session-id).
- Ein Primärbutton unten in der `BottomStack`, der dem Fortschritt folgt:
  „Schritt n abhaken“ → nach dem letzten Schritt „Fertig – Gericht wiegen“ →
  beim Wiegen „Kochen abschließen“ (status=completed) → danach „Als Mealprep
  einräumen“ (`/mealprep?session={id}`).
- Karte „Gericht wiegen“ (geführt):
  1. Topf oder Pfanne (Tara-Profil kind="cookware", zeigt Leergewicht).
  2. „Gewicht mit Topf“ (g).
  3. Netto-Endgewicht und „pro 100 g“ kcal + P/K/F, live.
  4. Teller-Rechner: Gramm → kcal/Makros.
  Nach dem Abschluss zeigt die Karte „Fertig gekocht“ Netto, pro 100 g und
  den Teller-Rechner.

### 9.5 Timer-Leiste (global, Phase 11b)

- Volle Breite oben in der `BottomStack`, nur sichtbar wenn >= 1 Timer aktiv
  (`TimerBar.svelte` + `timerStore`): nächster Timer mit Label, Restzeit
  `mm:ss` (DM Mono) und „+n“ für weitere. Tap → Sheet mit allen Timern:
  Label, Restzeit, Pause/Fortsetzen, +1 Min, Entfernen.
- Abgelaufen: rote Fläche mit „{Label} ist fertig“ und „Stopp“ direkt in der
  Leiste (ein Tap quittiert); Alarm (Sound + Vibration) bis dahin. Der Ring
  pulsiert nur ohne Reduced Motion.
- Implementierung strikt nach Abschnitt 6.3; die Anzeige folgt dem Tick des
  Stores, kein zweites Intervall.

### 9.6 Mealprep `/mealprep` (Tabs: "Inventar" | "Einräumen", Phase 11d)

Ohne `?session=`/`?recipe=` öffnet „Inventar“, mit einem der Parameter
„Einräumen“.

Tab "Einräumen" (Query-Param `?session=` bevorzugt, sonst Auswahl):
- Quelle als Segmented „Gekocht“ | „Manuell“: einen Kochvorgang wählen →
  Endgewicht vorbefüllt (oder manuell: Rezept + gekochtes Gewicht).
  Vorausgewählt wird nur ein abgeschlossener Kochvorgang; ein laufender zeigt
  „wird noch gekocht“ mit Link zum Kochmodus und kein Einräumen.
- Haltbarkeit: „Kühlschrank bis {d}“ / „Tiefkühler bis {d}“ mit schwächstem
  Glied, Zutatenliste mit Icon + Text je Gefrier-Eignung (`check_circle`
  „einfrierbar“, `warning` „bedingt einfrierbar“, `block` „nicht einfrieren“,
  `info` „keine Angabe“).
- Aufteilungs-Zeilen: [Dosen-Profil (kind="storage"), Gewicht mit Dose → Netto
  live, Segmented Kühlschrank/Tiefkühler]. „+ Dose“. Aktionsleiste:
  „Verteilt x von y g“ mit Balken, Rest bzw. „zu viel“ (rot + Speichern
  blockiert bei Überschreitung). Warnung nach 6.5 mit Schalter „Trotzdem
  einfrieren“.

Tab "Inventar":
- Alle nicht-verbrauchten Dosen in Gruppen „Abgelaufen“, „Bald fällig“
  (≤ 2 Tage), „Kühlschrank“, „Tiefkühler“, je Gruppe nach expires_at
  aufsteigend: Rezeptname, Dose und Nettogewicht, „bis {d} · noch n Tage“ mit
  Status-Icon und Farbe (grün > 2 Tage, amber ≤ 2 Tage, rot abgelaufen).
- Aktionen pro Zeile: Icon-Button „Verbraucht“ (consumed=true, sofort aus der
  Liste, Snackbar mit „Rückgängig“), Löschen im ⋮-Menü (Bestätigung).

### 9.7 Vorrat `/vorrat` (Tabs: "Vorrat" | "Was kann ich kochen?")

Tab "Vorrat" (Phase 11e):
- Liste: Zutat, Menge (optional), MHD (optional, Status-Icon + Text und Farbe
  wie Inventar). Tap auf die Zeile bearbeitet, „Entfernen“ mit „Rückgängig“.
  Hinweis: "Grundzutaten (Salz, Öl, ...) gelten immer als vorhanden."
- „Zutat hinzufügen“ (Aktionsleiste; im leeren Vorrat der eine CTA des
  Empty-States) öffnet die Zutatenwahl im Vollbild wie im Editor; eine fehlende
  Zutat wird dort angelegt („Neue Zutat“ bzw. Online-Treffer) und direkt
  übernommen. Danach ein Sheet mit Menge (g) und MHD. Ist die Zutat schon im
  Vorrat, öffnet sich ihr Eintrag zum Bearbeiten.

Tab "Was kann ich kochen?":
- Rezeptliste mit Rezeptbild und Coverage-Badge als Icon + Text:
  `check_circle` „Sofort kochbar“, `shopping_basket` „Es fehlen n“ mit den
  fehlenden Zutaten darunter, `lightbulb` „Inspiration x %“. < 60 % ausgeblendet.
- Hinweis "verbraucht {Zutat}" bei MHD-Priorisierung. Tap → Rezept-Detail.

### 9.8 Zutatenverwaltung `/zutaten`

- Erreichbar über Einstellungen-Link, App-Bar mit „Zurück“. Suchbare Liste:
  Name, kcal/100g, P/C/F, Badges (Grundzutat, Kohlenhydrat-Basis),
  Stückgewicht, Haltbarkeiten, Gefrier-Eignung als Icon + Text (wie 9.6).
  Tap auf die Zeile bearbeitet; Löschen im ⋮-Menü mit Bestätigung.
- „Neue Zutat“ (Aktionsleiste) / Edit: Sheet mit allen Ingredient-Feldern in
  Abschnitten (Basis, Nährwerte pro 100 g, Stück, Haltbarkeit, Eigenschaften);
  ein geleertes Nährwertfeld bleibt leer und sperrt das Speichern (keine stille 0).
- „Barcode scannen“ (`barcode_scanner` in der App-Bar): immer sichtbar. Ohne `BarcodeDetector` **oder** ohne
  Secure Context (`window.isSecureContext`, also ohne HTTPS/Tailscale-URL)
  **oder** ohne Kamera ist der Button deaktiviert und erklärt im Hinweistext
  direkt unter der Suche (per `aria-describedby` am Button), was fehlt ("Scanner benötigt HTTPS (Tailscale-URL) und Chrome");
  zusätzlich steht der Hinweis im Zutaten-Formular. Erkannte Formate:
  `['ean_13', 'ean_8', 'upc_a', 'upc_e']`. Fullscreen-Modal mit Kamerabild +
  Zielrahmen; bei Erkennung:
  kurze Vibration, Overlay "Gefunden: {Produktname}", Buttons "Übernehmen"
  (Felder vorbefüllt) / "Erneut scannen". Kein Treffer → "Manuell anlegen";
  mit eingerichteter KI zusätzlich "Nährwerttabelle fotografieren".
- Online-Suche: ab 2 Zeichen im Suchfeld (und im Formular "Neue Zutat" mit
  dem eingegebenen Namen) ein Abschnitt "Online · Open Food Facts" mit Button
  "„…“ online suchen", Lade-Platzhaltern, Treffern (Name, Marke, kcal/P/K/F
  pro 100 g), "Mehr laden" und Fehlerhinweis mit "Noch einmal". Ein Treffer
  füllt das Formular vor (Name mit Marke in Klammern, Barcode); ist der
  Barcode schon im Katalog, steht "im Katalog" daneben und der Tipp öffnet
  die vorhandene Zutat. Offline: "Offline – nur dein Katalog".
- "Nährwerttabelle fotografieren" (nur beim Anlegen, nur mit eingerichteter
  KI): Modal mit "Nährwerttabelle" und "Vorderseite mit Name (optional)",
  "Werte auslesen" füllt das Formular vor, Hinweis "Aus deinem Foto gelesen.
  Vergleiche mit dem Etikett, bevor du speicherst."
- Löschschutz: bei Verwendung in Rezepten ein Dialog „Wird in n Rezepten
  verwendet“ mit Links zu diesen Rezepten (Editor).

### 9.9 Einstellungen `/einstellungen`

Gruppierte Liste (Phase 11e): Verbindung (nur APK) · Darstellung · Küche
(Tara-Profile, Zutaten) · KI · Daten · Info.

- Dark Mode: System | Hell | Dunkel (Auswahlliste).
- Tara-Profile: Liste + CRUD (Name, Leergewicht g, Typ Kochgeschirr/Vorratsdose)
  im Sheet; Löschen im Sheet mit Bestätigung.
- Link zur Zutatenverwaltung.
- Backup: Button "Export (JSON)" (Download), "Import" (Upload + Confirm-Dialog
  "Ersetzt alle Daten").
- Info: App-Version, DB-Pfad, API-Status (Ping).
- KI-Import (Phase 6): Felder "API-Adresse" (Vorbelegung OpenRouter,
  Schnellauswahl OpenRouter | OpenAI | Eigene), "API-Key" (Passwortfeld, leer
  lassen = unverändert; Anzeige "gespeichert …{key_hint}"), "Modell":
  Suchfeld mit Ergebnisliste aus `/ai-settings/models` (Badge "Bild" bei
  `vision = true`), freie Eingabe einer Modell-ID immer möglich. Buttons
  "Speichern", "Verbindung testen", "KI-Import entfernen" (Confirm).
  Hinweis in der APK: "Der Key wird im Heimnetz unverschlüsselt (HTTP) zum
  Pi übertragen."

## 10. Auth (minimal)

- Optionale Umgebungsvariable `KITCHENFORGE_PASSCODE`. Wenn gesetzt: einfache
  Passcode-Seite, Backend-Middleware prüft Cookie (HttpOnly, 30 Tage).
  Wenn nicht gesetzt: kein Login. Kein User-Management.

## 11. Seed-Daten (idempotent, `seed.py`)

- Mind. 50 deutsche Grundzutaten mit realistischen Nährwerten/100 g
  (BLS/USDA-orientiert), u. a. zwingend: Ei (S/M/L), Hähnchenbrust roh,
  Magerquark, Reis (roh), Pasta (roh), Kartoffeln, Haferflocken, Quinoa,
  Olivenöl, Mehl, Salz, Pfeffer, Wasser, Zucker, Butter, Zwiebel, Knoblauch,
  Tomaten, Brokkoli, Linsen, Kidneybohnen, Hackfleisch gemischt, Lachs, Tofu.
- Staples (`is_staple=True`): Salz, Pfeffer, Wasser, Olivenöl, Mehl, Zucker.
- Carb-Basen (`is_carb_base=True`): Pasta, Reis, Kartoffeln, Quinoa,
  Haferflocken, Brot, Couscous.
- Sinnvolle Haltbarkeiten + Gefrier-Scores für alle Seeds.
- 3 Beispielrezepte mit Schritten und Timer-Texten:
  "Hähnchen-Reis-Bowl", "Overnight Oats mit Magerquark", "Chili con Carne".
- 4 ContainerProfile: "Topf groß" (cookware, 1200 g), "Pfanne" (cookware, 900 g),
  "Glasbox 1L" (storage, 450 g), "Glasbox 500ml" (storage, 320 g).

## 12. Phasenplan (strikt nacheinander, nach jeder Phase STOPPEN + Bericht)

- Phase 0 – Scaffold: Repo, FastAPI-Hello, SvelteKit+Tailwind+PWA-Setup,
  SQLite+WAL, Dockerfile + docker-compose.yml, README mit Startbefehlen.
  DoD: `docker compose up` lokal startet, `/api/health` → 200, PWA installierbar.
- Phase 1 – Rezept-Kern: Datenmodell (ohne CookSession/Batch/Pantry/Barcode),
  Seed, Zutatenverwaltung, Rezept-Editor komplett (Sticky Bar, Tags, Bild-Upload,
  Schritte), Übersicht + Detail, Auto-Taxonomie, Skalierung.
  DoD: Beispielrezept anlegbar, Makros live korrekt, Bild als WebP < 300 KB.
- Phase 2 – Timer: Regex-Erkennung, TimerChips, TimerDock, Sleep-Resilience,
  Sound+Vibration. DoD: 2 parallele Timer überleben 30 s Bildschirmsperre.
- Phase 3 – Kochmodus: Session-Start/Snapshot, Overrides, Fertigstellung mit
  Tara + Schwund, Teller-Rechner. DoD: kompletter Durchlauf mit korrekten
  gekocht/100g-Werten; Basisrezept unverändert.
- Phase 4 – Mealprep: Tara-Profile-UI, MHD-Berechnung, Batch-Aufteilung,
  Inventar mit Countdowns, 🔴-Warnung. DoD: Chili einfrieren → 4 Dosen,
  korrekte MHDs, "verbraucht" funktioniert.
- Phase 5 – Pantry & Barcode: Pantry CRUD, Coverage-Matcher, OFF-Lookup mit
  Cache, Scanner-Modal, Backup Export/Import, optionaler Passcode.
  DoD: 🟢/🟡-Kategorisierung korrekt, Scan befüllt Zutat, Export→Import-Roundtrip.

KI-Rezeptimport (Abschnitt 6.8). Die Reihenfolge gegenüber APK-Ausbaustufe B
(Abschnitt 2) legt der Nutzer fest. Alle Backend-Tests laufen mit gemocktem
HTTP, ohne echten Key und ohne Netz.

- Phase 6 – KI-Einstellungen: `keystore.py`, `llm.py` (Client, Modellliste,
  Test), Router `ai_settings`, UI-Block in Einstellungen (9.9).
  DoD: Key gespeichert, `GET /ai-settings` liefert ihn nie (nur `key_hint`);
  Datei hat `0600` und taucht im `/export` nicht auf; Modellsuche filtert
  sowohl eine OpenRouter-artige als auch eine schlanke OpenAI-artige
  `/models`-Antwort korrekt; frei eingetippte Modell-ID speicherbar;
  `base_url`-Wechsel ohne neuen Key → 422; "Verbindung testen" zeigt Erfolg
  bzw. die Fehlertexte aus Abschnitt 8.
- Phase 7 – Bild-/Text-Import: `recipe_import.py` (Abgleich + Gramm, reine
  Funktionen mit Tests), `POST /recipe-import`, Import-Modal und
  Entwurfsmarkierungen im Editor (9.3).
  DoD: gemockte Modellantwort ergibt einen Entwurf mit je einer Zeile
  `matched`, `uncertain`, `unknown` und `estimated`; Editor ist vorbefüllt,
  DB unverändert bis "Speichern"; Speichern blockiert bei `unknown`;
  ungültiges JSON → 502, ohne Key → Card deaktiviert. Manuell: ein echter
  Screenshot mit dem eigenen Key ergibt einen brauchbaren Entwurf.
- Phase 8 – Video-Import (erst nach ausdrücklicher Freigabe durch den Nutzer
  beginnen): `ffmpeg` im Dockerfile, Transkriptions-Einstellung im Keystore,
  `ImportJob`, `POST /recipe-import/video`, Job-Abfrage, Video-Option im Modal.
  DoD: 60-s-Testvideo → Job `done` mit Entwurf (ffmpeg echt, LLM und
  Transkription gemockt); Temp-Dateien nach Erfolg und Fehler gelöscht;
  ARM64-Build mit `ffmpeg` per `buildx --platform linux/arm64` geprüft.
- Phase 9 – UI-Check (Plan: `docs/PHASE_9_UI_CHECK.md`, Deutsch und
  Englisch): Prüfskript im Browser (Überlauf, abgeschnittener Text,
  Überlappung, Tap-Ziele < 44 px), Stress-Daten nur in einer Test-DB, alle
  Seiten und Modals bei 360/375/412 px, hell/dunkel, Schrift 100/130 %;
  Fixes nur mit festen Mustern (`min-w-0`, `truncate`/`line-clamp`,
  `break-words` + `hyphens-auto`, `flex-wrap`, `shrink-0`). Keine neue
  Dependency. DoD: Skript meldet 0 Befunde in der ganzen Matrix,
  Screenshots bei 360 px durchgesehen, alle Checks grün.
- Phase 10 – Review-Fixes (Plan: `docs/PHASE_10_REVIEW_FIXES.md`, Deutsch
  und Englisch; unabhängig von Phase 9): fehlende OFF-Nährwerte mit „Bitte
  prüfen“ markieren statt still 0; Etikett-Antwort nachsichtig lesen
  (`uncertain: null`, fehlendes `basis`); Galerie beim Etikett-Foto erlauben;
  OFF-Throttle threadsicher; Online-Treffer in `/zutaten` sichtbar halten;
  `request()`-Offline-Fallback als reine Funktion testen. DoD siehe Plan.
- Phase 11 – UX/UI-Review & Design-Revamp (Plan:
  `docs/PHASE_11_UX_UI_REVAMP.md`, Deutsch und Englisch; erst nach Freigabe
  der Entscheidungen im Plan beginnen): Design-System mit DM Sans und
  Material Symbols Rounded, beide selbst gehostet (zur Laufzeit kein Abruf
  bei Google, offline in PWA und APK); Farb- und Typo-Tokens mit Kontrast
  nach WCAG 2.2 AA; Overlays auf `<dialog>`; eine `BottomStack` für alles,
  was unten fixiert ist; danach alle Bildschirme neu. Teilphasen 11a–11f,
  nach jeder STOPPEN + Bericht. `lucide-svelte` entfällt, keine neue
  Runtime-Dependency. SPEC-Änderungen in §2 und §9 trägt die Teilphase ein,
  die sie umsetzt. DoD: jeder Bildschirm besteht alle zehn Kriterien des
  Plans, belegt durch `ui-check.js` (0 Befunde in der Matrix), Messwerte und
  Screenshots; alle Checks grün.

## 13. Arbeitsregeln für den Agenten

1. Vor jeder Phase: kurzer Plan (max. 10 Bullet Points), dann umsetzen.
2. Nach jeder Phase: Checks ausführen (Frontend: `npm run check` + Build;
   Backend: `python -m pytest` bzw. Smoke-Tests), Fehler selbst fixen.
3. Nach jeder Phase STOPPEN und berichten: Was wurde gebaut, wie manuell testen,
   getroffene Annahmen.
4. Git: initialisieren, ein Commit pro logischem Schritt (Conventional Commits).
5. Keine neuen Dependencies ohne Begründung im Bericht.
6. Keine Features außerhalb dieser SPEC. Keine Platzhalter-Funktionen.
7. Formeln/Regeln aus Abschnitt 6 exakt implementieren (inkl. Schwellenwerte).