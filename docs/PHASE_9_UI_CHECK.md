# Phase 9 – UI-Check / UI checkup

Status: umgesetzt am 07.12.2026, Handy-Test offen. / Done 2026-12-07, phone check open.

Ergebnis / Result: `frontend/scripts/ui-check.js` meldet über 10 Routen ×
360/375/412 px × hell/dunkel × 100/130 % Schrift keine Befunde mehr.
Behoben: globaler Umbruch langer Wörter (`overflow-wrap: anywhere` am
`body`), Zahlen in der Makro-Leiste `whitespace-nowrap`, Tag-Eingabe
(`min-w-0` + `shrink-0`), Zutatenzeile im Editor neu (Suche volle Breite,
Pfeile/Löschen hinter „optional“), Dauer-Zeile der Schritte `flex-wrap`,
Statusleiste der APK (`env(safe-area-inset-top)` im Layout, in der
Makro-Leiste und im Scanner).
Verbindlich ist der Eintrag in SPEC.md §12; diese Datei ist der Arbeitsplan.
SPEC.md §12 is binding; this file is the working plan.

- [Deutsch](#deutsch)
- [English](#english)

---

## Deutsch

**Ziel:** Kein Text läuft über, wird ungewollt abgeschnitten oder überdeckt
anderes – auf allen Seiten, bei Handy-Breite, hell und dunkel, mit großer
Android-Schrift. Keine neue Funktion, keine neue Dependency.

### Plan

1. **Bestandsaufnahme:** alle Routen und Zustände, die Text zeigen: Übersicht,
   Rezept-Detail, Editor (auch Import-Entwurf), Kochmodus inkl. Abschluss,
   Mealprep (Einräumen + Inventar), Vorrat (beide Tabs), Zutaten (inkl.
   Online-Suche), Einstellungen, Login, Fehlerseite; dazu Modals (Zutat,
   Etikett-Foto, Scanner, Import, Bestätigungen), TimerDock, Toasts,
   Offline-Banner, Sticky-Leisten.
2. **Stress-Daten:** eine Test-Fixture (nur in einer eigenen Test-DB, nie in
   echten Daten) mit langen deutschen Namen („Hähnchenbrustfilet ohne Haut,
   roh (Tiefkühlware)“, 50-Zeichen-Komposita), langen Rezepttiteln, vielen
   Tags, fünfstelligen kcal, 10 parallelen Timern, langen Fehlermeldungen.
3. **Prüfskript** `frontend/scripts/ui-check.js`, im Browser ausgeführt: meldet
   je Seite Elemente mit `scrollWidth > clientWidth` (abgeschnittener Text ohne
   `truncate`), Elemente breiter als der Viewport, waagerechtes Scrollen der
   Seite, sich überlappende Geschwister in Flex-Zeilen, Tap-Ziele < 44 px.
   Ausgabe als JSON-Bericht.
4. **Matrix:** jede Seite bei 360, 375 und 412 px Breite, hell und dunkel,
   Schriftgröße 100 % und 130 %. Pro Fall ein Screenshot für die Sichtprüfung.
5. **Befunde sortieren:** pro Seite eine Liste (Element, Ursache, Fix),
   sortiert nach Sichtbarkeit; Ergebnis als Bericht an den Nutzer, bevor
   gefixt wird.
6. **Fixes mit wenigen festen Mustern:** `min-w-0` an Flex-Kindern, `truncate`
   bzw. `line-clamp-2` für Titel, `break-words` + `hyphens-auto`
   (`<html lang="de">` prüfen), `flex-wrap` für Chip-Zeilen, `shrink-0` für
   Icons und Zahlen, `tabular-nums` für Werte. Keine Einzel-Hacks.
7. **Regressionsschutz:** dasselbe Skript nach jedem Fix erneut; Ziel null
   Befunde bei 360 px. Reine Text-Helfer (z. B. Kürzungen) bekommen
   `npm test`-Tests.
8. **Doku:** AGENTS.md „Conventions“ um die festen Muster und den Aufruf des
   Skripts ergänzen.

### DoD

- `ui-check.js` meldet auf allen Seiten der Matrix **0 Befunde**.
- Screenshots aller Seiten bei 360 px, hell und dunkel, durchgesehen.
- `pytest`, `npm run check`, `npm test`, `npm run build` grün.
- Bericht: was gefunden, was gefixt, was bewusst so bleibt.

### Nicht Teil der Phase

Neues Design, neue Komponentenbibliothek, Playwright o. Ä. als Dependency
(das Skript läuft im eingebauten Browser), iOS-Prüfung.

---

## English

**Goal:** no text overflows, gets cut off unintentionally or covers anything
else – on every page, at phone width, light and dark, with Android's large
font. No new feature, no new dependency.

### Plan

1. **Inventory:** every route and state that shows text: overview, recipe
   detail, editor (including an import draft), cooking mode with completion,
   mealprep (both tabs), pantry (both tabs), ingredients (including the online
   search), settings, login, error page; plus the modals (ingredient, label
   photo, scanner, import, confirmations), timer dock, toasts, offline banner
   and sticky bars.
2. **Stress data:** a test fixture (only in a separate test database, never
   in real data) with long German names ("Hähnchenbrustfilet ohne Haut, roh
   (Tiefkühlware)", 50-character compounds), long recipe titles, many tags,
   five-digit kcal values, 10 parallel timers and long error messages.
3. **Check script** `frontend/scripts/ui-check.js`, run in the browser: per
   page it reports elements with `scrollWidth > clientWidth` (clipped text
   without `truncate`), elements wider than the viewport, horizontal page
   scrolling, overlapping siblings in flex rows, and tap targets under 44 px.
   Output is a JSON report.
4. **Matrix:** every page at 360, 375 and 412 px width, light and dark, font
   size 100 % and 130 %. One screenshot per case for a visual pass.
5. **Triage:** one list per page (element, cause, fix), ordered by how visible
   it is; reported to the user before fixing.
6. **Fixes from a few fixed patterns:** `min-w-0` on flex children,
   `truncate` or `line-clamp-2` for titles, `break-words` + `hyphens-auto`
   (check `<html lang="de">`), `flex-wrap` for chip rows, `shrink-0` for icons
   and numbers, `tabular-nums` for values. No one-off hacks.
7. **Regression guard:** the same script after every fix; target zero
   findings at 360 px. Pure text helpers (e.g. shortening) get `npm test`
   tests.
8. **Docs:** add the fixed patterns and how to run the script to AGENTS.md
   "Conventions".

### Definition of done

- `ui-check.js` reports **0 findings** on every page of the matrix.
- Screenshots of every page at 360 px, light and dark, reviewed.
- `pytest`, `npm run check`, `npm test`, `npm run build` green.
- Report: what was found, what was fixed, what stays as it is on purpose.

### Not part of this phase

A new design, a new component library, Playwright or similar as a dependency
(the script runs in the built-in browser), iOS checks.
