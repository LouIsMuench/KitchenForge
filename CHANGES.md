# CHANGES.md – Änderungsliste KitchenForge

## C1 – PWA muss installierbar sein (Chrome/Android)

> **Erledigt** (Commit `03093ef`). `id: "/"` ergänzt, Icons über
> `backend/scripts/generate_pwa_icons.py` als echte PNGs neu erzeugt
> (192/512/512-maskable + apple-touch-icon), Service Worker war bereits im
> Production-Build registriert und hatte einen Fetch-Handler — beides gegen
> einen gebauten Bundle über uvicorn verifiziert.

Problem: Am Handy wird nur "Zum Startbildschirm hinzufügen" (Shortcut)
angeboten, nicht "App installieren".
Umsetzung:
- Manifest prüfen/fixen: name, short_name, id: "/", start_url: "/",
  scope: "/", display: "standalone", theme_color #d97706, background_color.
- Echte PNG-Icons generieren (192x192, 512x512, plus 512x512 maskable mit
  Safe-Zone-Padding) – z. B. per Pillow-Skript aus einem Quell-Icon.
- Service Worker muss im Production-Build registriert sein und einen
  Fetch-Handler haben; nach Deploy ggf. einmal hart neu laden (SW-Update).
DoD: Chrome/Android zeigt "App installieren". Nach Installation startet die
App standalone ohne Browser-UI. DevTools > Application > Manifest zeigt
keine Fehler/Warnungen.

## C2 – Barcode-Scanner sichtbar und robust

> **Erledigt** (Commit `2a03974`). `scanBlocker()` prüft `BarcodeDetector`,
> `isSecureContext` und Kamera und liefert den Hinweistext; der Button auf
> `/zutaten` ist immer sichtbar, nur deaktiviert, der Hinweis steht auch im
> Zutaten-Formular. Formate auf `['ean_13','ean_8','upc_a','upc_e']` reduziert.

Problem: Scanner-Button ist nicht auffindbar.
Umsetzung:
- Prüfen: Feature-Detection auf window.BarcodeDetector UND
  window.isSecureContext. Button NICHT mehr komplett ausblenden, sondern
  deaktiviert mit Hinweis-Tooltip: "Scanner benötigt HTTPS (Tailscale-URL)
  und Chrome".
- Button liegt auf /zutaten (Formular-Modal) – zusätzlich Hinweistext dort.
- BarcodeDetector-Formate: ['ean_13', 'ean_8', 'upc_a', 'upc_e'].
DoD: Über die Tailscale-HTTPS-URL erscheint der aktive Scan-Button auf
/zutaten, Scan einer EAN befüllt das Zutaten-Formular. Über http://LAN-IP
erscheint der deaktivierte Button mit Hinweis.

## C3 – Kein Toast beim Timer-Start

> **Erledigt** (Commit `61b0bbb`). Der Erfolgs-Toast in `TimerChips.start()`
> ist entfernt; Fehler-Toasts bleiben unverändert.

Der grüne Erfolgs-Toast beim Starten eines Timers wird ersatzlos entfernt.
Fehler-Toasts bleiben. Visuelles Feedback = Timer erscheint im Dock.

## C4 – Timer-Label kürzen

> **Erledigt** (Commit `aa4f85e`). `stepTimerLabel(n)` liefert nur noch
> `"Schritt {n}"`; SPEC.md Abschnitt 9.2 ist angepasst.

Timer-Label ist ab jetzt NUR "Schritt {n}" – kein Rezepttitel mehr.
SPEC.md Abschnitt 9.2 entsprechend anpassen.

## C5 – Portions-Skalierung in den Kochmodus übernehmen

> **Erledigt** (Commit `408516d`). `POST /api/recipes/{id}/cook-sessions`
> akzeptiert `{ "scale_factor": f }` (0,5–10, Default 1.0), der Snapshot
> speichert `amount_g × f` auf 1 Nachkommastelle, `CookSession.scale_factor`
> kommt per guarded `ALTER TABLE` (keine Daten gelöscht), die Detailseite sendet
> den Stepper-Faktor mit und der Kochmodus zeigt das Badge `skaliert ×{f}`.
> SPEC.md Abschnitte 5, 6.4, 7 und 9.4 sind angepasst.

Problem: Auf der Detailseite hochskalierte Portionen gehen beim Start des
Kochmodus verloren.
Umsetzung:
- POST /api/recipes/{id}/cook-sessions akzeptiert Body
  { "scale_factor": float } mit Validierung 0.5 <= f <= 10 (Default 1.0).
- Snapshot in CookSessionIngredient speichert amount_g * scale_factor
  (gerundet auf 1 Nachkommastelle); raw_total_weight_g entsprechend.
- CookSession bekommt Spalte scale_factor (float, Default 1.0) –
  Migration per guarded ALTER TABLE in db.py (keine Daten löschen).
- Frontend: "Kochmodus starten" sendet den aktuellen Stepper-Faktor mit.
- Kochmodus zeigt Badge "skaliert ×{f}", wenn f != 1.0.
- SPEC.md Abschnitte 6.4 und 7 (Endpunkt-Tabelle) aktualisieren.
DoD: Detailseite 8 statt 4 Portionen → Kochmodus startet mit verdoppelten
Mengen, Basisrezept unverändert.