# KitchenForge

Self-hosted, mobile-first PWA für präzise Rezept-Nährwertberechnung, Live-
Skalierung, Kochmodus mit Roh-vs-Gekocht-Kalkulation, Mealprep-/Tiefkühl-
Inventar und Pantry-Matching.

Die verbindliche Spezifikation steht in [`SPEC.md`](./SPEC.md) — sie ist die
einzige Quelle der Wahrheit für Scope, Datenmodell, Formeln und UI.

Zielhardware ist ein Raspberry Pi 4 (ARM64) mit Docker Compose und HTTPS über
Tailscale Serve. Endgeräte sind ausschließlich Android-Smartphones (Chrome);
Desktop funktioniert, ist aber zweitrangig. UI-Sprache ist Deutsch, Code und
Kommentare sind Englisch.

## Aktueller Stand

**Phase 0 (Scaffold), Phase 1 (Rezept-Kern), Phase 2 (Timer), Phase 3
(Kochmodus), Phase 4 (Mealprep) und Phase 5 (Vorrat & Barcode) umgesetzt.**
Enthalten: FastAPI-Grundgerüst mit `/api/health`, SQLite mit WAL-Modus,
SvelteKit + Tailwind + PWA-Setup, Multi-Stage-Dockerfile und Compose-Datei,
Rezept-Datenmodell mit Seed, Zutatenverwaltung, kompletter Rezept-Editor,
Übersicht/Detail mit Live-Skalierung und Auto-Taxonomie, der globale
Timer-Dock (Zeit-Erkennung per Regex, Sleep-Resilience, Ton + Vibration), der
Kochmodus (Sessions als Snapshot des Rezepts, Ist-Mengen-Overrides,
Fertigstellung mit Tara und Schrumpfung, Nährwerte pro 100 g gekocht und
Teller-Rechner), das Mealprep (Tara-Profil-CRUD in den Einstellungen,
MHD-Berechnung nach dem schwächsten Glied, Aufteilung eines Gerichts auf
Vorratsdosen mit 🔴-Einfrier-Warnung, Inventar mit Farb-Countdown) sowie der
Vorrat: Pantry-CRUD mit Coverage-Matcher (🟢/🟡/⚪, SPEC.md Abschnitt 6.6),
Open-Food-Facts-Lookup mit 90-Tage-SQLite-Cache, nativer Barcode-Scanner
(`BarcodeDetector`, ohne ZXing), JSON-Backup mit Export→Import-Roundtrip und
der optionale Passcode-Login (SPEC.md Abschnitt 10).

## Starten mit Docker (empfohlen)

```bash
docker compose up --build
```

Danach ist die App unter <http://localhost:8000> erreichbar, der Health-Check
unter <http://localhost:8000/api/health>. Die SQLite-Datenbank liegt im
Volume `kitchenforge-data` auf `/app/data` und überlebt Rebuilds.

Optionales Single-User-Passwort (SPEC.md Abschnitt 10): nur wenn gesetzt, wird
ein Login verlangt. In eine lokale `.env` legen, niemals committen:

```bash
KITCHENFORGE_PASSCODE=dein-passcode
```

## Android-App (APK)

`apk/` ist eine Capacitor-Hülle mit eingebauter Oberfläche. Beim ersten Start
fragt die App in den Einstellungen nach der IP des Pi im Heimnetz (z. B.
`192.168.1.20`, ohne Port gilt 8000) und prüft, ob dort wirklich KitchenForge
antwortet. Alle Handys arbeiten auf derselben Datenbank auf dem Pi. Offline
gibt es bisher nur die eingebaute Oberfläche ohne Daten; Offline-Cache und
Offline-Bearbeiten folgen als nächste Ausbaustufe.

Auf dem PC wird nur Node (>= 24) und Docker Desktop gebraucht, kein Android
Studio. Die Oberfläche steckt in der APK: Nach Frontend-Änderungen muss die
APK neu gebaut und installiert werden.

Einmalig den Release-Schlüssel anlegen (liegt danach in
`~/.kitchenforge-signing`, **doppelt sichern**: ohne ihn installiert Android
kein Update mehr, nur Deinstallieren hilft):

```bash
cd apk
npm install
npm run apk:keystore
```

Bauen (baut auch `frontend/build-native`, dafür muss `frontend/` installiert
sein):

```bash
cd apk
npm run apk
```

Das Ergebnis liegt in `apk/dist/`. Ohne Keystore entsteht eine Debug-APK zum
Testen. Installieren per `adb install -r apk/dist/<datei>.apk` oder Datei aufs
Handy kopieren. Vorher committen, denn der `versionCode` ist die Anzahl der
Git-Commits und muss bei Updates steigen.

## Entwicklung ohne Docker

Backend (venv auf Python 3.11+; die Entwicklungsmaschine nutzt 3.14, das
Container-Image pinnt 3.12):

```bash
python -m venv .venv
.venv/Scripts/python -m pip install -r backend/requirements.txt   # Windows
cd backend && ../.venv/Scripts/python -m uvicorn app.main:app --reload
```

Frontend (Node >= 18.13):

```bash
cd frontend
npm install
npm run dev
```

Der Dev-Server liefert nur das Frontend; für das Zusammenspiel muss das
Backend den gebauten Bundle ausliefern (`KITCHENFORGE_STATIC_DIR`).

## Prüfen

```bash
cd backend && python -m pytest        # Backend-Smoke-Tests
cd frontend && npm run check          # svelte-check (0 errors erwartet)
cd frontend && npm run build          # Produktions-Build inkl. Service Worker
cd frontend && npm test               # Timer-Logik-Tests (Node-Test-Runner)
```

## Nützliche Umgebungsvariablen

| Variable | Standard | Zweck |
|---|---|---|
| `KITCHENFORGE_DB_PATH` | `/app/data/kitchenforge.db` | Pfad der SQLite-Datei |
| `KITCHENFORGE_STATIC_DIR` | `/app/static` | Verzeichnis des Frontend-Builds |
| `KITCHENFORGE_PASSCODE` | nicht gesetzt | Aktiviert den Login |

## Projektstruktur

```
kitchenforge/
├── SPEC.md               # verbindliche Spezifikation
├── Dockerfile            # Multi-Stage: Frontend-Build -> Backend serviert Static
├── docker-compose.yml
├── backend/
│   ├── app/              # main.py, db.py (+ models/schemas/routers/services ab Phase 1)
│   ├── tests/
│   └── requirements.txt
└── frontend/
    ├── src/routes/       # UI (SPEC.md Abschnitt 9)
    ├── src/lib/          # components, stores
    ├── tests/            # Timer-Logik-Tests (npm test)
    └── static/icons/     # PWA-Icons
```
