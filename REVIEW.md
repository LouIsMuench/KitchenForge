# KitchenForge — Code-Review (SPEC.md vs. backend/app + frontend/src)

Review-Durchgänge:
1. **SPEC-Konformität** (Abschnitt für Abschnitt, inkl. Formeln/Schwellen/Rundung aus §6)
2. **Korrektheit kritischer Logik** (Makros, Auto-Taxonomie, Tara/Schwund, Coverage, Timer, SQLite/WAL, Bilder)
3. **Robustheit & Sicherheit** (Upload, Pfade, OFF-API, Passcode-Middleware, Docker)

Geänderter Code: **keiner**. Alle Befunde sind Beobachtungen am Ist-Zustand.

| Nr | Severity (high/med/low) | Datei:Zeile | Befund | Konkreter Fix-Vorschlag |
|----|-------------------------|-------------|--------|--------------------------|
| 1 | high | backend/app/routers/cook_sessions.py:92-120, 371-384; backend/app/models.py:173 | `delete_sessions_for_recipe()` und `delete_session()` löschen `CookSession`/`CookSessionIngredient`, aber **nicht** die zugehörigen `BatchContainer`. `BatchContainer.cook_session_id` (und `.recipe_id`) sind FK ohne `ON DELETE`. Bei `foreign_keys=ON` führt das Löschen einer Session oder eines Rezepts mit eingelagerten Dosen zu `IntegrityError` → HTTP 500. Rezept-Löschung mit „manual"-Dosen (`recipe-batches`, `cook_session_id=NULL`) scheitert ebenso an `BatchContainer.recipe_id`. | Vor jedem `CookSession`-/`Recipe`-DELETE zuerst die abhängigen `BatchContainer` löschen (bzw. Kaskade in der Datenbank/ORM-Relation definieren). In `delete_sessions_for_recipe` und `delete_session` sowie in `delete_recipe` (inkl. manueller Dosen) Dosen vor Elternzeile entfernen. |
| 2 | high | frontend/src/lib/time.ts:24 | Regex-Alternation `…|sek|s|Stunden?|h` ist case-insensitive und „s" matcht den Anfangsbuchstaben jedes mit S/s beginnenden Wortes **vor** „Stunden?". Verifiziert: `"2 Stunden köcheln"` → `2 Sekunden`, `"2 Scheiben Brot"`, `"Schritt 2 sautieren"`/`"2 Stück"` erzeugen falsche Timer. Kernfeature Timer wird für eine häufige Einheit (`Stunden`) und viele deutsche Begriffe stillschweigend falsch. | Alternation umsortieren und mit Wortgrenze absichern, z. B. `(?:Minuten?|Min\.?|min|Sekunden?|sek\.?|Stunden?|Std\.?|h|(?<![\p{L}])s(?![\p{L}]))` bzw. `Stunden?`/`Sekunden?` **vor** `s` ziehen und `s` auf ein Wortende (`\b`) beschränken. |
| 3 | med | backend/app/services/coverage.py:67-75 | `level_for()` liefert `yellow` sobald 1–2 Zutaten fehlen, **unabhängig vom Prozentwert**. Bei kleinen Rezepten wird dadurch auch unterhalb der 60 %-Schwelle angezeigt: 2 relevante Zutaten / 1 fehlt = 50 % → 🟡 statt „ausgeblendet". Widerspricht §6.6/§9.7 „unter 60 %: ausgeblendet". | Reihenfolge im `level_for` umdrehen: zuerst `if percent < MIN_COVERAGE_PERCENT: return HIDDEN`, danach 🟢/🟡/⚪. |
| 4 | med | backend/app/routers/auth.py:298-309; backend/app/main.py:473 | `PasscodeMiddleware` schützt nur `/api/*`. Die unter `/images/*` gemounteten Rezept-Bilder sind damit **ohne** Passcode abrufbar, obwohl §10 eine Cookie-prüfende Middleware für die App verlangt. Private Rezeptfotos sind ungeschützt. | Bild-Mount ebenfalls mit Auth versehen (eigene Dependency auf `is_authenticated`) oder `/images` in die geschützten Pfade der Middleware aufnehmen. |
| 5 | med | backend/app/routers/ingredients.py:119-144 | `delete_ingredient` prüft nur `RecipeIngredient` (`recipes_using`). Ist die Zutat aber in `PantryItem` (unique-FK) oder einer `CookSessionIngredient`-Snapshot referenziert, führt der DELETE erneut zu `IntegrityError` → 500 statt der in §5 geforderten sauberen Blockade/Fehlermeldung. | Blockade-Logik auf `PantryItem` und `CookSessionIngredient` erweitern (409 mit Liste), die Nutzung in Rezepten weiterhin zuerst prüfen. |
| 6 | med | backend/app/routers/backup.py:244 | `import_backup` liest den Upload komplett (`await file.read()`) und dekodiert ihn ohne Größenlimit. Ein großer JSON-Dump kann den Arbeitsspeicher des (RAM-knappen) Raspberry Pi erschöpfen. | Vor dem Einlesen eine Obergrenze erzwingen (z. B. `Content-Length` prüfen oder chunkweise lesen und abbrechen). |
| 7 | low | backend/app/routers/recipes.py:406-412 | Bild-Upload liest erst den **gesamten** Body in den Speicher und prüft `len(data) > 10 MB` erst danach. Die 10-MB-Grenze (§8) wird eingehalten, aber nicht streamend – ein sehr großer Upload beansprucht vor der Ablehnung voll den Speicher. | Größenlimit **vor** dem vollständigen `read()` prüfen (`Content-Length`) oder in Chunks lesen und ab einer Grenze 422 werfen. |
| 8 | low | backend/app/routers/auth.py:199 | Cookie-HMAC-Secret `_COOKIE_SECRET` ist eine fest verdrahtete Konstante und damit für **alle** Installationen identisch. Damit ist ein abgefangenes Cookie offline trivial gegen zu ratende Passcodes durchzuprobieren (HMAC-SHA256 ist billig) und es existiert keine installationsspezifische Entropie. | Secret aus `KITCHENFORGE_SECRET` lesen bzw. beim ersten Start zufällig erzeugen und unter `/app/data` persistieren. |
| 9 | low | backend/app/routers/auth.py:261-268 | Session-Cookie wird ohne `secure=True` gesetzt. Hinter Tailscale (HTTPS) unkritisch, bei direktem Zugriff auf Port 8000 (http) fließt das Auth-Cookie im Klartext. | `secure=True` setzen (Funktion bleibt hinter Tailscale intakt, schützt den http-Fall). |
| 10 | low | frontend/src/lib/stores/timer.ts:125-131 | `ensureTicking()` registriert `visibilitychange`/`focus`-Listener bei **jedem** Aufruf (startTimer/resume/extend/init) erneut; nur das Intervall und `attachAudioUnlock` sind gegen Doppel-Registrierung abgesichert. Es sammeln sich Duplikat-Listener an (mehrfaches `syncNow`, Speicherleck). | Listener-Registrierung ebenfalls hinter einem „bereits aktiv"-Guard (analog `intervalId`/`detachUnlock`). |
| 11 | low | backend/app/routers/backup.py:134,223 | Export nutzt lokale naive Zeit (`datetime.now()`) für `exported_at` und Dateinamen, während die DB durchgängig UTC (`utcnow`) speichert. Zeitstempel im Dump sind damit nicht eindeutig/UTC. | `utcnow()` bzw. aware-timestamps für `exported_at` und Dateistempel verwenden. |
| 12 | low | backend/app/routers/barcode.py:408 (auch 104, 158, 246) | Konsistenz: hier `HTTP_422_UNPROCESSABLE_CONTENT`, im Rest der App `HTTP_422_UNPROCESSABLE_ENTITY`. Funktional Alias, aber inkonsistent. | Auf einen konstanten Namen vereinheitlichen. |

## Konformität/Logik ohne Befund (positiv verifiziert)

- **§6.1 Makros**: `amount_g/100 × value`, Portion = gesamt/servings, Rundung kcal=0 / P/C/F=1 Stelle — backend (`macros.py`) und frontend (`macros.ts`) identisch. ✅
- **§6.2 Auto-Taxonomie**: Protein ≥ 20 g, Carb-Basis (`is_carb_base`) ≥ 15 g, jeweils höchster Beitrag. ✅
- **§6.4 Schwund/Tara**: `cooked_weight_g = brutto − tare`, `> 0` erzwungen (Schema `gt=0` + 422 in `cook_sessions.py`); gekocht/100 g = `roh_gesamt/cooked_weight × 100`; Teller-Rechner korrekt. ✅
- **§6.5 MHD**: schwächstes Glied via `min`, TK als `relativedelta`, „unbekannt" bei `None`, 🔴-Blockade (409) + explizites `confirmed_freezer_warnings`, Summen-Kappung (`fits_within`). ✅
- **§6.6 Coverage**: Staples/Optionals verlassen Zähler **und** Nenner, 100 %/1-2 fehlt/≥60 %-Logik und MHD-Priorisierung vorhanden (nur die Grenze <60 %, siehe Befund 3). ✅
- **§6.3 Timer-Timestamps**: `target = Date.now() + dauer×1000`, Rest bei `visibilitychange`/`focus` aus Wanduhr neu berechnet (kein Akkumulieren), Pause speichert Restms / Resume neuer Target, >24 h abgelehnt. ✅
- **§6.7 OFF**: v2-Endpunkt + `fields`, korrekter User-Agent, 5 s Timeout, 90-Tage-Cache, 1 req/s Throttle, Stale-Cache als Offline-Fallback, Throttle läuft in Threadpool (sync-Endpoint, kein Event-Loop-Block). ✅
- **SQLite/WAL**: `PRAGMA journal_mode=WAL` + `foreign_keys=ON` beim Verbinden; Datei/Volume `/app/data`. ✅
- **Bild-Pipeline**: jpeg/png/webp, 10 MB, WebP q80, max 1200 px, EXIF-Transpose dann EXIF-Verwurf. ✅
- **Seed** §11: Eier 45/55/65 g, 6 Staples, 7 Carb-Basen, 4 ContainerProfile (Werte aus SPEC) vorhanden. ✅
- **Docker**: Multi-Stage (node:22 → python:3.12-slim), non-root uid 10001, Healthcheck, Volume auf `/app/data`, `.dockerignore` schließt Secrets/DB aus. ✅

## Top 5 priorisierte Befunde

1. **#1 (high)** — Session-/Rezept-Löschung lässt `BatchContainer` zurück → `IntegrityError`/500 bei eingelagerten Dosen.
2. **#2 (high)** — Timer-Regex „s" erfasst „Stunden"/„Scheiben"/„Stück"/„Schritt" falsch → „2 Stunden" = 2 Sekunden, Phantom-Timer.
3. **#3 (med)** — Coverage „🟡" wird auch unter 60 % angezeigt („ausgeblendet"-Regel verletzt).
4. **#4 (med)** — Rezeptbilder (`/images/*`) umgehen die Passcode-Middleware.
5. **#5 (med)** — Zutaten-Löschung prüft Pantry-/Session-Referenzen nicht → 500 statt sauberer Blockade.