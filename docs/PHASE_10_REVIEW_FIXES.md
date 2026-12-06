# Phase 10 – Review-Fixes / Review fixes

Status: umgesetzt am 06.12.2026, Handy-Test offen. / Done 2026-12-06, phone check open.
Verbindlich ist der Eintrag in SPEC.md §12; diese Datei ist der Arbeitsplan.
SPEC.md §12 is binding; this file is the working plan.
Quelle: Code-Review vom 06.12.2026 über `c216484` (APK-Offline-Cache) und
`fd62924` (OFF-Suche + Etikett-Foto). / Source: code review of 2026-12-06.

Unabhängig von Phase 9 (UI-Check); Reihenfolge legt der Nutzer fest.
Independent of phase 9 (UI checkup); the user decides the order.

- [Deutsch](#deutsch)
- [English](#english)

---

## Deutsch

**Ziel:** Kein falscher Wert wird mehr still gespeichert; kleine UX- und
Robustheitslücken aus dem Review schließen. Keine neue Funktion, keine neue
Dependency.

### Plan

1. **Fehlende OFF-Werte markieren** (`frontend/src/lib/foodSearch.ts`
   `productDraft`, `IngredientModal.svelte`): Ist ein Nährwert eines
   Suchtreffers oder Scans `null` (fehlt oder war unplausibel, z. B. KH > 101 g),
   bleibt das Feld 0, wird aber wie beim Etikett-Foto mit „Bitte prüfen“
   markiert. `productDraft` liefert dazu die Liste der fehlenden Felder;
   Test in `tests/foodSearch.test.ts`.
2. **Etikett-Antwort nachsichtig lesen** (`backend/app/services/label_import.py`
   `LabelAnswer`): `uncertain: null` → `[]`, fehlendes/ungültiges `basis` →
   `"per100g"`, Zahlen als Strings weiter akzeptieren. Nur eine Antwort ohne
   lesbares JSON-Objekt bleibt 502. Tests für beide Fälle.
3. **Galerie erlauben** (`LabelPhotoModal.svelte`): `capture="environment"`
   entfernen, damit Android Kamera **oder** Galerie anbietet. Manuell auf dem
   Handy prüfen (PWA und APK).
4. **Throttle threadsicher** (`backend/app/services/off.py` `_throttle`):
   `threading.Lock` um Lesen/Schreiben von `_last_request_at`, damit zwei
   gleichzeitige Anfragen (Suche + Barcode) nicht beide sofort rausgehen.
   Test mit zwei Threads und gemockter Uhr.
5. **Online-Treffer sichtbar halten** (`routes/zutaten/+page.svelte`): Bei
   mehr als 5 lokalen Treffern den Online-Block **über** die lokale Liste
   setzen oder die lokale Liste auf 5 kürzen mit „Alle anzeigen“ – Variante
   mit dem kleinsten Diff wählen, im Bericht nennen.
6. **`request()`-Fallback testen** (`frontend/src/lib/api.ts`): die Logik
   „Cache-Treffer bei Netzfehler, `online` setzen“ in eine reine Funktion in
   `offlineCache.ts` ziehen (fetch und Store injiziert) und mit `npm test`
   abdecken; `api.ts` ruft sie nur auf.
7. **Bewusst offen lassen:** `warmRecipeCache` (eine Anfrage pro Rezept bei
   jedem Laden der Übersicht in der APK) bleibt mit seinem `shortcut:`-
   Kommentar; erst bei spürbarer Last auf dem Pi angehen (Teil von
   APK-Ausbaustufe B).
8. **Doku:** AGENTS.md nur ergänzen, wo sich Verhalten ändert (Punkte 1, 2, 4).

### DoD

- Ein OFF-Treffer mit fehlenden Kohlenhydraten zeigt „Bitte prüfen“ an dem Feld.
- Eine Modellantwort mit `"uncertain": null` und ohne `basis` ergibt Werte statt 502.
- Auf einem Android-Handy bietet „Foto aufnehmen“ Kamera und Galerie an.
- Zwei gleichzeitige OFF-Anfragen liegen ≥ 1 s auseinander (Test).
- `pytest`, `npm run check`, `npm test`, `npm run build` grün; keine APK-Build
  ohne Auftrag.
- Bericht: was geändert, wie manuell testen, Annahmen.

---

## English

**Goal:** no wrong value gets saved silently any more; close the small UX and
robustness gaps from the review. No new feature, no new dependency.

### Plan

1. **Flag missing OFF values** (`frontend/src/lib/foodSearch.ts`
   `productDraft`, `IngredientModal.svelte`): when a nutrition value of a
   search hit or scan is `null` (missing or implausible, e.g. carbs > 101 g),
   the field stays 0 but is marked "Bitte prüfen", as with the label photo.
   `productDraft` returns the list of missing fields; test in
   `tests/foodSearch.test.ts`.
2. **Read the label answer leniently** (`backend/app/services/label_import.py`
   `LabelAnswer`): `uncertain: null` → `[]`, missing or invalid `basis` →
   `"per100g"`, numbers as strings still accepted. Only an answer without a
   readable JSON object stays a 502. Tests for both cases.
3. **Allow the gallery** (`LabelPhotoModal.svelte`): remove
   `capture="environment"` so Android offers camera **or** gallery. Check by
   hand on a phone (PWA and APK).
4. **Thread-safe throttle** (`backend/app/services/off.py` `_throttle`): a
   `threading.Lock` around reading and writing `_last_request_at`, so two
   concurrent requests (search + barcode) don't both go out at once. Test with
   two threads and a mocked clock.
5. **Keep online hits visible** (`routes/zutaten/+page.svelte`): with more than
   5 local hits, put the online block **above** the local list, or cut the
   local list to 5 with "Alle anzeigen" – pick the smaller diff and name it in
   the report.
6. **Test the `request()` fallback** (`frontend/src/lib/api.ts`): move the
   "cached copy on a network error, set `online`" logic into a pure function
   in `offlineCache.ts` (fetch and store injected) and cover it with
   `npm test`; `api.ts` only calls it.
7. **Left open on purpose:** `warmRecipeCache` (one request per recipe on every
   overview load in the APK) keeps its `shortcut:` comment; tackle it only
   once the Pi feels the load (part of APK stage B).
8. **Docs:** update AGENTS.md only where behaviour changes (items 1, 2, 4).

### Definition of done

- An OFF hit with missing carbs shows "Bitte prüfen" on that field.
- A model answer with `"uncertain": null` and no `basis` gives values, not a 502.
- On an Android phone, "Foto aufnehmen" offers camera and gallery.
- Two concurrent OFF requests are ≥ 1 s apart (test).
- `pytest`, `npm run check`, `npm test`, `npm run build` green; no APK build
  unless asked.
- Report: what changed, how to test by hand, assumptions.
