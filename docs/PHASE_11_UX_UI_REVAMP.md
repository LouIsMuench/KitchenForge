# Phase 11 – UX/UI-Review & Design-Revamp / UX/UI review & design revamp

Status: geplant am 08.12.2026; am selben Tag mit den empfohlenen Entscheidungen 1–9 freigegeben („starte mit Phase 11a“); 11a–11e umgesetzt. / Planned 2026-12-08, approved the same day with the recommended decisions 1–9; 11a–11e implemented.
Verbindlich ist der Eintrag in SPEC.md §12; diese Datei ist der Arbeitsplan.
SPEC.md §12 is binding; this file is the working plan.
Quelle: UX/UI-Review vom 08.12.2026 über `a3f6d7b`: Code aller 10 Routen und
19 Komponenten, Durchlauf im Browser bei 375 px (hell, das Rezept-Detail auch
dunkel), Messungen zu Schriften, Icons und Kontrast. / Source: UX/UI review of
2026-12-08 over `a3f6d7b`.
Mockup (Übersicht, Detail, Kochmodus; hell und dunkel; anklickbar):
https://claude.ai/artifact/E8XRQGZftgY97e7k6DgfA2. Die Speise-Icons dort
stehen für Rezeptfotos; wo das Mockup vom Plan abweicht, gilt der Plan (Liste
am Ende von „Design-System“). / Clickable mockup of overview, detail and
cooking mode, light and dark; the food icons stand in for photos, and where
it differs from the plan, the plan wins.

**Urteil:** Die App kann fachlich alles, was die SPEC verlangt, aber kein
Bildschirm erreicht heute 10/10. Es fehlen ein Design-System, barrierefreie
Overlays und eine Ordnung für alles, was unten fixiert ist. Außerdem erfüllt
die Markenfarbe als Buttonfläche den WCAG-Kontrast nicht. Deshalb kommt ein
kompletter Revamp in sechs Teilphasen: erst Fundament und Interaktion, dann
die Optik Bildschirm für Bildschirm. DM Sans und Material Symbols Rounded
werden selbst gehostet.

**Verdict:** functionally complete, but no screen is 10/10 today. What is
missing: a design system, accessible overlays, and an order for everything
pinned to the bottom. The brand colour also fails WCAG contrast as a button
fill. Hence a full revamp in six sub-phases, interaction first, paint second,
with DM Sans and Material Symbols Rounded self-hosted.

- [Deutsch](#deutsch)
- [English](#english)

---

## Deutsch

**Ziel:** Jeder Bildschirm, jedes Overlay und jeder Zustand besteht alle zehn
Kriterien des Maßstabs. Das wird belegt durch Prüfskript, Messwerte und
Screenshots, nicht durch einen Eindruck. Keine neue Fachfunktion außer den
markierten SPEC-Änderungen. Keine neue Runtime-Dependency: Schriften sind
Assets, und `lucide-svelte` entfällt.

### Maßstab: wann ist etwas 10/10?

Ein Bildschirm ist 10/10, wenn er alle zehn Kriterien besteht. Bewertet wird
nur bestanden oder nicht bestanden, Teilpunkte gibt es nicht.

| # | Kriterium | Bestanden, wenn … |
|---|---|---|
| 1 | Klarheit | Zweck und Hauptaktion ohne Scrollen erkennbar sind, es genau eine Primäraktion gibt und kein Jargon vorkommt („Session“, „Seed“, „Faktor“). |
| 2 | Effizienz | Kernaufgaben die Tap-Zahl der Zieltabelle unten erreichen. |
| 3 | Zustände | es Laden (Skeleton), Leer (Empty-State mit Aktion), Fehler (am Ort, mit „Erneut versuchen“) und Offline gibt; offline sind Schreibaktionen gesperrt, mit Begründung. |
| 4 | Fehlertoleranz | Umkehrbares ein „Rückgängig“ hat und Endgültiges eine Bestätigung; Eingaben gehen nie still verloren und nichts wird doppelt angelegt. |
| 5 | Konsistenz | gleiche Aufgaben die gleiche Komponente nutzen (ein Dialog, ein Sheet, ein Menü, ein Tab-Typ) und nur Material Symbols vorkommen, keine Emojis. |
| 6 | Barrierefreiheit | WCAG 2.2 AA erfüllt ist: Text ≥ 4,5:1; Icons, Feldränder und große Schrift ≥ 3:1; Fokus sichtbar; Overlays mit Fokusfalle, Esc und Rückfokus; ARIA für Tabs, Menüs und Dialoge; Ziele ≥ 44 px; Umbruch bei 320 px. |
| 7 | Handy-Ergonomie | die Primäraktion unten in Daumenreichweite liegt, kein fixes Element Inhalt oder ein anderes fixes Element verdeckt, Safe Areas stimmen und jedes Feld die passende Tastatur hat (`inputmode`). |
| 8 | Lesbarkeit | nur Stufen der Typo-Skala vorkommen, nichts unter 12 px liegt und sich ändernde Zahlen nicht springen. |
| 9 | Gefühlte Geschwindigkeit | jeder Tap sofort einen Pressed-Zustand zeigt und es keinen Theme-Blitz und keinen Layout-Sprung durch Schrift, Bild oder Daten gibt. |
| 10 | Ästhetik & Dark Mode | nur Tokens verwendet werden (4-px-Raster, 3 Radien, 2 Schatten), die Markenfarbe nur für Aktionen und Auswahl steht und der Dunkelmodus eigens gestaltet ist, nicht invertiert. |

**Prüfmatrix:** jeder Bildschirm in jedem seiner Zustände (Laden, leer,
gefüllt, Fehler, offline, Stress-Daten aus Phase 9) bei 360/375/412 px,
hell/dunkel und Schrift 100/130 %. Zusätzlich einmal bei 320 px für WCAG 1.4.10.

**Zieltabelle Effizienz:**

| Aufgabe | heute | Ziel |
|---|---|---|
| Kochmodus starten ab Übersicht | 2 Taps | 2 Taps |
| Timer aus einem Schritt starten | 1 | 1 |
| Zutat im Rezept abhaken | 1, aber Ziel 20 px groß | 1 auf die ganze Zeile |
| Schritt im Kochmodus abhaken | 1, nur auf den Nummernkreis | 1 auf die ganze Karte oder den Primärbutton unten |
| Dose als verbraucht markieren | 1, kein Rückgängig | 1, mit Rückgängig |
| Unbekannte Zutat in den Vorrat | Sackgasse (Toast) | im selben Sheet: Neue Zutat → Speichern → übernommen |
| Filter setzen, Rezept öffnen, zurück | Filter weg | Filter bleiben (URL) |
| Gekochtes wiegen und einräumen | Formular vor den Schritten, eigener Speichern-Button | nach dem letzten Schritt 1 Tap auf „Fertig – Gericht wiegen“; Mengen speichern automatisch |

### Ist-Stand (vorläufig)

Stichprobe: Code aller Routen, Browser bei 375 px hell, Detail dunkel. Die
Tabelle nennt nur Kriterien, die nachweislich durchfallen (Befund-Nr. in
Klammern). Was nicht genannt ist, ist noch nicht geprüft, also **nicht**
bestanden. Die vollständige Basis entsteht in 11a, Schritt 0.

| Bildschirm | durchgefallen | höchstens |
|---|---|---|
| Alle (global) | 6 (G1, G8), 8 (G6), 9 (G5), 10 (G10) | 6/10 |
| Übersicht `/` | global + 2 (U1, U2), 5 (U3) | 4/10 |
| Rezept-Detail | global + 2 (D1, D3), 5 (D2, D6), 7 (G3) | 3/10 |
| Editor | global + 2 (E2), 4 (E1, G12), 5 (E6, E7), 7 (E3, E4) | 2/10 |
| Kochmodus | global + 1 (K1, K7), 2 (K2, K4), 4 (K3), 7 (K5, G3) | 2/10 |
| Mealprep | global + 1 (M2), 2 (M1), 4 (M5), 5 (M3, M4) | 2/10 |
| Vorrat | global + 2 (V1), 3 (V1), 5 (V4) | 3/10 |
| Zutaten | global + 1 (Z2, Z4), 3 (Z1), 5 (Z5) | 3/10 |
| Einstellungen | global + 2 (S1) | 5/10 |
| Timer-Dock | global + 5 (T1), 7 (G3) | 4/10 |
| Overlays (Dialoge, Sheets, Menü) | global + 5 (G4), 7 (E3, F3) | 4/10 |

**Noch nicht gesehen** (Schritt 0 von 11a): alle Modals und Sheets im
Einzelnen (Zutat, Etikett-Foto, Import inkl. Video-Job, Scanner,
Bestätigungen), Login, Fehlerseite, Leer-, Lade- und Offline-Zustände je
Seite (sind Schreibaktionen offline gesperrt?), Timer-Dock „abgelaufen“, Tab
„Was kann ich kochen?“, Import-Markierungen im Editor, abgeschlossene und
abgebrochene Session, APK-Blöcke in den Einstellungen, die Sidebar ab `md`,
Dunkelmodus außer dem Detail, Schrift 130 %.

**Schritt 0, erledigt am 08.12.2026** (altes UI, Build `a3f6d7b`, frische
Seed-DB, 375 px): Der Lauf des Phase-9-Skripts bei 375 px, hell und dunkel,
130 %, über alle acht Routen ergab 0 Befunde. Die alten Prüfungen sind also
grün, die Ist-Werte oben bleiben gültig. Gesehen und bestätigt:
- Dunkelmodus auf Vorrat, Mealprep, Einstellungen, Zutaten, Fehlerseite:
  bestätigt G1 (weiße Schrift auf Amber), G2 (`/zutaten` und `/rezepte/1`,
  auch in der Sidebar ab `md`, ohne aktiven Eintrag) und G7.
- Timer-Dock „abgelaufen“ (2 Timer, dunkel) liegt über „Kochmodus starten“:
  bestätigt G3.
- Vorrat leer: zwei gleichwertige CTAs („Hinzufügen“ und „Zutat hinzufügen“).
  Neu als **V5** (niedrig, K 1), Fix in 11e: ein CTA im Empty-State.
- „Was kann ich kochen?“ zeigt eine Karte mit 🟢-Punkt und „Sofort kochbar“:
  bestätigt V4.
- Mealprep, Quelle „Manuell“: deaktiviertes „Einräumen“ in Amber mit
  gedimmtem Text, kaum als deaktiviert lesbar. Fällt unter M5 und G1.
- Zutat-Modal: Esc schließt nicht, der Fokus bleibt auf dem Auslöser hinter
  dem Modal, Zahlenfelder stehen auf 0. Bestätigt G4, F1 und F3.
- Fehlerseite (404): ok bis auf die globalen Punkte.
- `/login` ohne Passcode leitet auf `/` weiter. Der Login-Bildschirm selbst
  braucht `KITCHENFORGE_PASSCODE`.

Nicht im Browser gesehen, dafür im Code geprüft: Etikett-Foto,
Import-Modal mit Video-Job, Scanner (braucht Kamera bzw. KI-Key), Login mit
Passcode, Ladezustände, beendete und abgebrochene Session, APK-Blöcke.
Diese Zustände sieht die Teilphase, die den jeweiligen Bildschirm neu baut
(11b–11e). Ihre DoD verlangt, jede Route in jedem Zustand zu sehen.

### Befunde

Schwere: **hoch** = blockiert, verliert Daten, legt doppelt an oder verletzt
WCAG AA; **mittel** = kostet spürbar Zeit oder verwirrt; **niedrig** = Politur.
K = verletztes Kriterium. SPEC: „ok“ = Fix liegt innerhalb der SPEC;
„Änderung §x“ = braucht eine SPEC-Änderung (siehe Entscheidungen).

**Global**

| Nr | Schwere | Ort | Befund | Fix | K | SPEC |
|---|---|---|---|---|---|---|
| G1 | hoch | `app.css`, Primärbuttons, FAB, Offline-Banner in `+layout.svelte` | Weiß auf amber-600 = 3,19:1, Banner weiß auf amber-500 = 2,15:1 (AA verlangt 4,5:1). | Primärfläche #B45309 (5,02:1); Banner neutral mit `cloud_off`. | 6 | Änderung §9.0 |
| G2 | hoch | `BottomNav.svelte` (`current === item.href`) | Auf `/rezepte/*`, `/kochen/*` und `/zutaten` ist kein Nav-Eintrag aktiv. | Zuordnung per Präfix: `/rezepte` und `/kochen` → Rezepte, `/zutaten` → Einstellungen. Gilt für die Sidebar ab `md`; auf dem Handy zeigen diese Seiten keine Nav (Entscheidung 7). | 1 | ok |
| G3 | hoch | `TimerDock.svelte` (`bottom-24 z-50`), `ToastHost.svelte` (`bottom-24 z-60`), Sticky-Leisten | Dock und Toasts liegen auf der Höhe der Sticky-CTAs; ausgeklappt verdeckt das Dock „Kochmodus starten“ ganz (im Browser geprüft). | Eine `BottomStack`-Region im Layout stapelt Snackbar → Timer-Leiste → Aktionsleiste der Seite → Nav. Sie misst ihre Höhe (`ResizeObserver` → `--bottom-stack`) für das Padding von `main`. | 7 | Änderung §9.0, §9.5 |
| G4 | hoch | `ConfirmDialog`, `IngredientModal`, `LabelPhotoModal`, `RecipeImportCard`, Vorrat-Sheet, Menü in `rezepte/[id]` | Sechs Eigenbau-Overlays: keine Fokusfalle, kein Start- oder Rückfokus; Esc nur im ConfirmDialog; Android-Zurück schließt keins; z-Index 30–80 gemischt. | `Dialog`/`Sheet` auf `<dialog>` + `showModal()` (Fokusfalle, Esc, inerter Hintergrund, Top-Layer, Zurück-Geste per CloseWatcher in Chrome; in der APK-WebView prüfen); `Menu` per Popover API. | 5, 6 | ok |
| G5 | mittel | `+layout.svelte` (`onMount`), `stores/ui.ts`, `app.html` | Das Theme wird erst nach dem Mount gesetzt, also blitzt es im Dunkelmodus hell auf; ein Wechsel im System wird ignoriert; `theme-color` steht fest auf #d97706. | Inline-Skript in `app.html` vor dem ersten Paint, `matchMedia`-Listener, `theme-color` je Schema (Surface-Farbe). | 9, 10 | ok (Manifest bleibt #d97706) |
| G6 | mittel | alle; `BottomNav` `text-[11px]` | Systemschrift ohne Skala: `text-sm` 140×, `text-xs` 89×, `text-[11px]` 12×. | DM Sans selbst gehostet, Typo-Skala mit 10 Stufen, min. 12 px. | 8, 10 | Änderung §2, §9.0 |
| G7 | mittel | 🥩🍚 (`rezepte/[id]`), 🟢🟡🔴❄️⚠️ (`mealprep`), 🟢🟡⚪ (`vorrat`), 🟢🟡🔴 (`zutaten`, `types.ts`, `stores/pantry.ts`), ⏱ (Editor) | Emojis neben Icons, teils doppelt (⚠️ + Warn-Icon, ⏱ + Uhr-Icon). Sie sehen je Gerät anders aus, und der Screenreader liest „grüner Kreis“. | Material Symbols + Textlabel; Status immer als Icon + Farbe + Text. | 5, 6 | Änderung §9.0, §9.2, §9.5–§9.8 |
| G8 | mittel | global | Kein `:focus-visible`-Stil, kein `prefers-reduced-motion`; `animate-pulse` läuft dauerhaft (LIVE-Badge, abgelaufener Timer). | Globaler Fokusring (2 px Primär, 2 px Abstand), Reduced-Motion-Regeln, Puls nur beim Alarm und nur ohne Reduced Motion. | 6 | ok |
| G9 | mittel | `ToastHost.svelte`, `pushToast` in `stores/ui.ts` | Toasts ohne Aktion (kein Rückgängig), fest 4 s, mit veraltetem `svelte:component`; Fehler mit Inhalt verschwinden. | `Snackbar` (Warteschlange, optionale Aktion, Top-Layer per `popover`); Fehler, die man lesen oder lösen muss, am Ort. | 3, 4 | ok |
| G10 | niedrig | `app.css`, `MacroChips`, `TagInput`, `TimerChips`, `RecipeCard` | Amber steht für Primär, Kohlenhydrate, Warnung, Tags, Timer und kcal, also sticht nichts heraus. | Markenfarbe nur für Aktionen und Auswahl, neue Makro-Palette, kcal in Textfarbe. | 10 | Änderung §9.0 |
| G11 | niedrig | `package.json` | `lucide-svelte` ist upstream abgekündigt und die einzige Runtime-Dependency. | Material Symbols Rounded als Subset-Schrift + `Icon.svelte`; `lucide-svelte` entfernen. | 5 | Änderung §2, §9.0 |
| G12 | mittel | `RecipeEditor.svelte` 924–935, kein `beforeNavigate` | Zurück-Geste oder Nav verwerfen Änderungen still; „Abbrechen“ fragt auch ohne Änderungen. | Änderungen verfolgen; nur dann nachfragen, auch bei Zurück, Nav und Schließen des Tabs. | 4 | ok |
| G13 | niedrig | `BottomNav.svelte` | In DM Sans ist „Einstellungen“ bei der neuen Mindestgröße 12 px 75–78 px breit (gemessen), ein Nav-Platz bei 360 px aber nur 72–76 px; bei Schrift 130 % bricht das Label um. | In der Bottom-Nav „Mehr“ mit `more_horiz`; Seitentitel und Sidebar ab `md` bleiben „Einstellungen“ (Entscheidung 9). | 6, 8 | Änderung §9.0 |

**Übersicht `/`**

| Nr | Schwere | Ort | Befund | Fix | K | SPEC |
|---|---|---|---|---|---|---|
| U1 | mittel | `+page.svelte` 221–305 | Tag-Chips und 3 Selects belegen ~300 px vor dem ersten Rezept; Filter gehen beim Zurück verloren. | Eine Chip-Zeile („Filter“ mit Zähler, Sortieren, aktive Filter als entfernbare Chips) öffnet ein Filter-Sheet; Zustand in der URL (`?q=&tag=&sort=`). | 2 | Änderung §9.1 |
| U2 | mittel | `RecipeCard.svelte` | 16:9-Karten zeigen ~1,3 Rezepte pro Bildschirm. | Handy: Listenkarte (Bild 72 px links, Titel zweizeilig, kcal + Makro-Punkte); Grid ab `sm`. | 2 | Änderung §9.1 |
| U3 | niedrig | `RecipeImage.svelte` 46–58 | Platzhalter (gelber Verlauf + `ImageOff`) wirkt wie ein Fehler. | Neutrale Fläche mit Gericht-Icon. | 5, 10 | ok |
| U4 | niedrig | `+page.svelte` 197–203 | „Erneut versuchen“ lädt die ganze Seite neu (`location.reload()`). | Nur die Daten neu laden. | 3 | ok |
| U5 | niedrig | `RecipeCard.svelte` :28, `MacroChips.svelte` 21–28 | kcal in Amber, Makros als bunte Kästen. | kcal in Textfarbe; Makros als Punkt + Buchstabe + Zahl. | 10 | ok |

**Rezept-Detail `/rezepte/[id]`**

| Nr | Schwere | Ort | Befund | Fix | K | SPEC |
|---|---|---|---|---|---|---|
| D1 | mittel | `rezepte/[id]/+page.svelte` 164–170 | Zurück ist `href="/"`, damit sind Scroll-Position und Filter weg. | `history.back()`, wenn man aus der App kam, sonst `/`. | 2 | ok |
| D2 | mittel | 179–208 | Eigenbau-Menü ohne Esc, Klick außerhalb und Fokus. | `Menu`-Primitive. | 5, 6 | ok |
| D3 | mittel | 299–305 | Checkbox 20 px, die Zeile ist nicht tippbar. | Ganze Zeile als Label (≥ 48 px); abgehakt = durchgestrichen und gedimmt. | 2, 7 | ok |
| D4 | niedrig | 315–320 | Menge doppelt: „110 g · × 2 (110 g)“. | „2 Stück · 110 g“. | 1 | ok |
| D5 | niedrig | :273 | „Faktor ×1,5“ ist Jargon. | „für 6 Portionen“, daneben klein „×1,5“. | 1 | ok |
| D6 | niedrig | 224, 229 | Auto-Badges 🥩/🍚. | Chips „Protein: Hähnchen“ (`egg_alt`) und „Basis: Reis“ (`grain`). | 5 | Änderung §9.2 |

**Rezept-Editor**

| Nr | Schwere | Ort | Befund | Fix | K | SPEC |
|---|---|---|---|---|---|---|
| E1 | hoch | `RecipeEditor.svelte` 409–438 | Das Rezept wird angelegt, dann scheitert der Bild-Upload. Ein erneutes „Speichern“ legt ein **zweites** Rezept an. | Nach `createRecipe` die neue ID sofort übernehmen (`replaceState` auf `/rezepte/{id}/bearbeiten`); Bild getrennt wiederholbar: „Rezept gespeichert, Bild nicht hochgeladen“ + „Erneut versuchen“. | 4 | ok |
| E2 | mittel | 601–739 | Eine Zutatenzeile ist ~240 px hoch; 6 Zutaten ≈ 3 Bildschirmhöhen. | Kompakte Zeile: Zutat · Menge + Einheit · ⋮ (optional, hoch/runter, löschen). Import-Markierungen bleiben sichtbar. | 2 | Änderung §9.3 |
| E3 | mittel | `IngredientPicker.svelte` 81–83 | Das Dropdown (`absolute … max-h-96`) läuft aus Sheets heraus und unter die Tastatur (im Vorrat geprüft). | Handy: Auswahl im Vollbild (Suchfeld oben, Treffer, OFF-Block, „Neue Zutat“); ab `md` als Popover. | 7 | ok |
| E4 | mittel | Layout | Bottom-Nav + Sticky-Footer + Makro-Leiste + Tastatur lassen kaum Platz. | Bottom-Nav auf dem Handy nur auf den Hauptseiten (Rezepte, Vorrat, Mealprep, Einstellungen); Detail, Editor, Kochmodus und Zutaten mit App-Bar + Zurück, der Editor mit „Schließen“ (Entscheidung 7). | 7 | Änderung §9.0 |
| E5 | niedrig | `MacroBar.svelte` | Bei 375 px brechen die Chips in zwei Zeilen um. | Eine Zeile: kcal/Portion groß, P/K/F kompakt; Tap zeigt die Gesamtwerte. | 8 | ok |
| E6 | niedrig | 563–586 | Portionen mit Pfeil runter/hoch statt −/+. | `Stepper`-Primitive (`remove`/`add`). | 5 | ok |
| E7 | niedrig | 802–805 | Uhr-Icon und ⏱ doppelt. | Ein Chip mit `timer`. | 5 | ok |
| E8 | niedrig | :437 | Toter Code `void finalImageUrl`. | Entfernen. | – | ok |

**Formulare**

| Nr | Schwere | Ort | Befund | Fix | K | SPEC |
|---|---|---|---|---|---|---|
| F1 | mittel | `IngredientForm.svelte` 87–123 | Wer ein Nährwertfeld leert, sieht sofort 0 (`numberOrNull(...) ?? 0`); ein Feld lässt sich nicht leeren, eine fehlende Angabe sieht aus wie eine echte Null. | `NumberField`: Text-Zustand intern, Komma erlaubt, `inputmode="decimal"` (Gramm: `numeric`), Einheit als Suffix, Prüfung erst beim Speichern. | 4, 7 | ok |
| F2 | mittel | Formulare allgemein | Labels 11–12 px in zinc-500 (4,63:1, knapp). | Label-Stufe 13 px/600 in `text-2` (7,0:1). | 6, 8 | ok |
| F3 | mittel | `IngredientModal.svelte` 165–176, 223–238 | Kein Esc; Speichern erst am Ende eines langen Formulars. | `Sheet` mit fester Aktionsleiste unten. | 6, 7 | ok |

**Kochmodus `/kochen/[sessionId]`**

| Nr | Schwere | Ort | Befund | Fix | K | SPEC |
|---|---|---|---|---|---|---|
| K1 | mittel | `kochen/[sessionId]/+page.svelte` 289–298 | „Beenden“ bricht ab (status=cancelled), das Icon `Square` wirkt wie eine leere Checkbox; leicht mit „fertig“ zu verwechseln. | „Kochen abbrechen“ ins ⋮-Menü (mit Bestätigung). Unten ein Primärbutton, der dem Fortschritt folgt: „Schritt n abhaken“, nach dem letzten Schritt „Fertig – Gericht wiegen“; „Gericht ist fertig“ zusätzlich im ⋮-Menü, falls Schritte übersprungen werden. | 1 | Änderung §9.4 |
| K2 | mittel | 302–375 | Das Ist-Mengen-Formular steht vor den Schritten. | Ist-Mengen als eingeklappte Zeile „Mengen anpassen“ über den Schritten; die Schritte füllen den Bildschirm. | 1, 2 | Änderung §9.4 |
| K3 | mittel | 361–368 | Eigener Button „Ist-Mengen speichern“; wer ihn vergisst, verliert die Änderungen. | Automatisch speichern beim Verlassen des Felds (PATCH, entprellt), mit Status „Gespeichert“. | 4 | ok |
| K4 | mittel | 393–410 | Nur der Nummernkreis hakt einen Schritt ab. | Die ganze Schrittkarte ist tippbar (Timer-Chips ausgenommen). | 2, 7 | ok |
| K5 | mittel | – | Kein Wake Lock: das Display geht beim Kochen aus. | `navigator.wakeLock` während einer aktiven Session, nach `visibilitychange` neu anfordern; Schalter „Bildschirm anlassen“. | 7 | Änderung §9.4 |
| K6 | niedrig | :262 | LIVE-Badge pulsiert dauerhaft. | Statischer Punkt. | 6, 10 | ok |
| K7 | niedrig | :510 | „Session abschließen“ ist Jargon. | „Kochen abschließen“. | 1 | Änderung §9.4 |

**Timer**

| Nr | Schwere | Ort | Befund | Fix | K | SPEC |
|---|---|---|---|---|---|---|
| T1 | mittel | `TimerDock.svelte` | Eigener 250-ms-Intervall neben dem Store-Tick; Text „Öffnen/Einklappen“ doppelt zum Icon; Ziffern in System-Mono. | Store-Tick nutzen; Leiste in voller Breite in der `BottomStack` (nächste Restzeit + Anzahl), ausgeklappt als Sheet; Ziffern in DM Mono (Entscheidung 4). | 5, 8 | Änderung §9.5 |
| T2 | niedrig | `TimerChips.svelte` | Chips in Amber wie alles andere. | Tonaler Chip mit `timer`-Icon. | 10 | ok |

**Mealprep `/mealprep`**

| Nr | Schwere | Ort | Befund | Fix | K | SPEC |
|---|---|---|---|---|---|---|
| M1 | mittel | `mealprep/+page.svelte` :72 | Ohne Parameter öffnet „Einräumen“; meist will man ins Inventar. | Ohne `?session=`/`?recipe=` öffnet „Inventar“. | 2 | ok |
| M2 | mittel | 136–142 | Die erste Session ist vorausgewählt, auch wenn sie noch läuft: „Verteilt: 0 g von 0 g“. | Nur abgeschlossene Sessions vorwählen; laufende mit „Erst Kochen abschließen“. | 1, 3 | ok |
| M3 | mittel | 343–369, 413–444 | Tabs und die Auswahl „Quelle“ sehen gleich aus; Tab-ARIA unvollständig. | `Tabs` (Unterstrich, ARIA) für Ansichten, `Segmented` für Auswahl. | 5, 6 | ok |
| M4 | niedrig | 660–681, 707–711 | ⚠️ + Warn-Icon doppelt; ❄️ neben winzigem Kühlschrank-Icon. | Ein Icon (`ac_unit` bzw. `kitchen`) + Text. | 5 | Änderung §9.6 |
| M5 | mittel | 726–744 | Großer Amber-Button „Verbraucht“ und „Löschen“ in jeder Zeile: die Liste wird zur Button-Wand. | Zeile: Rezept, Menge, Haltbarkeit; „Verbraucht“ als Icon-Button mit Rückgängig; Löschen im ⋮-Menü (mit Bestätigung); Gruppen „Abgelaufen“, „Bald“, „Kühlschrank“, „Tiefkühler“. | 2, 4, 10 | ok |

**Vorrat `/vorrat`**

| Nr | Schwere | Ort | Befund | Fix | K | SPEC |
|---|---|---|---|---|---|---|
| V1 | hoch | `vorrat/+page.svelte` :352 | „Neue Zutat“ endet im Toast „Bitte die Zutat zuerst in der Zutatenverwaltung anlegen.“ (Sackgasse). | Das Zutat-Formular direkt öffnen (wie im Editor), danach übernehmen. | 2, 3 | ok |
| V2 | mittel | 329–401 | Sheet `z-[70]` ohne `role=dialog`, Esc und Schließen per Hintergrund; der Picker läuft heraus (E3). | `Sheet`-Primitive. | 6 | ok |
| V3 | niedrig | Tabs, Coverage-Tab | „Was kann ich kochen?“ bricht um; Rezepte ohne Bild zeigen `ChefHat`. | Tabs mit zweizeiligem Label; Rezeptbild wie in der Übersicht. | 8 | ok |
| V4 | niedrig | Coverage-Badges | 🟢🟡⚪ | Icon + Text: `check_circle` „Sofort kochbar“, `shopping_basket` „Es fehlen 2“, `lightbulb` „Inspiration 70 %“. | 5, 6 | Änderung §9.7 |

**Zutaten `/zutaten`, Einstellungen, Login, Fehlerseite**

| Nr | Schwere | Ort | Befund | Fix | K | SPEC |
|---|---|---|---|---|---|---|
| Z1 | mittel | `zutaten/+page.svelte` 137–142 | Der Löschschutz (409) kommt als Toast, die Rezeptliste verschwindet nach 4 s. | Dialog „Wird in 3 Rezepten verwendet“ mit Links. | 3 | ok |
| Z2 | niedrig | 277–281 | Badge „Seed“ ist Entwickler-Sprache. | Entfernen. | 1 | ok |
| Z3 | niedrig | 191–196 | Scanner-Hinweis als dauerhafte Box. | Hinweis direkt am gesperrten Button (§9.8 verlangt ihn). | 10 | ok |
| Z4 | niedrig | Kopf | Kein Zurück, obwohl Unterseite der Einstellungen. | App-Bar mit Zurück. | 1 | ok |
| Z5 | niedrig | 148–152 | Gefrier-Score als 🟢🟡🔴. | Icon + Text. | 5 | Änderung §9.0 |
| S1 | niedrig | `einstellungen/+page.svelte` | Langer Kartenstapel; „Export (JSON)“ bricht um. | Gruppierte Liste: Darstellung · Küche (Tara-Profile, Zutaten) · KI · Daten · Info. | 2, 10 | ok |
| L1 | niedrig | `login/+page.svelte`, `+error.svelte` | Eigene, schlichte Stile. | Gleiche Primitives; Fehlerseite mit „Zur Übersicht“ und „Erneut versuchen“. | 5 | ok |

### Design-System

**Schriften (selbst gehostet, keine Anfrage an Google zur Laufzeit).**
Zur Laufzeit wird nichts von Google geladen. Das ist datenschutzrechtlich
nötig (LG München I, 20.01.2022, 3 O 17493/20), und nur so funktioniert die
App offline in PWA und APK.

- **DM Sans** variabel (wght 400–700, opsz 9–40) mit `font-optical-sizing: auto`
  und `font-display: swap`, plus eine metrisch angepasste Fallback-Schrift
  (`size-adjust`, `ascent-override`), damit beim Laden nichts springt.
- **Material Symbols Rounded** nur mit den genutzten Icons (Subset per
  `icon_names=`) und `font-display: block`. `Icon.svelte` hat eine feste Box
  mit `overflow: hidden` und `aria-hidden`, damit nie Ligatur-Text wie
  „delete“ durchscheint.
- **DM Mono 500**, nur Ziffern und `:`, für Zahlen, die sich ändern
  (Entscheidung 4). Gemessen: DM Sans hat in der Google-Auslieferung keine
  wirksamen Tabellenziffern; „1111“ ist 41 px breit, „0000“ 107 px (bei 40 px).

**Downloads in 11a** (einmalig per `frontend/scripts/fetch-fonts.mjs` von der
Google-Fonts-CSS2-API, eingecheckt unter `frontend/static/fonts/`; Größen am
08.12.2026 gemessen):

| Datei | Inhalt | Größe | Lizenz |
|---|---|---|---|
| `dm-sans-latin.woff2` | DM Sans, Latin | 61 KB | SIL OFL 1.1 |
| `dm-sans-latin-ext.woff2` | DM Sans, Latin Extended (lädt per `unicode-range` nur bei Bedarf) | 31 KB | SIL OFL 1.1 |
| `dm-mono-500-digits.woff2` | DM Mono 500, Ziffern + `:` (nur bei Entscheidung 4 = ja) | ≤ 9 KB (ganzes Latin: 9 KB) | SIL OFL 1.1 |
| `material-symbols-rounded.woff2` | FILL 0–1, wght 400, opsz 24, ~70 Icons | ~13 KB | Apache 2.0 |
| `OFL.txt`, `LICENSE-Apache-2.0.txt` | Lizenztexte | – | – |

Dazu kommen `woff2` in die Workbox-`globPatterns` (`vite.config.ts`) und
`preload` für DM Sans Latin und die Icons in `app.html`. Das Skript liest die
Icon-Liste aus `src/lib/icons.ts` und schreibt `fonts.lock.json` (URL, Größe,
SHA-256, Icon-Liste). Ein `npm test` prüft, dass Font und Liste
übereinstimmen. Ein Tippfehler im Icon-Namen fällt in `npm run check` auf,
weil `name` den Typ `IconName` hat.

**Farben** (Kontrast gerechnet nach WCAG 2.x; Makro-Palette mit Simulation
von Prot-, Deuter- und Tritanopie nach Machado 2009: kleinster Abstand
zwischen den drei hellen Makrofarben ΔE ≥ 15):

| Token | Hell | Dunkel | Zweck, Kontrast |
|---|---|---|---|
| `bg` | #F7F5F2 | #171412 | Seitenhintergrund, warm |
| `surface` | #FFFFFF | #1F1B18 | Karten, Sheets |
| `surface-2` | #EFEBE5 | #2A2522 | Felder, tonale Flächen |
| `border` | #E4DED6 | #3A342F | Trennlinien (dekorativ) |
| `outline` | #847B72 | #857B72 | Feldränder: ≥ 3,5:1 hell, ≥ 3,6:1 dunkel |
| `text` | #1C1917 | #F5F1EC | ≥ 14,7:1 hell, ≥ 13,4:1 dunkel |
| `text-2` | #57534E | #B8AFA6 | ≥ 6,4:1 hell, ≥ 7,0:1 dunkel |
| `text-3` | #6B645D | #9C9288 | Platzhalter, Hinweise: ≥ 4,9:1 hell, ≥ 4,96:1 dunkel |
| `primary` | #B45309 | #F59E0B | Buttons, FAB, aktive Nav, Fokus, Links |
| `on-primary` | #FFFFFF | #1C1917 | 5,02:1 hell, 8,14:1 dunkel |
| `primary-soft` / `on-primary-soft` | #FCEBD7 / #78350F | #3A2A17 / #FDE68A | Auswahl, aktueller Schritt: 7,78:1 hell, 11,07:1 dunkel |
| `success` | #15803D | #4ADE80 | ≥ 4,6:1 auf bg/surface |
| `warning` | #A16207 | #FACC15 | ≥ 4,5:1 auf bg/surface |
| `danger` | #B91C1C | #F87171 | ≥ 5,9:1; gefüllter Button weiß auf #B91C1C: 6,47:1 |
| `protein` | #2563EB | #60A5FA | Grafik ≥ 3:1 (4,35:1 / 5,96:1) |
| `carbs` | #0D9488 | #2DD4BF | Grafik ≥ 3:1 (3,15:1 / 8,14:1) |
| `fat` | #DB2777 | #F472B6 | Grafik ≥ 3:1 (3,87:1 / 5,72:1) |

Regeln: Primärfarbe als Text nur auf `bg` und `surface` (auf `surface-2`
4,23:1). Makrofarben nur für Punkte und Balken, immer mit Buchstabe (P/K/F)
und Zahl in Textfarbe. Status immer als Icon + Text, nie nur Farbe. Die
Markenfarbe bleibt warmes Amber, nur dunkler (Entscheidung 1). Das
Manifest-`theme_color` #d97706 und die App-Icons bleiben.

**Typo-Skala** (DM Sans; Größe/Zeilenhöhe in px, Gewicht):

| Stufe | Wert | Einsatz |
|---|---|---|
| Display | 40/44, 700, −0,02 em | kcal-Zahl im Detail, Timer groß |
| Title L | 28/34, 700, −0,01 em | Seitentitel |
| Title M | 20/26, 650 | Kartentitel, Sheet-Titel; Timer-Leiste (Ziffern DM Mono 500) |
| Title S | 17/22, 600 | Listentitel, Abschnitte |
| Body XL | 18/28, 400 | aktueller Schritt im Kochmodus (lesbar auf Armlänge) |
| Body L | 16/24, 400 | Fließtext, Eingabefelder |
| Body M | 15/22, 400 | Listen-Unterzeilen |
| Label L | 15/20, 600 | Buttons |
| Label M | 13/16, 600 | Feld-Labels, Chips |
| Caption | 12/16, 500 (Nav-Labels 600) | Hinweise, Zeitstempel, Nav-Labels |

**Form:** Abstände im 4-px-Raster (Tailwind-Stufen 1, 2, 3, 4, 5, 6, 8, 10,
12); Radien `sm` 8 px (Chips), `md` 12 px (Felder, Listenkarten), `lg` 20 px
(Karten, Sheets), `full` (Buttons, FAB, Suchleiste, Timer-Leiste und
Timer-Chips); Schatten `1` (Karten hell) und `2`
(Sheets, FAB, Timer-Leiste), im Dunkelmodus Flächenstufen + `border` statt
Schatten. Bewegung: 120 ms (Druck), 200 ms (Aufklappen, Snackbar), 300 ms
(Sheet, Seitenwechsel), Kurve `cubic-bezier(0.2, 0, 0, 1)`; bei Reduced
Motion nur Überblenden. Ebenen: `sticky` 20, `bottom-stack` 30; Dialoge,
Sheets, Menüs und Snackbar liegen im Top-Layer und brauchen keinen z-Index.

**Primitives** (`src/lib/components/ui/`): `Icon`, `Button` (filled, tonal,
outlined, text, danger; 48 px; `loading`; mit `href` als Link), `IconButton`
(48 px, Pflicht-`label`), `Field`, `NumberField`, `Select`, `Switch`,
`CheckRow`, `Segmented`, `Tabs` (ARIA, Pfeiltasten), `Chip` (Filter, Aktion,
Eingabe), `ListItem`, `Card`, `Dialog`, `Sheet`, `ConfirmDialog`, `Menu`,
`Snackbar`, `EmptyState`, `Skeleton`, `TopAppBar`, `Stepper`,
`LinearProgress`, `StatusBadge`, `BottomStack`.

**Icons: Lucide → Material Symbols Rounded** (alle 54 genutzten):

| Lucide | Symbol | Lucide | Symbol | Lucide | Symbol |
|---|---|---|---|---|---|
| Plus | `add` | X | `close` | Trash2 | `delete` |
| Camera | `photo_camera` | Snowflake | `ac_unit` | Info | `info` |
| Search | `search` | Check | `check` | ChefHat | `skillet` |
| Pencil | `edit` | Upload | `upload` | Sparkles | `auto_awesome` |
| Package | `inventory_2` | Users | `group` | ChevronDown | `expand_more` |
| ChevronUp | `expand_less` | Timer | `timer` | UtensilsCrossed | `restaurant` |
| ArrowLeft | `arrow_back` | Barcode | `barcode` | RefreshCw | `refresh` |
| BookOpen | `menu_book` | Settings | `settings` | Thermometer | `thermometer` |
| Clock | `schedule` | ImageOff | entfällt (Platzhalter `restaurant`) | Film | `movie` |
| AlarmClock | `alarm` | Bell | `notifications_active` | Pause | `pause` |
| Play | `play_arrow` | CheckCircle2 | `check_circle` | XCircle | `cancel` |
| TriangleAlert | `warning` | WifiOff | `cloud_off` | SlidersHorizontal | `tune` |
| Database | `database` | Download | `download` | House | `home` |
| Monitor | `brightness_auto` | Moon | `dark_mode` | Sun | `light_mode` |
| Flame | `local_fire_department` | RotateCcw | `restart_alt` | Scale | `scale` |
| Square | entfällt (Menü „Kochen abbrechen“) | KeyRound | `key` | AlertTriangle | `warning` |
| Refrigerator | `kitchen` | Utensils | `restaurant` | Minus | `remove` |
| MoreVertical | `more_vert` | PackagePlus | `add_box` | ScanLine | `barcode_scanner` |

Neu: `grocery` (Nav Vorrat), `takeout_dining` (Nav Mealprep), `more_horiz`
(Nav Mehr), `radio_button_unchecked` (offener Schritt), `egg_alt` und
`grain` (Auto-Badges), `lightbulb`, `shopping_basket`, `block`, `error`
(Status), `more_time` (+1 Min), `undo`, `filter_list`, `sort`,
`chevron_right`. In der Nav ist das aktive Icon gefüllt (FILL 1), die übrigen
sind Kontur. Fehlt ein Name im Font, rendert das Icon breiter als hoch; das
meldet `ui-check.js`.

**Abweichungen im Mockup** (es gilt der Plan): Filter-Chips 40 px hoch (Plan:
Tap-Fläche ≥ 44 px, SPEC §9.0); Icon-Buttons im Detail-Hero, am Stepper und
in der Timer-Leiste 44 px, Buttons der Aktionsleisten 52 px (Plan: `IconButton`
und `Button` 48 px); Timer-Ziffern 22/26 (Plan: Title M 20/26); Radius 16 px
bei kommenden Schritten (Plan: 20 px wie alle Karten).

### Teilphasen

**Zielplattform: APK zuerst** (Entscheidung vom 08.12.2026, nach 11a). Die
APK ist eine Capacitor-Hülle, in der die Android System WebView läuft, also
Chromium. Rendering, `<dialog>` und Popover prüft deshalb der eingebaute
Browser wie bisher. Was die WebView anders macht als Chrome, löst jede
Teilphase für die APK zuerst; die PWA muss weiter funktionieren:
- **Zurück-Taste:** Sie geht an Capacitor, nicht an CloseWatcher. Ohne
  eigene Behandlung schließt sie kein Overlay, sondern navigiert zurück oder
  beendet die App.
- **Wake Lock:** `navigator.wakeLock` ist in der WebView nach meinem Stand
  nicht verfügbar.
- **Kein Service Worker:** Die APK bringt alle Dateien selbst mit.
- **Barcode:** schon gelöst über ML Kit.
- **Online-Status:** `request()` mit Cache aus Ausbaustufe B.

Neue Runtime-Dependencies gibt es weiterhin nicht. Native Lücken schließt
ein kleines eigenes Plugin nach dem Muster von `SecureKeyPlugin` und
`BackupDownloadPlugin` (`// TODO(ANNahme)`: kein `@capacitor/app` und kein
Keep-Awake-Paket).

Jede Teilphase endet mit demselben Gate. Erst dann wird **gestoppt und
berichtet**. Gate: `pytest`, `npm run check`, `npm test`, `npm run build`,
`npm run build:native`. Dazu der APK-Ablauf im Browser mit nachgebautem
`window.Capacitor` für jede Route, die die Teilphase anfasst;
`ui-check.js` mit 0 Befunden über die Matrix (erweitert um Kontrast,
Überdeckung fixer Elemente, Fokus und Icon-Box); Screenshots bei 360 px hell
und dunkel durchgesehen; Bericht mit „wie manuell testen“ und Annahmen
(`// TODO(ANNahme): …`). SPEC-Änderungen werden in der Teilphase eingetragen,
die sie umsetzt.

**11a – Fundament** (sichtbar: neue Schrift, Farben, Icons; Layouts noch alt)

0. Bestandsaufnahme der noch nicht gesehenen Zustände (Liste oben); Ist-Tabelle
   vervollständigen.
1. `fetch-fonts.mjs`, Fonts und Lizenzen, `@font-face`, `preload`, Workbox
   `woff2`; offline geprüft (PWA neu laden ohne Netz, `build:native`).
2. `icons.ts` (`IconName`), `Icon.svelte`, Test; alle 54 Lucide-Icons
   ersetzen, `lucide-svelte` entfernen.
3. Tokens in `app.css` (`@theme static`): Farben hell/dunkel als
   CSS-Variablen, Typo-Utilities, Radien, Schatten, Bewegung, Ebenen.
4. Basis: Fokusring, Reduced Motion, Theme-Skript in `app.html` mit Listener
   und `theme-color`.
5. Primitives aus der Liste oben, jede mit allen Zuständen (default, pressed,
   disabled, loading, Fehler).
6. Galerie-Route nur im Dev-Server (hinter `dev` aus `$app/environment`, im
   Build eine 404) zum Prüfen jeder Primitive hell/dunkel.
7. `ui-check.js` um die neuen Prüfungen erweitern.
8. AGENTS.md: Design-System, Icon-Ablauf, Schriften.

DoD: kein `lucide-svelte`-Import mehr; alle im Design-System erlaubten
Text-Paare ≥ 4,5:1 und Grafik-Paare ≥ 3:1 (Skript); Schrift und Icons offline aus dem Precache und
in `build-native`; kein Theme-Blitz bei kaltem Start im Dunkelmodus.

**Ergebnis 11a (08.12.2026):**
- `lucide-svelte` ist entfernt (54 Icons ersetzt, `npm uninstall`). Es gibt
  65 Glyphen in `icons.ts`. Ihre Fonts sind 61 + 31 + 4 + 12 KB groß, die
  Lizenzen liegen in `static/fonts/`.
- Kontrast: `tests/tokens.test.ts` liest die Werte aus `app.css`, alle
  erlaubten Paare bestehen, hell und dunkel. Dazu gehört `on-danger`
  (dunkel #1C1917), ein Token, das nicht in der Tabelle steht, aber für den
  gefüllten Löschen-Button gebraucht wird.
- Schriften liegen im Workbox-Precache (4 × `woff2` in `sw.js`) und in
  `build-native`. Kein Build verweist auf Google. **Nicht geprüft:** „PWA
  ohne Netz neu laden“. Zu Beginn kontrollierte noch ein Service Worker aus
  einem älteren Build den Tab. Nach dem Abmelden scheiterte im eingebauten
  Browser jede neue Registrierung mit „An unknown error occurred when
  fetching the script“. Der Request für `/sw.js` kam nie am Server an, auch
  nicht auf `127.0.0.1`. Diese Prüfung bleibt offen, im eigenen Chrome oder
  im Handy-Test (11f).
- Theme: Das Inline-Skript in `app.html` setzt `.dark` vor dem ersten Paint.
  `theme-color` folgt dem Schema, ein Wechsel im System greift sofort.
- Galerie `/dev/ui`: alle Primitives und alle 65 Icons, hell und dunkel,
  dazu Dialog und Bestätigen-Dialog offen. `ui-check.js` meldet 0 Befunde.
  Im Build antwortet die Route mit 404. Per Tastatur geprüft: Esc schließt
  das Sheet, der Fokus geht zurück auf den Auslöser, das Menü fokussiert
  den ersten Eintrag.
- **Abweichung vom Gate, bewusst** (`TODO(ANNahme)`): Die Matrix lief über
  12 Routen auf der Seed-DB plus `ui-stress-data.mjs`: `/`,
  `/rezepte/1`, `/rezepte/4` (Stress-Rezept), `/rezepte/4/bearbeiten`,
  `/rezepte/neu`, `/kochen/1` und `/kochen/2` (aktive Sessions), `/vorrat`,
  `/mealprep`, `/zutaten`, `/einstellungen` und die 404-Seite. Jede Route
  bei 360, 375 und 412 px, hell und dunkel, 100 und 130 %, also 144
  Läufe. Ergebnis: 0 Befunde bei den alten Prüfungen und bei
  `fixed-overlap`, `focus` und `icon-missing`.

  Die neue Kontrastprüfung meldet je Breite 156 Befunde. Alle hängen an
  alten Tailwind-Klassen, die schon vor 11a durchfielen und die 11b–11e
  ersetzen:
  - Amber-600-Flächen mit 3,19–3,22:1 (G1): Nav, „Hinzufügen“,
    „Speichern“, Schrittnummern, „Kochmodus starten“, „Zur Rezeptübersicht“,
    Einheiten-Umschalter im Editor;
  - Makro-Chips `bg-amber-500/15` mit 4,16–4,48:1;
  - `zinc-500` auf `zinc-100` mit 4,39:1 (MHD-Kästen, Kochgeschirr-Auswahl);
  - LIVE-Badge 3,57:1, MHD-Badge im Vorrat 3,22:1, „ok“ in den
    Einstellungen 3,22:1;
  - dunkel: „+7“ in `text-[11px]` mit 3,67:1.

  Eine Gruppe hatte 11a selbst kippen lassen: `zinc-500`-Text direkt auf
  dem wärmeren `bg` #F7F5F2 (4,44:1). Betroffen waren die Zähler in
  Übersicht, Zutaten, Vorrat- und Mealprep-Tabs, die Fehlerseite und vier
  Hinweise im Kochmodus. Sie verwenden jetzt `text-text-3` und bestehen.
  Die Zielmarke „0 Befunde“ gilt ab der Teilphase, die den jeweiligen
  Bildschirm umstellt.
- Screenshots bei 360 px: Übersicht, Stress-Rezept, Kochmodus,
  Einstellungen und Mealprep, hell und dunkel. Neue Schrift, Icons und
  warmer Hintergrund sind sichtbar, das Layout ist unverändert.
- Fokus wird statisch geprüft: Es muss eine globale `:focus-visible`-Regel
  geben, und kein Bedienelement darf `outline-none` tragen. Grund: Ein
  programmatischer Fokus trifft in Chrome bei Buttons nie
  `:focus-visible`. Den echten Tastatur-Durchlauf verlangt die DoD von 11b.

**11b – Shell & globale Muster**

1. `BottomNav`: Präfix-Zuordnung (G2), Material-Stil, FAB in Primär.
2. `BottomStack` im Layout (G3); Seiten reichen ihre Aktionsleiste als Snippet
   hinein.
3. Timer-Leiste statt Dock (T1); abgelaufen: rote Fläche + Alarm, Puls nur ohne
   Reduced Motion.
4. `Snackbar` statt `ToastHost` (G9), mit Rückgängig nur dort, wo ein
   vorhandener Endpunkt es umkehren kann (z. B. `consumed` zurücksetzen,
   Vorrat neu anlegen); Löschen bleibt mit Bestätigung.
5. Alle Overlays auf `Dialog`/`Sheet`/`Menu` (G4, D2, F3, V2); Scanner als
   Vollbild-Dialog.
6. `TopAppBar` mit Zurück-Logik (D1, Z4); auf dem Handy Nav nur auf den
   Hauptseiten, Label „Mehr“ (E4, G13, Entscheidungen 7 und 9).
7. Ungespeicherte Änderungen: Helfer mit `beforeNavigate` + `beforeunload`
   (G12).
8. Offline-Banner neutral; Schreibaktionen offline gesperrt, mit Grund.
9. Optional: Seitenübergänge per View Transitions API, bei Reduced Motion aus.
10. **APK-Zurück-Taste:** Ein natives Back-Callback in `MainActivity` schickt
    ein Ereignis in die WebView. Die App schließt dann das oberste Overlay;
    gibt es keins, geht sie eine Seite zurück, und auf einer Hauptseite
    schließt sie die App. Ein Test der reinen Entscheidungslogik gehört
    dazu.

DoD: Tastatur-Durchlauf durch jedes Overlay (Fokusfalle, Esc, Rückfokus); im
APK-Ablauf mit nachgebautem Capacitor schließt das Zurück-Ereignis jedes
Overlay und navigiert sonst zurück; kein
fixes Element überdeckt ein anderes oder Inhalt (Skript, alle Routen, mit 1
und 10 Timern); die Nav markiert jede Hauptseite, die Sidebar ab `md` jede
Route.

**Ergebnis 11b (08.12.2026):**
- **Shell:** `BottomNav` mit Präfix-Zuordnung (`lib/back.ts`, Test), aktives
  Icon gefüllt, FAB in Primär, „Mehr“ auf dem Handy; Sidebar ab `md` auf
  allen Routen, mit „Neues Rezept“. Auf dem Handy zeigt nur `/`, `/vorrat`,
  `/mealprep` und `/einstellungen` die Nav. `BottomStack` im Layout: Timer-Leiste →
  Aktionsleiste (`<PageActions>`, Detail, Editor, Mealprep) → Nav; `main`
  polstert nach `--bottom-stack`, `bottom-above-nav` ist entfernt.
- **Timer-Leiste** (`TimerBar.svelte`) statt `TimerDock`: Anzeige aus dem
  Store-Tick (`now`), Sheet mit allen Timern; abgelaufen rote Fläche mit
  „Stopp“ in der Leiste, Ring pulsiert nur ohne Reduced Motion.
- **Snackbar** (`SnackbarHost`) statt `ToastHost`: Warteschlange, `pushToast`
  mit optionaler Aktion. Rückgängig: Dose „Verbraucht“ (PATCH
  `consumed=false`) und Vorrat-Eintrag entfernen (POST legt ihn neu an;
  dafür entfällt dort die Bestätigung, `TODO(ANNahme)`). Löschen bleibt mit
  Bestätigung.
- **Overlays:** Die alte `ConfirmDialog` ist entfernt, alle 9 Aufrufe nutzen
  `ui/ConfirmDialog`. Zutat, Etikett-Foto, Import und Vorrat sind `Sheet`s, mit
  fester Aktionsleiste, wo es eine gibt. Der Scanner ist ein Vollbild-`Dialog`
  (`dark`), das Menü im Detail das `Menu`. Dialog und Menü melden sich in
  einem Overlay-Stapel an. Ein Dialog, der aus einem Menüpunkt geöffnet wurde,
  gibt den Fokus an den Menü-Button zurück.
- **App-Bar:** Der Editor hat „Schließen“, Zutaten „Zurück“, das Detail und
  der Kochmodus Zurück-Buttons. Alle gehen über die Historie zurück, wenn man
  aus der App kam, sonst zur Elternseite (`goBack`).
- **Änderungsschutz:** `UnsavedGuard` (beforeNavigate + beforeunload) im
  Editor, er fragt nur bei Änderungen. Der Abbrechen-Button entfällt, „Schließen“
  übernimmt.
- **Offline:** Das Banner ist neutral (`surface-2`, `cloud_off`), mit „Erneut
  prüfen“. `<Button write>` sperrt Schreib-Buttons und verweist auf das Banner.
  Gesetzt ist es bisher auf den Aktionsleisten und Sheets aus 11b, der Rest
  folgt je Bildschirm (`TODO(ANNahme)`).
- **APK-Zurück-Taste:** `BackButtonPlugin.java` (`OnBackPressedCallback` →
  Fenster-Ereignis `kitchenforge:back`, `exitApp` = `moveTaskToBack`,
  `TODO(ANNahme)`), Entscheidung in `decideBack` mit Test. `npm run apk` baut
  und signiert (`kitchenforge-0.1.0-58-release.apk`); auf dem Handy nicht
  geprüft.
- **Gate:** `pytest` (255 bestanden, 2 übersprungen), `npm run check`,
  `npm test` (92), `npm run build`, `npm run build:native`: alle grün.
- **Matrix** (Endstand): 13 Routen (die 12 aus 11a plus `/mealprep?recipe=1`)
  × 360/375/412 × hell/dunkel × 100/130 % mit 1 Timer, dazu 360 und 412 mit
  10 Timern (2 abgelaufen), zusammen 260 Läufe. Neue Prüfung `covered`:
  Inhalt am Seitenende unter der `BottomStack`. Sie schlägt an, wenn `main`
  kein Padding hat (Gegenprobe: 2 Befunde). Gefunden und behoben: die
  Nav-Pille war bei 360 px / 130 % breiter als ihr Platz. Außerdem quetschte
  die Portionen-Zeile im Detail bei 130 % den Text „Faktor 1×“. Die Zeile
  bricht jetzt um, bei 360 px auch schon bei 100 % („Rezept für n“ steht
  dann unter dem Stepper; der wird in 11c neu gebaut). Beim Hinsehen
  (`ui-check` sah es nicht) fiel auf, dass „Kochmodus starten“ bei 130 %
  mitten im Wort über drei Zeilen brach. Die Aktionsleiste im Detail bricht
  jetzt um, „Mealprep“ steht dann darunter. Danach liefern alle Läufe 0
  Befunde außer Kontrast, `fixed-overlap` und `covered` auch mit 10 Timern.
  Der 360-px-Lauf und die beiden 10-Timer-Läufe liegen vor diesen zwei
  Korrekturen; für die Detail-Routen sind sie danach in allen Breiten,
  Themes, Skalierungen und mit 1 und 10 Timern wiederholt (32 Läufe, 0). Die Kontrastbefunde sinken je Breite (13 Routen, hell und dunkel, 100 und
  130 %) von 156 auf 124. Alle
  liegen im Inhalt noch alter Seiten und gehören zu den Gruppen der
  Baseline: Schrittnummern und Einheiten-Umschalter in Amber 3,2:1, Makro-
  und Tag-Chips, `zinc-500` auf `zinc-100`, LIVE, MHD-Badge, „ok“,
  „Hinzufügen“ und „Speichern“ in Vorrat und Einstellungen, der Link auf der
  Fehlerseite. Shell, Nav, Timer-Leiste, Aktionsleisten und Snackbar haben 0
  Kontrastbefunde. Harness-Hinweis: Im verdeckten Browser-Fenster laufen
  keine Frames (der ResizeObserver der BottomStack feuert nicht) und
  verkettete Timer nur einmal pro Minute. Der Lauf wartet deshalb über
  `MessageChannel` und übernimmt den Messschritt (`offsetHeight` →
  `--bottom-stack`) selbst. Ohne diesen Eingriff hatten die 52 Läufe bei
  360 px 0 `covered`; die echte Messung zeigt außerdem jeder Screenshot.
- **Tastatur** (echte Tasten): Menü, Bestätigen-Dialog, Zutat-Sheet,
  Vorrat-Sheet, Timer-Sheet und Änderungsschutz halten den Fokus in sich,
  auch über 30 Tab-Schritte. Esc schließt jedes, der Fokus geht zurück auf
  den Auslöser. Rückgängig im Vorrat stellt den Eintrag wieder her.
- **APK-Ablauf** mit nachgebautem `window.Capacitor`: Das Zurück-Ereignis
  schließt Menü, Bestätigen-Dialog, Vorrat- und Timer-Sheet sowie den
  Änderungsschutz (der Editor bleibt dabei offen). Ohne Overlay geht es von
  `/rezepte/1` zu `/`, aus der App gekommen über die Historie. Aus dem
  geänderten Editor fragt es erst nach. Auf `/` ruft es
  `BackButton.exitApp` auf.
- **Nachgeprüft mit Stubs:** Scanner (`BarcodeDetector` und Kamera
  nachgebaut) als Vollbild-Dialog dunkel auch im hellen Theme; dafür löst
  `body .dark` die `--color-*`-Aliase neu auf. Import- und Etikett-Sheet in
  der nachgebauten APK (Key aus `SecureKey`), das Etikett-Sheet über dem
  Zutat-Sheet: das Zurück-Ereignis schließt erst das obere, dann das untere,
  dann geht es zu `/einstellungen`. Fokusfalle, Esc und Rückfokus wie oben,
  `ui-check` bei 360 px und 130 % ohne neue Befunde. Offline (Fetch
  abgelehnt): Banner neutral, „Speichern“ im Vorrat-Sheet gesperrt mit
  `aria-describedby`, „Erneut prüfen“ erst `text` (4,23:1 auf `surface-2`),
  jetzt `tonal`, 0 Befunde hell und dunkel. Mit Verbindung verschwindet das
  Banner nach „Erneut prüfen“.
- **Historie:** Nach dem Speichern ersetzt der Editor seinen Eintrag
  (`replaceTo`). Kam man aus dem Detail, geht es per Historie dorthin
  zurück (`TODO(ANNahme)`). Löschen im Detail ersetzt zu `/`. Im Browser und
  in der nachgebauten APK geprüft: neues Rezept, Bearbeiten aus dem Detail,
  Bearbeiten per Direktlink und Löschen. „Zurück“ landet danach nie im
  Editor oder auf dem gelöschten Rezept, das Zurück-Ereignis endet auf `/`
  mit `exitApp`. Der Scanner stoppt die Kamera bei Esc und bei ✕ (Track
  `ended`), die Tastatur-Runde lief auch durch Import- und gestapeltes
  Etikett-Sheet.
- **Screenshots 360 px:** Detail hell (Timer-Leiste über der Aktionsleiste,
  keine Nav), Vorrat dunkel (Nav mit „Mehr“, aktives Icon), Kochmodus dunkel
  mit abgelaufenem Timer und Timer-Sheet, dazu einmal 900 px (Sidebar
  markiert „Rezepte“ auf dem Detail, die Leiste beginnt rechts davon). Nach
  den Korrekturen neu: Detail hell 100 % und dunkel 130 % (Portionen-Zeile,
  Aktionsleiste ein- bzw. zweizeilig), Editor 130 %, Scanner, Import- und
  gestapeltes Etikett-Sheet, Offline-Banner auf Vorrat.
- Optionale View Transitions (Punkt 9) sind nicht gebaut.

**11c – Rezepte** (Übersicht, Detail, Editor)

1. Übersicht: Suchfeld, Chip-Zeile, Filter-Sheet, URL-Zustand (U1); Listenkarte
   mobil, Grid ab `sm` (U2); Skeleton, Empty-State, „Keine Treffer“ mit
   „Filter zurücksetzen“; Platzhalter (U3); Daten-Retry (U4).
2. Detail: Hero mit Icon-Buttons auf Scrim, Titel, Tag- und Auto-Chips (D6),
   Portionen-Stepper (D5), Makro-Panel (kcal groß, P/K/F-Balken), Zutaten als
   Checkliste (D3, D4), Schritte mit Timer-Chips, Aktionsleiste
   „Einräumen“ (tonal, zugänglicher Name „Mealprep einräumen“) |
   „Kochmodus starten“ (primär); beide Langformen passen bei 360 px nicht
   nebeneinander.
3. Editor: Vollbild mit App-Bar, Makro-Leiste einzeilig (E5), kompakte
   Zutatenzeilen + Zeilenmenü (E2), Picker im Vollbild (E3), `NumberField`
   (F1), Schrittkarten mit Dauer-Chip (E7), Teil-Speichern-Fix (E1),
   Änderungsschutz (G12), Import-Markierungen neu gestaltet.

DoD: Zieltabelle für diese Bildschirme erreicht; E1 per Test oder
nachgestelltem Upload-Fehler belegt: kein zweites Rezept.

**Ergebnis 11c (08.12.2026; Eintrag am 09.12. aus dem Statusbericht der
11c-Sitzung nachgetragen, die am Nutzungslimit stoppte):**
- **Übersicht:** Chip-Zeile mit „Filter“ und Sortierung, Filter-Sheet,
  Zustand in der URL (`lib/recipeFilters.ts`, Test), Listenkarten, Skeletons,
  „Keine Treffer“ mit „Filter zurücksetzen“, Ladefehler am Ort.
- **Detail:** Checklisten-Zeilen, Portionen-Stepper, Makro-Panel mit Balken,
  Auto-Chips, Aktionsleiste „Einräumen“ | „Kochmodus starten“.
- **Editor:** Vollbild, kompakte Zutatenzeilen mit Zeilenmenü,
  `IngredientPickerScreen` im Vollbild (ab `md` als Dialog), `NumberField`,
  Schrittkarten, Mengen `number | null` („Menge fehlt“ sperrt das
  Speichern). E1: `lib/recipeSave.ts` (Test); im Browser belegt, dass ein
  fehlgeschlagener Upload und erneutes Speichern genau ein Rezept ergeben.
- **Gate:** `pytest` (255 bestanden, 2 übersprungen), `npm run check`,
  `npm test` (103), `npm run build`, `npm run build:native`: grün.
- **Matrix:** 140 Läufe über 7 Rezeptrouten (inkl. URL-Zustand und „keine
  Treffer“), 360/375/412 × hell/dunkel × 100/130 % mit 1 Timer, dazu 360/412
  mit 10 Timern (2 abgelaufen): 0 Befunde, Kontrast eingeschlossen. 48
  Overlay-/Zustandsläufe (Filter-Sheet, Detailmenü, Picker, Zeilenmenü,
  Import-Markierungen, Bildfehler): 0 Befunde.
- **Tastatur und APK-Back (gestubbt):** Fokus bleibt im Overlay, Esc schließt,
  Fokus kehrt zurück; Back schließt das oberste Overlay, danach Detail → `/`,
  Editor → Detail.
- **Offen:** Screenshots bei 360 px hell/dunkel nicht angesehen.
  `TODO(ANNahme)`: Protein-/Carb-URL-Parameter, Picker ab `md` als Dialog,
  „Einräumen“ bei schmaler Breite nur als Icon, `history.back()` nach dem
  Speichern, alter `IngredientPicker` in `/vorrat` bis 11e.

**11d – Kochen & Mealprep**

1. Kochmodus wie im Mockup: App-Bar mit Zurück, Titel und „Live ·
   3 Portionen“ (statischer Punkt, K6); Fortschritt „Schritt 2 von 5“ mit
   Balken; „Mengen anpassen“ eingeklappt über den Schritten, mit Autosave
   (K2, K3); erledigte Schritte kompakt mit Häkchen, der aktuelle groß mit
   Rahmen in Primär, ganze Karte tippbar (K4), Timer-Chips 56 px; unten in
   der `BottomStack` Timer-Leiste und Primärbutton „Schritt n abhaken“, am
   Ende „Fertig – Gericht wiegen“ (K1); ⋮-Menü mit „Bildschirm anlassen“
   (K5), „Gericht ist fertig“ und „Kochen abbrechen“ (K1). „Bildschirm
   anlassen“ setzt in der APK über ein eigenes Plugin
   `FLAG_KEEP_SCREEN_ON`, im Browser nutzt es `navigator.wakeLock`.
2. Fertigstellung als geführte Karte: Topf wählen → brutto wiegen → Netto und
   pro 100 g → Teller-Rechner; „Kochen abschließen“ (K7) und
   „Als Mealprep einräumen“.
3. Mealprep: Inventar als Standard (M1), Gruppen, Zeilenaktion „Verbraucht“
   mit Rückgängig, Löschen im Menü (M5); Einräumen mit `Segmented` für die
   Quelle (M3), richtige Vorauswahl (M2), MHD-Vorschau mit Status-Icons (M4),
   kompakte Dosenzeilen, „Verteilt x von y g“ als Balken.
4. Optimistische Updates für Abhaken und „Verbraucht“, mit Rücknahme bei
   Fehler.

DoD: kompletter Durchlauf Kochen → Wiegen → Einräumen → Verbraucht →
Rückgängig, hell und dunkel; „Bildschirm anlassen“ im APK-Ablauf
(Plugin-Aufruf) und in Chrome geprüft, auf dem Handy offen.

**Ergebnis 11d (09.12.2026):**
- **Kochmodus** (`kochen/[sessionId]`): App-Bar mit Zurück, Titel und
  „Live · n Portionen (×f)“ mit statischem Punkt (`TopAppBar live`);
  ⋮-Menü mit „Bildschirm anlassen“ (Häkchen, `Menu` kann jetzt `checked`),
  „Gericht ist fertig“ und „Kochen abbrechen“ (Bestätigung, danach
  `replaceTo` zum Rezept). Fortschritt „Schritt n von m“ mit Balken.
  „Mengen anpassen“ eingeklappt über den Schritten; Mengen speichern
  automatisch (entprellt 0,8 s und beim Verlassen des Felds, nur geänderte
  Zeilen, ein PATCH zur Zeit), Status „Gespeichert“ bzw. Fehler mit „Erneut
  speichern“. Schritte wie im Mockup: erledigt kompakt mit Häkchen, aktuell
  groß mit Rahmen in Primär und „Jetzt“, kommend schlicht; Nummer und Text
  sind ein Button, die Timer-Chips daneben. Ein Primärbutton folgt dem
  Fortschritt: „Schritt n abhaken“ → „Fertig – Gericht wiegen“ → „Kochen
  abschließen“ → „Als Mealprep einräumen“.
- **Wiegen** als geführte Karte: 1. Topf, 2. Gewicht mit Topf, 3. netto und
  pro 100 g, 4. Teller-Rechner. Abgeschlossen: Karte „Fertig gekocht“,
  abgebrochen: Hinweis. Kein „Session“ mehr im UI.
- **Bildschirm anlassen:** `lib/keepAwake.ts` (Test) und
  `KeepAwakePlugin.java` (`FLAG_KEEP_SCREEN_ON` im UI-Thread), registriert in
  `MainActivity`. Im Browser `navigator.wakeLock` mit Neuanforderung nach
  `visibilitychange`. Standard an (`TODO(ANNahme)`), gilt nur, solange der
  Kochvorgang läuft, und wird beim Verlassen der Seite freigegeben.
- **Mealprep:** Tabs-Primitive, „Inventar“ ist Standard ohne Parameter (M1).
  Gruppen „Abgelaufen“, „Bald fällig“, „Kühlschrank“, „Tiefkühler“
  (`mhd.groupInventory`, `sortInventory`, `expiryStatus`, Test). Zeile:
  Rezept, Lagerort-Icon, Dose und Gewicht, „bis … · noch n Tage“ mit
  Status-Icon; „Verbraucht“ als Icon-Button, optimistisch, mit Rückgängig;
  Löschen im ⋮-Menü. Einräumen: `Segmented` „Gekocht“ | „Manuell“ (M3), nur
  abgeschlossene Kochvorgänge vorausgewählt, ein laufender zeigt „wird noch
  gekocht“ mit Link (M2); Manuell ohne Vorauswahl (`TODO(ANNahme)`).
  Haltbarkeit mit Icon + Text je Zutat (M4), kompakte Dosen-Karten,
  „Verteilt x von y g“ mit Balken in der Aktionsleiste, Warnung mit
  Schalter „Trotzdem einfrieren“, Änderungsschutz für die Aufteilung.
  Fehler am Ort mit „Erneut versuchen“ (lädt nur die Daten).
- **Gate:** `pytest` (255 bestanden, 2 übersprungen), `npm run check`,
  `npm test` (110), `npm run build`, `npm run build:native`: grün.
  `npm run apk` lief bis Gradle, Docker Desktop war aus: **`KeepAwakePlugin`
  ist nicht kompiliert.**
- **Matrix:** 10 Zustände (Kochmodus aktiv, Mengen offen, Wiegen mit Werten,
  abgeschlossen, abgebrochen; Mealprep Inventar, `?session=` fertig,
  `?session=` läuft, `?recipe=`, Manuell ohne Rezept) × 360/375/412 ×
  hell/dunkel × 100/130 % mit 1 Timer = 120 Läufe. Einziger Befund: das
  Datum im Inventar bei 360 px / 130 % auf 53 px gequetscht (`spill`);
  behoben, die fünf Mealprep-Zustände danach neu geprüft (60 Läufe, 0
  Befunde). **0 Kontrastbefunde**
  auf diesen Routen.
- **Zustände per gestubbtem `fetch`:** leeres Inventar, Gruppe
  „Abgelaufen“ und offline ohne Cache (beide Routen: Fehler am Ort mit
  „Erneut versuchen“, Offline-Banner) je 360 px × hell/dunkel × 100/130 %:
  0 Befunde. Verbraucht-Rollback bei fehlschlagendem PATCH, Autosave-Fehler
  mit „Erneut speichern“ und blockiertes Abschließen bei ungespeicherten
  Mengen geprüft. Offline nach dem Laden: Verbraucht und Einräumen gesperrt
  (`aria-describedby` auf den Banner), Löschen zeigt einen Hinweis.
- **APK-Stub (`window.Capacitor`):** aktiver Kochvorgang ruft
  `KeepAwake.keepOn`, der Menüschalter `allowSleep`/`keepOn`, Verlassen
  `allowSleep`; das Back-Event schließt Menü und Bestätigungsdialog, danach
  zurück zu `/`. „Back nach einem aus dem Menü geöffneten Dialog“ ließ im
  verborgenen Browser-Pane ein Overlay stehen – dort feuern weder
  `requestAnimationFrame` noch das `close`-Event eines `<dialog>` (auch auf
  `/rezepte/1`); auf dem Gerät **nicht geprüft**.
- **Ablauf** (Schritte → wiegen → abschließen → zwei Dosen einräumen →
  verbraucht → rückgängig) nur in dunkel bei 360 px durchgespielt.
- **Offen:** Wake Lock im Browser wurde im verborgenen Pane abgelehnt
  (`NotAllowedError`, still behandelt) – in Chrome am Handy prüfen;
  `KeepAwakePlugin` kompilieren und auf dem Gerät prüfen.

**11e – Vorrat, Zutaten, Einstellungen, Login, Fehler**

1. Vorrat: Zeilen mit MHD-Status, Hinzufügen-Sheet mit „Neue Zutat“ direkt
   (V1, V2); Tab „Was kann ich kochen?“ mit Rezeptbild und Badges (V3, V4).
2. Zutaten: App-Bar mit Zurück (Z4), Liste mit Werten und Badges ohne „Seed“
   (Z2, Z5), Lösch-Dialog mit Rezeptlinks (Z1), Scanner-Button mit Hinweis
   (Z3), Online-Treffer und Etikett-Foto im neuen Stil.
3. `IngredientForm` in Abschnitten (Basis, Nährwerte pro 100 g, Stück,
   Haltbarkeit) mit `NumberField` und „Bitte prüfen“-Markierung (F1, F2).
4. Einstellungen als gruppierte Liste (S1); Tara-Profile im Sheet; KI-Block
   und APK-Blöcke neu gegliedert.
5. Login und Fehlerseite (L1).

DoD: Zieltabelle vollständig erreicht; jede Route der Matrix in jedem Zustand
gesehen.

**Ergebnis 11e (09.12.2026):**
- **Vorrat:** Tabs-Primitive; Liste als eine Karte (Zutat, Menge, MHD mit
  Status-Icon + Text), Tap bearbeitet, Entfernen mit „Rückgängig“.
  „Zutat hinzufügen“ in der Aktionsleiste, im leeren Vorrat als einziger CTA
  (V5). Hinzufügen über `IngredientPickerScreen` (Vollbild wie im Editor);
  „Neue Zutat“ bzw. ein Online-Treffer legt die Zutat im selben Ablauf an und
  übernimmt sie (V1), danach Sheet mit Menge und MHD (V2). Eine Zutat, die
  schon im Vorrat ist, öffnet ihren Eintrag (der POST würde still
  überschreiben). „Was kann ich kochen?“ mit Rezeptbild und Badge als Icon +
  Text (V3, V4). Der alte `IngredientPicker` und `mhd.expiryClass` sind weg.
- **Zutaten:** App-Bar mit Zurück und Scanner (Z4); gesperrter Scanner mit
  Hinweis direkt unter der Suche, per `aria-describedby` (Z3); eine
  Listenkarte mit Werten, Badges ohne „Seed“ (Z2) und Gefrier-Eignung als
  Icon + Text (Z5); Löschen im ⋮-Menü mit Bestätigung; ein 409 öffnet „Wird
  in n Rezepten verwendet“ mit Links in den Editor (Z1, `blockingRecipes`,
  `TODO(ANNahme)`: Zuordnung über den Titel, Backend unverändert). „Neue
  Zutat“ in der Aktionsleiste, Ladefehler am Ort.
- **Zutat-Formular:** Abschnitte Basis, Nährwerte pro 100 g, Stück,
  Haltbarkeit, Eigenschaften (Schalter) mit `NumberField`/`Field`/`Select`;
  Nährwerte starten leer und sperren das Speichern, solange eins fehlt (F1);
  „Bitte prüfen“ als Icon + Text (F2). Etikett-Foto und Scanner auf Tokens
  und `Button`.
- **Änderungsschutz in Sheets:** `Dialog`/`Sheet` haben `dirty`; ✕, Esc,
  Hintergrund, APK-Zurück und „Abbrechen“ fragen dann „Änderungen
  verwerfen?“ (Zutat, Vorrat, Tara-Profil). Nebenbei: `Dialog` schließt jetzt
  synchron statt erst mit dem `close`-Event, das im Browser-Pane spät kam
  (ein schnelles Wiederöffnen scheiterte; vermutlich auch die offene Frage
  aus 11d „Back nach Dialog aus Menü“).
- **Einstellungen** als gruppierte Liste (S1): Verbindung (APK), Darstellung
  (Auswahlliste), Küche (Tara-Profile mit Sheet, Zutaten), KI (Anbieter als
  Select, Felder als `Field`, Änderungsschutz), Daten (Export, Import), Info
  (Status-Badge). Kein „Kochsession“ mehr.
- **Login und Fehlerseite** (L1): Card mit `Field`/`Button`, Fehler am Feld;
  Fehlerseite als Empty-State mit „Zur Rezeptübersicht“ und bei anderen
  Fehlern „Erneut versuchen“.
- **SPEC:** §9.0 (keine Emojis, Änderungsschutz in Sheets), §9.7, §9.8, §9.9.
- **Gate:** `pytest` (255 bestanden, 2 übersprungen), `npm run check`,
  `npm test` (115), `npm run build`, `npm run build:native`: grün. `npm run
  apk` nicht gelaufen: Docker Desktop war aus (`KeepAwakePlugin` aus 11d
  weiter nicht kompiliert).
- **Matrix:** 23 Zustände (Vorrat: Liste, Kochen-Tab, leer, leer/Kochen,
  Inspiration, Ladefehler, Picker, Bearbeiten, Neue Zutat aus dem Picker;
  Zutaten: Liste, Suche, keine Treffer, Ladefehler, Bearbeiten,
  Pflichtfeld-Fehler, 409-Dialog, Verwerfen-Rückfrage; Einstellungen, Tara
  bearbeiten, Tara neu; Login, Login-Fehler; 404) × 360/375/412 ×
  hell/dunkel × 100/130 % = 276 Läufe: 0 Befunde, Kontrast eingeschlossen.
  Nach den letzten Korrekturen 7 Zustände erneut über alle 12 Kombinationen
  sowie 11 Overlay-Zustände (mit Editor-Picker und Mealprep-Menü) in 3
  Kombinationen: 0 Befunde.
- **APK-Stub (`window.Capacitor`):** 34 Prüfungen grün: Zurück schließt
  Scanner (ML-Kit-Aufruf), Zutat-Sheet, Etikett-Sheet darüber (nur das
  oberste), Menü, Bestätigung, 409-Dialog, Picker, Mengen-Sheet,
  Tara-Sheet; bei Eingaben fragt Zurück erst, ein zweites Zurück schließt nur
  die Rückfrage (Eingabe bleibt); Unterseite → Elternseite, Hauptseite →
  `exitApp`; KI-Block „auf diesem Handy“ sichtbar.
- **Zusatzprüfungen:** Scanner (APK: leer, „nicht gefunden“, „Gefunden“)
  und APK-Einstellungen mit/ohne Server hell 100 % / dunkel 130 %: 0
  Befunde. V1 komplett: Picker → „neu anlegen“ → Speichern → Mengen-Sheet →
  Zeile → Entfernen → „Rückgängig“ (Server hat den Eintrag wieder).
  Regressionen am gemeinsamen `Dialog` (APK-Stub): Rezept löschen
  (Abbrechen, sofort wieder öffnen, Zurück, Fokus zurück aufs ⋮), Editor
  dirty → Zurück fragt → „Verwerfen“ verlässt ihn, Kochen abbrechen
  (Zurück, Bestätigen), Mealprep löschen: alles grün. Echte Esc-Taste:
  unverändertes Sheet schließt (Fokus zurück auf „Neue Zutat“), geändertes
  fragt, zweites Esc schließt nur die Rückfrage. Nicht im Matrix-Lauf: das
  Etikett-Sheet im Fehler-/„keine Tabelle“-Zustand (nur geöffnet/geschlossen).
- **Screenshots** bei 360 px hell und dunkel angesehen, dazu eine
  Abschneide-Sonde (Ellipse/Zeilenlimit, umbrechende Fußleisten), die der
  ui-check nicht kennt. Korrigiert: „System“ (Design jetzt als Auswahlliste),
  „OpenRouter“ (Anbieter als Select), „Kochgeschirr | Vorratsdose“ (Select),
  Fußleiste des Zutat-Sheets bei 100 % („Anlegen“, Fokus aufs erste leere
  Feld). Bewusst gelassen: bei 130 % stapeln sich die zwei Fußleisten-Knöpfe
  der Sheets, sehr lange Rezeptnamen und „„…“ online suchen“ enden mit „…“.
- **Offen:** Handy (APK zuerst); `npm run apk`.

**11f – Verifikation & Doku**

1. Volle Matrix mit dem erweiterten Skript, dazu 320 px einmal.
2. Endtabelle: je Bildschirm alle 10 Kriterien mit Beleg (Skript-Lauf,
   Messwert, Screenshot, Tap-Zahl).
3. `build:native`, ein APK-Build (`npm run apk`) und der APK-Ablauf im
   Browser mit nachgebautem `Capacitor` über alle Routen.
4. Docs: AGENTS.md, SPEC §2 und §9 vollständig nachgezogen.
5. Liste für den Handy-Test, **zuerst die APK**, dann die PWA: Zurück-Taste
   und -Geste schließen Overlays, Bildschirm bleibt an, Vibration, Safe
   Areas (edge-to-edge), Tastatur über Feldern, ML-Kit-Scanner,
   Etikett-Foto. Danach in der PWA: offline neu laden (aus 11a offen).

DoD: Endtabelle zeigt für jeden Bildschirm 10/10; alle Checks grün.

### Entscheidungen (vor 11a)

| # | Frage | Empfehlung |
|---|---|---|
| 1 | Markenfarbe | Warmes Amber behalten, als Fläche dunkler (#B45309, dunkel #F59E0B). |
| 2 | Makro-Farben | Blau/Petrol/Pink statt Himmelblau/Amber/Rosé (Abstand zur Marke, farbsehschwäche-fest). |
| 3 | Übersicht auf dem Handy | Kompakte Listenkarten statt 16:9-Karten; Grid ab `sm`. |
| 4 | Zahlen, die sich ändern | DM Mono 500 nur für Ziffern (≤ 9 KB). |
| 5 | Kochmodus | Wake Lock mit Schalter; „Kochen abbrechen“ ins Menü; „Mengen anpassen“ eingeklappt über den Schritten; Primärbutton „Schritt n abhaken“, am Ende „Fertig – Gericht wiegen“. |
| 6 | Emojis | Alle durch Icon + Text ersetzen (betrifft die in §9 genannten 🟢🟡🔴⚪❄️🥩🍚⏱📷). |
| 7 | Bottom-Nav | Auf dem Handy nur auf den Hauptseiten (Rezepte, Vorrat, Mealprep, Einstellungen); Detail, Editor, Kochmodus und Zutaten mit App-Bar + Zurück. Die Sidebar ab `md` bleibt überall. |
| 8 | Timer | Volle Leiste in der `BottomStack` (über Aktionsleiste bzw. Nav) statt Pill unten rechts. |
| 9 | Nav-Label für Einstellungen | „Mehr“ (`more_horiz`), weil „Einstellungen“ bei 360 px nicht in den Nav-Platz passt (G13); Seitentitel und Sidebar bleiben „Einstellungen“. |

### Nicht Teil der Phase

Neue Fachfunktionen außer den markierten SPEC-Änderungen; APK-Ausbaustufe B
(Offline-Schreiben); Backend-Änderungen (keine nötig, sonst im Bericht);
iOS; App-Icon und Logo (bleiben); Swipe-Gesten; neue Runtime-Dependencies;
Playwright, axe-core o. Ä. als Dependency (das Skript läuft im eingebauten
Browser).

---

## English

**Goal:** every screen, overlay and state passes all ten criteria below,
proven by the check script, measurements and screenshots. No new feature
beyond the marked SPEC changes, no new runtime dependency (fonts are assets,
`lucide-svelte` goes away). Finding IDs (G1 …, U1 …) refer to the German
tables above; file and line references are the same.

### Rubric

Pass/fail per screen, no partial credit: (1) clarity, (2) efficiency (tap
targets of the task table), (3) states (loading skeleton, empty with action,
inline error with retry, offline with writes disabled and explained),
(4) error tolerance (undo for reversible, confirm for final, no silent loss,
no duplicates), (5) consistency (one dialog, sheet, menu and tab type; only
Material Symbols, no emoji), (6) WCAG 2.2 AA (text 4.5:1, icons, field
borders and large text 3:1, visible focus, focus trap + Esc + focus return,
ARIA, 44 px targets, reflow at 320 px), (7) phone ergonomics (primary action
in thumb reach, no fixed element covering content or another fixed element,
safe areas, right keyboard), (8) readability (type scale only, nothing under
12 px, changing numbers don't jump), (9) perceived speed (pressed state, no
theme flash, no layout shift), (10) aesthetics and dark mode (tokens only,
brand colour only for actions and selection, a designed dark theme).
Matrix: every screen in every state at 360/375/412 px, light/dark, font
100/130 %, plus 320 px once.

### Current state (provisional)

From a sample (all code, browser at 375 px light, detail also dark), only
criteria that demonstrably fail are counted, so these are upper bounds:
global failures on 6, 8, 9 and 10 cap every screen at 6/10. Overview 4,
detail 3, editor 2, cooking mode 2, mealprep 2, pantry 3, ingredients 3,
settings 5, timer dock 4, overlays 4. The states not seen yet are listed in
the German section and are step 0 of 11a.

### Findings (summary)

- **High:** G1 primary fill contrast (3.19:1, banner 2.15:1), G2 nav shows
  nothing active on sub-routes, G3 dock and toasts cover the sticky CTAs
  (verified), G4 six home-made overlays without focus trap or back handling,
  E1 a failed image upload after a successful create makes the next save
  create a **second** recipe, V1 pantry "new ingredient" ends in a toast dead
  end.
- **Medium:** G5 theme flash, no system listener; G6 no type scale; G7 emoji
  mixed with icons; G8 no focus style or reduced motion; G9 toasts without
  undo; G12 editor discards changes silently; U1/U2 overview filters eat
  ~300 px and get lost, big cards; D1–D3 detail back link, menu, 20 px
  checkbox; E2–E4 editor rows ~240 px, picker overflows sheets, too many
  fixed bars; F1–F3 number fields snap to 0, small grey labels, long modal
  without Esc; K1–K5 cooking mode "Beenden" ambiguity, form before steps,
  explicit save, only the number circle toggles, no wake lock; T1 dock
  timer; M1–M3, M5 mealprep default tab, wrong preselection, tabs vs radio
  look alike, button wall; V2 pantry sheet; Z1 delete conflict as a toast.
- **Low:** the rest (U3–U5, D4–D6, E5–E8, K6–K7, T2, M4, V3–V4, Z2–Z5, S1,
  L1, G10–G11), and G13: the nav label "Einstellungen" does not fit a
  360 px slot at 12 px.

### Design system

- **Fonts, self-hosted** (no runtime request to Google; GDPR, offline in PWA
  and APK): DM Sans variable (61 KB latin + 31 KB latin-ext on demand),
  Material Symbols Rounded subset (~13 KB for ~70 icons,
  `font-display: block`, fixed icon box), DM Mono 500 digits only for
  changing numbers (decision 4; DM Sans as served has no working tabular
  figures, measured). Downloaded once by `frontend/scripts/fetch-fonts.mjs`,
  committed with licences (OFL 1.1, Apache 2.0) and a `fonts.lock.json`;
  `woff2` added to the Workbox precache; preload in `app.html`.
- **Colour tokens** as in the German table: warm neutrals, primary #B45309
  (white 5.02:1) / dark #F59E0B (dark text 8.14:1), macros protein #2563EB,
  carbs #0D9488, fat #DB2777 (dark #60A5FA, #2DD4BF, #F472B6; ≥ 3:1 as
  graphics, ΔE ≥ 15 under simulated colour-vision deficiency). Status always
  icon + text.
- **Type scale:** Display 40/44, Title L 28/34, Title M 20/26, Title S 17/22,
  Body XL 18/28 (current cooking step), Body L 16/24, Body M 15/22, Label L
  15/20, Label M 13/16, Caption 12/16 (nav labels in 600).
- **Shape and motion:** 4 px grid, radii 8/12/20/full, two shadows (borders
  in dark mode), 120/200/300 ms, overlays in the top layer.
- **Primitives** in `src/lib/components/ui/` (list in the German section),
  and the full Lucide → Material Symbols mapping table there.
- **Mockup deviations** (chips 40 px, some icon buttons 44 px, action
  buttons 52 px, timer digits 22/26, one 16 px radius) are listed in the
  German section; the plan wins.

### Sub-phases

**Target: APK first** (decided 2026-12-08, after 11a). The APK runs the
Android System WebView (Chromium), so the built-in browser still covers
rendering. Each sub-phase solves the WebView differences for the APK first,
without breaking the PWA: the back button goes to Capacitor, not
CloseWatcher; no `navigator.wakeLock`; no service worker. Native gaps get
small own plugins like `SecureKeyPlugin`, with no new dependency. The gate
adds `npm run build:native` and the APK flow with a stubbed
`window.Capacitor` on the routes a sub-phase touches; 11b adds the
back-button handling, 11d keep-screen-on via `FLAG_KEEP_SCREEN_ON`, and the
11f phone check runs on the APK first.

Each ends with the same gate, then **stop and report**: `pytest`,
`npm run check`, `npm test`, `npm run build`, `ui-check.js` with 0 findings
over the matrix (extended with contrast, fixed-element overlap, focus and
icon-box checks), screenshots at 360 px light and dark. SPEC changes are
written in the sub-phase that implements them.

- **11a Foundation:** step 0 inventory of unseen states; fonts + script +
  precache; `Icon` + typed names + test, replace all 54 Lucide icons and
  remove `lucide-svelte`; tokens; focus, reduced motion, pre-paint theme
  script; primitives; dev-only gallery route; extended check script;
  AGENTS.md.
  *Done 2026-12-08* (details in the German "Ergebnis 11a"): fonts,
  tokens, icons, primitives and gallery are in; the old checks and
  fixed-overlap/focus/icon-missing show 0 findings over 12 routes (stress
  recipe and cooking mode included) × 360/375/412 × light/dark × 100/130 %.
  The new contrast check reports 156 findings per width. All of them sit on
  old Tailwind classes that already failed before 11a (amber-600 fills 3.2:1
  = G1, macro chips, `zinc-500` on `zinc-100`). They are the baseline for
  11b–11e. The few spots that 11a's warmer background pushed below 4.5:1
  now use `text-text-3`. Offline reload of the PWA could not be
  verified: after unregistering an old service worker, every new
  registration in the built-in browser failed before reaching the server.
  This check stays open, in your own Chrome or in the phone check.
- **11b Shell:** nav prefix matching, `BottomStack` (snackbar → timer bar →
  page action bar → nav), timer bar, snackbar with undo where an existing
  endpoint can reverse it, all overlays on `Dialog`/`Sheet`/`Menu`, app bar
  with back logic, on phones the nav only on the main pages (settings
  labelled "Mehr"), unsaved-changes guard, neutral
  offline banner, optional view transitions.
  *Done 2026-12-08* (details in the German "Ergebnis 11b"):
  gate green; matrix 0 findings apart from the contrast baseline on
  old page content (124 per width, down from 156), shell
  itself 0; fixed-overlap and covered 0 with 1 and 10 timers; keyboard pass
  and stubbed-Capacitor back flow pass for every overlay (scanner, label
  photo and import with stubbed camera/key), offline state checked; `BackButtonPlugin` compiles in `npm run apk`, not run on
  a phone; view transitions skipped.
- **11c Recipes:** overview (chip row, filter sheet, URL state, list cards),
  detail (checklist rows, stepper, macro panel, action bar "Einräumen" |
  "Kochmodus starten"), editor
  (full-screen, compact rows, full-screen picker, `NumberField`, E1 fix,
  dirty guard).
  *Done 2026-12-08* (details in the German "Ergebnis 11c"): gate green,
  140-run matrix and 48 overlay runs with 0 findings, E1 proven in the
  browser; screenshots at 360 px not reviewed.
- **11d Cooking & mealprep:** progress bar, "Mengen anpassen" collapsed
  above the steps with autosave, whole-card toggle, a primary button
  "Schritt n abhaken" that becomes "Fertig – Gericht wiegen", wake lock,
  cancel in the menu, guided completion; inventory as the
  default tab, grouped rows with undo, segmented source, correct
  preselection; optimistic updates.
  *Done 2026-12-09* (details in the German "Ergebnis 11d"):
  gate green; 120-run matrix over ten cooking/mealprep states, 0 contrast
  findings, one spill fixed; full flow cook → weigh → store → consumed →
  undo checked; keep-screen-on via `lib/keepAwake.ts` and
  `KeepAwakePlugin.java`, the plugin not compiled (Docker was off).
- **11e Pantry, ingredients, settings, login, error:** inline ingredient
  creation, coverage badges, delete dialog with recipe links, sectioned
  ingredient form, grouped settings.
  *Done 2026-12-09* (details in the German "Ergebnis 11e"): gate green
  (`npm run apk` not run, Docker was off); 276-run matrix over 23 states
  with 0 findings; 34 stubbed-APK back checks pass; sheets with input ask
  before discarding; `Dialog` now finishes closing synchronously.
- **11f Verification & docs:** full matrix plus 320 px, final table with
  evidence per criterion, `build:native` flow, AGENTS.md and SPEC §2/§9,
  phone checklist.

### Decisions (before 11a)

Recommended: (1) keep warm amber, darker as a fill; (2) blue/teal/pink
macros; (3) compact list cards on phones; (4) DM Mono digits; (5) wake lock,
cancel in the menu, amounts collapsed above the steps, a primary button that
follows progress; (6) replace all emoji with icon + text; (7) on phones the
nav only on the main pages, an app bar with back elsewhere, the `md` sidebar
everywhere; (8) a full-width timer bar in the bottom stack; (9) nav label
"Mehr" instead of "Einstellungen" (G13).

### Not part of this phase

New features beyond the marked SPEC changes, APK stage B, backend changes
(none expected), iOS, app icon and logo, swipe gestures, new runtime
dependencies, Playwright or axe-core as a dependency.
